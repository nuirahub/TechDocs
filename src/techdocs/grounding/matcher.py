"""Grounding: find where an extracted value appears on the page.

The LLM returns text, not coordinates. Each entity is matched back to OCR / text-layer
tokens; the matched tokens give the page and bounding box. An entity that cannot be
matched with enough confidence stays ungrounded — it is kept, flagged and counted in
evaluation, never given an invented location.
"""

from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

from techdocs.extraction.schema import ExtractedEntity, GroundedEntity
from techdocs.models import BBox, Document, Evidence, Page
from techdocs.stages import PipelineContext, Stage

_DASHES = dict.fromkeys(map(ord, "‐‑‒–—−"), "-")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_DASHES).casefold()
    text = re.sub(r"\s+", " ", text)
    return text.strip(" .,;:()[]")


def _narrow(bbox: BBox, text: str, start: int, length: int) -> BBox:
    """Approximate the sub-box of a single token (OCR line) by character position."""
    if not text:
        return bbox
    width = bbox.x1 - bbox.x0
    x0 = bbox.x0 + width * start / len(text)
    x1 = bbox.x0 + width * (start + length) / len(text)
    return BBox(x0=x0, y0=bbox.y0, x1=x1, y1=bbox.y1)


def _ratio(matches: int, length: int) -> float:
    """The formula SequenceMatcher uses for its ratios, so a bound compares exactly."""
    return 2.0 * matches / length if length else 1.0


# (score, token indices of the window, its normalized text, offset of an exact match or -1)
_Window = tuple[float, list[int], str, int]


def match_on_page(
    query: str, page: Page, *, at_least: float = 0.0, above: float = -1.0
) -> tuple[float, BBox, str] | None:
    """Best window of consecutive tokens matching `query`: (score, bbox, quote).

    Only a window scoring at least `at_least` and more than `above` counts; None when no
    window does. A window whose upper bound on the similarity cannot count is not scored,
    which skips most windows on a long page: the full ratio is the costly step.
    """
    target = normalize(query)
    if not target or not page.tokens:
        return None
    order = page.reading_order()
    texts = [t.text for t in page.tokens]
    words = max(1, len(target.split()))
    best: _Window | None = None
    best_score = above

    def counts(bound: float) -> bool:
        return bound > best_score and bound >= at_least

    for size in range(max(1, words - 1), words + 2):
        for start in range(0, max(1, len(order) - size + 1)):
            window = order[start : start + size]
            candidate = normalize(" ".join(texts[i] for i in window))
            offset = candidate.find(target)
            if offset >= 0:
                score = 1.0
            else:
                total = len(target) + len(candidate)
                if not counts(_ratio(min(len(target), len(candidate)), total)):
                    continue
                matcher = SequenceMatcher(None, target, candidate)
                if not counts(matcher.quick_ratio()):
                    continue
                score = matcher.ratio()
            if counts(score):
                best, best_score = (score, window, candidate, offset), score
            if score == 1.0 and len(window) <= words:
                break
        else:
            continue
        break
    return _located(best, page, len(target))


def _located(best: _Window | None, page: Page, length: int) -> tuple[float, BBox, str] | None:
    """Box and quote of the winning window, built once rather than for every window."""
    if best is None:
        return None
    score, window, candidate, offset = best
    bbox = BBox.enclosing(page.tokens[i].bbox for i in window)
    if offset >= 0 and len(window) == 1:
        bbox = _narrow(bbox, candidate, offset, length)
    return score, bbox, " ".join(page.tokens[i].text for i in window)


def ground_entity(entity: ExtractedEntity, document: Document, min_score: float) -> Evidence | None:
    """Ground the entity's value (parameters) or name; search the hinted page first."""
    query = entity.value or entity.name
    pages = sorted(document.pages, key=lambda p: p.number != entity.page)
    best: tuple[float, BBox, str, int] | None = None
    for page in pages:
        # A page counts only if it beats the best page so far and reaches min_score.
        found = match_on_page(query, page, at_least=min_score, above=best[0] if best else -1.0)
        if found:
            best = (*found, page.number)
        if best and best[0] == 1.0:
            break
    if best is None or best[0] < min_score:
        return None
    score, bbox, quote, page_number = best
    return Evidence(
        file=Path(document.path).name, page=page_number, bbox=bbox, quote=quote, score=score
    )


class GroundingStage(Stage):
    def run(self, ctx: PipelineContext) -> str:
        if ctx.extraction is None:
            return "nothing to ground"
        min_score = float(self.spec.option("min_score", 0.85))
        ctx.grounded = [
            GroundedEntity(entity=e, evidence=ground_entity(e, ctx.document, min_score))
            for e in ctx.extraction.entities
        ]
        grounded = sum(g.evidence is not None for g in ctx.grounded)
        return f"{grounded}/{len(ctx.grounded)} entities grounded"
