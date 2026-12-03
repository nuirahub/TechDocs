"""OCR for pages without a text layer: RapidOCR, OpenVINO on CPU by default."""

from __future__ import annotations

from typing import Any, ClassVar

import pymupdf

from techdocs.errors import StageDependencyError
from techdocs.models import BBox, Token
from techdocs.stages import PipelineContext, Stage


def tokens_from_rapidocr(result: Any, scale: float) -> list[Token]:
    """Convert RapidOCR output (polygons in pixels) into tokens in PDF points."""
    boxes = getattr(result, "boxes", None)
    if boxes is None:
        return []
    tokens = []
    for box, text, score in zip(boxes, result.txts, result.scores, strict=False):
        if not str(text).strip():
            continue
        xs = [float(point[0]) for point in box]
        ys = [float(point[1]) for point in box]
        bbox = BBox(x0=min(xs) * scale, y0=min(ys) * scale, x1=max(xs) * scale, y1=max(ys) * scale)
        tokens.append(Token(text=str(text), bbox=bbox, confidence=float(score)))
    return tokens


class RapidOcrStage(Stage):
    _engines: ClassVar[dict[str, Any]] = {}

    def run(self, ctx: PipelineContext) -> str:
        pending = [p for p in ctx.document.pages if p.needs_ocr]
        if not pending:
            return "no scanned pages"

        engine = self._engine(str(self.spec.option("engine", "rapidocr")))
        zoom = float(self.spec.option("zoom", 2.0))
        with pymupdf.open(ctx.document.path) as pdf:
            for page in pending:
                pixmap = pdf[page.number - 1].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))
                page.tokens = tokens_from_rapidocr(engine(pixmap.tobytes("png")), scale=1 / zoom)
                page.source = "ocr" if page.tokens else "empty"
        return f"{len(pending)} page{'s' * (len(pending) != 1)} recognised"

    @classmethod
    def _engine(cls, name: str) -> Any:
        if name not in cls._engines:
            try:
                from rapidocr import EngineType, RapidOCR
            except ImportError as exc:
                raise StageDependencyError(
                    "OCR of scanned pages needs the [ocr] extra:  pip install -e .[ocr]"
                ) from exc
            params = {
                "Det.engine_type": EngineType.OPENVINO,
                "Cls.engine_type": EngineType.OPENVINO,
                "Rec.engine_type": EngineType.OPENVINO,
            }
            cls._engines[name] = RapidOCR(params=params)
        return cls._engines[name]
