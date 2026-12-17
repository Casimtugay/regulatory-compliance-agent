"""Evaluation runner executing the 10-scenario gold set and reflection comparison."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from app.config import Settings
from app.graph import run_compliance_research
from app.schemas import ResearchRequest
from eval.metrics import score_report


GOLD_SET_PATH = Path(__file__).resolve().parent / "golden_tasks.json"


def run_evaluation(
    mode: str = "offline",
    enable_reflection: bool = True,
    llm_provider: str = "mock",
) -> dict[str, Any]:
    """Run all scenarios in eval/golden_tasks.json and aggregate metrics."""
    gold = json.loads(GOLD_SET_PATH.read_text(encoding="utf-8"))
    scenarios = gold["scenarios"]
    settings = Settings(
        llm_provider=llm_provider,  # type: ignore[arg-type]
        default_mode=mode,  # type: ignore[arg-type]
        enable_reflection=enable_reflection,
    )

    per_scenario: list[dict[str, Any]] = []
    total_tp = 0
    total_pred = 0
    total_exp = 0
    total_sourced = 0
    total_obs = 0
    total_critical = 0
    total_fabricated = 0
    scope_matches = 0
    t0 = time.perf_counter()

    for sc in scenarios:
        req_payload = dict(sc["input"])
        req_payload["mode"] = mode
        req_payload["enable_reflection"] = enable_reflection
        req = ResearchRequest.model_validate(req_payload)
        sc_t0 = time.perf_counter()
        report = run_compliance_research(req, settings=settings, job_id=f"eval-{sc['id']}")
        latency_ms = round((time.perf_counter() - sc_t0) * 1000, 2)
        metrics = score_report(report, sc["ground_truth"])

        total_tp += metrics["true_positives"]
        total_pred += metrics["predicted_count"]
        total_exp += metrics["expected_count"]
        total_sourced += metrics["sourced_obligations"]
        total_obs += metrics["total_obligations"]
        total_critical += metrics["critical_effective_date_errors"]
        total_fabricated += metrics["fabricated_documents"]
        if metrics["scope_match"]:
            scope_matches += 1

        per_scenario.append(
            {
                "id": sc["id"],
                "title": sc["title"],
                "status": report.status,
                "mode": report.mode,
                "latency_ms": latency_ms,
                "turns": report.run_log.turns,
                "reflection_triggered": report.run_log.reflection_triggered,
                **metrics,
            }
        )

    precision = total_tp / total_pred if total_pred > 0 else 1.0
    recall = total_tp / total_exp if total_exp > 0 else 1.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    sourced_rate = total_sourced / total_obs if total_obs > 0 else 1.0

    return {
        "mode": mode,
        "enable_reflection": enable_reflection,
        "llm_provider": llm_provider,
        "scenario_count": len(scenarios),
        "scope_accuracy": round(scope_matches / len(scenarios), 4),
        "true_positives": total_tp,
        "predicted_obligations": total_pred,
        "expected_obligations": total_exp,
        "obligation_precision": round(precision, 4),
        "obligation_recall": round(recall, 4),
        "obligation_f1": round(f1, 4),
        "sourced_obligations": total_sourced,
        "total_obligations": total_obs,
        "sourced_claim_rate": round(sourced_rate, 4),
        "critical_effective_date_errors": total_critical,
        "fabricated_documents": total_fabricated,
        "total_latency_ms": round((time.perf_counter() - t0) * 1000, 2),
        "scenarios": per_scenario,
    }


def run_reflection_comparison(mode: str = "offline", llm_provider: str = "mock") -> dict[str, Any]:
    """Compare gold-set metrics with reflection disabled vs enabled."""
    without_ref = run_evaluation(mode=mode, enable_reflection=False, llm_provider=llm_provider)
    with_ref = run_evaluation(mode=mode, enable_reflection=True, llm_provider=llm_provider)
    return {
        "without_reflection": without_ref,
        "with_reflection": with_ref,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Regulatory Compliance Agent gold-set evaluation.")
    parser.add_argument("--mode", choices=["live", "offline", "mock"], default="offline")
    parser.add_argument("--llm-provider", choices=["gemini", "anthropic", "mock"], default="mock")
    parser.add_argument("--compare-reflection", action="store_true")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    if args.compare_reflection:
        result = run_reflection_comparison(mode=args.mode, llm_provider=args.llm_provider)
    else:
        result = run_evaluation(mode=args.mode, enable_reflection=True, llm_provider=args.llm_provider)

    text = json.dumps(result, indent=2)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
