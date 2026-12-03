"""The quickstart path on the real samples and recordings: ingest, ask, graph, API."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import CONFIG, REPO
from techdocs.api.app import create_app
from techdocs.cli import main
from techdocs.config import load_settings

pytest.importorskip("rapidocr", reason="the scanned sample needs the [ocr] extra")
pytestmark = pytest.mark.ocr

QUESTION = "Which pump models are compatible with seal kit SK-40?"


@pytest.fixture(scope="module")
def config(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A config that extends the baseline, with the graph in a temporary folder."""
    tmp = tmp_path_factory.mktemp("demo")
    path = tmp / "pipeline.yaml"
    path.write_text(
        f"extends: {CONFIG.as_posix()}\n"
        "llm:\n"
        f"  recordings_dir: {(REPO / 'recordings').as_posix()}\n"
        "storage:\n"
        f"  path: {(tmp / 'graph.db').as_posix()}\n",
        encoding="utf-8",
    )
    assert main(["ingest", str(REPO / "samples"), "--config", str(path)]) == 0
    return path


def test_ask_cites_the_source_region(config, capsys, tmp_path):
    assert main(["ask", QUESTION, "--config", str(config), "--preview", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "P-200" in out and "P-250" in out
    assert "pump_p200.pdf, page 2" in out
    assert (tmp_path / "citation_1.png").stat().st_size > 0


def test_graph_shows_relations(config, capsys):
    assert main(["graph", "SK-40", "--config", str(config)]) == 0
    assert "--compatible_with--> P-250" in capsys.readouterr().out


def test_api_answers_a_recorded_question(config, tmp_path):
    client = TestClient(create_app(load_settings(config), upload_dir=tmp_path))
    response = client.post("/api/ask", json={"question": QUESTION})
    assert response.status_code == 200
    citations = response.json()["citations"]
    assert {c["label"] for c in citations} >= {"P-200", "P-250"}
    # Local file paths stay on the server.
    assert all("path" not in c for c in citations)


def test_unrecorded_question_is_answered_from_the_graph(config, capsys):
    assert main(["ask", "Which parts belong to motor M-55?", "--config", str(config)]) == 0
    out = capsys.readouterr().out
    assert "graph answer, no LLM" in out
    assert "TB-2 part of it" in out


def test_api_lists_recorded_questions(config, tmp_path):
    client = TestClient(create_app(load_settings(config), upload_dir=tmp_path))
    questions = client.get("/api/questions").json()
    assert QUESTION in questions
    assert len(questions) == 6
    # Recorded on the held-out documents, so it cannot replay on this graph.
    assert "Which oil separator replaces OS-22?" not in questions


def test_api_serves_facts_evidence_and_documents(config, tmp_path):
    client = TestClient(create_app(load_settings(config), upload_dir=tmp_path))
    found = client.get("/api/facts", params={"name": "SK-40"}).json()
    [seal_kit] = [f for f in found if f["name"] == "SK-40" and f["file"] == "pump_p200.pdf"]
    assert "path" not in seal_kit
    assert "P-250" in {r["other_name"] for r in seal_kit["relations"]}

    fact = client.get(f"/api/facts/{seal_kit['id']}").json()
    assert fact["evidence"]["page"] == 2
    preview = client.get(f"/api/facts/{seal_kit['id']}/preview.png")
    assert preview.headers["content-type"] == "image/png" and preview.content[:4] == b"\x89PNG"
    assert client.get("/api/facts/999999").status_code == 404

    documents = client.get("/api/documents").json()
    assert len(documents) == 10 and all("path" not in d for d in documents)
    assert {d["title"] for d in documents} >= {"Seal kit SK-40", "Service bulletin SB-017"}
    pdf = client.get(f"/api/documents/{documents[0]['id']}/file")
    assert pdf.headers["content-type"] == "application/pdf"
    facts = client.get(f"/api/documents/{documents[0]['id']}/facts").json()
    assert facts and all(f["document_id"] == documents[0]["id"] for f in facts)
    thumbnail = client.get(f"/api/documents/{documents[0]['id']}/pages/1.png")
    assert thumbnail.content[:4] == b"\x89PNG"
    assert client.get(f"/api/documents/{documents[0]['id']}/pages/99.png").status_code == 404


def test_api_merges_entities_across_documents(config, tmp_path):
    client = TestClient(create_app(load_settings(config), upload_dir=tmp_path))
    graph = client.get("/api/graph").json()
    entities = {e["name"]: e for e in graph["entities"]}

    # The pump is named by its datasheet, the motor, the seal kit, the bulletin and the manual.
    pump = entities["P-200"]
    assert pump["type"] == "product" and len(pump["documents"]) == 5
    # The bulletin lowers a rating the datasheet states; both values are kept.
    [conflict] = pump["conflicts"]
    assert conflict["name"] == "Max. fluid temperature"
    assert {(r["file"], r["value"]) for r in conflict["ratings"]} == {
        ("pump_p200.pdf", "90 °C"),
        ("bulletin_sb017.pdf", "80 °C"),
    }
    # Parameters are ratings, not entities, and every cited fact leads to an entity.
    assert all(e["type"] != "parameter" for e in graph["entities"])
    assert graph["facts"][str(conflict["ratings"][0]["fact_id"])] == pump["key"]
    links = {(link["source"], link["type"], link["target"]) for link in graph["links"]}
    assert ("m-55", "compatible_with", "d7-075") in links


def test_store_survives_concurrent_requests(config):
    """The API serves requests from a thread pool over one SQLite connection."""
    from concurrent.futures import ThreadPoolExecutor

    from techdocs.graph.store import GraphStore

    store = GraphStore(load_settings(config).storage.path)
    ids = [d.id for d in store.documents()] * 20
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(store.document_facts, ids))
    assert all(results)
    store.close()


def test_qa_evaluation_replays_every_answer(config, tmp_path):
    from techdocs.evaluation.qa import load_cases, score_answer, summarize_qa
    from techdocs.pipeline import build_services
    from techdocs.qa.answer import Answerer

    settings = load_settings(config)
    services = build_services(settings)
    answerer = Answerer(services.store, services.llm, settings)
    cases = load_cases(REPO / "eval" / "qa.jsonl")
    summary = summarize_qa([score_answer(c, answerer.ask(c.question)) for c in cases])
    services.store.close()
    assert summary["model_answers"] == len(cases)
    assert summary["citations"] > 0


def test_demo_prepare_only_builds_the_data_and_exits(tmp_path, capsys):
    import json
    import shutil

    samples = tmp_path / "samples"
    samples.mkdir()
    shutil.copy(REPO / "samples" / "pump_p200.pdf", samples)
    [line] = [
        json.loads(raw)
        for raw in (REPO / "eval" / "ground_truth.jsonl").read_text(encoding="utf-8").splitlines()
        if "pump_p200.pdf" in raw
    ]
    line["file"] = str(samples / "pump_p200.pdf")
    ground_truth = tmp_path / "ground_truth.jsonl"
    ground_truth.write_text(json.dumps(line) + "\n", encoding="utf-8")
    config = tmp_path / "pipeline.yaml"
    config.write_text(
        f"extends: {CONFIG.as_posix()}\n"
        f"llm:\n  recordings_dir: {(REPO / 'recordings').as_posix()}\n"
        f"storage:\n  path: {(tmp_path / 'data' / 'graph.db').as_posix()}\n",
        encoding="utf-8",
    )
    args = ["demo", "--prepare-only", "--config", str(config), "--samples", str(samples)]
    args += ["--ground-truth", str(ground_truth), "--questions", str(tmp_path / "none.jsonl")]
    assert main(args) == 0  # returns instead of serving; no web build needed
    saved = json.loads((tmp_path / "data" / "evaluation.json").read_text(encoding="utf-8"))
    assert [run["label"] for run in saved["runs"]] == ["baseline"]
    assert "Demo data ready" in capsys.readouterr().out
