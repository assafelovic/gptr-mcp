import asyncio
import os
from unittest.mock import patch

from fastmcp import Client

import server
from utils import validate_research_query


class MockResearcher:
    def __init__(self, query):
        self.query = query

    async def conduct_research(self):
        return None

    def get_research_context(self):
        return "Mock research context"

    def get_research_sources(self):
        return [{"title": "Mock source", "url": "https://example.com", "content": "body"}]

    def get_source_urls(self):
        return ["https://example.com"]

    async def quick_search(self, query):
        return [{"href": "https://example.com", "body": "Mock result"}]

    async def write_report(self, custom_prompt=None):
        return "Mock report"

    def get_costs(self):
        return {"total": 0}


def test_validate_research_query():
    assert validate_research_query("  MCP  ")[0]
    assert validate_research_query("  MCP  ")[1] == "MCP"
    assert not validate_research_query("   ")[0]
    assert not validate_research_query(None)[0]
    assert not validate_research_query("x" * 4001)[0]


def test_resolve_transport_from_environment():
    with patch.dict(os.environ, {"MCP_TRANSPORT": "streamable-http"}, clear=False):
        assert server.resolve_transport() == "streamable-http"
    with patch.dict(os.environ, {"MCP_TRANSPORT": "http"}, clear=False):
        assert server.resolve_transport() == "streamable-http"
    with patch.dict(os.environ, {"MCP_TRANSPORT": "bogus"}, clear=False):
        try:
            server.resolve_transport()
        except ValueError:
            pass
        else:
            raise AssertionError("unsupported transport should raise")


def test_resolve_transport_docker_default():
    with patch.dict(os.environ, {"MCP_TRANSPORT": "", "DOCKER_CONTAINER": "true"}, clear=False):
        with patch("server.os.path.exists", return_value=False):
            assert server.resolve_transport() == "streamable-http"


def test_resolve_port_validation():
    with patch.dict(os.environ, {"PORT": "8123"}, clear=False):
        assert server.resolve_port() == 8123
    with patch.dict(os.environ, {"PORT": "not-a-port"}, clear=False):
        try:
            server.resolve_port()
        except ValueError:
            pass
        else:
            raise AssertionError("invalid port should raise")


def test_invalid_deep_research_query():
    result = asyncio.run(server.deep_research("   "))
    assert result["status"] == "error"


def test_quick_search_success(monkeypatch):
    monkeypatch.setattr(server, "GPTResearcher", MockResearcher)
    result = asyncio.run(server.quick_search("MCP testing"))
    assert result["status"] == "success"
    assert result["result_count"] == 1
    assert result["search_results"][0]["href"] == "https://example.com"


def test_deep_research_success(monkeypatch):
    monkeypatch.setattr(server, "GPTResearcher", MockResearcher)
    result = asyncio.run(server.deep_research("MCP testing"))
    assert result["status"] == "success"
    assert result["source_count"] == 1
    assert result["context"] == "Mock research context"
    assert result["research_id"]


def test_missing_research_id():
    result = asyncio.run(server.write_report("missing-id"))
    assert result["status"] == "error"
    assert "Research ID not found" in result["message"]


def test_mcp_in_memory_client_lists_tools(monkeypatch):
    async def exercise():
        async with Client(server.mcp) as client:
            tools = await client.list_tools()
            names = {tool.name for tool in tools}
            assert "deep_research" in names
            assert "quick_search" in names
            assert "write_report" in names

    asyncio.run(exercise())
