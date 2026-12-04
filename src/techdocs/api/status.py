"""The status page's checks: which parts of the system work, and which of them live or offline.

Every check is cheap and runs on each request; none calls the model, so a status request
costs nothing and works on the read-only demo. A failing check reports the type of the error
only, never a message that could hold a local path.
"""

from __future__ import annotations

import importlib.util
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from techdocs import __version__
from techdocs.config import Settings
from techdocs.graph.store import GraphStore
from techdocs.ingest.ocr import ocr_backend
from techdocs.pipeline import stage_table
from techdocs.qa.answer import Answerer, recorded_questions
from techdocs.stages import Mode

# live: works now, with whatever it needs. replay: works offline, from saved results.
# off: switched off on purpose. warn: works, but something is missing. down: does not work.
State = Literal["live", "replay", "off", "warn", "down"]
Group = Literal["service", "model", "pipeline"]


class Check(BaseModel):
    key: str
    group: Group
    name: str
    state: State
    detail: str


class Status(BaseModel):
    state: Literal["ok", "warn", "down"]
    read_only: bool
    version: str
    started: str
    checked: str
    checks: list[Check]


def _iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, UTC).isoformat(timespec="seconds")


class StatusReport:
    def __init__(
        self,
        settings: Settings,
        store: GraphStore,
        answerer: Answerer,
        *,
        read_only: bool,
        evaluation_path: Path,
    ) -> None:
        self.settings = settings
        self.store = store
        self.answerer = answerer
        self.read_only = read_only
        self.evaluation_path = evaluation_path
        self.started = time.time()

    def collect(self) -> Status:
        checks = [
            self._run("store", "service", "Graph database", self._store),
            self._run("files", "service", "Source documents", self._files),
            self._run("uploads", "service", "Uploads", self._uploads),
            self._run("llm", "model", "Language model", self._llm),
            self._run("answers", "model", "Recorded answers", self._answers),
            self._run("benchmark", "model", "Benchmark", self._benchmark),
            self._run("ocr", "pipeline", "OCR engine", self._ocr),
            self._run("stages", "pipeline", "Pipeline stages", self._stages),
        ]
        states = {c.state for c in checks}
        overall: Literal["ok", "warn", "down"] = (
            "down" if "down" in states else "warn" if "warn" in states else "ok"
        )
        return Status(
            state=overall,
            read_only=self.read_only,
            version=__version__,
            started=_iso(self.started),
            checked=_iso(time.time()),
            checks=checks,
        )

    @staticmethod
    def _run(key: str, group: Group, name: str, check: Callable[[], tuple[State, str]]) -> Check:
        try:
            state, detail = check()
        except Exception as exc:  # a status page reports failures, it does not raise them
            state, detail = "down", f"check failed: {type(exc).__name__}"
        return Check(key=key, group=group, name=name, state=state, detail=detail)

    def _store(self) -> tuple[State, str]:
        stats = self.store.stats()
        if not stats["documents"]:
            return "warn", "SQLite is open, but the graph is empty: ingest documents first"
        return "live", (
            f"SQLite · {stats['documents']} documents, {stats['nodes']} facts, "
            f"{stats['edges']} relations"
        )

    def _files(self) -> tuple[State, str]:
        documents = self.store.documents()
        missing = [d.file for d in documents if not Path(d.path).exists()]
        if missing:
            return "warn", f"{len(missing)} of {len(documents)} PDFs missing: {', '.join(missing)}"
        return "live", f"all {len(documents)} PDFs on disk, for previews and downloads"

    def _uploads(self) -> tuple[State, str]:
        if self.read_only:
            return "off", "read-only demo: new documents are refused"
        return "live", "POST /api/documents ingests PDFs up to 20 MB"

    def _llm(self) -> tuple[State, str]:
        llm = self.settings.llm
        if llm.provider == "recorded":
            return "replay", f"no network: answers recorded with {llm.model} are replayed"
        return "live", f"{llm.provider} · {llm.model}, called on every question (not probed here)"

    def _answers(self) -> tuple[State, str]:
        recorded = recorded_questions(self.settings.llm.recordings_dir, self.settings.llm.model)
        if self.settings.llm.provider != "recorded":
            return "live", "a live model answers any question"
        if not recorded:
            return "warn", "no recorded answers: every question gets a graph answer"
        # Recordings made on other documents (the held-out set) do not replay here, as expected.
        replaying = self.answerer.recorded_questions(self.settings.llm.recordings_dir)
        if not replaying:
            return "warn", (
                f"{len(recorded)} recorded answers, none for the documents in this graph: "
                "every question gets a graph answer"
            )
        return "replay", (
            f"{len(replaying)} questions have a recorded answer on this graph; "
            "others get a graph answer"
        )

    def _benchmark(self) -> tuple[State, str]:
        if not self.evaluation_path.exists():
            return "off", "not saved: python -m techdocs demo runs and saves it"
        saved = _iso(self.evaluation_path.stat().st_mtime)
        return "replay", f"saved results from {saved[:16].replace('T', ' ')} UTC"

    def _ocr(self) -> tuple[State, str]:
        ocr_spec = self.settings.ingest.get("ocr")
        configured = str(ocr_spec.option("backend", "openvino")) if ocr_spec else "openvino"
        backend = ocr_backend(configured)
        installed = all(importlib.util.find_spec(m) for m in ("rapidocr", backend))
        if installed:
            label = "ONNX Runtime" if backend == "onnxruntime" else "OpenVINO"
            return "live", f"RapidOCR on {label} (CPU), for scanned pages"
        if self.read_only:
            return "off", "not installed; not needed while uploads are off"
        return "warn", "not installed: scanned pages cannot be read (pip install -e .[ocr])"

    def _stages(self) -> tuple[State, str]:
        rows = stage_table(self.settings)
        placeholders = [r.name for r in rows if r.mode is Mode.MOCK]
        built = len(rows) - len(placeholders)
        detail = f"{built} built"
        if placeholders:
            detail += f" · placeholders: {', '.join(placeholders)}"
        return "live", detail
