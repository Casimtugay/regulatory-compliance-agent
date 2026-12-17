import csv
import json
from unittest.mock import patch

from app.cli import run_cli_demo
from app.config import Settings
from app.graph import run_compliance_research
from app.schemas import ProductInput, ResearchRequest


def test_t06_full_400v_panel_demo_offline_returns_partial_with_checklist():
    req = ResearchRequest(
        product=ProductInput(
            name="400 V Industrial Electrical Control Panel",
            intended_use="Power distribution and industrial control",
            voltage_min_v=400.0,
            voltage_max_v=400.0,
            voltage_type="AC",
            target_market="EU",
            role="manufacturer",
            as_of="2026-12-17",
            attributes={"requests_harmonised_standards": True},
        ),
        mode="offline",
    )
    settings = Settings(llm_provider="mock", default_mode="offline")
    report = run_compliance_research(req, settings=settings)

    assert report.mode == "offline"
    assert report.status == "partial"  # offline must never claim complete
    assert report.scope_assessment == "in_scope"
    assert len(report.sources) >= 3
    assert len(report.obligations) >= 3
    assert len(report.checklist) >= 3
    valid_ids = {s.id for s in report.sources}
    assert all(ob.source_id in valid_ids for ob in report.obligations)
    assert report.markdown_report.startswith("# Regulatory Compliance Report")


def test_t01_incomplete_product_produces_conditional_verdict():
    req = ResearchRequest(
        product=ProductInput(
            name="Industrial Electrical Panel",
            intended_use="Factory automation",
            target_market="EU",
            voltage_min_v=None,
            voltage_max_v=None,
            role=None,
            as_of="2026-12-17",
        ),
        mode="offline",
    )
    report = run_compliance_research(req, settings=Settings(llm_provider="mock"))
    assert report.scope_assessment == "incomplete"
    assert report.status == "partial"
    assert all(ob.applicability != "yes" for ob in report.obligations)


def test_reflection_loop_bounded_at_max_two_retries():
    req = ResearchRequest(
        question="400 V AC industrial panel for EU market, manufacturer",
        mode="offline",
        enable_reflection=True,
    )
    settings = Settings(llm_provider="mock", max_retries=2, max_turns=3)

    def force_fail(state, settings=None):
        rc = int(state.get("retry_count", 0))
        will_retry = rc < 2
        return {
            "retry_count": rc + 1 if will_retry else rc,
            "reflection_triggered": True,
            "limitations": list(state.get("limitations", [])) + ["Forced eval issue"],
            "evaluation": {
                "passed": False,
                "will_retry": will_retry,
                "issues": ["Forced eval issue"],
                "revision_instructions": "Retry fetch",
            },
        }

    with patch("app.graph.evaluator_node", side_effect=force_fail):
        report = run_compliance_research(req, settings=settings)

    assert report.run_log.reflection_triggered is True
    assert report.run_log.turns <= 3
    assert any("Forced eval issue" in lim for lim in report.limitations)


def test_reflection_disabled_skips_retry_edge():
    req = ResearchRequest(
        question="400 V AC industrial panel for EU market, manufacturer",
        mode="offline",
        enable_reflection=False,
    )
    settings = Settings(llm_provider="mock", enable_reflection=False)

    def force_fail_no_retry(state, settings=None):
        return {
            "retry_count": 0,
            "reflection_triggered": False,
            "limitations": list(state.get("limitations", [])) + ["Issue logged without retry"],
            "evaluation": {
                "passed": False,
                "will_retry": False,
                "issues": ["Issue logged without retry"],
                "revision_instructions": "",
            },
        }

    with patch("app.graph.evaluator_node", side_effect=force_fail_no_retry):
        report = run_compliance_research(req, settings=settings)

    assert report.run_log.turns == 1
    assert report.run_log.reflection_triggered is False


def test_cli_writes_markdown_json_csv_outputs(tmp_path):
    settings = Settings(llm_provider="mock", default_mode="offline", outputs_dir=tmp_path)
    run_cli_demo(mode="offline", settings=settings)

    md_path = tmp_path / "demo_report.md"
    json_path = tmp_path / "demo_report.json"
    csv_path = tmp_path / "demo_checklist.csv"
    log_path = tmp_path / "demo_run_log.json"

    assert md_path.exists()
    assert json_path.exists()
    assert csv_path.exists()
    assert log_path.exists()

    parsed = json.loads(json_path.read_text(encoding="utf-8"))
    assert parsed["status"] == "partial"
    assert len(parsed["obligations"]) >= 3

    with csv_path.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) >= 3
    assert {"obligation_id", "evidence_needed", "status"} <= set(rows[0].keys())
