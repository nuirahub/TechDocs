"""Mocked stages: extension points with a real place and contract in the pipeline.

A mock behaves deterministically, logs [MOCK] and never changes extracted facts.
"""

from __future__ import annotations

from techdocs.stages import MockStage, PipelineContext


class VlmEscalationMock(MockStage):
    """Finds the pages a vision-language model would re-read; does not call one.

    The page selection is real (OCR confidence below `min_confidence`); the VLM call is
    the extension point, e.g. Gemini Vision or a local Qwen-VL.
    """

    def simulate(self, ctx: PipelineContext) -> str:
        threshold = float(self.spec.option("min_confidence", 0.6))
        low = [p.number for p in ctx.document.pages if p.confidence < threshold]
        return f"would escalate pages {low} to a VLM" if low else "no page below threshold"
