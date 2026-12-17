"""LangGraph 5-agent StateGraph workflow for the Regulatory Compliance Agent."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Any

from langgraph.graph import END, StateGraph

from agents.evaluator import evaluator_node
from agents.planner import planner_node
from agents.researcher import researcher_node
from agents.specialist import specialist_node
from agents.synthesizer import synthesizer_node
from app.config import Settings, get_settings
from app.schemas import ComplianceReport, ResearchRequest
from app.state import ComplianceState


def _should_retry(state: ComplianceState) -> str:
    """Conditional edge: route back to Planner on bounded reflection retry, else Synthesizer."""
    evaluation = state.get("evaluation") or {}
    if (
        evaluation.get("will_retry")
        and state.get("enable_reflection", True)
        and int(state.get("turns", 1)) < int(state.get("max_turns", 3))
    ):
        return "planner"
    return "synthesizer"


def build_graph(settings: Settings | None = None) -> Any:
    """Compile the 5-agent LangGraph StateGraph."""
    cfg = settings or get_settings()
    builder = StateGraph(ComplianceState)

    builder.add_node("planner", lambda s: planner_node(s, settings=cfg))
    builder.add_node("researcher", lambda s: researcher_node(s, settings=cfg))
    builder.add_node("specialist", specialist_node)
    builder.add_node("evaluator", lambda s: evaluator_node(s, settings=cfg))
    builder.add_node("synthesizer", lambda s: synthesizer_node(s, settings=cfg))

    builder.set_entry_point("planner")
    builder.add_edge("planner", "researcher")
    builder.add_edge("researcher", "specialist")
    builder.add_edge("specialist", "evaluator")
    builder.add_conditional_edges(
        "evaluator",
        _should_retry,
        {"planner": "planner", "synthesizer": "synthesizer"},
    )
    builder.add_edge("synthesizer", END)

    return builder.compile()


def run_compliance_research(
    request: ResearchRequest,
    settings: Settings | None = None,
    job_id: str | None = None,
) -> ComplianceReport:
    """Execute the full 5-agent LangGraph workflow and return a validated ComplianceReport."""
    cfg = settings or get_settings()
    graph = build_graph(cfg)
    mode = request.mode or cfg.default_mode
    run_id = job_id or f"job-{uuid.uuid4().hex[:10]}"

    initial_state: ComplianceState = {
        "question": request.question or "",
        "raw_request": request.model_dump(),
        "as_of": request.as_of or (request.product.as_of if request.product else None) or date.today().isoformat(),
        "mode": mode,
        "enable_reflection": request.enable_reflection and cfg.enable_reflection,
        "max_retries": cfg.max_retries,
        "max_turns": cfg.max_turns,
        "max_external_requests": cfg.max_external_requests,
        "job_id": run_id,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "turns": 0,
        "retry_count": 0,
        "external_requests": 0,
        "reflection_triggered": False,
        "sources": [],
        "evidence": [],
        "findings": [],
        "obligations": [],
        "checklist": [],
        "limitations": [],
        "errors": [],
        "tool_calls": [],
    }

    final_state = graph.invoke(initial_state)
    return ComplianceReport.model_validate(final_state["final_report"])
