"""
GPT Researcher MCP Server

This script implements an MCP server for GPT Researcher, allowing AI assistants
to conduct web research and generate reports via the MCP protocol.
"""

import os
import uuid
import logging
from typing import Dict, Any, Optional
from dotenv import load_dotenv
from fastapi.responses import JSONResponse
from fastmcp import FastMCP
from gpt_researcher import GPTResearcher
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware

# Load environment variables
load_dotenv()

from utils import (
    research_store,
    create_success_response, 
    create_error_response,
    handle_exception,
    get_researcher_by_id, 
    format_sources_for_response,
    format_context_with_sources, 
    store_research_results,
    create_research_prompt,
    validate_research_query
)

logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s][%(levelname)s] - %(message)s',
)

logger = logging.getLogger(__name__)

# Initialize FastMCP server
mcp = FastMCP(
    name="GPT Researcher"
)

# Initialize researchers dictionary
if not hasattr(mcp, "researchers"):
    mcp.researchers = {}


@mcp.resource("research://{topic}")
async def research_resource(topic: str) -> str:
    """
    Provide research context for a given topic directly as a resource.
    
    This allows LLMs to access web-sourced information without explicit function calls.
    
    Args:
        topic: The research topic or query
        
    Returns:
        String containing the research context with source information
    """
    valid, topic_or_error = validate_research_query(topic)
    if not valid:
        return f"Error: {topic_or_error}"
    topic = topic_or_error

    # Check if we've already researched this topic
    if topic in research_store:
        logger.info(f"Returning cached research for topic: {topic}")
        return research_store[topic]["context"]
    
    # If not, conduct the research
    logger.info(f"Conducting new research for resource on topic: {topic}")
    
    # Initialize GPT Researcher
    researcher = GPTResearcher(topic)
    
    try:
        # Conduct the research
        await researcher.conduct_research()
        
        # Get the context and sources
        context = researcher.get_research_context() or ""
        sources = researcher.get_research_sources() or []
        source_urls = researcher.get_source_urls() or []
        
        # Format with sources included
        formatted_context = format_context_with_sources(topic, context, sources)
        
        # Store for future use
        store_research_results(topic, context, sources, source_urls, formatted_context)
        
        return formatted_context
    except Exception as e:
        return f"Error conducting research on '{topic}': {str(e)}"


@mcp.tool()
async def deep_research(query: str) -> Dict[str, Any]:
    """
    Conduct a web deep research on a given query using GPT Researcher. 
    Use this tool when you need time-sensitive, real-time information like stock prices, news, people, specific knowledge, etc.
    
    Args:
        query: The research query or topic
        
    Returns:
        Dict containing research status, ID, and the actual research context and sources
        that can be used directly by LLMs for context enrichment
    """
    valid, query_or_error = validate_research_query(query)
    if not valid:
        return create_error_response(query_or_error)
    query = query_or_error
    logger.info(f"Conducting research on query: {query}...")
    
    # Generate a unique ID for this research session
    research_id = str(uuid.uuid4())
    
    # Initialize GPT Researcher
    researcher = GPTResearcher(query)
    
    # Start research
    try:
        await researcher.conduct_research()
        mcp.researchers[research_id] = researcher
        logger.info(f"Research completed for ID: {research_id}")
        
        # Get the research context and sources
        context = researcher.get_research_context() or ""
        sources = researcher.get_research_sources() or []
        source_urls = researcher.get_source_urls() or []
        
        # Store in the research store for the resource API
        store_research_results(query, context, sources, source_urls)
        
        return create_success_response({
            "research_id": research_id,
            "query": query,
            "source_count": len(sources),
            "context": context,
            "sources": format_sources_for_response(sources),
            "source_urls": source_urls
        })
    except Exception as e:
        return handle_exception(e, "Research")


@mcp.tool()
async def quick_search(query: str) -> Dict[str, Any]:
    """
    Perform a quick web search on a given query and return search results with snippets.
    This optimizes for speed over quality and is useful when an LLM doesn't need in-depth
    information on a topic.
    
    Args:
        query: The search query
        
    Returns:
        Dict containing search results and snippets
    """
    valid, query_or_error = validate_research_query(query)
    if not valid:
        return create_error_response(query_or_error)
    query = query_or_error
    logger.info(f"Performing quick search on query: {query}...")
    
    # Generate a unique ID for this search session
    search_id = str(uuid.uuid4())
    
    # Initialize GPT Researcher
    researcher = GPTResearcher(query)
    
    try:
        # Perform quick search
        search_results = await researcher.quick_search(query=query)
        mcp.researchers[search_id] = researcher
        logger.info(f"Quick search completed for ID: {search_id}")
        
        return create_success_response({
            "search_id": search_id,
            "query": query,
            "result_count": len(search_results) if search_results else 0,
            "search_results": search_results or []
        })
    except Exception as e:
        return handle_exception(e, "Quick search")


@mcp.tool()
async def write_report(research_id: str, custom_prompt: Optional[str] = None) -> Dict[str, Any]:
    """
    Generate a report based on previously conducted research.
    
    Args:
        research_id: The ID of the research session from deep_research
        custom_prompt: Optional custom prompt for report generation
        
    Returns:
        Dict containing the report content and metadata
    """
    success, researcher, error = get_researcher_by_id(mcp.researchers, research_id)
    if not success:
        return error
    
    logger.info(f"Generating report for research ID: {research_id}")
    
    try:
        # Generate report
        report = await researcher.write_report(custom_prompt=custom_prompt)
        
        # Get additional information
        sources = researcher.get_research_sources() or []
        costs = researcher.get_costs() or {}
        
        return create_success_response({
            "report": report,
            "source_count": len(sources),
            "costs": costs
        })
    except Exception as e:
        return handle_exception(e, "Report generation")


@mcp.tool()
async def get_research_sources(research_id: str) -> Dict[str, Any]:
    """
    Get the sources used in the research.
    
    Args:
        research_id: The ID of the research session
        
    Returns:
        Dict containing the research sources
    """
    success, researcher, error = get_researcher_by_id(mcp.researchers, research_id)
    if not success:
        return error
    
    sources = researcher.get_research_sources() or []
    source_urls = researcher.get_source_urls() or []
    
    return create_success_response({
        "sources": format_sources_for_response(sources),
        "source_urls": source_urls
    })


@mcp.tool()
async def get_research_context(research_id: str) -> Dict[str, Any]:
    """
    Get the full context of the research.
    
    Args:
        research_id: The ID of the research session
        
    Returns:
        Dict containing the research context
    """
    success, researcher, error = get_researcher_by_id(mcp.researchers, research_id)
    if not success:
        return error
    
    context = researcher.get_research_context() or ""
    
    return create_success_response({
        "context": context
    })


@mcp.prompt()
def research_query(topic: str, goal: str, report_format: str = "research_report") -> str:
    """
    Create a research query prompt for GPT Researcher.
    
    Args:
        topic: The topic to research
        goal: The goal or specific question to answer
        report_format: The format of the report to generate
        
    Returns:
        A formatted prompt for research
    """
    return create_research_prompt(topic, goal, report_format)

@mcp.custom_route("/health", methods=["GET"])
async def health_check(request):
    return JSONResponse({"status": "healthy", "service": "mcp-server"})

SUPPORTED_TRANSPORTS = {"stdio", "sse", "streamable-http", "http"}


def resolve_transport() -> str:
    """Resolve the configured transport without corrupting stdio's JSON-RPC stream."""
    configured = os.getenv("MCP_TRANSPORT", "").strip().lower()
    if configured:
        transport = "streamable-http" if configured == "http" else configured
        if transport not in SUPPORTED_TRANSPORTS:
            raise ValueError(
                f"Unsupported MCP_TRANSPORT '{configured}'. "
                "Use stdio, sse, http, or streamable-http."
            )
        return transport

    docker_container = os.getenv("DOCKER_CONTAINER", "").strip().lower() in {
        "1",
        "true",
        "yes",
    }
    if os.path.exists("/.dockerenv") or docker_container:
        return "streamable-http"
    return "stdio"


def resolve_port() -> int:
    raw_port = os.getenv("PORT", "8000").strip()
    try:
        port = int(raw_port)
    except ValueError as exc:
        raise ValueError(f"PORT must be an integer, got '{raw_port}'") from exc
    if not 1 <= port <= 65535:
        raise ValueError(f"PORT must be between 1 and 65535, got '{port}'")
    return port


def resolve_cors_origins() -> list[str]:
    raw_origins = os.getenv("MCP_ALLOWED_ORIGINS", "*")
    origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]
    return origins or ["*"]


def build_http_middleware() -> list[Middleware]:
    allow_origins = resolve_cors_origins()
    allow_credentials = (
        "*" not in allow_origins
        and os.getenv("MCP_CORS_ALLOW_CREDENTIALS", "false").strip().lower()
        in {"1", "true", "yes"}
    )
    return [
        Middleware(
            CORSMiddleware,
            allow_origins=allow_origins,
            allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
            allow_headers=["*"],
            expose_headers=[
                "Mcp-Session-Id",
                "mcp-session-id",
                "Mcp-Protocol-Version",
            ],
            allow_credentials=allow_credentials,
        )
    ]


def has_llm_provider() -> bool:
    provider_keys = (
        "OPENAI_API_KEY",
        "OPENROUTER_API_KEY",
        "ANTHROPIC_API_KEY",
        "GOOGLE_API_KEY",
        "GEMINI_API_KEY",
    )
    return any(os.getenv(key, "").strip() for key in provider_keys)


def run_server():
    """Run the MCP server using FastMCP's built-in event loop handling."""
    if not has_llm_provider():
        logger.error(
            "No LLM provider key found. Set OPENAI_API_KEY, OPENROUTER_API_KEY, "
            "ANTHROPIC_API_KEY, GOOGLE_API_KEY, or GEMINI_API_KEY."
        )
        return

    try:
        transport = resolve_transport()
        logger.info(f"Starting GPT Researcher MCP Server with {transport} transport...")

        if transport == "stdio":
            mcp.run(transport="stdio", show_banner=False)
        elif transport == "sse":
            mcp.run(
                transport="sse",
                host=os.getenv("MCP_HOST", "0.0.0.0"),
                port=resolve_port(),
                middleware=build_http_middleware(),
                host_origin_protection=False,
                allowed_origins=resolve_cors_origins(),
                show_banner=False,
            )
        else:
            mcp.run(
                transport="streamable-http",
                host=os.getenv("MCP_HOST", "0.0.0.0"),
                port=resolve_port(),
                middleware=build_http_middleware(),
                host_origin_protection=False,
                allowed_origins=resolve_cors_origins(),
                show_banner=False,
                stateless_http=os.getenv(
                    "MCP_STATELESS_HTTP", "false"
                ).strip().lower()
                in {"1", "true", "yes"},
            )
    except Exception as exc:
        logger.error(f"Error running MCP server: {exc}")
        return


if __name__ == "__main__":
    # Use the non-async approach to avoid asyncio nesting issues
    run_server()
