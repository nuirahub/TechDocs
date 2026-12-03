"""HTTP API under /api: ingest documents, ask questions, browse the graph and its evidence.

With `web_dir` the built web demo is served at /. With `read_only`, uploads are refused,
so a public demo only serves what was ingested beforehand.
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from techdocs import __version__
from techdocs.api.status import Status, StatusReport
from techdocs.config import DEFAULT_CONFIG, Settings, load_settings
from techdocs.errors import TechDocsError
from techdocs.graph.entities import EntityGraph, EntityGraphCache
from techdocs.graph.store import DocumentInfo, Fact
from techdocs.pipeline import (
    IngestSummary,
    Pipeline,
    StageRow,
    build_services,
    stage_table,
    summarize,
)
from techdocs.qa.answer import Answer, Answerer
from techdocs.qa.preview import evidence_png, page_png, pdf_title

MAX_UPLOAD_BYTES = 20 * 1024 * 1024


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)


def create_app(
    settings: Settings | None = None,
    upload_dir: Path = Path("data/uploads"),
    *,
    web_dir: Path | None = None,
    read_only: bool = False,
    evaluation_path: Path | None = None,
) -> FastAPI:
    settings = settings or load_settings(DEFAULT_CONFIG)
    services = build_services(settings)
    store = services.store
    pipeline = Pipeline(settings, services)
    answerer = Answerer(store, services.llm, settings)
    entity_graph = EntityGraphCache(store)
    evaluation_path = evaluation_path or settings.storage.path.parent / "evaluation.json"
    report = StatusReport(
        settings, store, answerer, read_only=read_only, evaluation_path=evaluation_path
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        store.close()

    app = FastAPI(
        title="TechDocs",
        version=__version__,
        description="Evidence-grounded knowledge graphs from technical documents.",
        lifespan=lifespan,
    )
    api = APIRouter(prefix="/api")

    @app.exception_handler(TechDocsError)
    async def techdocs_error(_: Request, exc: TechDocsError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    def fact_or_404(fact_id: int) -> Fact:
        fact = store.get(fact_id)
        if fact is None:
            raise HTTPException(404, f"No fact with id {fact_id}")
        return fact

    @api.get("/health")
    def health() -> dict:
        return {
            "status": "ok",
            "llm": services.llm.name,
            "model": settings.llm.model,
            "read_only": read_only,
            "graph": store.stats(),
        }

    @api.get("/status")
    def status() -> Status:
        """What works and how: live, replayed offline, switched off, or down. Cheap enough
        to poll; it never calls the model."""
        return report.collect()

    @api.get("/stages")
    def stages() -> list[StageRow]:
        return stage_table(settings)

    @api.get("/documents")
    def documents() -> list[DocumentInfo]:
        return [d.model_copy(update={"title": pdf_title(Path(d.path))}) for d in store.documents()]

    @api.post("/documents")
    async def ingest(file: UploadFile) -> IngestSummary:
        if read_only:
            raise HTTPException(403, "This demo is read-only; run it locally to ingest files.")
        data = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, f"The file is larger than {MAX_UPLOAD_BYTES // 2**20} MB.")
        if not data.startswith(b"%PDF-"):
            raise HTTPException(415, "Only PDF files can be ingested.")
        # Only the base name is kept, so a name cannot point outside the upload folder. A file
        # with the same name replaces the earlier upload, and its graph (see GraphStore.save).
        name = Path(file.filename or "").name or "upload.pdf"
        upload_dir.mkdir(parents=True, exist_ok=True)
        path = upload_dir / Path(name).with_suffix(".pdf")
        path.write_bytes(data)
        ctx = await run_in_threadpool(pipeline.run, path)
        return summarize(ctx)

    def document_or_404(document_id: str) -> DocumentInfo:
        match = next((d for d in store.documents() if d.id == document_id), None)
        if match is None or not Path(match.path).exists():
            raise HTTPException(404, f"No document with id {document_id}")
        return match

    @api.get("/documents/{document_id}/file")
    def document_file(document_id: str) -> FileResponse:
        match = document_or_404(document_id)
        return FileResponse(
            match.path,
            media_type="application/pdf",
            filename=match.file,
            content_disposition_type="inline",
        )

    @api.get("/documents/{document_id}/facts")
    def document_facts(document_id: str) -> list[Fact]:
        document_or_404(document_id)
        return store.document_facts(document_id)

    @api.get("/documents/{document_id}/pages/{page}.png")
    def page_thumbnail(document_id: str, page: int) -> Response:
        match = document_or_404(document_id)
        if not 1 <= page <= match.pages:
            raise HTTPException(404, f"{match.file} has no page {page}")
        png = page_png(Path(match.path), page)
        return Response(png, media_type="image/png", headers={"Cache-Control": "max-age=3600"})

    @api.get("/graph")
    def graph() -> EntityGraph:
        """Facts merged into one entity per name across documents, with ratings, conflicts
        and links; each part keeps the ids of the facts it came from."""
        return entity_graph.get()

    @api.get("/facts")
    def find_facts(name: str) -> list[Fact]:
        """Entities whose name contains `name`, with their relations."""
        return store.find(name)

    @api.get("/facts/{fact_id}")
    def fact(fact_id: int) -> Fact:
        return fact_or_404(fact_id)

    @api.get("/facts/{fact_id}/preview.png")
    def fact_preview(fact_id: int) -> Response:
        """The page strip around the fact's evidence, with the box highlighted."""
        found = fact_or_404(fact_id)
        if found.evidence is None:
            raise HTTPException(404, f"Fact {fact_id} has no evidence")
        png = evidence_png(Path(found.path), found.evidence.page, found.evidence.bbox)
        return Response(png, media_type="image/png", headers={"Cache-Control": "max-age=3600"})

    @api.post("/ask")
    def ask(request: AskRequest) -> Answer:
        return answerer.ask(request.question)

    @api.get("/questions")
    def questions() -> list[str]:
        """Questions with a recorded model answer; others get a graph answer offline."""
        return answerer.recorded_questions(settings.llm.recordings_dir)

    @api.get("/evaluation")
    def evaluation() -> dict:
        """The last benchmark saved by `techdocs demo`."""
        if not evaluation_path.exists():
            raise HTTPException(404, "No evaluation saved; run: python -m techdocs demo")
        return json.loads(evaluation_path.read_text(encoding="utf-8"))

    app.include_router(api)
    if web_dir is not None:
        # Mounted last, so /api and /docs keep priority over the static files.
        app.mount("/", StaticFiles(directory=web_dir, html=True), name="web")
    return app
