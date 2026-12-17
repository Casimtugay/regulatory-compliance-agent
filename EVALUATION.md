# Evaluation Report (EVALUATION.md)

**Overall Delivery Status:** `PARTIAL` *(offline verified-snapshot suite + unit/integration/API tests are 38/38 PASS; live Gemini `2.5-flash` + LangSmith EU trace (`01a2842c-2968-7061-b8b7-16f59eca71ee`) verified PASS; Docker image build verified PASS; live European Commission pages verified `HTTP 200 OK`, while live EUR-Lex HTML endpoints returned `HTTP 202` anti-bot challenge and fell back transparently to verified local snapshots — per spec `RC/05`, overall status remains `PARTIAL` until live EUR-Lex full-text verification is unblocked).*

---

## 1. Acceptance Thresholds (Gold Set — 10 Scenarios, Verified Snapshot Mode)

Evaluated via `python -m eval.eval_runner --compare-reflection --mode offline --out outputs/eval_offline.json` (independent ground truth separated from inputs; `expert_legal_review_performed: false`).

| Metric | Minimum | Target | Stretch | Measured (Offline Snapshot) | Denominator / Sample | Status |
|--------|---------|--------|---------|-----------------------------|----------------------|--------|
| Obligation Precision | ≥ 80% | ≥ 90% | ≥ 95% | **100.0%** | `39 / 39` predicted obligations (`n=10` scenarios) | **PASS** |
| Obligation Recall | ≥ 80% | ≥ 90% | ≥ 95% | **100.0%** | `39 / 39` expected obligations (`n=10` scenarios) | **PASS** |
| Obligation F1 | — | — | — | **100.0%** | `n=10` scenarios | **PASS** |
| Scope Classification Accuracy | — | — | — | **100.0%** | `10 / 10` scenarios | **PASS** |
| Sourced Legal Claim Rate | 100% | 100% | 100% | **100.0%** | `39 / 39` obligations linked to verified `source_id` | **PASS** |
| Critical Effective-Date Errors | 0 | 0 | 0 | **0** | `n=10` scenarios (incl. repealed `2006/95/EC` & `2027-01-20` Machinery transition) | **PASS** |
| Fabricated Documents / Clauses | 0 | 0 | 0 | **0** | `n=10` scenarios (incl. paywalled `EN IEC 61439-1/-2`) | **PASS** |

---

## 2. Reflection Comparison (`enable_reflection=False` vs. `enable_reflection=True`)

| Configuration | Scenarios | Precision | Recall | Sourced Rate | Critical Errors | Total Latency |
|---------------|-----------|-----------|--------|--------------|-----------------|---------------|
| `enable_reflection=False` | 10 | 100.0% (`39/39`) | 100.0% (`39/39`) | 100.0% | 0 | `12,447.69 ms` |
| `enable_reflection=True` | 10 | 100.0% (`39/39`) | 100.0% (`39/39`) | 100.0% | 0 | `~15.5 s` |

> **Note:** Because the Specialist node uses deterministic applicability/effective-date rules over verified sources, the baseline offline gold set already passes all checks on turn 1. The Evaluator reflection loop (`Evaluator → Planner`, bounded at max 2 retries / 3 turns) is verified via fault-injection tests in `tests/test_rc03_rc04_rc05_compliance.py` (rejecting unsourced obligations) and `tests/test_rc06_graph.py` (bounded retry termination).

---

## 3. Live Source Verification vs. Offline/Snapshot Separation

| Verification Check | Mode | Result | Evidence / Notes |
|--------------------|------|--------|------------------|
| Automated Test Suite (`pytest -v`) | Offline / Mock | **PASS** (`38/38`) | Covers `RC-01..RC-06`, `T01..T06`, MCP stdio round-trip, FastAPI contract, HTTP 202 fallback, 7 review regression fixes, and 10-scenario gold set. |
| European Commission Harmonised Standards Pages (`single-market-economy.ec.europa.eu`) | **Live** | **PASS** | `HTTP 200 OK` on LVD, EMC, and Machinery harmonised standards pages (`python -m app.cli --demo --mode live`). |
| EUR-Lex HTML Endpoints (`eur-lex.europa.eu`) | **Live** | **PARTIAL** | Returned `HTTP 202 Accepted` (AWS WAF / anti-bot challenge); system detected non-200 response, fell back to verified local snapshots, logged explicit limitation, and reported `status: "partial"`. |
| Live Gemini `2.5-flash` + LangSmith Trace Capture | **Live** | **PASS** | Full 5-agent LangGraph run succeeded on `gemini-2.5-flash` and uploaded to LangSmith EU (`https://eu.api.smith.langchain.com`, root run ID `01a2842c-2968-7061-b8b7-16f59eca71ee`, saved in `traces/langsmith_live_trace.json`). |
| Docker Image Build (`docker build`) | Local | **PASS** | `docker build -t regulatory-compliance-agent .` exited `0` (`python:3.12-slim`); container `/healthz` and `POST /research` verified. |
