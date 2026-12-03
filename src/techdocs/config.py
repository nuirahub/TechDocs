"""Load `config/pipeline.yaml` into typed settings."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, ValidationError

from techdocs.errors import ConfigError
from techdocs.stages import StageSpec

DEFAULT_CONFIG = Path("config/pipeline.yaml")

ProviderName = Literal["recorded", "gemini"]


class LLMSettings(BaseModel):
    provider: ProviderName = "recorded"
    # The model the recordings in recordings/ were made with, so replay works by default.
    model: str = "gemini-3.1-flash-lite"
    recordings_dir: Path = Path("recordings")


class StorageSettings(BaseModel):
    path: Path = Path("data/techdocs.db")


class Settings(BaseModel):
    llm: LLMSettings = Field(default_factory=LLMSettings)
    storage: StorageSettings = Field(default_factory=StorageSettings)
    ingest: dict[str, StageSpec] = Field(default_factory=dict)
    query: dict[str, StageSpec] = Field(default_factory=dict)

    def groups(self) -> dict[str, dict[str, StageSpec]]:
        return {"ingest": self.ingest, "query": self.query}


def _merge(base: dict, override: dict) -> dict:
    """Recursive dict merge: values in `override` win, nested sections are merged."""
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _read(path: Path, seen: tuple[Path, ...] = ()) -> dict:
    """Read a config file; `extends: <file>` (relative to it) inherits another config."""
    if not path.exists():
        hint = "" if path.is_absolute() else " (paths are relative: run from the repository root)"
        raise ConfigError(f"Config file not found: {path}{hint}")
    if path.resolve() in seen:
        raise ConfigError(f"Config {path} extends itself")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    parent = raw.pop("extends", None)
    if parent is None:
        return raw
    return _merge(_read(path.parent / parent, (*seen, path.resolve())), raw)


def load_settings(path: Path = DEFAULT_CONFIG) -> Settings:
    raw = _read(path)
    try:
        return Settings.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError(f"Invalid config {path}:\n{exc}") from exc
