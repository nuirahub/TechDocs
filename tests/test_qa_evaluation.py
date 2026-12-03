import pytest

from conftest import REPO
from techdocs.evaluation.qa import QACase, load_cases, score_answer, summarize_qa
from techdocs.models import BBox
from techdocs.qa.answer import Answer, Citation

CASE = QACase.model_validate(
    {
        "question": "What is the maximum fluid temperature of pump P-200?",
        "answer_includes": ["90 °C", "80 °C"],
        "answer_excludes": ["70 °C"],
        "subjects": ["P-200"],
        "claims": [
            {"names": ["Max. fluid temperature"], "files": ["samples/pump_p200.pdf"]},
            {"names": ["Max. fluid temperature"], "files": ["samples/bulletin_sb017.pdf"]},
        ],
    }
)


def cite(name: str, file: str, fact_id: int = 1) -> Citation:
    box = BBox(x0=0, y0=0, x1=1, y1=1)
    return Citation(
        fact_id=fact_id, name=name, label=name, file=file, path=file, page=1, bbox=box, quote=name
    )


def test_an_answer_that_hides_the_disagreement_is_wrong():
    answer = Answer(
        question=CASE.question,
        answer="The maximum fluid temperature is 90°C.",  # spacing does not matter
        citations=[
            cite("Max. fluid temperature", "pump_p200.pdf"),
            cite("P-200", "pump_p200.pdf", 2),  # the subject, in a supporting document
            cite("P-200", "motor_m55.pdf", 3),  # the subject, in a document that states nothing
        ],
    )
    score = score_answer(CASE, answer)
    assert not score.correct and score.missing == ["80 °C"] and score.wrong == []
    assert (score.relevant_citations, score.citations) == (2, 3)
    # Citing the subject does not support a claim: only the temperature facts do.
    assert (score.supported_claims, score.claims) == (1, 2)


def test_a_complete_answer_cites_both_documents():
    answer = Answer(
        question=CASE.question,
        answer="The datasheet gives 90 °C; bulletin SB-017 lowers it to 80 °C.",
        citations=[
            cite("Max. fluid temperature", "pump_p200.pdf"),
            cite("max. fluid temperature", "bulletin_sb017.pdf", 2),
        ],
    )
    score = score_answer(CASE, answer)
    assert score.correct
    summary = summarize_qa([score])
    assert summary["answer_accuracy"] == 1.0
    assert summary["citation_precision"] == 1.0 and summary["claim_support"] == 1.0


def test_excluded_text_makes_an_answer_wrong():
    answer = Answer(question=CASE.question, answer="90 °C, 80 °C or 70 °C.")
    assert score_answer(CASE, answer).wrong == ["70 °C"]


@pytest.mark.parametrize(
    ("questions", "ground_truth"),
    [("qa.jsonl", "ground_truth.jsonl"), ("qa_heldout.jsonl", "ground_truth_heldout.jsonl")],
)
def test_every_case_has_a_recorded_answer_and_known_documents(questions, ground_truth):
    from techdocs.evaluation.runner import load_ground_truth
    from techdocs.qa.answer import recorded_questions

    cases = load_cases(REPO / "eval" / questions)
    files = {g.file for g in load_ground_truth(REPO / "eval" / ground_truth)}
    recorded = set(recorded_questions(REPO / "recordings", "gemini-3.1-flash-lite"))
    assert cases and {c.question for c in cases} <= recorded
    assert all(f in files for c in cases for claim in c.claims for f in claim.files)
