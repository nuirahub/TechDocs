"""Extraction and grounding metrics against the ground truth written with the samples."""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel, Field

from techdocs.extraction.schema import ExtractionResult, GroundedEntity
from techdocs.grounding.matcher import normalize
from techdocs.models import BBox


class GoldEntity(BaseModel):
    type: str
    name: str
    value: str | None = None
    page: int | None = None
    bbox: list[float] | None = None


class GoldRelation(BaseModel):
    source: str = Field(description="Entity name")
    type: str
    target: str = Field(description="Entity name")


class GoldDocument(BaseModel):
    file: str
    entities: list[GoldEntity] = Field(default_factory=list)
    relations: list[GoldRelation] = Field(default_factory=list)


@dataclass
class PRF:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else 0.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else 0.0

    def __add__(self, other: PRF) -> PRF:
        return PRF(self.tp + other.tp, self.fp + other.fp, self.fn + other.fn)


def prf(predicted: set, gold: set) -> PRF:
    return PRF(tp=len(predicted & gold), fp=len(predicted - gold), fn=len(gold - predicted))


@dataclass
class Scores:
    """Per-stage scores, so each kind of error is counted once.

    Entities match on normalised name. Type, parameter value and grounding are then scored
    on the entities that were found, so a wrong type or value is not also counted as a
    missed entity, and a missed entity is not also counted as a grounding miss.
    """

    entities: PRF
    relations: PRF
    grounding_hits: int = 0
    grounding_total: int = 0
    ungrounded: int = 0
    types_correct: int = 0
    types_total: int = 0
    values_correct: int = 0
    values_total: int = 0

    @property
    def grounding_hit_rate(self) -> float:
        return _ratio(self.grounding_hits, self.grounding_total)

    @property
    def type_accuracy(self) -> float:
        return _ratio(self.types_correct, self.types_total)

    @property
    def value_accuracy(self) -> float:
        return _ratio(self.values_correct, self.values_total)

    def __add__(self, other: Scores) -> Scores:
        return Scores(
            self.entities + other.entities,
            self.relations + other.relations,
            self.grounding_hits + other.grounding_hits,
            self.grounding_total + other.grounding_total,
            self.ungrounded + other.ungrounded,
            self.types_correct + other.types_correct,
            self.types_total + other.types_total,
            self.values_correct + other.values_correct,
            self.values_total + other.values_total,
        )

    def as_dict(self) -> dict[str, float]:
        return {
            "entity_precision": round(self.entities.precision, 3),
            "entity_recall": round(self.entities.recall, 3),
            "type_accuracy": round(self.type_accuracy, 3),
            "value_accuracy": round(self.value_accuracy, 3),
            "relation_precision": round(self.relations.precision, 3),
            "relation_recall": round(self.relations.recall, 3),
            "grounding_hit_rate": round(self.grounding_hit_rate, 3),
            "ungrounded": self.ungrounded,
            # Counts behind the ratios: on a small set one fact moves a ratio by points.
            "entities_correct": self.entities.tp,
            "entities_extracted": self.entities.tp + self.entities.fp,
            "entities_gold": self.entities.tp + self.entities.fn,
            "types_correct": self.types_correct,
            "types_total": self.types_total,
            "values_correct": self.values_correct,
            "values_total": self.values_total,
            "relations_correct": self.relations.tp,
            "relations_extracted": self.relations.tp + self.relations.fp,
            "relations_gold": self.relations.tp + self.relations.fn,
            "grounding_hits": self.grounding_hits,
            "grounding_total": self.grounding_total,
        }


def _ratio(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else 0.0


SYMMETRIC_RELATIONS = {"compatible_with"}


def normalize_value(value: str) -> str:
    """A parameter value for comparison: NFKC (m³ = m3), case and spacing ignored."""
    return normalize(value).replace(" ", "")


def relation_key(source: str, type_: str, target: str) -> tuple[str, str, str]:
    """Normalised relation; direction is ignored for symmetric types."""
    a, b = normalize(source), normalize(target)
    if type_ in SYMMETRIC_RELATIONS and b < a:
        a, b = b, a
    return a, type_, b


def score_document(
    gold: GoldDocument,
    extraction: ExtractionResult,
    grounded: list[GroundedEntity],
    iou_threshold: float = 0.5,
) -> Scores:
    predicted = {normalize(g.entity.name): g for g in grounded}
    gold_entities = {normalize(e.name): e for e in gold.entities}

    names = {e.id: e.name for e in extraction.entities}
    predicted_relations = {
        relation_key(names[r.source], r.type, names[r.target]) for r in extraction.relations
    }
    gold_relations = {relation_key(r.source, r.type, r.target) for r in gold.relations}

    scores = Scores(
        entities=prf(set(predicted), set(gold_entities)),
        relations=prf(predicted_relations, gold_relations),
        ungrounded=sum(g.evidence is None for g in grounded),
    )
    for key, entity in gold_entities.items():
        match = predicted.get(key)
        if match is None:
            continue
        scores.types_total += 1
        scores.types_correct += match.entity.type == entity.type
        if entity.value is not None:
            scores.values_total += 1
            scores.values_correct += match.entity.value is not None and normalize_value(
                match.entity.value
            ) == normalize_value(entity.value)
        if entity.bbox is not None and entity.page is not None:
            scores.grounding_total += 1
            ev = match.evidence
            scores.grounding_hits += bool(
                ev
                and ev.page == entity.page
                and ev.bbox.iou(BBox.from_list(entity.bbox)) >= iou_threshold
            )
    return scores


# Reported metrics and the counts behind each ratio: (metric, numerator, denominator).
REPORT = [
    ("entity_precision", "entities_correct", "entities_extracted"),
    ("entity_recall", "entities_correct", "entities_gold"),
    ("type_accuracy", "types_correct", "types_total"),
    ("value_accuracy", "values_correct", "values_total"),
    ("relation_precision", "relations_correct", "relations_extracted"),
    ("relation_recall", "relations_correct", "relations_gold"),
    ("grounding_hit_rate", "grounding_hits", "grounding_total"),
    ("ungrounded", None, None),
]


def format_metric(
    values: dict[str, float],
    metric: str,
    numerator: str | None = None,
    denominator: str | None = None,
) -> str:
    """`0.947 (36/38)` for a ratio, the plain number otherwise. The counts default to the
    ones `REPORT` lists for the metric."""
    if numerator is None:
        numerator, denominator = next((n, d) for m, n, d in REPORT if m == metric)
    if numerator is None or denominator is None:
        return str(values[metric])
    return f"{values[metric]:.3f} ({values[numerator]}/{values[denominator]})"
