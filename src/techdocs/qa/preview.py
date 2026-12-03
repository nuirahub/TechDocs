"""Render a cropped preview of the cited page region with the evidence box highlighted.

Renders are cached in memory per file version (path, size and modification time), so the
same thumbnail or citation crop is drawn once, and a replaced file is drawn anew.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pymupdf

from techdocs.models import BBox

# A file's identity for the caches: its path and the stat fields that change when it does.
_Version = tuple[str, int, int]


def _version(pdf_path: Path) -> _Version:
    stat = pdf_path.stat()
    return str(pdf_path), stat.st_size, stat.st_mtime_ns


def evidence_png(
    pdf_path: Path, page: int, bbox: BBox, margin: float = 36, zoom: float = 2
) -> bytes:
    """PNG of the page strip around `bbox`, with the box drawn in orange."""
    return _evidence_png(_version(pdf_path), page, tuple(bbox.as_list()), margin, zoom)


@lru_cache(maxsize=256)
def _evidence_png(
    version: _Version, page: int, box: tuple[float, ...], margin: float, zoom: float
) -> bytes:
    with pymupdf.open(version[0]) as pdf:
        pdf_page = pdf[page - 1]
        rect = pymupdf.Rect(*box)
        pdf_page.draw_rect(rect, color=(0.95, 0.45, 0.05), width=1.5)
        # Full page width, so the row label next to the value stays visible.
        page_rect = pdf_page.rect
        clip = pymupdf.Rect(
            page_rect.x0 + margin, rect.y0 - margin, page_rect.x1 - margin, rect.y1 + margin
        ).intersect(page_rect)
        return pdf_page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip).tobytes("png")


def page_png(pdf_path: Path, page: int, zoom: float = 0.5) -> bytes:
    """PNG of a whole page, small by default (a thumbnail)."""
    return _page_png(_version(pdf_path), page, zoom)


@lru_cache(maxsize=128)
def _page_png(version: _Version, page: int, zoom: float) -> bytes:
    with pymupdf.open(version[0]) as pdf:
        if not 1 <= page <= pdf.page_count:
            raise IndexError(f"{Path(version[0]).name} has no page {page}")
        return pdf[page - 1].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")


def pdf_title(pdf_path: Path) -> str | None:
    """The title in the PDF's metadata, if the file has one."""
    if not pdf_path.exists():
        return None
    return _pdf_title(_version(pdf_path))


@lru_cache(maxsize=256)
def _pdf_title(version: _Version) -> str | None:
    with pymupdf.open(version[0]) as pdf:
        return (pdf.metadata or {}).get("title") or None


def render_evidence(
    pdf_path: Path, page: int, bbox: BBox, out: Path, margin: float = 36, zoom: float = 2
) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(evidence_png(pdf_path, page, bbox, margin, zoom))
    return out
