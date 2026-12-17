"""Pydantic data contract for the Regulatory Compliance Agent."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator


ScopeAssessment = Literal["in_scope", "out_of_scope", "incomplete"]
ReportStatus = Literal["complete", "partial", "blocked"]
RunMode = Literal["live", "offline", "mock"]
Applicability = Literal["yes", "no", "uncertain"]
LegislationStatus = Literal["in_force", "repealed", "future", "unknown"]
ChecklistStatus = Literal["required", "conditional", "unavailable_standard"]
SourceType = Literal["legislation", "harmonised_standard", "guidance"]
AccessStatus = Literal["full_text", "paywalled_reference_only", "unavailable"]
JobStatus = Literal["queued", "running", "done", "failed"]


class ProductInput(BaseModel):
    """Normalized product specification; missing fields stay None (null)."""

    name: str | None = None
    intended_use: str | None = None
    voltage_min_v: float | None = None
    voltage_max_v: float | None = None
    voltage_type: Literal["AC", "DC", "AC/DC"] | None = None
    target_market: str | None = None
    role: Literal["manufacturer", "importer", "distributor", "authorized_representative"] | None = None
    as_of: str | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)

    @field_validator("as_of")
    @classmethod
    def validate_product_as_of(cls, v: str | None) -> str | None:
        if v is None:
            return None
        date.fromisoformat(v)
        return v


class ResearchRequest(BaseModel):
    """API and CLI input accepting free-text question and/or structured product."""

    question: str | None = None
    product: ProductInput | None = None
    as_of: str | None = None
    mode: RunMode | None = None
    sync: bool = False
    enable_reflection: bool = True

    @field_validator("as_of")
    @classmethod
    def validate_request_as_of(cls, v: str | None) -> str | None:
        if v is None:
            return None
        date.fromisoformat(v)
        return v

    @model_validator(mode="after")
    def validate_non_empty(self) -> "ResearchRequest":
        has_question = bool(self.question and self.question.strip())

        def _has_value(val: Any) -> bool:
            if val is None or val == {}:
                return False
            if isinstance(val, str):
                return bool(val.strip())
            return True

        has_product = self.product is not None and any(
            _has_value(v) for v in self.product.model_dump().values()
        )
        if not has_question and not has_product:
            raise ValueError("Either a non-empty 'question' or 'product' must be provided.")
        return self


class SourceRecord(BaseModel):
    """Official regulatory document or harmonised standard source metadata."""

    id: str
    title: str
    url: str
    retrieved_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    locator: str
    snapshot_hash: str
    source_type: SourceType = "legislation"
    access_status: AccessStatus = "full_text"
    origin: Literal["live", "verified_snapshot", "synthetic_fixture"] = "verified_snapshot"


class Finding(BaseModel):
    """Traceable domain analysis finding."""

    id: str
    category: str
    summary: str
    verdict: str
    source_ids: list[str] = Field(default_factory=list)
    rule_trace: str = ""


class Obligation(BaseModel):
    """Article-level regulatory obligation linked to a verified source."""

    id: str
    act_id: str
    article: str
    applicability: Applicability
    rationale: str
    status: LegislationStatus
    effective_date: str | None = None
    source_id: str


class ChecklistItem(BaseModel):
    """Compliance evidence checklist item."""

    obligation_id: str
    evidence_needed: str
    status: ChecklistStatus


class ToolCallRecord(BaseModel):
    """Structured record of a single MCP or domain tool invocation."""

    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    status: Literal["ok", "fallback", "error"] = "ok"
    duration_ms: float = 0.0
    detail: str = ""


class RunLog(BaseModel):
    """Agent execution telemetry and audit log."""

    job_id: str
    started_at: str
    completed_at: str
    turns: int = 1
    external_requests: int = 0
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    reflection_triggered: bool = False


class ComplianceReport(BaseModel):
    """Unified output data contract satisfying RC/01-05 and Common Standard."""

    request: ProductInput
    as_of: str = Field(default_factory=lambda: date.today().isoformat())
    scope_assessment: ScopeAssessment
    status: ReportStatus
    mode: RunMode
    sources: list[SourceRecord] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    obligations: list[Obligation] = Field(default_factory=list)
    checklist: list[ChecklistItem] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    run_log: RunLog
    markdown_report: str = ""


class JobRecord(BaseModel):
    """Async FastAPI job state record."""

    job_id: str
    status: JobStatus
    created_at: str
    updated_at: str
    result: ComplianceReport | None = None
    error: str | None = None
