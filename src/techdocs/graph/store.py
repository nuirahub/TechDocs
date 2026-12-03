"""Graph store on SQLite: nodes, edges and evidence, with FTS5 keyword search.

The schema mirrors a property graph (nodes with a type, typed directed edges), so it can
move to Neo4j or PostgreSQL without changing the model.
"""

from __future__ import annotations

import functools
import re
import sqlite3
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, ParamSpec, TypeVar

from pydantic import BaseModel, Field
from pydantic.json_schema import SkipJsonSchema

from techdocs.extraction.schema import ExtractionResult, GroundedEntity
from techdocs.models import BBox, Document, Evidence
from techdocs.stages import PipelineContext, Stage

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id          TEXT PRIMARY KEY,
    file        TEXT NOT NULL,
    path        TEXT NOT NULL,
    pages       INTEGER NOT NULL,
    ingested_at TEXT NOT NULL,
    ocr_pages   INTEGER
);
CREATE TABLE IF NOT EXISTS nodes (
    id          INTEGER PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    local_id    TEXT NOT NULL,
    type        TEXT NOT NULL,
    name        TEXT NOT NULL,
    value       TEXT,
    UNIQUE (document_id, local_id)
);
CREATE TABLE IF NOT EXISTS evidence (
    node_id INTEGER PRIMARY KEY REFERENCES nodes(id) ON DELETE CASCADE,
    page    INTEGER NOT NULL,
    x0 REAL NOT NULL, y0 REAL NOT NULL, x1 REAL NOT NULL, y1 REAL NOT NULL,
    quote   TEXT NOT NULL,
    score   REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS edges (
    id          INTEGER PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    source_id   INTEGER NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    type        TEXT NOT NULL,
    target_id   INTEGER NOT NULL REFERENCES nodes(id) ON DELETE CASCADE
);
CREATE VIRTUAL TABLE IF NOT EXISTS nodes_fts USING fts5(
    name, value, type, tokenize = "unicode61 tokenchars '-'"
);
"""

_FACT_SELECT = """
SELECT n.id, n.document_id, d.file, d.path, n.type, n.name, n.value,
       e.page, e.x0, e.y0, e.x1, e.y1, e.quote, e.score
FROM nodes n
JOIN documents d ON d.id = n.document_id
LEFT JOIN evidence e ON e.node_id = n.id
"""


class RelationView(BaseModel):
    type: str
    direction: Literal["out", "in"]
    other_id: int
    other_name: str
    other_type: str


class DocumentInfo(BaseModel):
    id: str
    file: str
    # Local path, used to serve the file; kept out of API responses.
    path: SkipJsonSchema[str] = Field(exclude=True)
    pages: int
    # Pages read with OCR; None for a document stored before this was recorded.
    ocr_pages: int | None = None
    # The title in the PDF's metadata, filled in by the API; not stored.
    title: str | None = None


class Fact(BaseModel):
    """A node with its evidence and neighbouring relations."""

    id: int
    document_id: str
    file: str
    # Local path, used to render previews; kept out of API responses.
    path: SkipJsonSchema[str] = Field(exclude=True)
    type: str
    name: str
    value: str | None = None
    evidence: Evidence | None = None
    relations: list[RelationView] = Field(default_factory=list)

    def label(self) -> str:
        return f"{self.name} = {self.value}" if self.value else self.name


P = ParamSpec("P")
R = TypeVar("R")


def _locked(method: Callable[P, R]) -> Callable[P, R]:
    """Serialise access to the shared connection: the API calls the store from several
    threads, and concurrent queries on one SQLite connection corrupt each other."""

    @functools.wraps(method)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        with args[0]._lock:  # type: ignore[attr-defined]
            return method(*args, **kwargs)

    return wrapper


class GraphStore:
    def __init__(self, path: Path | str) -> None:
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(SCHEMA)
        columns = {row[1] for row in self._conn.execute("PRAGMA table_info(documents)")}
        if "ocr_pages" not in columns:  # a graph stored by an earlier version
            self._conn.execute("ALTER TABLE documents ADD COLUMN ocr_pages INTEGER")
        self._writes = 0

    @_locked
    def revision(self) -> tuple[int, int]:
        """Changes whenever the graph does, so views built from it can be cached: writes
        through this store, and SQLite's data_version for commits by another connection
        (a CLI ingest into the database the API serves)."""
        return self._writes, self._conn.execute("PRAGMA data_version").fetchone()[0]

    @_locked
    def close(self) -> None:
        self._conn.close()

    @_locked
    def save(
        self, document: Document, extraction: ExtractionResult, grounded: list[GroundedEntity]
    ) -> None:
        """Store one document's graph, replacing any previous version of it: the same content,
        or an earlier content of the same file (path)."""
        evidence = {g.entity.id: g.evidence for g in grounded}
        with self._conn:
            replaced = [
                row[0]
                for row in self._conn.execute(
                    "SELECT id FROM documents WHERE id = ? OR path = ?",
                    (document.id, document.path),
                )
            ]
            for old_id in replaced:
                self._delete(old_id)
            self._conn.execute(
                "INSERT INTO documents (id, file, path, pages, ingested_at, ocr_pages) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    document.id,
                    Path(document.path).name,
                    document.path,
                    len(document.pages),
                    datetime.now(UTC).isoformat(timespec="seconds"),
                    sum(page.source == "ocr" for page in document.pages),
                ),
            )
            node_ids: dict[str, int] = {}
            for entity in extraction.entities:
                cursor = self._conn.execute(
                    "INSERT INTO nodes (document_id, local_id, type, name, value) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (document.id, entity.id, entity.type, entity.name, entity.value),
                )
                node_id = cursor.lastrowid
                assert node_id is not None  # set by every INSERT
                node_ids[entity.id] = node_id
                self._conn.execute(
                    "INSERT INTO nodes_fts (rowid, name, value, type) VALUES (?, ?, ?, ?)",
                    (node_id, entity.name, entity.value or "", entity.type),
                )
                ev = evidence.get(entity.id)
                if ev is not None:
                    self._conn.execute(
                        "INSERT INTO evidence VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (node_id, ev.page, *ev.bbox.as_list(), ev.quote, ev.score),
                    )
            for relation in extraction.relations:
                self._conn.execute(
                    "INSERT INTO edges (document_id, source_id, type, target_id) "
                    "VALUES (?, ?, ?, ?)",
                    (
                        document.id,
                        node_ids[relation.source],
                        relation.type,
                        node_ids[relation.target],
                    ),
                )
        self._writes += 1

    @_locked
    def search(self, text: str, top_k: int = 10) -> list[Fact]:
        """BM25 keyword search over node names, values and types."""
        terms = re.findall(r"[\w-]+", text.casefold())
        if not terms:
            return []
        query = " OR ".join(f'"{t}"' for t in terms)
        # Ties in score are broken by file, then by row id. Within one document row ids follow
        # the extraction's order, so the hits, and the Q&A prompt built from them, do not
        # depend on the order in which documents were ingested.
        rows = self._conn.execute(
            """
            SELECT f.rowid FROM nodes_fts f
            JOIN nodes n ON n.id = f.rowid
            JOIN documents d ON d.id = n.document_id
            WHERE nodes_fts MATCH ?
            ORDER BY bm25(nodes_fts), d.file, n.id
            LIMIT ?
            """,
            (query, top_k),
        ).fetchall()
        return self._facts([row[0] for row in rows])

    @_locked
    def expand(self, facts: list[Fact], limit: int = 20) -> list[Fact]:
        """Add the one-hop neighbours of `facts` (up to `limit` new facts), keeping order."""
        known = {f.id for f in facts}
        neighbour_ids = [r.other_id for f in facts for r in f.relations if r.other_id not in known]
        new_ids = list(dict.fromkeys(neighbour_ids))[:limit]
        return facts + self._facts(new_ids)

    @_locked
    def find(self, name: str) -> list[Fact]:
        """Facts whose name contains `name`, literally: `%` and `_` are not wildcards."""
        escaped = re.sub(r"([\\%_])", r"\\\1", name)
        rows = self._conn.execute(
            r"SELECT id FROM nodes WHERE name LIKE ? ESCAPE '\' ORDER BY name", (f"%{escaped}%",)
        ).fetchall()
        return self._facts([row[0] for row in rows])

    @_locked
    def get(self, node_id: int) -> Fact | None:
        facts = self._facts([node_id])
        return facts[0] if facts else None

    @_locked
    def document_facts(self, document_id: str) -> list[Fact]:
        """All facts read from one document, grouped by type."""
        rows = self._conn.execute(
            "SELECT id FROM nodes WHERE document_id = ? ORDER BY type, id", (document_id,)
        ).fetchall()
        return self._facts([row[0] for row in rows])

    @_locked
    def remove(self, document_id: str) -> None:
        """Delete a document with its facts, relations and evidence."""
        with self._conn:
            self._delete(document_id)
        self._writes += 1

    def _delete(self, document_id: str) -> None:
        self._conn.execute(
            "DELETE FROM nodes_fts WHERE rowid IN (SELECT id FROM nodes WHERE document_id = ?)",
            (document_id,),
        )
        self._conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))

    @_locked
    def all_facts(self) -> list[Fact]:
        """Every fact in the graph, with its relations (for the entity view)."""
        rows = self._conn.execute("SELECT id FROM nodes ORDER BY id").fetchall()
        return self._facts([row[0] for row in rows])

    @_locked
    def documents(self) -> list[DocumentInfo]:
        rows = self._conn.execute(
            "SELECT id, file, path, pages, ocr_pages FROM documents ORDER BY file"
        )
        return [DocumentInfo(id=i, file=f, path=p, pages=n, ocr_pages=o) for i, f, p, n, o in rows]

    @_locked
    def stats(self) -> dict[str, int]:
        tables = ("documents", "nodes", "edges", "evidence")
        return {t: self._conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}

    def _facts(self, node_ids: list[int]) -> list[Fact]:
        if not node_ids:
            return []
        marks = ",".join("?" * len(node_ids))
        rows = self._conn.execute(f"{_FACT_SELECT} WHERE n.id IN ({marks})", node_ids).fetchall()
        by_id = {row[0]: self._fact(row) for row in rows}
        for node_id, relations in self._relations(list(by_id)).items():
            by_id[node_id].relations = relations
        return [by_id[i] for i in node_ids if i in by_id]

    @staticmethod
    def _fact(row: tuple) -> Fact:
        node_id, doc_id, file, path, type_, name, value, page, x0, y0, x1, y1, quote, score = row
        evidence = None
        if page is not None:
            bbox = BBox(x0=x0, y0=y0, x1=x1, y1=y1)
            evidence = Evidence(file=file, page=page, bbox=bbox, quote=quote, score=score)
        return Fact(
            id=node_id,
            document_id=doc_id,
            file=file,
            path=path,
            type=type_,
            name=name,
            value=value,
            evidence=evidence,
        )

    def _relations(self, node_ids: list[int]) -> dict[int, list[RelationView]]:
        """The relations of every node in `node_ids`, in one query rather than one per node.

        Outgoing first, then by the edge's file and row id (see `search`): the order reaches
        the Q&A prompt, so it must not depend on the order of ingest."""
        result: dict[int, list[RelationView]] = {}
        if not node_ids:
            return result
        marks = ",".join("?" * len(node_ids))
        rows = self._conn.execute(
            f"""
            SELECT e.source_id, e.type, 'out', n.id, n.name, n.type, 0 AS side, d.file, e.id
            FROM edges e JOIN nodes n ON n.id = e.target_id
            JOIN documents d ON d.id = e.document_id WHERE e.source_id IN ({marks})
            UNION ALL
            SELECT e.target_id, e.type, 'in', n.id, n.name, n.type, 1 AS side, d.file, e.id
            FROM edges e JOIN nodes n ON n.id = e.source_id
            JOIN documents d ON d.id = e.document_id WHERE e.target_id IN ({marks})
            ORDER BY 7, 8, 9
            """,
            [*node_ids, *node_ids],
        ).fetchall()
        for owner, t, d, i, n, ot, *_ in rows:
            result.setdefault(owner, []).append(
                RelationView(type=t, direction=d, other_id=i, other_name=n, other_type=ot)
            )
        return result


class GraphStoreStage(Stage):
    def run(self, ctx: PipelineContext) -> str:
        extraction = ctx.extraction or ExtractionResult()
        self.services.store.save(ctx.document, extraction, ctx.grounded)
        return f"{len(extraction.entities)} nodes, {len(extraction.relations)} edges saved"
