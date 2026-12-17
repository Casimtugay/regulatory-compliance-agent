"""Synthesizer Agent: compiles final ComplianceReport and structured Markdown report."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.config import Settings, get_settings
from app.schemas import (
    ChecklistItem,
    ComplianceReport,
    Finding,
    Obligation,
    ProductInput,
    ReportStatus,
    RunLog,
    SourceRecord,
    ToolCallRecord,
)
from app.state import ComplianceState
from tools.llm_adapter import get_llm, invoke_with_backoff


def _determine_status(
    mode: str,
    scope: str,
    sources: list[SourceRecord],
    limitations: list[str],
    errors: list[str],
) -> ReportStatus:
    """Strictly enforce mode/status honesty per RC/05."""
    if scope != "out_of_scope" and not sources:
        return "blocked"
    # Offline or mock runs NEVER claim complete (live verification required for complete)
    if mode in ("offline", "mock"):
        return "partial"
    if scope == "incomplete" or errors:
        return "partial"
    if mode == "live" and any(s.origin != "live" for s in sources):
        return "partial"
    if any("fell back" in lim.lower() or "fallback" in lim.lower() for lim in limitations):
        return "partial"
    return "complete"


def _render_markdown(report: ComplianceReport, executive_summary: str) -> str:
    lines = [
        f"# Regulatory Compliance Report — {report.request.name or 'Unspecified Product'}",
        "",
        f"- **Review Date (`as_of`):** `{report.as_of}`",
        f"- **Target Market:** `{report.request.target_market}`",
        f"- **Economic Operator Role:** `{report.request.role}`",
        f"- **Scope Assessment:** `{report.scope_assessment}`",
        f"- **Report Status:** `{report.status}` (mode: `{report.mode}`)",
        "",
        "> **Disclaimer:** This is an automated research prototype based on official EUR-Lex / European Commission references. It is not legal advice, certification, or an EU Declaration of Conformity.",
        "",
        "## Executive Summary",
        executive_summary,
        "",
        "## Obligations (Binding EU Legislation)",
        "",
        "| ID | Act | Article | Applicability | Status | Effective Date | Source | Rationale |",
        "|----|-----|---------|---------------|--------|----------------|--------|-----------|",
    ]
    if report.obligations:
        for ob in report.obligations:
            lines.append(
                f"| {ob.id} | {ob.act_id} | {ob.article} | **{ob.applicability}** | {ob.status} | "
                f"{ob.effective_date or 'N/A'} | `{ob.source_id}` | {ob.rationale} |"
            )
    else:
        lines.append("| — | — | — | — | — | — | — | No applicable EU obligations identified. |")

    lines.extend(
        [
            "",
            "## Compliance Evidence Checklist",
            "",
            "| Obligation / Ref | Status | Evidence Needed |",
            "|------------------|--------|-----------------|",
        ]
    )
    if report.checklist:
        for item in report.checklist:
            lines.append(f"| {item.obligation_id} | `{item.status}` | {item.evidence_needed} |")
    else:
        lines.append("| — | — | No checklist items generated. |")

    lines.extend(
        [
            "",
            "## Official Sources & Voluntary Standard References",
            "",
            "| Source ID | Type | Access | Origin | Locator | URL |",
            "|-----------|------|--------|--------|---------|-----|",
        ]
    )
    for src in report.sources:
        lines.append(
            f"| `{src.id}` | {src.source_type} | `{src.access_status}` | `{src.origin}` | "
            f"`{src.locator}` | {src.url} |"
        )

    lines.extend(["", "## Limitations & Abstentions", ""])
    if report.limitations:
        for lim in report.limitations:
            lines.append(f"- {lim}")
    else:
        lines.append("- None recorded.")

    lines.extend(
        [
            "",
            "## Run Telemetry",
            f"- **Job ID:** `{report.run_log.job_id}`",
            f"- **Turns:** `{report.run_log.turns}` | **External Requests:** `{report.run_log.external_requests}` | **Reflection Triggered:** `{report.run_log.reflection_triggered}`",
        ]
    )
    return "\n".join(lines) + "\n"


def synthesizer_node(state: ComplianceState, settings: Settings | None = None) -> dict[str, Any]:
    """Build final ComplianceReport and Markdown document."""
    cfg = settings or get_settings()
    product = ProductInput.model_validate(state["product"])
    mode = state.get("mode", cfg.default_mode)
    scope = state.get("scope_assessment", "incomplete")
    as_of = state["as_of"]

    sources = [
        SourceRecord.model_validate(
            {
                "id": s["id"],
                "title": s["title"],
                "url": s["url"],
                "retrieved_at": s.get("retrieved_at", datetime.now(timezone.utc).isoformat()),
                "locator": s["locator"],
                "snapshot_hash": s["snapshot_hash"],
                "source_type": s.get("source_type", "legislation"),
                "access_status": s.get("access_status", "full_text"),
                "origin": s.get("origin", "verified_snapshot"),
            }
        )
        for s in state.get("sources", [])
    ]
    findings = [Finding.model_validate(f) for f in state.get("findings", [])]
    obligations = [Obligation.model_validate(o) for o in state.get("obligations", [])]
    checklist = [ChecklistItem.model_validate(c) for c in state.get("checklist", [])]
    limitations = list(dict.fromkeys(state.get("limitations", [])))
    errors = list(state.get("errors", []))
    tool_calls = [ToolCallRecord.model_validate(tc) for tc in state.get("tool_calls", [])]

    if mode in ("offline", "mock"):
        limitations.append(
            f"Run executed in '{mode}' mode without live EUR-Lex verification; overall status is marked 'partial'."
        )
        limitations = list(dict.fromkeys(limitations))
    limitations = [cfg.redact_secrets(lim) for lim in limitations]

    status = _determine_status(mode, scope, sources, limitations, errors)
    completed_at = datetime.now(timezone.utc).isoformat()
    run_log = RunLog(
        job_id=state.get("job_id", "local-run"),
        started_at=state.get("started_at", completed_at),
        completed_at=completed_at,
        turns=int(state.get("turns", 1)),
        external_requests=int(state.get("external_requests", 0)),
        tool_calls=tool_calls,
        errors=[cfg.redact_secrets(e) for e in errors],
        reflection_triggered=bool(state.get("reflection_triggered", False)),
    )

    applicable_count = sum(1 for o in obligations if o.applicability == "yes")
    uncertain_count = sum(1 for o in obligations if o.applicability == "uncertain")
    executive_summary = (
        f"Evaluated **{product.name or 'product'}** for market `{product.target_market}` "
        f"(role: `{product.role}`, as_of: `{as_of}`). Scope assessment: `{scope}`. "
        f"Identified {applicable_count} applicable and {uncertain_count} conditional/uncertain obligations "
        f"across {len(sources)} official sources/references."
    )

    if cfg.llm_provider != "mock" and obligations:
        try:
            llm = get_llm(cfg)
            prompt = (
                "Write a 2-sentence factual executive summary of this EU electrical compliance assessment. "
                "Do not add any legislation, articles, or standards not listed below.\n"
                f"Summary facts: {executive_summary}\n"
                f"Obligations: {[(o.act_id, o.article, o.applicability) for o in obligations]}"
            )
            executive_summary = invoke_with_backoff(llm, prompt, max_attempts=2).strip()
        except Exception:  # noqa: BLE001
            pass

    report = ComplianceReport(
        request=product,
        as_of=as_of,
        scope_assessment=scope,  # type: ignore[arg-type]
        status=status,
        mode=mode,  # type: ignore[arg-type]
        sources=sources,
        findings=findings,
        obligations=obligations,
        checklist=checklist,
        limitations=limitations,
        run_log=run_log,
    )
    report.markdown_report = cfg.redact_secrets(_render_markdown(report, executive_summary))

    return {
        "final_report": report.model_dump(),
        "markdown_report": report.markdown_report,
    }
