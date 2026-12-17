import json
from pathlib import Path

from eval.eval_runner import run_evaluation, run_reflection_comparison
from eval.metrics import score_report


GOLD_PATH = Path(__file__).resolve().parent.parent / "eval" / "golden_tasks.json"


def test_gold_set_has_at_least_10_independent_scenarios():
    data = json.loads(GOLD_PATH.read_text(encoding="utf-8"))
    scenarios = data["scenarios"]
    assert len(scenarios) >= 10
    assert data.get("expert_legal_review_performed") is False
    for sc in scenarios:
        assert "id" in sc
        assert "input" in sc
        assert "ground_truth" in sc
        # Ensure ground truth is cleanly separated from input payload
        assert "ground_truth" not in sc["input"]


def test_eval_runner_meets_target_thresholds():
    summary = run_evaluation(mode="offline", enable_reflection=True)
    assert summary["scenario_count"] >= 10
    assert summary["obligation_precision"] >= 0.90
    assert summary["obligation_recall"] >= 0.90
    assert summary["sourced_claim_rate"] == 1.0
    assert summary["critical_effective_date_errors"] == 0
    assert summary["fabricated_documents"] == 0


def test_reflection_comparison_produces_both_runs():
    comp = run_reflection_comparison(mode="offline")
    assert "without_reflection" in comp
    assert "with_reflection" in comp
    assert comp["with_reflection"]["scenario_count"] >= 10
    assert comp["without_reflection"]["scenario_count"] >= 10
