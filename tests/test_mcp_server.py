#!/usr/bin/env python3
"""Chatbot-style smoke test for the GPT Researcher MCP server."""

import argparse
import asyncio
import json

from fastmcp import Client


def summarize_result(result) -> dict:
    structured = getattr(result, "structured_content", None)
    if structured is not None:
        return structured

    content = getattr(result, "content", None) or []
    for item in content:
        text = getattr(item, "text", None)
        if text:
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return {"text": text}
    return {"text": ""}


async def run_smoke_test(url: str, query: str, timeout: float) -> int:
    print(f"Connecting MCP client to {url}")
    async with Client(url, timeout=timeout) as client:
        print("MCP session initialized")
        print(f"Ping: {await client.ping()}")

        tools = await client.list_tools()
        tool_names = [tool.name for tool in tools]
        print(f"Tools discovered: {', '.join(tool_names)}")

        if "quick_search" not in tool_names:
            print("quick_search is not available")
            return 1

        print(f"Calling quick_search with: {query}")
        result = await client.call_tool(
            "quick_search",
            {"query": query},
            timeout=timeout,
        )
        summary = summarize_result(result)
        if getattr(result, "is_error", False):
            print(f"Tool call failed: {summary}")
            return 1

        print(
            "quick_search succeeded: "
            f"status={summary.get('status')} "
            f"results={summary.get('result_count', 0)}"
        )
        return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--url",
        default="http://localhost:8000/mcp",
        help="Streamable HTTP or SSE MCP URL",
    )
    parser.add_argument(
        "--query",
        default="latest MCP protocol updates",
        help="Query passed to quick_search",
    )
    parser.add_argument("--timeout", type=float, default=60.0)
    args = parser.parse_args()
    return asyncio.run(run_smoke_test(args.url, args.query, args.timeout))


if __name__ == "__main__":
    raise SystemExit(main())
