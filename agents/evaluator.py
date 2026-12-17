"""Evaluator Agent: deterministic evidence/citation verifier + reflection critique."""

from __future__ import annotations

from typing import Any

from app.config import Settings, get_settings
from app.state import ComplianceState
from tools.llm_adapter import get_llm, invoke_with_backoff


def evaluator_node(state: ComplianceState, settings: Settings | None = None) -> dict[str, Any]:
    """Verify every obligation is grounded, valid on as_of, and free of fabricated standards."""
    cfg = settings or get_settings()
    sources = state.get("sources", [])
    valid_source_ids = {s["id"] for s in sources if "id" in s}
    obligations = list(state.get("obligations", []))
    limitations = list(state.get("limitations", []))
    scope = state.get("scope_assessment", "in_scope")

    issues: list[str] = []
    verified_obligations: list[dict[str, Any]] = []

    for ob in obligations:
        src_id = ob.get("source_id", "")
        act_id = ob.get("act_id", "")
        if not src_id or src_id not in valid_source_ids:
            issues.append(
                f"Rejected unsourced obligation {ob.get('id', '?')} ({act_id} {ob.get('article', '')}): "
                f"invalid source_id '{src_id}'."
            )
            continue
        if act_id.startswith("EN ") or act_id.startswith("IEC "):
            issues.append(
                f"Rejected voluntary standard '{act_id}' placed inside binding obligations[]."
            )
            continue
        if ob.get("status") == "repealed" and ob.get("applicability") == "yes":
            issues.append(
                f"Critical effective-date error: repealed act {act_id} marked applicability='yes'."
            )
            continue
        verified_obligations.append(ob)

    if scope == "in_scope" and not sources:
        issues.append("No official regulatory sources retrieved for an in-scope product.")

    checklist = [dict(c) for c in state.get("checklist", [])]
    if scope == "incomplete":
        downgraded_ids: set[str] = set()
        for ob in verified_obligations:
            if ob.get("applicability") == "yes":
                ob["applicability"] = "uncertain"
                if ob.get("id"):
                    downgraded_ids.add(ob["id"])
        for item in checklist:
            if item.get("obligation_id") in downgraded_ids and item.get("status") == "required":
                item["status"] = "conditional"

    # Optional LLM reflection pass when live LLM is configured and no deterministic blocker exists
    llm_note = ""
    if cfg.llm_provider != "mock" and state.get("enable_reflection", True) and verified_obligations:
        try:
            llm = get_llm(cfg)
            prompt = (
                "Evaluate whether these EU compliance obligations are concise, well-justified, "
                f"and strictly grounded in sources {sorted(valid_source_ids)}. "
                f"Reply with brief JSON: {{\"passed\": true, \"notes\": \"...\"}}.\n"
                f"Obligations count: {len(verified_obligations)}, issues so far: {issues}"
            )
            llm_note = invoke_with_backoff(llm, prompt, max_attempts=2)
        except Exception as exc:  # noqa: BLE001
            limitations.append(f"LLM reflection note skipped due to transient error: {cfg.redact_secrets(str(exc))}")

    passed = len(issues) == 0
    retry_count = int(state.get("retry_count", 0))
    max_retries = int(state.get("max_retries", cfg.max_retries))
    enable_reflection = bool(state.get("enable_reflection", cfg.enable_reflection))

    will_retry = (not passed) and enable_reflection and (retry_count < max_retries)
    revision_instructions = "; ".join(issues) if issues else ""

    if not passed and not will_retry:
        limitations.extend(issues)

    return {
        "obligations": verified_obligations,
        "checklist": checklist,
        "limitations": list(dict.fromkeys(limitations)),
        "retry_count": retry_count + 1 if will_retry else retry_count,
        "reflection_triggered": bool(state.get("reflection_triggered", False) or will_retry),
        "evaluation": {
            "passed": passed,
            "will_retry": will_retry,
            "issues": issues,
            "revision_instructions": revision_instructions,
            "llm_note": llm_note,
        },
    }
