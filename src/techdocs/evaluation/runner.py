"""Run a baseline and candidate configurations on the same labelled documents."""

from __future__ import annotations

import csv
import json
import logging
from datetime import datetime
from pathlib import Path

from techdocs.config import ProviderName, load_settings
from techdocs.errors import TechDocsError
from techdocs.evaluation.metrics import GoldDocument, Scores, score_document
from techdocs.extraction.schema import ExtractionResult
from techdocs.pipeline import Pipeline, build_services

logger = logging.getLogger(__name__)


def load_ground_truth(path: Path) -> list[GoldDocument]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [GoldDocument.model_validate_json(line) for line in lines if line.strip()]


def _labels(configs: list[Path]) -> list[str]:
    """First config is the baseline; candidates are named after their file."""
    stems = ["baseline"] + [c.stem for c in configs[1:]]
    return [s if stems.count(s) == 1 else f"{i}_{s}" for i, s in enumerate(stems)]


def run_evaluation(
    configs: list[Path],
    ground_truth: Path,
    out_root: Path = Path("eval_results"),
    llm_provider: ProviderName | None = None,
    iou_threshold: float = 0.5,
    record: bool = False,
    files: list[str] | None = None,
) -> dict[str, dict[str, float]]:
    """Return {config label: metrics}; writes results.csv and summary.json per run.

    `files` limits the run to those documents (by file name), e.g. the ones every config
    has recordings for.
    """
    gold_documents = load_ground_truth(ground_truth)
    if not gold_documents:
        logger.warning("No ground truth in %s, nothing to evaluate.", ground_truth)
        return {}
    if files:
        known = {Path(g.file).name for g in gold_documents}
        if unknown := sorted(set(files) - known):
            raise TechDocsError(f"Not in the ground truth: {', '.join(unknown)}")
        gold_documents = [g for g in gold_documents if Path(g.file).name in files]

    out = out_root / datetime.now().strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    summary: dict[str, dict[str, float]] = {}

    for label, config in zip(_labels(configs), configs, strict=True):
        settings = load_settings(config)
        if llm_provider:
            settings.llm.provider = llm_provider
        settings.storage.path = out / f"{label}.db"
        services = build_services(settings, record=record)
        pipeline = Pipeline(settings, services)

        total: Scores | None = None
        for gold in gold_documents:
            ctx = pipeline.run(Path(gold.file))
            scores = score_document(
                gold, ctx.extraction or ExtractionResult(), ctx.grounded, iou_threshold
            )
            rows.append({"config": label, "file": gold.file, **scores.as_dict()})
            total = scores if total is None else total + scores
        services.store.close()
        if total is None:
            raise TechDocsError(f"No documents to evaluate in {ground_truth}")
        summary[label] = total.as_dict()

    with (out / "results.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    logger.info("Evaluation results written to %s", out)
    return summary
