"""The sample documents and their ground truth stay consistent with the pipeline.

Oracle check: gold entities (instead of LLM output) are grounded on the real sample PDFs;
every one must land on its gold box. Guards both the generator and the grounding stage.
"""

from pathlib import Path

import pytest

from conftest import REPO
from techdocs.config import load_settings
from techdocs.evaluation.metrics import relation_key
from techdocs.evaluation.runner import load_ground_truth
from techdocs.extraction.schema import ExtractedEntity
from techdocs.grounding.matcher import ground_entity
from techdocs.ingest.ocr import RapidOcrStage
from techdocs.ingest.pdf import PdfIngestStage, document_id
from techdocs.layout.reading_order import ReadingOrderStage
from techdocs.models import BBox, Document
from techdocs.stages import PipelineContext

GOLD = load_ground_truth(REPO / "eval" / "ground_truth.jsonl")
HELDOUT = load_ground_truth(REPO / "eval" / "ground_truth_heldout.jsonl")


def _prepare(path: Path) -> Document:
    settings = load_settings(REPO / "config" / "pipeline.yaml")
    ctx = PipelineContext(document=Document(id=document_id(path), path=str(path)))
    for name, stage in [
        ("ingest", PdfIngestStage),
        ("ocr", RapidOcrStage),
        ("layout", ReadingOrderStage),
    ]:
        stage(name, settings.ingest[name], services=None).run(ctx)
    return ctx.document


@pytest.mark.parametrize(
    ("folder", "gold"), [("samples", GOLD), ("samples/heldout", HELDOUT)], ids=["dev", "heldout"]
)
def test_every_sample_has_ground_truth(folder, gold):
    samples = {f"{folder}/{p.name}" for p in (REPO / folder).glob("*.pdf")}
    assert samples and samples == {g.file for g in gold}


@pytest.mark.parametrize("gold", GOLD + HELDOUT, ids=lambda g: Path(g.file).name)
def test_gold_entities_ground_on_their_boxes(gold):
    path = REPO / gold.file
    if "scan" in path.name:
        pytest.importorskip("rapidocr", reason="scanned sample needs the [ocr] extra")
    document = _prepare(path)

    misses = []
    for g in gold.entities:
        entity = ExtractedEntity(id="x", type=g.type, name=g.name, value=g.value, page=g.page)
        evidence = ground_entity(entity, document, min_score=0.85)
        ok = (
            evidence is not None
            and evidence.page == g.page
            and evidence.bbox.iou(BBox.from_list(g.bbox)) >= 0.5
        )
        if not ok:
            misses.append(g.value or g.name)
    assert misses == []


@pytest.mark.parametrize("gold", GOLD + HELDOUT, ids=lambda g: Path(g.file).name)
def test_gold_relations_refer_to_gold_entities(gold):
    names = {g.name for g in gold.entities}
    for r in gold.relations:
        assert r.source in names and r.target in names, r


def test_symmetric_relations_ignore_direction():
    assert relation_key("SK-40", "compatible_with", "P-200") == relation_key(
        "P-200", "compatible_with", "SK-40"
    )
    assert relation_key("P-200", "replaces", "P-180") != relation_key("P-180", "replaces", "P-200")
