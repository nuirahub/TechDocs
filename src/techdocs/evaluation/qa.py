"""Question answering against expected answers and the documents that support them.

Each case in `eval/qa.jsonl` gives a question, text a correct answer must contain (and must
not), and the claims the answer rests on. A claim is supported when the answer cites a fact
with one of the claim's names from one of the claim's documents. A citation is relevant when
it supports a claim, or names one of the case's `subjects` (what the question is about) in a
document that states a claim; any other citation is irrelevant.
"""

from __future__ import annotations

import csv
import json
import logging
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, Field

from techdocs.config import ProviderName, load_settings
from techdocs.evaluation.runner import load_ground_truth
from techdocs.grounding.matcher import normalize
from techdocs.pipeline import Pipeline, build_services
from techdocs.qa.answer import Answer, Answerer, Citation

logger = logging.getLogger(__name__)


class Claim(BaseModel):
    names: list[str]
    files: list[str]

    def supported_by(self, citation: Citation) -> bool:
        return normalize(citation.name) in {normalize(n) for n in self.names} and (
            citation.file in {Path(f).name for f in self.files}
        )


class QACase(BaseModel):
    question: str
    answer_includes: list[str] = Field(default_factory=list)
    answer_excludes: list[str] = Field(default_factory=list)
    subjects: list[str] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list)
    note: str | None = None

    def relevant(self, citation: Citation) -> bool:
        if any(claim.supported_by(citation) for claim in self.claims):
            return True
        files = {Path(f).name for claim in self.claims for f in claim.files}
        subjects = {normalize(s) for s in self.subjects}
        return normalize(citation.name) in subjects and citation.file in files


class QAScore(BaseModel):
    question: str
    source: str
    answer: str
    correct: bool
    missing: list[str]
    wrong: list[str]
    citations: int
    relevant_citations: int
    claims: int
    supported_claims: int


def _contains(text: str, phrase: str) -> bool:
    return normalize(phrase).replace(" ", "") in normalize(text).replace(" ", "")


def score_answer(case: QACase, answer: Answer) -> QAScore:
    missing = [p for p in case.answer_includes if not _contains(answer.answer, p)]
    wrong = [p for p in case.answer_excludes if _contains(answer.answer, p)]
    relevant = [c for c in answer.citations if case.relevant(c)]
    supported = [cl for cl in case.claims if any(cl.supported_by(c) for c in answer.citations)]
    return QAScore(
        question=case.question,
        source=answer.source,
        answer=answer.answer,
        correct=not missing and not wrong,
        missing=missing,
        wrong=wrong,
        citations=len(answer.citations),
        relevant_citations=len(relevant),
        claims=len(case.claims),
        supported_claims=len(supported),
    )


def summarize_qa(scores: list[QAScore]) -> dict[str, float]:
    def ratio(n: int, d: int) -> float:
        return round(n / d, 3) if d else 0.0

    correct = sum(s.correct for s in scores)
    cited = sum(s.citations for s in scores)
    relevant = sum(s.relevant_citations for s in scores)
    claims = sum(s.claims for s in scores)
    supported = sum(s.supported_claims for s in scores)
    return {
        "answer_accuracy": ratio(correct, len(scores)),
        "citation_precision": ratio(relevant, cited),
        "claim_support": ratio(supported, claims),
        "model_answers": sum(s.source == "model" for s in scores),
        "answers_correct": correct,
        "questions": len(scores),
        "citations_relevant": relevant,
        "citations": cited,
        "claims_supported": supported,
        "claims": claims,
    }


# Reported metrics and the counts behind each ratio, as in `metrics.REPORT`.
QA_REPORT = [
    ("answer_accuracy", "answers_correct", "questions"),
    ("citation_precision", "citations_relevant", "citations"),
    ("claim_support", "claims_supported", "claims"),
    ("model_answers", None, None),
]


def load_cases(path: Path) -> list[QACase]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [QACase.model_validate_json(line) for line in lines if line.strip()]


def run_qa_evaluation(
    config: Path,
    cases_path: Path,
    ground_truth: Path,
    out_root: Path = Path("eval_results"),
    llm_provider: ProviderName | None = None,
) -> tuple[dict[str, float], list[QAScore]]:
    """Build the graph from the ground-truth documents, ask every case and score it.

    Writes qa_results.csv and qa_summary.json to a new run folder under `out_root`.
    """
    cases = load_cases(cases_path)
    if not cases:
        logger.warning("No questions in %s, nothing to evaluate.", cases_path)
        return {}, []
    out = out_root / datetime.now().strftime("%Y%m%d-%H%M%S-qa")
    out.mkdir(parents=True, exist_ok=True)

    settings = load_settings(config)
    if llm_provider:
        settings.llm.provider = llm_provider
    settings.storage.path = out / "graph.db"
    services = build_services(settings)
    try:
        pipeline = Pipeline(settings, services)
        for gold in load_ground_truth(ground_truth):
            pipeline.run(Path(gold.file))
        answerer = Answerer(services.store, services.llm, settings)
        scores = [score_answer(case, answerer.ask(case.question)) for case in cases]
    finally:
        services.store.close()

    summary = summarize_qa(scores)
    with (out / "qa_results.csv").open("w", newline="", encoding="utf-8") as handle:
        rows = [s.model_dump(exclude={"answer"}) for s in scores]
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (out / "qa_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    logger.info("Q&A evaluation results written to %s", out)
    return summary, scores
