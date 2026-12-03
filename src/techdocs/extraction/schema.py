"""Output schema the LLM must follow when extracting entities and relations."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from techdocs.models import Evidence

EntityType = Literal["product", "part", "parameter", "standard", "organisation", "other"]
RelationType = Literal[
    "compatible_with",
    "part_of",
    "has_parameter",
    "requires",
    "complies_with",
    "replaces",
    "other",
]


class ExtractedEntity(BaseModel):
    id: str = Field(description="Short id, unique within the document, e.g. 'e1'")
    type: EntityType
    name: str = Field(description="Exact surface form as written in the document")
    value: str | None = Field(
        default=None, description="For parameters: value with unit, exactly as written"
    )
    page: int | None = Field(default=None, description="Page number from the [page N] marker")


class ExtractedRelation(BaseModel):
    source: str = Field(description="Entity id")
    type: RelationType
    target: str = Field(description="Entity id")


class ExtractionResult(BaseModel):
    entities: list[ExtractedEntity] = Field(default_factory=list)
    relations: list[ExtractedRelation] = Field(default_factory=list)


class GroundedEntity(BaseModel):
    """An extracted entity with the evidence found for it; `evidence` is None if not grounded."""

    entity: ExtractedEntity
    evidence: Evidence | None = None
