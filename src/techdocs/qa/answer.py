"""Question answering over the graph, with citations to page regions.

With a model answer (live or recorded) the model writes the answer from the facts it is
shown. Offline, a question without a recording gets a graph answer instead: the matching
facts and their relations, each with its citation, and no generated text.
"""

from __future__ import annotations

import json
import logging
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from pydantic.json_schema import SkipJsonSchema

from techdocs.config import Settings
from techdocs.errors import RecordingNotFound
from techdocs.extraction.stage import prompt_variant
from techdocs.graph.store import Fact, GraphStore
from techdocs.llm import LLMProvider
from techdocs.models import BBox
from techdocs.stages import Mode, StageSpec

logger = logging.getLogger(__name__)

QA_PROMPT = """\
Answer the question using only the facts below. Each fact starts with its id in brackets
and lists its relations as `subject relation object`.
- Follow relations across facts when the question needs more than one step.
- In `cited_fact_ids`, include the fact of every entity or value your answer names.
- If the facts do not answer the question, say so and cite nothing.

Question: {question}

Facts:
{facts}
"""

# Prompt variants, chosen with the qa stage's `prompt` option (see extraction/prompts.py).
QA_PROMPTS: dict[str, str] = {"baseline": QA_PROMPT}

# How many keyword hits a graph answer lists; the model sees their neighbours too.
GRAPH_ANSWER_FACTS = 5


class AnswerDraft(BaseModel):
    answer: str
    cited_fact_ids: list[int] = Field(default_factory=list)


class Citation(BaseModel):
    fact_id: int
    name: str
    label: str
    file: str
    # Local path, used to render previews; kept out of API responses.
    path: SkipJsonSchema[str] = Field(exclude=True)
    page: int
    bbox: BBox
    quote: str


class Answer(BaseModel):
    question: str
    answer: str
    # "model": written by the LLM from the facts; "graph": the facts themselves, no LLM.
    source: Literal["model", "graph"] = "model"
    citations: list[Citation] = Field(default_factory=list)
    facts_considered: int = 0


def format_fact(number: int, fact: Fact) -> str:
    """One fact line. `number` is its position in the prompt, not the database id, so the
    prompt depends only on document content — re-ingesting must not change it."""
    relations = "; ".join(
        f"{fact.name} {r.type} {r.other_name}"
        if r.direction == "out"
        else f"{r.other_name} {r.type} {fact.name}"
        for r in fact.relations
    )
    source = f"{fact.file}, page {fact.evidence.page}" if fact.evidence else f"{fact.file}"
    line = f"[{number}] {fact.type}: {fact.label()}"
    return f"{line} | {relations} ({source})" if relations else f"{line} ({source})"


def describe_fact(fact: Fact) -> str:
    """A fact and its relations as one readable line, for graph answers."""
    relations = ", ".join(
        f"{r.type.replace('_', ' ')} {r.other_name}"
        if r.direction == "out"
        else f"{r.other_name} {r.type.replace('_', ' ')} it"
        for r in fact.relations
    )
    line = f"{fact.label()} ({fact.type})"
    return f"{line}: {relations}" if relations else line


def citation_for(fact: Fact) -> Citation | None:
    if fact.evidence is None:
        return None
    return Citation(
        fact_id=fact.id,
        name=fact.name,
        label=fact.label(),
        file=fact.file,
        path=fact.path,
        page=fact.evidence.page,
        bbox=fact.evidence.bbox,
        quote=fact.evidence.quote,
    )


def recorded_questions(recordings_dir: Path, model: str) -> list[str]:
    """Questions that have a recorded model answer, so they can be replayed offline."""
    folder = recordings_dir / "qa"
    return list(_recorded_questions(str(folder), _folder_version(folder), model))


def _folder_version(folder: Path) -> int:
    """Changes when a recording is added or removed: the folder's modification time."""
    return folder.stat().st_mtime_ns if folder.exists() else -1


@lru_cache(maxsize=8)
def _recorded_questions(folder: str, version: int, model: str) -> tuple[str, ...]:
    questions = []
    for path in sorted(Path(folder).glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        match = re.search(r"^Question: (.+)$", record.get("prompt", ""), re.MULTILINE)
        if record.get("model") == model and match:
            questions.append(match.group(1).strip())
    return tuple(sorted(set(questions)))


class Answerer:
    def __init__(self, store: GraphStore, llm: LLMProvider, settings: Settings) -> None:
        self.store = store
        self.llm = llm
        search = settings.query.get("search", StageSpec(mode=Mode.REAL))
        self.top_k = int(search.option("top_k", 10))
        self.expand_limit = int(search.option("expand_neighbours", 20))
        qa = settings.query.get("qa", StageSpec(mode=Mode.REAL))
        self.prompt = QA_PROMPTS[prompt_variant(qa, QA_PROMPTS, "qa")]
        embeddings = settings.query.get("embeddings")
        self.embeddings_mocked = embeddings is not None and embeddings.mode is Mode.MOCK
        self._replaying: tuple[tuple[object, ...], list[str]] | None = None

    def _context(self, question: str) -> tuple[list[Fact], list[Fact], str]:
        """Search hits, the facts shown to the model and the prompt built from them."""
        hits = self.store.search(question, self.top_k)
        # Keyword hits are entry points; their graph neighbours supply multi-hop context.
        facts = self.store.expand(hits, self.expand_limit) if hits else []
        lines = "\n".join(format_fact(n, f) for n, f in enumerate(facts, start=1))
        return hits, facts, self.prompt.format(question=question, facts=lines)

    def replays(self, question: str) -> bool:
        """Whether a recorded answer exists for this question on the current graph. A live
        provider can answer anything."""
        path_for = getattr(self.llm, "path_for", None)
        if path_for is None:
            return True
        hits, _, prompt = self._context(question)
        return bool(hits) and path_for("qa", prompt).exists()

    def recorded_questions(self, recordings_dir: Path) -> list[str]:
        """Recorded questions whose answer replays on this graph; a recording made on other
        documents (such as the held-out set) is left out.

        Checking one runs its search, so the list is kept until the graph or the recordings
        change: the status page and the sample questions ask for it on every page view.
        """
        key = (self.store.revision(), str(recordings_dir), _folder_version(recordings_dir / "qa"))
        if self._replaying is None or self._replaying[0] != key:
            questions = recorded_questions(recordings_dir, self.llm.model)
            self._replaying = (key, [q for q in questions if self.replays(q)])
        return list(self._replaying[1])

    def ask(self, question: str) -> Answer:
        if self.embeddings_mocked:
            logger.info("[MOCK] stage=embeddings hybrid re-ranking skipped, using BM25 only")
        hits, facts, prompt = self._context(question)
        if not hits:
            return Answer(question=question, answer="No relevant facts found in the graph.")
        try:
            draft = self.llm.generate("qa", prompt, AnswerDraft)
        except RecordingNotFound:
            logger.info("No recorded answer for this question; answering from the graph")
            return self._graph_answer(question, hits, len(facts))

        # Only cite facts that were actually shown to the model and have evidence.
        by_id = dict(enumerate(facts, start=1))
        citations = [
            c
            for i in dict.fromkeys(draft.cited_fact_ids)
            if (f := by_id.get(i)) is not None and (c := citation_for(f)) is not None
        ]
        return Answer(
            question=question,
            answer=draft.answer,
            citations=citations,
            facts_considered=len(facts),
        )

    def _graph_answer(self, question: str, hits: list[Fact], considered: int) -> Answer:
        shown = [f for f in hits if f.evidence is not None][:GRAPH_ANSWER_FACTS]
        lines = "\n".join(f"- {describe_fact(f)}" for f in shown)
        return Answer(
            question=question,
            answer=(
                "No model answer is recorded for this question, so these are the matching "
                f"facts from the graph, each with its source:\n{lines}"
            ),
            source="graph",
            citations=[c for f in shown if (c := citation_for(f)) is not None],
            facts_considered=considered,
        )
