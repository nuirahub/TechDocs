"""Stage contract and the modes a stage can run in.

real  implemented and working
mock  extension point: the stage's place and contract exist, its behaviour is a
      deterministic stand-in, logged with [MOCK]; it never changes extracted facts
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any, ClassVar

from pydantic import BaseModel, ConfigDict

from techdocs.extraction.schema import ExtractionResult, GroundedEntity
from techdocs.models import Document

if TYPE_CHECKING:
    from techdocs.graph.store import GraphStore
    from techdocs.llm import LLMProvider

logger = logging.getLogger(__name__)


class Mode(StrEnum):
    REAL = "real"
    MOCK = "mock"


class StageSpec(BaseModel):
    """One entry of `pipeline.yaml`; any extra keys are stage options."""

    model_config = ConfigDict(extra="allow")

    mode: Mode
    note: str = ""

    def option(self, key: str, default: Any = None) -> Any:
        return (self.model_extra or {}).get(key, default)


@dataclass
class StageRun:
    name: str
    mode: Mode
    seconds: float
    note: str = ""


@dataclass
class PipelineContext:
    """State passed from stage to stage while one document is processed."""

    document: Document
    extraction: ExtractionResult | None = None
    grounded: list[GroundedEntity] = field(default_factory=list)
    trace: list[StageRun] = field(default_factory=list)


@dataclass
class Services:
    """Shared dependencies injected into stages."""

    llm: LLMProvider
    store: GraphStore


class Stage(ABC):
    mode: ClassVar[Mode] = Mode.REAL

    def __init__(self, name: str, spec: StageSpec, services: Services) -> None:
        self.name = name
        self.spec = spec
        self.services = services

    @abstractmethod
    def run(self, ctx: PipelineContext) -> str:
        """Update `ctx` in place and return a short note for the trace."""


class MockStage(Stage):
    """Base for mocked stages: same contract, deterministic behaviour, visible in logs."""

    mode = Mode.MOCK

    def run(self, ctx: PipelineContext) -> str:
        note = self.simulate(ctx)
        logger.info("[MOCK] stage=%s %s", self.name, note)
        return note

    @abstractmethod
    def simulate(self, ctx: PipelineContext) -> str:
        """Describe what the real stage would do; must not change extracted facts."""
