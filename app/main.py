"""FastAPI backend for the Regulatory Compliance Agent."""

from __future__ import annotations

import json
import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import BackgroundTasks, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from app.config import Settings, get_settings
from app.graph import run_compliance_research
from app.schemas import JobRecord, ResearchRequest


logger = logging.getLogger("regulatory_compliance_api")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
logger.setLevel(logging.INFO)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    cfg = settings or get_settings()
    app = FastAPI(
        title="Regulatory Compliance Agent API",
        version="0.1.0",
        description="Multi-agent LangGraph + MCP system for EU low-voltage industrial electrical compliance.",
    )

    jobs: dict[str, JobRecord] = {}

    def _log_event(payload: dict[str, Any]) -> None:
        raw = json.dumps(payload, ensure_ascii=False, default=str)
        logger.info(cfg.redact_secrets(raw))

    @app.middleware("http")
    async def structured_logging_middleware(request: Request, call_next: Any) -> Any:
        t0 = time.perf_counter()
        job_id = request.path_params.get("job_id")
        try:
            response = await call_next(request)
            duration_ms = round((time.perf_counter() - t0) * 1000, 2)
            _log_event(
                {
                    "event": "http_request",
                    "route": request.url.path,
                    "method": request.method,
                    "status": response.status_code,
                    "duration_ms": duration_ms,
                    "job_id": job_id,
                }
            )
            return response
        except Exception as exc:  # noqa: BLE001
            duration_ms = round((time.perf_counter() - t0) * 1000, 2)
            safe_msg = cfg.redact_secrets(str(exc))
            _log_event(
                {
                    "event": "http_error",
                    "route": request.url.path,
                    "method": request.method,
                    "status": 500,
                    "duration_ms": duration_ms,
                    "job_id": job_id,
                    "error": safe_msg,
                }
            )
            return JSONResponse(
                status_code=500,
                content={"error": "internal_server_error", "detail": safe_msg},
            )

    @app.exception_handler(RequestValidationError)
    async def request_validation_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"error": "invalid_request", "detail": cfg.redact_secrets(str(exc.errors()))},
        )

    def _execute_job(job_id: str, req: ResearchRequest) -> None:
        now = datetime.now(timezone.utc).isoformat()
        jobs[job_id].status = "running"
        jobs[job_id].updated_at = now
        try:
            report = run_compliance_research(req, settings=cfg, job_id=job_id)
            jobs[job_id].status = "done"
            jobs[job_id].result = report
            jobs[job_id].updated_at = datetime.now(timezone.utc).isoformat()
            if report.run_log.errors:
                _log_event({"event": "tool_errors", "job_id": job_id, "errors": report.run_log.errors})
        except Exception as exc:  # noqa: BLE001
            safe_err = cfg.redact_secrets(str(exc))
            jobs[job_id].status = "failed"
            jobs[job_id].error = safe_err
            jobs[job_id].updated_at = datetime.now(timezone.utc).isoformat()
            _log_event({"event": "job_failed", "job_id": job_id, "error": safe_err})

    @app.get("/healthz")
    async def healthz() -> dict[str, Any]:
        return {
            "status": "ok",
            "service": "regulatory-compliance-agent",
            "llm_provider": cfg.llm_provider,
            "default_mode": cfg.default_mode,
        }

    @app.post("/research")
    async def research(payload: dict[str, Any], background_tasks: BackgroundTasks) -> JSONResponse:
        try:
            req = ResearchRequest.model_validate(payload)
        except ValidationError as exc:
            return JSONResponse(
                status_code=400,
                content={"error": "invalid_request", "detail": cfg.redact_secrets(str(exc))},
            )

        job_id = f"job-{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc).isoformat()
        jobs[job_id] = JobRecord(
            job_id=job_id,
            status="queued",
            created_at=now,
            updated_at=now,
        )

        if req.sync:
            try:
                report = run_compliance_research(req, settings=cfg, job_id=job_id)
                jobs[job_id].status = "done"
                jobs[job_id].result = report
                jobs[job_id].updated_at = datetime.now(timezone.utc).isoformat()
                return JSONResponse(
                    status_code=200,
                    content={"job_id": job_id, "status": "done", "result": report.model_dump()},
                )
            except Exception as exc:  # noqa: BLE001
                safe_err = cfg.redact_secrets(str(exc))
                jobs[job_id].status = "failed"
                jobs[job_id].error = safe_err
                jobs[job_id].updated_at = datetime.now(timezone.utc).isoformat()
                return JSONResponse(
                    status_code=500,
                    content={"error": "internal_server_error", "job_id": job_id, "detail": safe_err},
                )

        background_tasks.add_task(_execute_job, job_id, req)
        return JSONResponse(
            status_code=202,
            content={"job_id": job_id, "status": "queued"},
        )

    @app.get("/jobs/{job_id}")
    async def get_job(job_id: str) -> JSONResponse:
        record = jobs.get(job_id)
        if record is None:
            return JSONResponse(
                status_code=404,
                content={"error": "job_not_found", "job_id": job_id},
            )
        return JSONResponse(status_code=200, content=record.model_dump())

    return app


app = create_app()
