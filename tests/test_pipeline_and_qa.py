from conftest import CONFIG, PUMP_EXTRACTION, REPO, FakeLLM
from techdocs.config import load_settings
from techdocs.errors import RecordingNotFound
from techdocs.llm import RecordedProvider
from techdocs.pipeline import Pipeline, build_services, summarize
from techdocs.qa.answer import Answerer
from techdocs.qa.preview import render_evidence
from techdocs.stages import Mode


def test_pipeline_end_to_end(settings, fake_llm, pump_pdf):
    services = build_services(settings, llm=fake_llm)
    ctx = Pipeline(settings, services).run(pump_pdf)
    summary = summarize(ctx)

    assert (summary.entities, summary.relations) == (5, 3)
    assert (summary.grounded, summary.ungrounded) == (4, 1)
    modes = {step["stage"]: step["mode"] for step in summary.trace}
    assert modes["extraction"] is Mode.REAL
    assert modes["vlm_escalation"] is Mode.MOCK

    [fact] = services.store.find("SK-40")
    assert fact.evidence is not None and fact.evidence.page == 1
    [document] = services.store.documents()
    assert document.ocr_pages == 0  # a text layer, no OCR
    assert [(r.type, r.direction, r.other_name) for r in fact.relations] == [
        ("compatible_with", "out", "P-200")
    ]


def test_find_takes_the_name_literally(settings, fake_llm, pump_pdf):
    services = build_services(settings, llm=fake_llm)
    Pipeline(settings, services).run(pump_pdf)
    assert [f.name for f in services.store.find("SK-40")] == ["SK-40"]
    assert services.store.find("%") == [] and services.store.find("SK_40") == []


def test_reingesting_replaces_the_document(settings, fake_llm, pump_pdf):
    services = build_services(settings, llm=fake_llm)
    pipeline = Pipeline(settings, services)
    pipeline.run(pump_pdf)
    pipeline.run(pump_pdf)
    assert services.store.stats() == {"documents": 1, "nodes": 5, "edges": 3, "evidence": 4}


def test_a_changed_file_replaces_its_earlier_version(settings, fake_llm, pump_pdf):
    """The document id is a hash of the content; a new version of the same file must not
    leave the old one in the graph."""
    from conftest import PUMP_LINES, write_pdf

    services = build_services(settings, llm=fake_llm)
    pipeline = Pipeline(settings, services)
    pipeline.run(pump_pdf)
    write_pdf(pump_pdf, [[*PUMP_LINES, "Revision B"]])
    pipeline.run(pump_pdf)
    assert services.store.stats()["documents"] == 1
    assert len(services.store.search("SK-40")) == 1


def test_answer_cites_only_known_grounded_facts(settings, fake_llm, pump_pdf, tmp_path):
    services = build_services(settings, llm=fake_llm)
    Pipeline(settings, services).run(pump_pdf)
    [seal_kit] = services.store.find("SK-40")
    [impeller] = services.store.find("Impeller")  # ungrounded

    question = "Which pump fits seal kit SK-40 or impeller IM-7?"
    shown = services.store.expand(services.store.search(question, 10), 20)
    number = {f.id: n for n, f in enumerate(shown, start=1)}

    fake_llm.responses["qa"] = {
        "answer": "Seal kit SK-40 is compatible with pump P-200.",
        "cited_fact_ids": [number[seal_kit.id], number[impeller.id], 9999, number[seal_kit.id]],
    }
    answer = Answerer(services.store, fake_llm, settings).ask(question)

    # Unknown numbers, duplicates and ungrounded facts are dropped.
    assert [c.fact_id for c in answer.citations] == [seal_kit.id]
    task, prompt = fake_llm.prompts[-1]
    assert task == "qa" and f"[{number[seal_kit.id]}] part: SK-40" in prompt

    citation = answer.citations[0]
    out = render_evidence(pump_pdf, citation.page, citation.bbox, tmp_path / "c.png")
    assert out.stat().st_size > 0


def test_reingesting_keeps_the_qa_prompt_identical(settings, fake_llm, pump_pdf):
    """Recorded answers replay by prompt; re-ingest changes database ids, not the prompt."""
    services = build_services(settings, llm=fake_llm)
    pipeline = Pipeline(settings, services)
    answerer = Answerer(services.store, fake_llm, settings)
    fake_llm.responses["qa"] = {"answer": "x", "cited_fact_ids": []}

    pipeline.run(pump_pdf)
    answerer.ask("Which pump fits seal kit SK-40?")
    pipeline.run(pump_pdf)
    answerer.ask("Which pump fits seal kit SK-40?")

    first, second = (p for t, p in fake_llm.prompts if t == "qa")
    assert first == second


def test_no_facts_means_no_llm_call(settings, fake_llm):
    services = build_services(settings, llm=fake_llm)
    answer = Answerer(services.store, fake_llm, settings).ask("anything?")
    assert answer.citations == []
    assert fake_llm.prompts == []


class NoRecordingLLM(FakeLLM):
    """Has an extraction response, but no recorded Q&A answer."""

    def generate(self, task, prompt, schema, replay_key=None):
        if task == "qa":
            raise RecordingNotFound("no recording")
        return super().generate(task, prompt, schema)


def test_unrecorded_question_gets_a_graph_answer(settings, pump_pdf):
    llm = NoRecordingLLM({"extraction": PUMP_EXTRACTION})
    services = build_services(settings, llm=llm)
    Pipeline(settings, services).run(pump_pdf)

    answer = Answerer(services.store, llm, settings).ask("What is SK-40 compatible with?")

    assert answer.source == "graph"
    assert "SK-40 (part): compatible with P-200" in answer.answer
    assert [c.label for c in answer.citations] == ["SK-40"]


def test_graph_answer_cites_only_grounded_facts(settings, pump_pdf):
    llm = NoRecordingLLM({"extraction": PUMP_EXTRACTION})
    services = build_services(settings, llm=llm)
    Pipeline(settings, services).run(pump_pdf)

    # "Impeller IM-7" is extracted but not in the document, so it has no evidence.
    answer = Answerer(services.store, llm, settings).ask("Impeller IM-7")

    assert answer.source == "graph"
    assert answer.citations == []


def test_qa_prompt_does_not_depend_on_ingest_order(tmp_path):
    """Recorded answers are keyed by prompt, so the prompt must be the same however the
    graph was built: from scratch, or by adding documents to an existing one."""

    class PromptCatcher:
        name = "catcher"
        model = "catcher"

        def __init__(self):
            self.prompts = []

        def generate(self, task, prompt, schema, replay_key=None):
            self.prompts.append(prompt)
            raise RecordingNotFound("caught")

    files = ["pump_p200.pdf", "pump_p250.pdf", "motor_m55.pdf", "bulletin_sb017.pdf"]
    settings = load_settings(CONFIG)
    llm = RecordedProvider(REPO / "recordings", settings.llm.model)
    prompts = []
    for order in (files, files[::-1]):
        settings.storage.path = tmp_path / f"{order[0]}.db"
        services = build_services(settings, llm=llm)
        for name in order:
            Pipeline(settings, services).run(REPO / "samples" / name)
        catcher = PromptCatcher()
        Answerer(services.store, catcher, settings).ask(
            "Which pump models are compatible with seal kit SK-40?"
        )
        services.store.close()
        prompts.append(catcher.prompts[0])
    assert prompts[0] == prompts[1]


def test_a_graph_from_an_earlier_version_gets_the_ocr_column(tmp_path):
    import sqlite3

    from techdocs.graph.store import GraphStore

    path = tmp_path / "old.db"
    with sqlite3.connect(path) as conn:
        conn.execute(
            "CREATE TABLE documents (id TEXT PRIMARY KEY, file TEXT NOT NULL, "
            "path TEXT NOT NULL, pages INTEGER NOT NULL, ingested_at TEXT NOT NULL)"
        )
        conn.execute("INSERT INTO documents VALUES ('d1', 'a.pdf', 'a.pdf', 2, 'then')")
    conn.close()
    store = GraphStore(path)
    [document] = store.documents()
    assert (document.id, document.ocr_pages) == ("d1", None)
    store.close()
