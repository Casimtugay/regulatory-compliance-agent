"""Specialist Agent: deterministic compliance rules + source-constrained analysis."""

from __future__ import annotations

from typing import Any

from app.schemas import ProductInput
from app.state import ComplianceState
from tools.compliance_rules import evaluate_legislation


def specialist_node(state: ComplianceState) -> dict[str, Any]:
    """Run domain-specific compliance evaluation strictly grounded in fetched sources."""
    product = ProductInput.model_validate(state["product"])
    as_of = state["as_of"]
    sources = state.get("sources", [])
    existing_limitations = list(state.get("limitations", []))

    findings, obligations, checklist, new_limitations = evaluate_legislation(
        product=product,
        sources=sources,
        as_of=as_of,
    )

    merged_limitations = list(dict.fromkeys(existing_limitations + new_limitations))
    return {
        "findings": [f.model_dump() for f in findings],
        "obligations": [o.model_dump() for o in obligations],
        "checklist": [c.model_dump() for c in checklist],
        "limitations": merged_limitations,
    }
