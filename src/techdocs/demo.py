"""Prepare the data behind the web demo: the sample graph and a saved benchmark."""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from techdocs.config import Settings, load_settings
from techdocs.errors import RecordingNotFound
from techdocs.evaluation.qa import run_qa_evaluation
from techdocs.evaluation.runner import run_evaluation
from techdocs.ingest.pdf import document_id
from techdocs.pipeline import Pipeline, build_services

logger = logging.getLogger(__name__)


def ensure_graph(settings: Settings, samples: Path) -> None:
    """Make the graph hold exactly the samples: ingest new or changed files and remove
    documents that are no longer among them (such as an earlier version of a sample)."""
    services = build_services(settings)
    try:
        paths = sorted(samples.glob("*.pdf"))
        current = {document_id(p) for p in paths}
        stored = services.store.documents()
        for stale in [d for d in stored if d.id not in current]:
            logger.info("Removing %s (%s) from the demo graph", stale.file, stale.id)
            services.store.remove(stale.id)
        # A document stored before the OCR page count was recorded is ingested again.
        known = {d.id for d in stored if d.ocr_pages is not None}
        missing = [p for p in paths if document_id(p) not in known]
        if not missing:
            return
        pipeline = Pipeline(settings, services)
        for path in missing:
            pipeline.run(path)
        logger.info("Ingested %d samples: %s", len(missing), services.store.stats())
    finally:
        services.store.close()


def ensure_evaluation(
    out: Path,
    configs: list[Path],
    ground_truth: Path,
    work_dir: Path,
    questions: Path | None = None,
) -> dict | None:
    """Run the benchmark once per version of the ground truth and save it with the model of
    each config; with `questions`, also score the baseline's answers to them.

    The first config is the baseline. A candidate without recordings for every document is
    left out with a warning, rather than stopping the demo.
    """
    inputs = [ground_truth, *([questions] if questions and questions.exists() else [])]
    digest = hashlib.sha256(b"".join(p.read_bytes() for p in inputs)).hexdigest()[:12]
    if out.exists():
        saved = json.loads(out.read_text(encoding="utf-8"))
        if saved.get("ground_truth") == digest:
            return saved
    baseline, *candidates = configs
    summary = run_evaluation([baseline], ground_truth, work_dir, llm_provider="recorded")
    if not summary:
        return None
    runs = [_run("baseline", baseline, summary["baseline"])]
    for config in candidates:
        try:
            [metrics] = run_evaluation(
                [config], ground_truth, work_dir, llm_provider="recorded"
            ).values()
        except RecordingNotFound as exc:
            logger.warning("Candidate %s left out of the benchmark: %s", config.name, exc)
            continue
        runs.append(_run(config.stem, config, metrics))
    result: dict[str, Any] = {
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "documents": ground_truth.as_posix(),
        "ground_truth": digest,
        "runs": runs,
    }
    if questions and questions.exists():
        qa_metrics, scores = run_qa_evaluation(
            baseline, questions, ground_truth, work_dir, llm_provider="recorded"
        )
        result["qa"] = {"metrics": qa_metrics, "cases": [s.model_dump() for s in scores]}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def _run(label: str, config: Path, metrics: dict) -> dict:
    return {"label": label, "model": load_settings(config).llm.model, "metrics": metrics}
