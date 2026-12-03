"""Views and renders built from the graph are cached until what they come from changes."""

import json
import os

from conftest import PUMP_LINES, write_pdf
from techdocs.graph.entities import EntityGraphCache
from techdocs.graph.store import GraphStore
from techdocs.llm import RecordedProvider
from techdocs.models import BBox
from techdocs.pipeline import Pipeline, build_services
from techdocs.qa import preview
from techdocs.qa.answer import Answerer


def test_revision_changes_on_every_write(settings, fake_llm, pump_pdf):
    services = build_services(settings, llm=fake_llm)
    store = services.store
    before = store.revision()
    Pipeline(settings, services).run(pump_pdf)
    saved = store.revision()
    assert saved != before
    [document] = store.documents()
    store.remove(document.id)
    assert store.revision() != saved


def test_revision_sees_a_write_from_another_connection(settings, fake_llm, pump_pdf):
    reader = GraphStore(settings.storage.path)
    before = reader.revision()
    Pipeline(settings, build_services(settings, llm=fake_llm)).run(pump_pdf)  # its own store
    assert reader.revision() != before
    reader.close()


def test_entity_graph_is_rebuilt_only_after_a_change(settings, fake_llm, pump_pdf):
    services = build_services(settings, llm=fake_llm)
    cache = EntityGraphCache(services.store)
    empty = cache.get()
    assert cache.get() is empty
    Pipeline(settings, services).run(pump_pdf)
    built = cache.get()
    assert built is not empty and "sk-40" in {e.key for e in built.entities}
    assert cache.get() is built


def test_renders_are_cached_per_file_version(tmp_path):
    pdf = write_pdf(tmp_path / "pump.pdf", [PUMP_LINES])
    box = BBox(x0=72, y0=60, x1=200, y1=76)
    first = preview.evidence_png(pdf, 1, box)
    hits = preview._evidence_png.cache_info().hits
    assert preview.evidence_png(pdf, 1, box) == first
    assert preview._evidence_png.cache_info().hits == hits + 1
    thumbnail = preview.page_png(pdf, 1)

    # A replaced file is rendered anew, even within the same second.
    write_pdf(pdf, [["Another pump P-300"], ["Second page"]])
    stat = pdf.stat()
    os.utime(pdf, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))
    assert preview.evidence_png(pdf, 1, box) != first
    assert preview.page_png(pdf, 1) != thumbnail


def _record(llm, answerer, question):
    """Save a recorded answer for `question` on the current graph, as --record would."""
    prompt = answerer._context(question)[2]
    path = llm.path_for("qa", prompt)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"model": llm.model, "prompt": prompt, "response": {"answer": "P-200"}}
    path.write_text(json.dumps(record), encoding="utf-8")


def test_replaying_questions_are_kept_until_the_graph_or_recordings_change(
    settings, fake_llm, pump_pdf, monkeypatch
):
    services = build_services(settings, llm=fake_llm)
    Pipeline(settings, services).run(pump_pdf)
    folder = settings.llm.recordings_dir
    llm = RecordedProvider(folder, "recorded-model")
    answerer = Answerer(services.store, llm, settings)
    _record(llm, answerer, "Which seal kit fits P-200?")
    assert answerer.recorded_questions(folder) == ["Which seal kit fits P-200?"]

    checked = []
    monkeypatch.setattr(answerer, "replays", lambda q: checked.append(q) or True)
    assert answerer.recorded_questions(folder) == ["Which seal kit fits P-200?"]
    assert checked == []  # served from the cache, no search run

    monkeypatch.undo()
    _record(llm, answerer, "Which standard does P-200 meet?")
    folder_qa = folder / "qa"
    stat = folder_qa.stat()  # a new file must count even within the same clock tick
    os.utime(folder_qa, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))
    assert len(answerer.recorded_questions(folder)) == 2

    [document] = services.store.documents()
    services.store.remove(document.id)
    assert answerer.recorded_questions(folder) == []
