"""Load a PDF and read its text layer word by word (PyMuPDF)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pymupdf

from techdocs.errors import TechDocsError
from techdocs.models import BBox, Page, Token
from techdocs.stages import PipelineContext, Stage


def document_id(path: Path) -> str:
    """Content hash, so re-ingesting the same file replaces its previous version."""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


class PdfIngestStage(Stage):
    def run(self, ctx: PipelineContext) -> str:
        path = Path(ctx.document.path)
        if path.suffix.lower() != ".pdf":
            raise TechDocsError(f"Only PDF files are supported: {path}")

        with pymupdf.open(path) as pdf:
            for number, page in enumerate(pdf, start=1):
                # words: (x0, y0, x1, y1, text, block_no, line_no, word_no)
                tokens = [
                    Token(text=w[4], bbox=BBox(x0=w[0], y0=w[1], x1=w[2], y1=w[3]))
                    for w in page.get_text("words")
                    if w[4].strip()
                ]
                ctx.document.pages.append(
                    Page(
                        number=number,
                        width=page.rect.width,
                        height=page.rect.height,
                        source="text_layer" if tokens else "empty",
                        tokens=tokens,
                    )
                )

        scanned = sum(p.needs_ocr for p in ctx.document.pages)
        n = len(ctx.document.pages)
        return f"{n} page{'s' * (n != 1)}, {scanned} without text layer"
