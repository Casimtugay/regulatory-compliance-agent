"""Local stdio MCP server exposing EUR-Lex and European Commission research tools."""

from __future__ import annotations

import json

try:
    from mcp.server.mcpserver import MCPServer as _MCPServer
except ImportError:  # pragma: no cover - fallback for mcp 1.x
    from mcp.server.fastmcp import FastMCP as _MCPServer

from tools.domain_tools import (
    check_legislation_status,
    fetch_legal_document,
    get_harmonised_standards,
    search_eurlex,
)

mcp = _MCPServer("eurlex-compliance-server")


@mcp.tool()
def tool_search_eurlex(query: str, mode: str = "offline") -> str:
    """Search official EU electrical equipment legislation in the EUR-Lex registry."""
    return json.dumps(search_eurlex(query=query, mode=mode), ensure_ascii=False)


@mcp.tool()
def tool_fetch_legal_document(act_id: str, mode: str = "offline") -> str:
    """Fetch official EUR-Lex document metadata, URL, snapshot hash, and key articles."""
    return json.dumps(fetch_legal_document(act_id=act_id, mode=mode), ensure_ascii=False)


@mcp.tool()
def tool_get_harmonised_standards(act_id: str = "", mode: str = "offline") -> str:
    """Fetch European Commission harmonised standard references (reference-only if paywalled)."""
    target = act_id.strip() or None
    return json.dumps(get_harmonised_standards(act_id=target, mode=mode), ensure_ascii=False)


@mcp.tool()
def tool_check_legislation_status(act_id: str, as_of: str = "") -> str:
    """Check whether an EU act is in_force, repealed, or future on a given as_of date."""
    target_date = as_of.strip() or None
    return json.dumps(check_legislation_status(act_id=act_id, as_of=target_date), ensure_ascii=False)


if __name__ == "__main__":
    mcp.run(transport="stdio")
