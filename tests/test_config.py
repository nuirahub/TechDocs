"""Loading configs: inheritance, defaults and errors."""

from __future__ import annotations

import json

import pytest

from conftest import CONFIG, REPO
from techdocs.config import LLMSettings, load_settings
from techdocs.errors import ConfigError


def test_candidate_overrides_only_the_extraction_prompt():
    baseline = load_settings(CONFIG)
    candidate = load_settings(REPO / "config" / "candidates" / "type_definitions.yaml")
    assert candidate.ingest["extraction"].option("prompt") == "definitions"
    assert baseline.ingest["extraction"].option("prompt") is None
    assert candidate.llm == baseline.llm
    assert {k: v for k, v in candidate.ingest.items() if k != "extraction"} == {
        k: v for k, v in baseline.ingest.items() if k != "extraction"
    }
    assert candidate.query == baseline.query


def test_nested_sections_are_merged(tmp_path):
    path = tmp_path / "c.yaml"
    path.write_text(
        f"extends: {CONFIG.as_posix()}\ningest:\n  ocr: {{mode: real, zoom: 3.0}}\n",
        encoding="utf-8",
    )
    settings = load_settings(path)
    assert settings.ingest["ocr"].option("zoom") == 3.0
    assert "grounding" in settings.ingest  # other stages still come from the baseline


def test_config_cannot_extend_itself(tmp_path):
    path = tmp_path / "loop.yaml"
    path.write_text("extends: loop.yaml\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="extends itself"):
        load_settings(path)


def test_missing_relative_config_says_where_to_run_from():
    with pytest.raises(ConfigError, match="repository root"):
        load_settings(CONFIG.relative_to(REPO).with_name("missing.yaml"))


def test_default_model_has_recordings():
    models = {
        json.loads(f.read_text(encoding="utf-8"))["model"]
        for f in (REPO / "recordings").rglob("*.json")
    }
    assert LLMSettings().model in models
