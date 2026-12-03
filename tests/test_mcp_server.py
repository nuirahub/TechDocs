import asyncio
from typing import Any

import pytest

pytest.importorskip("mcp")

from mcp import Client  # noqa: E402

from techdocs.mcp_server import create_server  # noqa: E402
from techdocs.pipeline import Pipeline, build_services  # noqa: E402


@pytest.fixture
def graph(settings, fake_llm, pump_pdf):
    services = build_services(settings, llm=fake_llm)
    Pipeline(settings, services).run(pump_pdf)
    services.store.close()
    return settings


def call(settings, tool: str, arguments: dict[str, Any]) -> Any:
    async def run():
        async with Client(create_server(settings)) as client:
            return await client.call_tool(tool, arguments)

    return asyncio.run(run())


def test_every_tool_only_reads(graph):
    async def run():
        async with Client(create_server(graph)) as client:
            return (await client.list_tools()).tools

    tools = asyncio.run(run())
    assert [t.name for t in tools] == ["list_documents", "search_facts", "get_entity", "ask"]
    assert all(t.annotations and t.annotations.read_only_hint for t in tools)


def test_search_returns_facts_with_evidence_and_no_local_paths(graph):
    result = call(graph, "search_facts", {"query": "SK-40"})
    assert not result.is_error
    [fact] = result.structured_content["result"]
    assert fact["name"] == "SK-40"
    assert fact["evidence"]["page"] == 1
    assert [(r["type"], r["other_name"]) for r in fact["relations"]] == [
        ("compatible_with", "P-200")
    ]
    assert "path" not in fact


def test_entity_lists_its_ratings_and_links(graph):
    result = call(graph, "get_entity", {"name": "p-200"})
    [detail] = result.structured_content["result"]
    assert detail["entity"]["name"] == "P-200"
    assert [r["name"] for r in detail["entity"]["ratings"]] == ["Max. flow rate"]
    assert {(link["type"], link["source"]) for link in detail["links"]} >= {
        ("compatible_with", "sk-40")
    }


def test_ask_without_a_recording_answers_from_the_graph(graph):
    result = call(graph, "ask", {"question": "Which seal kit fits P-200?"})
    answer = result.structured_content
    assert answer["source"] == "graph"
    assert answer["citations"] and all("path" not in c for c in answer["citations"])


def test_documents_and_argument_checks(graph):
    [document] = call(graph, "list_documents", {}).structured_content["result"]
    assert (document["file"], document["ocr_pages"]) == ("pump.pdf", 0)
    assert call(graph, "search_facts", {"query": ""}).is_error
