import json

import pytest

from conftest import FakeLLM
from techdocs.config import LLMSettings
from techdocs.errors import ConfigError, RecordingNotFound, TechDocsError
from techdocs.extraction.schema import ExtractionResult
from techdocs.llm import GeminiProvider, RecordedProvider, RecordingProvider, build_provider

RESPONSE = {"entities": [{"id": "e1", "type": "part", "name": "SK-40"}], "relations": []}


def test_record_then_replay(tmp_path):
    live = FakeLLM({"extraction": RESPONSE})
    recorder = RecordingProvider(live, tmp_path)
    recorded = recorder.generate("extraction", "prompt", ExtractionResult)

    replayed = RecordedProvider(tmp_path, "fake-model").generate(
        "extraction", "prompt", ExtractionResult
    )
    assert replayed == recorded
    assert len(live.prompts) == 1


def test_missing_recording_explains_how_to_create_it(tmp_path):
    with pytest.raises(RecordingNotFound, match="--llm gemini --record"):
        RecordedProvider(tmp_path, "fake-model").generate(
            "extraction", "unknown prompt", ExtractionResult
        )


def test_record_requires_a_live_provider(tmp_path):
    with pytest.raises(ConfigError):
        build_provider(LLMSettings(provider="recorded", recordings_dir=tmp_path), record=True)


def test_recordings_are_per_model(tmp_path):
    RecordingProvider(FakeLLM({"extraction": RESPONSE}), tmp_path).generate(
        "extraction", "prompt", ExtractionResult
    )
    with pytest.raises(RecordingNotFound, match="other-model"):
        RecordedProvider(tmp_path, "other-model").generate("extraction", "prompt", ExtractionResult)


class FakeAPIError(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"HTTP {code}")
        self.code = code


class FakeGemini:
    """Stands in for `genai.Client`: returns texts or raises errors in order."""

    def __init__(self, outcomes: list) -> None:
        self.outcomes = outcomes
        self.calls = 0
        self.models = self

    def generate_content(self, **_):
        outcome = self.outcomes[self.calls]
        self.calls += 1
        if isinstance(outcome, Exception):
            raise outcome
        return type("Response", (), {"text": outcome})()


def gemini(outcomes: list, max_attempts: int = 3) -> GeminiProvider:
    """A GeminiProvider with a fake client, so no key, package or network is needed."""
    provider = GeminiProvider.__new__(GeminiProvider)
    provider.model = "gemini-test"
    provider.max_attempts = max_attempts
    provider.base_delay = 0
    provider._client = FakeGemini(outcomes)
    provider._api_error = FakeAPIError
    return provider


VALID = json.dumps(RESPONSE)


def test_gemini_retries_rate_limits_and_server_errors():
    provider = gemini([FakeAPIError(429), FakeAPIError(503), VALID])
    assert provider.generate("extraction", "p", ExtractionResult).entities[0].name == "SK-40"
    assert provider._client.calls == 3


def test_gemini_does_not_retry_client_errors():
    provider = gemini([FakeAPIError(400), VALID])
    with pytest.raises(TechDocsError, match="request failed"):
        provider.generate("extraction", "p", ExtractionResult)
    assert provider._client.calls == 1


def test_gemini_retries_output_that_does_not_match_the_schema():
    provider = gemini(['{"entities": "not a list"}', VALID])
    assert provider.generate("extraction", "p", ExtractionResult).entities
    assert provider._client.calls == 2


def test_gemini_rejects_invalid_output_after_the_last_attempt():
    provider = gemini(["not json", "{}x", "[]"], max_attempts=3)
    with pytest.raises(TechDocsError, match="does not match the ExtractionResult schema"):
        provider.generate("extraction", "p", ExtractionResult)


def test_extraction_replays_whatever_the_ocr_text(tmp_path):
    """OCR output differs slightly between machines; a recording made on one must replay on
    another, so extraction recordings are keyed by template and document, not by text."""
    from conftest import CONFIG
    from techdocs.config import load_settings
    from techdocs.extraction.stage import ExtractionStage
    from techdocs.graph.store import GraphStore
    from techdocs.models import BBox, Document, Line, Page, Token
    from techdocs.stages import PipelineContext, Services

    spec = load_settings(CONFIG).ingest["extraction"]

    def run(llm, text):
        box = BBox(x0=0, y0=0, x1=10, y1=10)
        page = Page(
            number=1,
            width=100,
            height=100,
            source="ocr",
            tokens=[Token(text=text, bbox=box)],
            lines=[Line(token_indices=[0], text=text, bbox=box)],
        )
        ctx = PipelineContext(document=Document(id="abc123", path="scan.pdf", pages=[page]))
        services = Services(llm=llm, store=GraphStore(":memory:"))
        ExtractionStage("extraction", spec, services).run(ctx)
        return ctx.extraction

    fake = FakeLLM({"extraction": RESPONSE})
    run(RecordingProvider(fake, tmp_path), "Seal kit SK-40")
    replayed = run(RecordedProvider(tmp_path, "fake-model"), "Seal kit SK-4O")  # O for 0
    assert replayed.entities[0].name == "SK-40"
    # Another document, or another template, is still a different recording.
    with pytest.raises(RecordingNotFound):
        other = Document(id="def456", path="scan.pdf", pages=[])
        ExtractionStage(
            "extraction",
            spec,
            Services(llm=RecordedProvider(tmp_path, "fake-model"), store=GraphStore(":memory:")),
        ).run(PipelineContext(document=other))
