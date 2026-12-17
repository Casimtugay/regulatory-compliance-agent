"""Objective code-based evaluation metrics (canonical key matching + zero-error checks)."""

from __future__ import annotations

from typing import Any

from app.schemas import ComplianceReport


KNOWN_OFFICIAL_ACT_IDS = {
    "2014/35/EU",
    "2006/95/EC",
    "2014/30/EU",
    "2004/108/EC",
    "2011/65/EU",
    "2006/42/EC",
    "(EU) 2023/1230",
}


def score_report(report: ComplianceReport, ground_truth: dict[str, Any]) -> dict[str, Any]:
    """Score a ComplianceReport against independent ground_truth."""
    expected_set = {
        (item["act_id"], item["article"], item["applicability"])
        for item in ground_truth.get("expected_obligations", [])
    }
    predicted_set = {
        (ob.act_id, ob.article, ob.applicability)
        for ob in report.obligations
    }

    true_positives = len(expected_set & predicted_set)
    pred_count = len(predicted_set)
    exp_count = len(expected_set)

    if pred_count == 0 and exp_count == 0:
        precision = 1.0
        recall = 1.0
    else:
        precision = true_positives / pred_count if pred_count > 0 else 0.0
        recall = true_positives / exp_count if exp_count > 0 else 0.0

    valid_source_ids = {s.id for s in report.sources}
    sourced_obligations = sum(1 for ob in report.obligations if ob.source_id in valid_source_ids)
    total_obligations = len(report.obligations)
    sourced_claim_rate = (
        sourced_obligations / total_obligations if total_obligations > 0 else 1.0
    )

    critical_effective_date_errors = 0
    for ob in report.obligations:
        if ob.status == "repealed" and ob.applicability == "yes":
            critical_effective_date_errors += 1
        if ob.status == "future" and ob.applicability == "yes":
            critical_effective_date_errors += 1

    fabricated_documents = 0
    for ob in report.obligations:
        if ob.act_id not in KNOWN_OFFICIAL_ACT_IDS:
            fabricated_documents += 1
        if ob.act_id.startswith("EN ") or ob.act_id.startswith("IEC "):
            fabricated_documents += 1

    scope_match = report.scope_assessment == ground_truth["scope_assessment"]
    paywall_ok = True
    if ground_truth.get("require_paywalled_abstention"):
        paywall_ok = any(c.status == "unavailable_standard" for c in report.checklist)

    return {
        "scope_match": scope_match,
        "true_positives": true_positives,
        "predicted_count": pred_count,
        "expected_count": exp_count,
        "precision": precision,
        "recall": recall,
        "sourced_obligations": sourced_obligations,
        "total_obligations": total_obligations,
        "sourced_claim_rate": sourced_claim_rate,
        "critical_effective_date_errors": critical_effective_date_errors,
        "fabricated_documents": fabricated_documents,
        "paywall_abstention_ok": paywall_ok,
    }
