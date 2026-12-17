"""Researcher Agent: collects official EUR-Lex & EC documents via MCP Client."""

from __future__ import annotations

import asyncio
import concurrent.futures
import time
from typing import Any

from app.config import Settings, get_settings
from app.state import ComplianceState
from tools.domain_tools import (
    check_legislation_status,
    fetch_legal_document,
    get_harmonised_standards,
)
from tools.mcp_client import ComplianceMCPClient


async def _fetch_via_mcp(
    target_acts: list[str],
    include_standards: bool,
    as_of: str,
    mode: str,
    settings: Settings,
    initial_request_count: int = 0,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str], list[str], int]:
    sources: list[dict[str, Any]] = []
    tool_calls: list[dict[str, Any]] = []
    limitations: list[str] = []
    errors: list[str] = []

    async with ComplianceMCPClient(
        settings=settings, initial_request_count=initial_request_count
    ) as client:
        for act_id in target_acts:
            res = await client.call_tool("fetch_legal_document", {"act_id": act_id, "mode": mode})
            tool_calls.append(
                {
                    "tool_name": "fetch_legal_document",
                    "arguments": {"act_id": act_id, "mode": mode},
                    "status": "fallback" if (res["data"] and res["data"].get("fallback_used")) else res["status"],
                    "duration_ms": res["duration_ms"],
                    "detail": res["error"] or f"Retrieved {act_id}",
                }
            )
            if res["status"] != "ok" or not res["data"]:
                errors.append(res["error"] or f"Failed to fetch {act_id}")
                continue

            doc = res["data"]
            if doc.get("limitation"):
                limitations.append(doc["limitation"])

            status_res = await client.call_tool(
                "check_legislation_status", {"act_id": act_id, "as_of": as_of}
            )
            tool_calls.append(
                {
                    "tool_name": "check_legislation_status",
                    "arguments": {"act_id": act_id, "as_of": as_of},
                    "status": status_res["status"],
                    "duration_ms": status_res["duration_ms"],
                    "detail": status_res["error"] or f"Status checked for {act_id}",
                }
            )
            sources.append(
                {
                    "id": doc["celex"],
                    "act_id": doc["act_id"],
                    "title": doc["title"],
                    "url": doc["url"],
                    "retrieved_at": doc["retrieved_at"],
                    "locator": doc["locator"],
                    "snapshot_hash": doc["snapshot_hash"],
                    "source_type": "legislation",
                    "access_status": doc.get("access_status", "full_text"),
                    "origin": doc.get("origin", "verified_snapshot"),
                    "effective_date": doc.get("effective_date"),
                    "repeal_date": doc.get("repeal_date"),
                    "superseded_by": doc.get("superseded_by"),
                    "amendments": doc.get("amendments", []),
                    "articles": doc.get("articles", {}),
                }
            )

        if include_standards:
            st_res = await client.call_tool("get_harmonised_standards", {"act_id": "", "mode": mode})
            any_std_fallback = bool(
                st_res["data"] and any(st.get("fallback_used") for st in st_res["data"])
            )
            tool_calls.append(
                {
                    "tool_name": "get_harmonised_standards",
                    "arguments": {"act_id": "", "mode": mode},
                    "status": "fallback" if any_std_fallback else st_res["status"],
                    "duration_ms": st_res["duration_ms"],
                    "detail": st_res["error"] or "Retrieved EC harmonised standard references",
                }
            )
            if st_res["status"] == "ok" and st_res["data"]:
                for st in st_res["data"]:
                    if st.get("limitation"):
                        limitations.append(st["limitation"])
                    sources.append(
                        {
                            "id": st["standard_id"],
                            "act_id": st["linked_act_id"],
                            "title": st["title"],
                            "url": st["url"],
                            "retrieved_at": st["retrieved_at"],
                            "locator": st["locator"],
                            "snapshot_hash": st["snapshot_hash"],
                            "source_type": "harmonised_standard",
                            "access_status": st.get("access_status", "paywalled_reference_only"),
                            "origin": st.get("origin", "verified_snapshot"),
                        }
                    )
            elif st_res["error"]:
                errors.append(st_res["error"])

        return sources, tool_calls, limitations, errors, client.request_count


def _run_async(coro: Any) -> Any:
    """Run an async coroutine safely whether or not an event loop is already active."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def _fallback_direct_fetch(
    target_acts: list[str],
    include_standards: bool,
    as_of: str,
    mode: str,
    settings: Settings,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str], list[str], int]:
    """Controlled direct fallback if MCP subprocess fails (per Common Standard)."""
    sources: list[dict[str, Any]] = []
    tool_calls: list[dict[str, Any]] = []
    limitations: list[str] = ["MCP transport failed; continued with controlled direct domain-tool fallback."]
    errors: list[str] = []
    count = 0
    for act_id in target_acts:
        t0 = time.perf_counter()
        doc = fetch_legal_document(act_id, mode=mode, settings=settings)
        check_legislation_status(act_id, as_of=as_of, settings=settings)
        count += 1
        tool_calls.append(
            {
                "tool_name": "fetch_legal_document_fallback",
                "arguments": {"act_id": act_id, "mode": mode},
                "status": "fallback",
                "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
                "detail": f"Fallback retrieved {act_id}",
            }
        )
        if doc.get("limitation"):
            limitations.append(doc["limitation"])
        sources.append(
            {
                "id": doc["celex"],
                "act_id": doc["act_id"],
                "title": doc["title"],
                "url": doc["url"],
                "retrieved_at": doc["retrieved_at"],
                "locator": doc["locator"],
                "snapshot_hash": doc["snapshot_hash"],
                "source_type": "legislation",
                "access_status": doc.get("access_status", "full_text"),
                "origin": doc.get("origin", "verified_snapshot"),
                "effective_date": doc.get("effective_date"),
                "repeal_date": doc.get("repeal_date"),
                "superseded_by": doc.get("superseded_by"),
                "amendments": doc.get("amendments", []),
                "articles": doc.get("articles", {}),
            }
        )
    if include_standards:
        for st in get_harmonised_standards(mode=mode, settings=settings):
            sources.append(
                {
                    "id": st["standard_id"],
                    "act_id": st["linked_act_id"],
                    "title": st["title"],
                    "url": st["url"],
                    "retrieved_at": st["retrieved_at"],
                    "locator": st["locator"],
                    "snapshot_hash": st["snapshot_hash"],
                    "source_type": "harmonised_standard",
                    "access_status": st.get("access_status", "paywalled_reference_only"),
                    "origin": st.get("origin", "verified_snapshot"),
                }
            )
    return sources, tool_calls, limitations, errors, count


def researcher_node(state: ComplianceState, settings: Settings | None = None) -> dict[str, Any]:
    """Collect official legislation and harmonised standard references via MCP."""
    cfg = settings or get_settings()
    plan = state.get("plan", {})
    target_acts = list(plan.get("target_acts", []))
    include_standards = bool(plan.get("include_harmonised_standards", False))
    as_of = state["as_of"]
    mode = state.get("mode", cfg.default_mode)

    existing_calls = list(state.get("tool_calls", []))
    existing_errors = list(state.get("errors", []))
    existing_limitations = list(state.get("limitations", []))
    prev_requests = int(state.get("external_requests", 0))

    if not target_acts:
        return {
            "sources": state.get("sources", []),
            "evidence": state.get("evidence", []),
            "tool_calls": existing_calls,
            "errors": existing_errors,
            "limitations": existing_limitations,
            "external_requests": prev_requests,
        }

    try:
        sources, calls, lims, errs, total_reqs = _run_async(
            _fetch_via_mcp(
                target_acts, include_standards, as_of, mode, cfg, initial_request_count=prev_requests
            )
        )
    except Exception as exc:  # noqa: BLE001
        existing_errors.append(f"MCP client error: {cfg.redact_secrets(str(exc))}")
        sources, calls, lims, errs, reqs = _fallback_direct_fetch(
            target_acts, include_standards, as_of, mode, cfg
        )
        total_reqs = prev_requests + reqs

    return {
        "sources": sources,
        "evidence": sources,
        "tool_calls": existing_calls + calls,
        "errors": existing_errors + errs,
        "limitations": list(dict.fromkeys(existing_limitations + lims)),
        "external_requests": total_reqs,
    }
