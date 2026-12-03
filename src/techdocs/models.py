"""Document model: pages, tokens, lines and the evidence that ties a fact to a page region."""

from __future__ import annotations

from collections.abc import Iterable
from statistics import fmean
from typing import Literal

from pydantic import BaseModel, Field


class BBox(BaseModel):
    """Axis-aligned box in PDF points, origin at the top-left corner of the page."""

    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def area(self) -> float:
        return max(0.0, self.x1 - self.x0) * max(0.0, self.y1 - self.y0)

    @property
    def height(self) -> float:
        return self.y1 - self.y0

    @property
    def y_center(self) -> float:
        return (self.y0 + self.y1) / 2

    @classmethod
    def enclosing(cls, boxes: Iterable[BBox]) -> BBox:
        boxes = list(boxes)
        if not boxes:
            raise ValueError("enclosing() needs at least one box")
        return cls(
            x0=min(b.x0 for b in boxes),
            y0=min(b.y0 for b in boxes),
            x1=max(b.x1 for b in boxes),
            y1=max(b.y1 for b in boxes),
        )

    @classmethod
    def from_list(cls, values: list[float]) -> BBox:
        x0, y0, x1, y1 = values
        return cls(x0=x0, y0=y0, x1=x1, y1=y1)

    def as_list(self) -> list[float]:
        return [self.x0, self.y0, self.x1, self.y1]

    def iou(self, other: BBox) -> float:
        """Intersection over union, 0.0 for disjoint boxes."""
        ix0, iy0 = max(self.x0, other.x0), max(self.y0, other.y0)
        ix1, iy1 = min(self.x1, other.x1), min(self.y1, other.y1)
        inter = max(0.0, ix1 - ix0) * max(0.0, iy1 - iy0)
        union = self.area + other.area - inter
        return inter / union if union > 0 else 0.0


class Token(BaseModel):
    """A word (text layer) or a text line (OCR) with its position."""

    text: str
    bbox: BBox
    confidence: float = 1.0


class Line(BaseModel):
    """A line of tokens in reading order."""

    token_indices: list[int]
    text: str
    bbox: BBox


class Page(BaseModel):
    number: int = Field(description="1-based page number")
    width: float
    height: float
    source: Literal["text_layer", "ocr", "empty"] = "empty"
    tokens: list[Token] = Field(default_factory=list)
    lines: list[Line] = Field(default_factory=list)

    @property
    def needs_ocr(self) -> bool:
        return not self.tokens

    @property
    def confidence(self) -> float:
        return fmean(t.confidence for t in self.tokens) if self.tokens else 0.0

    def reading_order(self) -> list[int]:
        """Token indices in reading order (layout lines if available)."""
        if self.lines:
            return [i for line in self.lines for i in line.token_indices]
        return list(range(len(self.tokens)))

    def text(self) -> str:
        if self.lines:
            return "\n".join(line.text for line in self.lines)
        return " ".join(t.text for t in self.tokens)


class Document(BaseModel):
    id: str
    path: str
    pages: list[Page] = Field(default_factory=list)

    def text(self) -> str:
        """Full text with `[page N]` markers, as sent to the LLM."""
        return "\n\n".join(f"[page {p.number}]\n{p.text()}" for p in self.pages)


class Evidence(BaseModel):
    """Where a fact was found: file, page, region and the matched text."""

    file: str
    page: int
    bbox: BBox
    quote: str
    score: float
