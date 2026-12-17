"""Planner Agent: RC-01 normalization and structured JSON research plan."""

from __future__ import annotations

from typing import Any

from app.config import Settings, get_settings
from app.schemas import ResearchRequest
from app.state import ComplianceState
from tools.llm_adapter import get_llm, invoke_with_backoff
from tools.normalizer import normalize_request


def planner_node(state: ComplianceState, settings: Settings | None = None) -> dict[str, Any]:
    """Normalize input (RC-01) and produce targeted EU legislation + standard queries."""
    cfg = settings or get_settings()
    raw_req = ResearchRequest.model_validate(state["raw_request"])
    product, missing, scope = normalize_request(raw_req)

    turns = int(state.get("turns", 0)) + 1
    prior_eval = state.get("evaluation") or {}
    revision = prior_eval.get("revision_instructions", "")

    # Determine target EU legislation acts based on normalized product scope
    target_acts: list[str] = []
    include_standards = False

    if scope != "out_of_scope":
        target_acts = ["2014/35/EU", "2014/30/EU", "2011/65/EU"]
        combined = f"{product.name or ''} {product.intended_use or ''} {state.get('question', '')}".lower()
        if "2006/95/ec" in combined:
            target_acts.append("2006/95/EC")
        if "2004/108/ec" in combined:
            target_acts.append("2004/108/EC")
        if product.attributes.get("is_machinery_related") or "machinery" in combined or "2023/1230" in combined or "2006/42" in combined:
            target_acts.extend(["2006/42/EC", "(EU) 2023/1230"])
        include_standards = bool(
            product.attributes.get("requests_harmonised_standards")
            or scope == "in_scope"
        )

    # Optional LLM planning note when a real provider is configured
    llm_plan_note = ""
    if cfg.llm_provider != "mock" and scope != "out_of_scope":
        try:
            llm = get_llm(cfg)
            prompt = (
                "You are a Regulatory Compliance Planner. Produce a concise JSON plan with keys "
                "'queries' and 'focus' for EU electrical equipment compliance.\n"
                f"Product: {product.model_dump_json()}\n"
                f"Revision feedback: {revision or 'none'}"
            )
            llm_plan_note = invoke_with_backoff(llm, prompt, max_attempts=2)
        except Exception:  # noqa: BLE001
            llm_plan_note = "Deterministic fallback plan used due to transient LLM error."

    plan = {
        "turn": turns,
        "scope_assessment": scope,
        "target_acts": list(dict.fromkeys(target_acts)),
        "include_harmonised_standards": include_standards,
        "revision_goal": revision or "Initial official document and harmonised standard retrieval",
        "llm_plan_note": llm_plan_note,
    }

    limitations = list(state.get("limitations", []))
    if missing:
        limitations.append(f"Missing product fields preserved as null: {', '.join(missing)}.")
    if scope == "out_of_scope":
        limitations.append(
            f"Product is out of v1 scope (EU low-voltage industrial electrical equipment); market={product.target_market}."
        )

    return {
        "product": product.model_dump(),
        "as_of": product.as_of or state["as_of"],
        "missing_fields": missing,
        "scope_assessment": scope,
        "turns": turns,
        "plan": plan,
        "limitations": list(dict.fromkeys(limitations)),
    }
