import json

import yaml

from conftest import CONFIG
from techdocs.config import load_settings
from techdocs.evaluation.metrics import PRF, Scores, format_metric, prf
from techdocs.evaluation.runner import run_evaluation
from techdocs.llm import RecordingProvider
from techdocs.pipeline import Pipeline, build_services

GOLD = {
    "entities": [
        {"type": "product", "name": "P-200"},
        {"type": "part", "name": "SK-40", "page": 1},
        {"type": "standard", "name": "ISO 9906"},
    ],
    "relations": [{"source": "SK-40", "type": "compatible_with", "target": "P-200"}],
}


def test_prf():
    scores = prf({"a", "b", "c"}, {"b", "c", "d", "e"})
    assert (scores.tp, scores.fp, scores.fn) == (2, 1, 2)
    assert scores.precision == 2 / 3
    assert scores.recall == 0.5


def test_empty_ground_truth_evaluates_nothing(tmp_path):
    assert run_evaluation([CONFIG], tmp_path / "missing.jsonl", tmp_path / "out") == {}


def test_evaluation_runs_offline_on_recorded_responses(tmp_path, pump_pdf, fake_llm):
    # A config that stores recordings in tmp_path.
    raw = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    raw["llm"]["recordings_dir"] = str(tmp_path / "recordings")
    raw["llm"]["model"] = "fake-model"
    config = tmp_path / "pipeline.yaml"
    # sort_keys=True on purpose: stage order must not depend on key order in the YAML.
    config.write_text(yaml.safe_dump(raw, sort_keys=True), encoding="utf-8")

    # Record the LLM response once, as `--llm gemini --record` would.
    settings = load_settings(config)
    settings.storage.path = tmp_path / "record.db"
    recorder = RecordingProvider(fake_llm, settings.llm.recordings_dir)
    Pipeline(settings, build_services(settings, llm=recorder)).run(pump_pdf)

    # Ground truth: SK-40 with the bbox the grounding stage found.
    [seal_kit] = build_services(settings).store.find("SK-40")
    gold = {"file": str(pump_pdf), **GOLD}
    gold["entities"][1]["bbox"] = seal_kit.evidence.bbox.as_list()
    ground_truth = tmp_path / "ground_truth.jsonl"
    ground_truth.write_text(json.dumps(gold) + "\n", encoding="utf-8")

    summary = run_evaluation([config], ground_truth, tmp_path / "out")
    metrics = summary["baseline"]
    assert metrics["entity_recall"] == 1.0
    assert metrics["entity_precision"] == 0.6  # 3 of 5 predicted entities are in the gold set
    assert metrics["relation_recall"] == 1.0
    assert metrics["type_accuracy"] == 1.0
    assert metrics["grounding_hit_rate"] == 1.0
    assert metrics["ungrounded"] == 1
    assert len(fake_llm.prompts) == 1  # evaluation replayed the recording, no live call
    assert list((tmp_path / "out").glob("*/summary.json"))


def test_report_shows_the_counts_behind_each_ratio():
    values = Scores(PRF(tp=36, fp=2, fn=2), PRF(tp=29, fp=4, fn=2), 37, 38).as_dict()
    assert format_metric(values, "entity_precision") == "0.947 (36/38)"
    assert format_metric(values, "relation_precision") == "0.879 (29/33)"
    assert format_metric(values, "relation_recall") == "0.935 (29/31)"
    assert format_metric(values, "grounding_hit_rate") == "0.974 (37/38)"
    assert format_metric(values, "ungrounded") == "0"


def _grounded(id_, type_, name, value=None, box=None):
    from techdocs.extraction.schema import ExtractedEntity, GroundedEntity
    from techdocs.models import BBox, Evidence

    evidence = (
        Evidence(file="d.pdf", page=1, bbox=BBox.from_list(box), quote=name, score=1.0)
        if box
        else None
    )
    entity = ExtractedEntity(id=id_, type=type_, name=name, value=value, page=1)
    return GroundedEntity(entity=entity, evidence=evidence)


def test_each_error_is_counted_once():
    from techdocs.evaluation.metrics import GoldDocument, score_document
    from techdocs.extraction.schema import ExtractionResult

    box = [10.0, 10.0, 50.0, 20.0]
    gold = GoldDocument.model_validate(
        {
            "file": "d.pdf",
            "entities": [
                {"type": "product", "name": "M-55", "page": 1, "bbox": box},
                {
                    "type": "parameter",
                    "name": "Rated power",
                    "value": "5.5 kW",
                    "page": 1,
                    "bbox": box,
                },
                {
                    "type": "parameter",
                    "name": "Max. flow",
                    "value": "12 m³/h",
                    "page": 1,
                    "bbox": box,
                },
                {"type": "part", "name": "BR-12", "page": 1, "bbox": box},
            ],
        }
    )
    grounded = [
        _grounded("e1", "part", "M-55", box=box),  # found, wrong type
        _grounded("e2", "parameter", "Rated power", "7.5 kW", box=box),  # wrong value
        _grounded("e3", "parameter", "Max. flow", "12 m3/h", box=[300, 300, 340, 310]),
    ]  # BR-12 missed
    scores = score_document(gold, ExtractionResult(entities=[g.entity for g in grounded]), grounded)

    # Found by name, whatever the type: 3 of 4, and nothing extra.
    assert (scores.entities.tp, scores.entities.fp, scores.entities.fn) == (3, 0, 1)
    assert (scores.types_correct, scores.types_total) == (2, 3)
    # m³ and m3 are the same value; 7.5 kW is not 5.5 kW.
    assert (scores.values_correct, scores.values_total) == (1, 2)
    # Grounding is scored on the 3 found entities; the missed BR-12 is not a grounding miss.
    assert (scores.grounding_hits, scores.grounding_total) == (2, 3)


def test_evaluation_refuses_files_outside_the_ground_truth(tmp_path):
    import pytest

    from techdocs.errors import TechDocsError

    ground_truth = tmp_path / "ground_truth.jsonl"
    ground_truth.write_text(json.dumps({"file": "samples/a.pdf"}) + "\n", encoding="utf-8")
    with pytest.raises(TechDocsError, match="b.pdf"):
        run_evaluation([CONFIG], ground_truth, tmp_path / "out", files=["b.pdf"])


def test_demo_benchmark_leaves_out_a_candidate_without_recordings(tmp_path):
    """A candidate that cannot be replayed on every document must not stop the demo."""
    from conftest import REPO
    from techdocs.demo import ensure_evaluation

    [line] = [
        json.loads(raw)
        for raw in (REPO / "eval" / "ground_truth.jsonl").read_text(encoding="utf-8").splitlines()
        if "pump_p200.pdf" in raw
    ]
    line["file"] = str(REPO / line["file"])
    ground_truth = tmp_path / "ground_truth.jsonl"
    ground_truth.write_text(json.dumps(line) + "\n", encoding="utf-8")
    configs = []
    for name, model in [("baseline", None), ("unrecorded", "no-such-model")]:
        config = tmp_path / f"{name}.yaml"
        model_line = f"  model: {model}\n" if model else ""
        config.write_text(
            f"extends: {CONFIG.as_posix()}\nllm:\n"
            f"  recordings_dir: {(REPO / 'recordings').as_posix()}\n{model_line}",
            encoding="utf-8",
        )
        configs.append(config)

    saved = ensure_evaluation(tmp_path / "evaluation.json", configs, ground_truth, tmp_path)
    assert [run["label"] for run in saved["runs"]] == ["baseline"]
    assert saved["runs"][0]["metrics"]["entities_gold"] == len(line["entities"])


def test_demo_graph_holds_exactly_the_samples(tmp_path, fake_llm, monkeypatch):
    from conftest import PUMP_LINES, write_pdf
    from techdocs import demo
    from techdocs.pipeline import build_services as real_build_services

    samples = tmp_path / "samples"
    samples.mkdir()
    pump = write_pdf(samples / "pump.pdf", [PUMP_LINES])
    settings = load_settings(CONFIG)
    settings.storage.path = tmp_path / "graph.db"
    monkeypatch.setattr(demo, "build_services", lambda s: real_build_services(s, llm=fake_llm))

    demo.ensure_graph(settings, samples)
    # An old version of the sample stored under another path stays only until the next run.
    old = write_pdf(tmp_path / "old_pump.pdf", [[*PUMP_LINES, "Revision A"]])
    services = real_build_services(settings, llm=fake_llm)
    Pipeline(settings, services).run(old)
    assert services.store.stats()["documents"] == 2
    services.store.close()

    demo.ensure_graph(settings, samples)
    services = real_build_services(settings, llm=fake_llm)
    assert [d.file for d in services.store.documents()] == [pump.name]
    services.store.close()
