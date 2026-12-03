"""Stage registry and the ingest pipeline.

The code fixes the order of stages; `pipeline.yaml` decides which implementation of each
stage runs (real / mock). Every stage must appear in the config, so switching a
stage is always an explicit decision.
"""

from __future__ import annotations

import logging
from pathlib import Path
from time import perf_counter

from pydantic import BaseModel

from techdocs.config import Settings
from techdocs.errors import ConfigError
from techdocs.extraction.stage import ExtractionStage
from techdocs.graph.store import GraphStore, GraphStoreStage
from techdocs.grounding.matcher import GroundingStage
from techdocs.ingest.ocr import RapidOcrStage
from techdocs.ingest.pdf import PdfIngestStage, document_id
from techdocs.layout.reading_order import ReadingOrderStage
from techdocs.llm import LLMProvider, build_provider
from techdocs.mocks import VlmEscalationMock
from techdocs.models import Document
from techdocs.stages import (
    Mode,
    PipelineContext,
    Services,
    Stage,
    StageRun,
    StageSpec,
)

logger = logging.getLogger(__name__)

INGEST_STAGES: dict[str, dict[Mode, type[Stage]]] = {
    "ingest": {Mode.REAL: PdfIngestStage},
    "ocr": {Mode.REAL: RapidOcrStage},
    "layout": {Mode.REAL: ReadingOrderStage},
    "vlm_escalation": {Mode.MOCK: VlmEscalationMock},
    "extraction": {Mode.REAL: ExtractionStage},
    "grounding": {Mode.REAL: GroundingStage},
    "graph_store": {Mode.REAL: GraphStoreStage},
}


def build_stage(name: str, spec: StageSpec, services: Services) -> Stage:
    implementations = INGEST_STAGES.get(name)
    if implementations is None:
        raise ConfigError(f"Unknown ingest stage '{name}'. Known: {', '.join(INGEST_STAGES)}")
    stage_class = implementations.get(spec.mode)
    if stage_class is None:
        available = ", ".join(implementations)
        raise ConfigError(f"Stage '{name}' has no '{spec.mode}' implementation ({available}).")
    return stage_class(name, spec, services)


def build_services(
    settings: Settings, *, record: bool = False, llm: LLMProvider | None = None
) -> Services:
    return Services(
        llm=llm or build_provider(settings.llm, record=record),
        store=GraphStore(settings.storage.path),
    )


class Pipeline:
    def __init__(self, settings: Settings, services: Services) -> None:
        unknown = set(settings.ingest) - set(INGEST_STAGES)
        if unknown:
            raise ConfigError(f"Unknown ingest stages: {', '.join(sorted(unknown))}")
        missing = [name for name in INGEST_STAGES if name not in settings.ingest]
        if missing:
            raise ConfigError(f"Config is missing ingest stages: {', '.join(missing)}")
        self.services = services
        self.stages = [build_stage(name, settings.ingest[name], services) for name in INGEST_STAGES]

    def run(self, path: Path) -> PipelineContext:
        ctx = PipelineContext(document=Document(id=document_id(path), path=str(path)))
        for stage in self.stages:
            started = perf_counter()
            note = stage.run(ctx)
            ctx.trace.append(StageRun(stage.name, stage.mode, perf_counter() - started, note))
            logger.debug("stage=%s mode=%s %s", stage.name, stage.mode, note)
        return ctx


class StageRow(BaseModel):
    group: str
    name: str
    mode: Mode
    note: str


def stage_table(settings: Settings) -> list[StageRow]:
    return [
        StageRow(group=group, name=name, mode=spec.mode, note=spec.note)
        for group, stages in settings.groups().items()
        for name, spec in stages.items()
    ]


class IngestSummary(BaseModel):
    document_id: str
    file: str
    pages: int
    entities: int
    relations: int
    grounded: int
    ungrounded: int
    trace: list[dict]


def summarize(ctx: PipelineContext) -> IngestSummary:
    extraction = ctx.extraction
    grounded = sum(g.evidence is not None for g in ctx.grounded)
    return IngestSummary(
        document_id=ctx.document.id,
        file=Path(ctx.document.path).name,
        pages=len(ctx.document.pages),
        entities=len(extraction.entities) if extraction else 0,
        relations=len(extraction.relations) if extraction else 0,
        grounded=grounded,
        ungrounded=len(ctx.grounded) - grounded,
        trace=[
            {"stage": r.name, "mode": r.mode, "seconds": round(r.seconds, 3), "note": r.note}
            for r in ctx.trace
        ],
    )
