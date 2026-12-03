"""Extraction stage: document text -> entities and relations (LLM, validated schema)."""

from __future__ import annotations

from techdocs.errors import ConfigError
from techdocs.extraction.prompts import EXTRACTION_PROMPTS, extraction_prompt
from techdocs.extraction.schema import ExtractionResult
from techdocs.stages import PipelineContext, Services, Stage, StageSpec


def prompt_variant(spec: StageSpec, variants: dict[str, str], stage: str) -> str:
    """The `prompt` option of a stage, checked against the known variants."""
    variant = spec.option("prompt", "baseline")
    if variant not in variants:
        known = ", ".join(variants)
        raise ConfigError(f"Unknown {stage} prompt '{variant}'. Known: {known}")
    return variant


def replay_key(ctx: PipelineContext, variant: str) -> str:
    """What an extraction recording is keyed by: the prompt template and the document's
    content hash. The prompt itself holds OCR text, which differs slightly between machines,
    so keying by it would make a recording replay on one machine only. A changed template
    or document still finds no recording."""
    return f"{EXTRACTION_PROMPTS[variant]}\ndocument {ctx.document.id}"


class ExtractionStage(Stage):
    def __init__(self, name: str, spec: StageSpec, services: Services) -> None:
        super().__init__(name, spec, services)
        self.variant = prompt_variant(spec, EXTRACTION_PROMPTS, "extraction")

    def run(self, ctx: PipelineContext) -> str:
        prompt = extraction_prompt(ctx.document, self.variant)
        result = self.services.llm.generate(
            "extraction", prompt, ExtractionResult, replay_key=replay_key(ctx, self.variant)
        )

        ids = {e.id for e in result.entities}
        relations = [r for r in result.relations if r.source in ids and r.target in ids]
        dropped = len(result.relations) - len(relations)
        ctx.extraction = result.model_copy(update={"relations": relations})

        note = f"{len(result.entities)} entities, {len(relations)} relations"
        return note + (f", {dropped} dangling relations dropped" if dropped else "")
