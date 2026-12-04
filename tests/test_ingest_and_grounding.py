from pathlib import Path

from conftest import PUMP_LINES
from techdocs.extraction.schema import ExtractedEntity
from techdocs.grounding.matcher import ground_entity, match_on_page, normalize
from techdocs.ingest.pdf import PdfIngestStage, document_id
from techdocs.layout.reading_order import build_lines
from techdocs.models import BBox, Document, Page, Token
from techdocs.stages import Mode, PipelineContext, StageSpec


def _ingest(path: Path) -> Document:
    ctx = PipelineContext(document=Document(id=document_id(path), path=str(path)))
    PdfIngestStage("ingest", StageSpec(mode=Mode.REAL), services=None).run(ctx)
    for page in ctx.document.pages:
        page.lines = build_lines(page)
    return ctx.document


def test_text_layer_and_reading_order(pump_pdf):
    document = _ingest(pump_pdf)
    assert len(document.pages) == 1
    page = document.pages[0]
    assert page.source == "text_layer"
    assert [line.text for line in page.lines] == PUMP_LINES


def test_ground_part_number(pump_pdf):
    document = _ingest(pump_pdf)
    entity = ExtractedEntity(id="e1", type="part", name="SK-40", page=1)
    evidence = ground_entity(entity, document, min_score=0.85)
    assert evidence is not None
    assert evidence.page == 1
    assert evidence.file == "pump.pdf"
    assert "SK-40" in evidence.quote
    line = document.pages[0].lines[2]
    assert line.bbox.iou(evidence.bbox) > 0


def test_ground_parameter_by_value(pump_pdf):
    document = _ingest(pump_pdf)
    entity = ExtractedEntity(id="e2", type="parameter", name="Max. flow rate", value="12 m3/h")
    evidence = ground_entity(entity, document, min_score=0.85)
    assert evidence is not None
    assert evidence.quote == "12 m3/h"


def test_entity_not_in_document_stays_ungrounded(pump_pdf):
    document = _ingest(pump_pdf)
    entity = ExtractedEntity(id="e5", type="part", name="Impeller IM-7")
    assert ground_entity(entity, document, min_score=0.85) is None


def test_fuzzy_match_respects_threshold(pump_pdf):
    document = _ingest(pump_pdf)
    entity = ExtractedEntity(id="e1", type="part", name="SK 40")
    assert ground_entity(entity, document, min_score=0.95) is None
    assert ground_entity(entity, document, min_score=0.7) is not None


def test_ocr_line_token_is_narrowed_to_the_match():
    line = Token(text="Compatible seal kit: SK-40", bbox=BBox(x0=0, y0=0, x1=260, y1=12))
    page = Page(number=1, width=600, height=800, tokens=[line], source="ocr")
    score, bbox, _ = match_on_page("SK-40", page)
    assert score == 1.0
    assert bbox.x0 > 150 and bbox.x1 <= 260


def test_a_window_counts_only_above_the_thresholds():
    words = ["Seal", "kit", "SK-41", "fits", "pump", "P-200"]
    tokens = [
        Token(text=word, bbox=BBox(x0=40 * i, y0=0, x1=40 * i + 35, y1=12))
        for i, word in enumerate(words)
    ]
    page = Page(number=1, width=600, height=800, tokens=tokens, source="text_layer")
    score, _, quote = match_on_page("SK-40", page)
    assert quote == "SK-41" and 0.7 < score < 1.0
    # The same window, skipped when it cannot reach `at_least` or beat `above`.
    assert match_on_page("SK-40", page, at_least=score) is not None
    assert match_on_page("SK-40", page, at_least=0.95) is None
    assert match_on_page("SK-40", page, above=score) is None


def test_normalize_unifies_dashes_and_case():
    assert normalize("  SK–40. ") == "sk-40"


def test_ocr_backend_env_override_and_validation(monkeypatch):
    import pytest

    from techdocs.errors import ConfigError
    from techdocs.ingest.ocr import ocr_backend

    monkeypatch.delenv("TECHDOCS_OCR_BACKEND", raising=False)
    assert ocr_backend() == "openvino"
    assert ocr_backend("onnxruntime") == "onnxruntime"

    monkeypatch.setenv("TECHDOCS_OCR_BACKEND", "ONNXRUNTIME")
    assert ocr_backend("openvino") == "onnxruntime"

    monkeypatch.setenv("TECHDOCS_OCR_BACKEND", "unknown")
    with pytest.raises(ConfigError):
        ocr_backend()
