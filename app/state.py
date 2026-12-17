"""LangGraph state and runtime configuration definitions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, TypedDict


@dataclass
class GraphConfig:
    """Per-run LangGraph configuration."""

    mode: str = "offline"
    max_turns: int = 3
    max_retries: int = 2
    max_external_requests: int = 20
    enable_reflection: bool = True
    job_id: str = "local-run"


class ComplianceState(TypedDict, total=False):
    """Shared state passed across the 5 LangGraph agent nodes."""

    question: str
    raw_request: dict[str, Any]
    product: dict[str, Any]
    as_of: str
    missing_fields: list[str]
    scope_assessment: str
    mode: str
    enable_reflection: bool
    max_retries: int
    max_turns: int
    max_external_requests: int
    job_id: str
    started_at: str

    plan: dict[str, Any]
    evidence: list[dict[str, Any]]
    sources: list[dict[str, Any]]
    findings: list[dict[str, Any]]
    obligations: list[dict[str, Any]]
    checklist: list[dict[str, Any]]
    limitations: list[str]
    errors: list[str]
    tool_calls: list[dict[str, Any]]
    external_requests: int
    turns: int
    retry_count: int
    reflection_triggered: bool
    evaluation: dict[str, Any]
    final_report: dict[str, Any]
    markdown_report: str
