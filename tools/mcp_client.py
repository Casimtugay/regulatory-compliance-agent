"""Async MCP stdio client with request-budget guard and graceful error handling."""

from __future__ import annotations

import json
import os
import sys
import time
from contextlib import AsyncExitStack
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from app.config import REPO_ROOT, Settings, get_settings


TOOL_NAME_MAP = {
    "search_eurlex": "tool_search_eurlex",
    "fetch_legal_document": "tool_fetch_legal_document",
    "get_harmonised_standards": "tool_get_harmonised_standards",
    "check_legislation_status": "tool_check_legislation_status",
}


class ComplianceMCPClient:
    """Connects to tools/mcp_server.py over stdio and enforces external request budgets."""

    def __init__(self, settings: Settings | None = None, initial_request_count: int = 0) -> None:
        self.settings = settings or get_settings()
        self._stack: AsyncExitStack | None = None
        self._session: ClientSession | None = None
        self.request_count: int = initial_request_count

    async def __aenter__(self) -> "ComplianceMCPClient":
        self._stack = AsyncExitStack()
        env = dict(os.environ)
        env.update(
            {
                "HTTP_TIMEOUT_S": str(self.settings.http_timeout_s),
                "CACHE_DIR": str(self.settings.cache_dir),
                "FIXTURES_DIR": str(self.settings.fixtures_dir),
                "MAX_EXTERNAL_REQUESTS": str(self.settings.max_external_requests),
            }
        )
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "tools.mcp_server"],
            cwd=str(REPO_ROOT),
            env=env,
        )
        read_stream, write_stream = await self._stack.enter_async_context(stdio_client(params))
        self._session = await self._stack.enter_async_context(ClientSession(read_stream, write_stream))
        await self._session.initialize()
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._stack is not None:
            await self._stack.aclose()
        self._session = None
        self._stack = None

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Call an MCP tool with budget enforcement, timing, and structured error response."""
        started = time.perf_counter()
        if self.request_count >= self.settings.max_external_requests:
            return {
                "status": "error",
                "tool_name": name,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                "error": (
                    f"Request budget exceeded ({self.settings.max_external_requests} max external requests)."
                ),
                "data": None,
            }

        if self._session is None:
            return {
                "status": "error",
                "tool_name": name,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                "error": "MCP client session is not initialized.",
                "data": None,
            }

        self.request_count += 1
        mcp_tool_name = TOOL_NAME_MAP.get(name, name)
        try:
            result = await self._session.call_tool(mcp_tool_name, arguments)
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            text_parts = [getattr(c, "text", str(c)) for c in result.content]
            raw_text = "\n".join(text_parts)
            if getattr(result, "isError", False):
                return {
                    "status": "error",
                    "tool_name": name,
                    "duration_ms": duration_ms,
                    "error": self.settings.redact_secrets(raw_text),
                    "data": None,
                }
            parsed = json.loads(raw_text)
            return {
                "status": "ok",
                "tool_name": name,
                "duration_ms": duration_ms,
                "error": None,
                "data": parsed,
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "status": "error",
                "tool_name": name,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                "error": self.settings.redact_secrets(str(exc)),
                "data": None,
            }
