"""MCP server: the graph as tools for an AI assistant (Model Context Protocol).

The third interface over the same core, next to the CLI and the HTTP API: the tools call
`GraphStore` and `Answerer` directly. They only read the graph; documents are ingested with
the CLI. Answers come from the configured provider, so with the default (recorded) the server
needs no API key and makes no network calls.

    python -m techdocs mcp       # stdio; run from the repo root, needs the [mcp] extra
"""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, Field

from techdocs import __version__
from techdocs.config import Settings
from techdocs.errors import StageDependencyError
from techdocs.graph.entities import Entity, EntityGraphCache, Link
from techdocs.graph.store import DocumentInfo, Fact
from techdocs.grounding.matcher import normalize
from techdocs.pipeline import build_services
from techdocs.qa.answer import Answer, Answerer

try:
    from mcp.server.mcpserver import MCPServer
    from mcp.types import ToolAnnotations
except ImportError as exc:  # the optional [mcp] extra
    raise StageDependencyError(
        "The MCP server needs the [mcp] extra:  pip install -e .[mcp]"
    ) from exc

INSTRUCTIONS = """\
A knowledge graph read from technical documents (datasheets, manuals, bulletins). Every
fact keeps the file, page and region it was read from. Prefer `ask` for questions; use
`search_facts` and `get_entity` to look things up, and `list_documents` to see what the
graph holds. When documents disagree on a value, `get_entity` lists both under conflicts."""


class EntityDetail(BaseModel):
    """An entity merged across documents, with the links that start or end at it."""

    entity: Entity
    links: list[Link] = Field(default_factory=list)


def create_server(settings: Settings) -> MCPServer:
    services = build_services(settings)
    store = services.store
    answerer = Answerer(store, services.llm, settings)
    entity_graph = EntityGraphCache(store)
    live = settings.llm.provider != "recorded"

    server: MCPServer = MCPServer(
        name="techdocs",
        title="TechDocs",
        version=__version__,
        instructions=INSTRUCTIONS,
    )
    reads = ToolAnnotations(read_only_hint=True, open_world_hint=False)

    @server.tool(annotations=reads)
    def list_documents() -> list[DocumentInfo]:
        """The documents in the graph, with their page counts and how many pages were
        read with OCR."""
        return store.documents()

    @server.tool(annotations=reads)
    def search_facts(
        query: Annotated[str, Field(min_length=1, max_length=500)],
        limit: Annotated[int, Field(ge=1, le=50)] = 10,
    ) -> list[Fact]:
        """Keyword (BM25) search over fact names, values and types. Each fact comes with
        its evidence (file, page, region, quoted text) and its relations."""
        return store.search(query, limit)

    @server.tool(annotations=reads)
    def get_entity(name: Annotated[str, Field(min_length=1, max_length=200)]) -> list[EntityDetail]:
        """Entities whose name contains `name`, merged across documents: where each is
        mentioned, its ratings, values that documents disagree on, and its links."""
        graph = entity_graph.get()
        wanted = normalize(name)
        return [
            EntityDetail(
                entity=entity,
                links=[link for link in graph.links if entity.key in (link.source, link.target)],
            )
            for entity in graph.entities
            if wanted in entity.key
        ]

    @server.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=live))
    def ask(question: Annotated[str, Field(min_length=1, max_length=500)]) -> Answer:
        """Answer a question from the graph, citing the facts used, each with its page and
        region. Without a recorded or live model answer, the matching facts are returned
        instead (source "graph")."""
        return answerer.ask(question)

    return server
