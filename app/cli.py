"""CLI runner for the Regulatory Compliance Agent reference demo and custom queries."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from app.config import Settings, get_settings
from app.graph import run_compliance_research
from app.schemas import ComplianceReport, ProductInput, ResearchRequest


def write_report_outputs(report: ComplianceReport, output_dir: Path, prefix: str = "demo") -> dict[str, Path]:
    """Persist Markdown, JSON, CSV checklist, and run_log JSON artifacts."""
    output_dir.mkdir(parents=True, exist_ok=True)

    md_path = output_dir / f"{prefix}_report.md"
    json_path = output_dir / f"{prefix}_report.json"
    csv_path = output_dir / f"{prefix}_checklist.csv"
    log_path = output_dir / f"{prefix}_run_log.json"

    md_path.write_text(report.markdown_report, encoding="utf-8")
    json_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    log_path.write_text(report.run_log.model_dump_json(indent=2), encoding="utf-8")

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["obligation_id", "status", "evidence_needed"])
        writer.writeheader()
        for item in report.checklist:
            writer.writerow(item.model_dump())

    return {"md": md_path, "json": json_path, "csv": csv_path, "run_log": log_path}


def run_cli_demo(mode: str = "offline", settings: Settings | None = None) -> ComplianceReport:
    """Run the RC/01 reference demo: 400 V industrial electrical panel, EU, manufacturer."""
    cfg = settings or get_settings()
    demo_req = ResearchRequest(
        product=ProductInput(
            name="400 V Industrial Electrical Control Panel",
            intended_use="Industrial power distribution and control assembly",
            voltage_min_v=400.0,
            voltage_max_v=400.0,
            voltage_type="AC",
            target_market="EU",
            role="manufacturer",
            as_of="2026-12-17",
            attributes={"requests_harmonised_standards": True},
        ),
        mode=mode,  # type: ignore[arg-type]
        enable_reflection=cfg.enable_reflection,
    )
    report = run_compliance_research(demo_req, settings=cfg, job_id="cli-demo-400v-panel")
    write_report_outputs(report, cfg.outputs_dir, prefix="demo")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Regulatory Compliance Agent CLI")
    parser.add_argument("--demo", action="store_true", help="Run the 400 V EU panel reference demo")
    parser.add_argument("--question", type=str, default=None, help="Free-text compliance query")
    parser.add_argument("--mode", choices=["live", "offline", "mock"], default="offline")
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args()

    cfg = get_settings()
    if args.output_dir:
        cfg.outputs_dir = args.output_dir

    if args.demo or not args.question:
        report = run_cli_demo(mode=args.mode, settings=cfg)
    else:
        req = ResearchRequest(question=args.question, mode=args.mode)
        report = run_compliance_research(req, settings=cfg)
        write_report_outputs(report, cfg.outputs_dir, prefix="custom")

    print(
        json.dumps(
            {
                "status": report.status,
                "mode": report.mode,
                "scope_assessment": report.scope_assessment,
                "obligations": len(report.obligations),
                "sources": len(report.sources),
                "outputs_dir": str(cfg.outputs_dir),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
