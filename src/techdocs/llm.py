"""LLM providers with structured (Pydantic) output.

recorded  replays saved responses from `recordings/` — no key, no network (default, used in CI)
gemini    Google Gemini via `google-genai`; with --record, responses are saved for replay
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from techdocs.config import LLMSettings
from techdocs.errors import ConfigError, RecordingNotFound, StageDependencyError, TechDocsError

if TYPE_CHECKING:
    # Types only: the [gemini] extra is optional, and tests use a fake client without it.
    from google.genai import types

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class LLMProvider(Protocol):
    name: str
    model: str

    def generate(self, task: str, prompt: str, schema: type[T], replay_key: str | None = None) -> T:
        """Return the model's answer to `prompt`, validated against `schema`.

        `replay_key` replaces the prompt in the recording key when the prompt holds text
        that is not reproducible across machines (OCR output); live providers ignore it.
        """
        ...


def recording_key(task: str, model: str, prompt: str) -> str:
    """Recordings are per model, so comparing two models never replays the wrong one."""
    return hashlib.sha256(f"{task}\n{model}\n{prompt}".encode()).hexdigest()[:16]


class RecordedProvider:
    name = "recorded"

    def __init__(self, directory: Path, model: str) -> None:
        self.directory = directory
        self.model = model

    def path_for(self, task: str, prompt: str) -> Path:
        return self.directory / task / f"{recording_key(task, self.model, prompt)}.json"

    def generate(self, task: str, prompt: str, schema: type[T], replay_key: str | None = None) -> T:
        path = self.path_for(task, replay_key or prompt)
        if not path.exists():
            raise RecordingNotFound(
                f"No recorded response of {self.model} for task '{task}' ({path}).\n"
                "Run once with a live model to create it:  --llm gemini --record"
            )
        data = json.loads(path.read_text(encoding="utf-8"))
        return schema.model_validate(data["response"])


class RecordingProvider:
    """Wraps a live provider and saves each response so it can be replayed offline."""

    def __init__(self, inner: LLMProvider, directory: Path) -> None:
        self.inner = inner
        self.model = inner.model
        self.recorded = RecordedProvider(directory, inner.model)
        self.name = f"{inner.name}+record"

    def generate(self, task: str, prompt: str, schema: type[T], replay_key: str | None = None) -> T:
        result = self.inner.generate(task, prompt, schema)
        path = self.recorded.path_for(task, replay_key or prompt)
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "task": task,
            "provider": self.inner.name,
            "model": self.inner.model,
            "prompt": prompt,
            "response": result.model_dump(mode="json"),
        }
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.info("Recorded response for task=%s -> %s", task, path)
        return result


class GeminiProvider:
    name = "gemini"

    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        max_attempts: int = 5,
        base_delay: float = 5.0,
    ) -> None:
        self.max_attempts = max_attempts
        self.base_delay = base_delay
        try:
            from google import genai
        except ImportError as exc:
            raise StageDependencyError(
                "The Gemini provider needs the [gemini] extra:  pip install -e .[gemini]"
            ) from exc
        key = api_key or os.environ.get("GEMINI_API_KEY")
        if not key:
            raise ConfigError("GEMINI_API_KEY is not set (see .env.example).")
        self.model = model
        self._client = genai.Client(api_key=key)
        self._api_error = genai.errors.APIError

    RETRYABLE = {429, 500, 503}

    def generate(self, task: str, prompt: str, schema: type[T], replay_key: str | None = None) -> T:
        config: types.GenerateContentConfigDict = {
            "response_mime_type": "application/json",
            "response_schema": schema,
            "temperature": 0,
        }
        for attempt in range(1, self.max_attempts + 1):
            try:
                response = self._client.models.generate_content(
                    model=self.model, contents=prompt, config=config
                )
                # An empty response fails validation like malformed output, and is retried.
                return schema.model_validate_json(response.text or "")
            except ValidationError as exc:
                # Output that does not match the schema never goes downstream.
                if attempt == self.max_attempts:
                    raise TechDocsError(
                        f"Gemini ({self.model}) output does not match the {schema.__name__} "
                        f"schema after {attempt} attempts:\n{exc}"
                    ) from exc
                logger.warning(
                    "Gemini output does not match %s (attempt %d/%d), retrying",
                    schema.__name__,
                    attempt,
                    self.max_attempts,
                )
            except self._api_error as exc:
                if exc.code not in self.RETRYABLE or attempt == self.max_attempts:
                    raise TechDocsError(f"Gemini ({self.model}) request failed: {exc}") from exc
                delay = self.base_delay * 2 ** (attempt - 1)
                logger.warning(
                    "Gemini %s (attempt %d/%d), retrying in %.0fs",
                    exc.code,
                    attempt,
                    self.max_attempts,
                    delay,
                )
                time.sleep(delay)
        raise AssertionError("unreachable")


def build_provider(settings: LLMSettings, *, record: bool = False) -> LLMProvider:
    recorded = RecordedProvider(settings.recordings_dir, settings.model)
    if settings.provider == "gemini":
        live = GeminiProvider(settings.model)
        return RecordingProvider(live, settings.recordings_dir) if record else live
    if record:
        raise ConfigError("--record needs a live provider, e.g. --llm gemini")
    return recorded
