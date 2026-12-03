from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest

from techdocs.config import Settings, load_settings

REPO = Path(__file__).resolve().parents[1]
CONFIG = REPO / "config" / "pipeline.yaml"

PUMP_LINES = [
    "Centrifugal pump P-200",
    "Max. flow rate: 12 m3/h",
    "Compatible seal kit: SK-40",
    "Complies with ISO 9906",
]

PUMP_EXTRACTION = {
    "entities": [
        {"id": "e1", "type": "product", "name": "P-200", "page": 1},
        {"id": "e2", "type": "parameter", "name": "Max. flow rate", "value": "12 m3/h", "page": 1},
        {"id": "e3", "type": "part", "name": "SK-40", "page": 1},
        {"id": "e4", "type": "standard", "name": "ISO 9906", "page": 1},
        # Not in the document: must stay ungrounded.
        {"id": "e5", "type": "part", "name": "Impeller IM-7", "page": 1},
    ],
    "relations": [
        {"source": "e1", "type": "has_parameter", "target": "e2"},
        {"source": "e3", "type": "compatible_with", "target": "e1"},
        {"source": "e1", "type": "complies_with", "target": "e4"},
        # Dangling: must be dropped.
        {"source": "e9", "type": "part_of", "target": "e1"},
    ],
}


class FakeLLM:
    """Returns canned responses per task and remembers the prompts it received."""

    name = "fake"
    model = "fake-model"

    def __init__(self, responses: dict[str, dict] | None = None) -> None:
        self.responses = responses or {}
        self.prompts: list[tuple[str, str]] = []

    def generate(self, task, prompt, schema, replay_key=None):
        self.prompts.append((task, prompt))
        return schema.model_validate(self.responses[task])


def write_pdf(path: Path, pages: list[list[str]]) -> Path:
    pdf = pymupdf.open()
    for lines in pages:
        page = pdf.new_page()
        for i, text in enumerate(lines):
            page.insert_text((72, 72 + i * 18), text, fontsize=11)
    pdf.save(path)
    pdf.close()
    return path


@pytest.fixture
def pump_pdf(tmp_path: Path) -> Path:
    return write_pdf(tmp_path / "pump.pdf", [PUMP_LINES])


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    settings = load_settings(CONFIG)
    settings.storage.path = tmp_path / "graph.db"
    settings.llm.recordings_dir = tmp_path / "recordings"
    return settings


@pytest.fixture
def fake_llm() -> FakeLLM:
    return FakeLLM({"extraction": PUMP_EXTRACTION})
