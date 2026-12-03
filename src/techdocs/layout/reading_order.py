"""Group tokens into lines and order them top-to-bottom, left-to-right.

Simplified: single-column layout; table rows are read as lines. Multi-column pages and
table structure recognition are out of scope.
"""

from __future__ import annotations

from statistics import median

from techdocs.models import BBox, Line, Page
from techdocs.stages import PipelineContext, Stage


def build_lines(page: Page, tolerance: float = 0.5) -> list[Line]:
    """Group tokens into lines.

    Tokens whose vertical centres differ by at most `tolerance` x median token height
    share a line.
    """
    if not page.tokens:
        return []
    order = sorted(range(len(page.tokens)), key=lambda i: page.tokens[i].bbox.y_center)
    max_gap = tolerance * median(t.bbox.height for t in page.tokens)

    groups: list[list[int]] = []
    for index in order:
        y = page.tokens[index].bbox.y_center
        if groups and abs(y - page.tokens[groups[-1][0]].bbox.y_center) <= max_gap:
            groups[-1].append(index)
        else:
            groups.append([index])

    lines = []
    for group in groups:
        group.sort(key=lambda i: page.tokens[i].bbox.x0)
        lines.append(
            Line(
                token_indices=group,
                text=" ".join(page.tokens[i].text for i in group),
                bbox=BBox.enclosing(page.tokens[i].bbox for i in group),
            )
        )
    return lines


class ReadingOrderStage(Stage):
    def run(self, ctx: PipelineContext) -> str:
        tolerance = float(self.spec.option("line_tolerance", 0.5))
        for page in ctx.document.pages:
            page.lines = build_lines(page, tolerance)
        return f"{sum(len(p.lines) for p in ctx.document.pages)} lines"
