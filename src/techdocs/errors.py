"""Errors with messages meant for the person running the tool."""


class TechDocsError(Exception):
    """Base class; the CLI prints the message and exits with status 1."""


class ConfigError(TechDocsError):
    """Invalid or inconsistent configuration."""


class RecordingNotFound(TechDocsError):
    """The `recorded` LLM provider has no response for this prompt."""


class StageDependencyError(TechDocsError):
    """A stage needs an optional dependency that is not installed."""
