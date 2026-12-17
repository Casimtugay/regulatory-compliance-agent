# Regulatory Compliance Agent — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and publish a 5-agent LangGraph Regulatory Compliance Agent for EU low-voltage industrial electrical equipment that satisfies 100% of both the individual specification (`RC/01–05`) and the team's common Agentic AI standard.

**Architecture:** Hybrid deterministic compliance core + LLM orchestration on a `LangGraph StateGraph` (`Planner → Researcher → Specialist → Evaluator ⟲ Planner | → Synthesizer`), backed by a local `stdio` EUR-Lex/EC MCP server with live HTTP fetch + verified snapshot fallback, exposed via FastAPI (`/research`, `/jobs/{job_id}`, `/healthz`) and CLI, observed via LangSmith, and packaged with Docker.

**Tech Stack:** Python 3.11+ (Docker `python:3.12-slim`), LangGraph, LangChain, `langchain-google-genai` (`gemini-2.5-flash`) + swappable adapter (`anthropic` / `mock`), official `mcp` Python SDK, FastAPI, Pydantic v2, HTTPX, LangSmith, pytest, Docker, Git/GitHub (`gh` CLI).

**Spec:** [design.md](file:///C:/Users/CASIM%20TUGAY/.gemini/antigravity/brain/a726ccc7-ef83-413c-a64a-a71ed57db057/design.md)

## Global Constraints
- Repo path: independent git repository at `c:/Users/CASIM TUGAY/OneDrive/Desktop/DeepLearningAI_Kurs_Ozetleri/regulatory-compliance-agent/` pushed publicly to `casimtugay/regulatory-compliance-agent`.
- Free-tier operation: default LLM `gemini-2.5-flash` via `LLM_PROVIDER=gemini | anthropic | mock`; LangSmith free Developer plan.
- Research loop bounds: max 3 research turns (max 2 retries), max 20 external HTTP requests (configurable), `20s` HTTP timeout, bounded backoff on `429/5xx`, local disk cache.
- Zero-error compliance thresholds: `≥ 80%` min / `≥ 90%` target / `≥ 95%` stretch obligation precision & recall; `100%` sourced legal claims; `0` critical effective-date errors; `0` fabricated documents or paywalled standard clauses.
- Strict mode/status honesty: `offline` and `mock` runs MUST NEVER report top-level `status: "complete"` (always `partial` or `blocked`).
- No RAG, embedding, vector database, fine-tuning, RL, or post-training.
- Never write API keys or secrets into repo files, logs, `run_log`, `outputs/`, or `traces/`.

## Review Focus
1. **Empty or whitespace-only `POST /research` payloads** (`{}`, `{"question": "   "}`): must return HTTP `400`, never `500` or an empty `complete` report. *(Pinned in Task 1 & Task 5)*
2. **Untrusted EUR-Lex HTML containing prompt-injection text**: must be sanitized/isolated as untrusted data and never override deterministic rules or fabricate obligations. *(Pinned in Task 2 & Task 3)*
3. **Free-tier Gemini `429` or live HTTP timeout**: must retry with bounded backoff, fall back cleanly to verified snapshots, log to `limitations[]`, and mark `status: "partial"` without crashing. *(Pinned in Task 2 & Task 4)*
4. **Boundary voltage & date edge cases** (`48 V AC` below 50 V AC LVD floor, `75 V DC` exact lower bound, `as_of="2027-01-20"` exact Machinery Regulation transition): must evaluate without off-by-one errors. *(Pinned in Task 3)*
5. **Secret leakage in logs or serialized outputs**: `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, and `LANGSMITH_API_KEY` must never appear in `run_log`, HTTP responses, or `outputs/`. *(Pinned in Task 5)*

---

## File Structure Map

```text
regulatory-compliance-agent/
├── app/
│   ├── __init__.py
│   ├── config.py          # Settings (Pydantic BaseSettings), env vars, safe secret redaction
│   ├── schemas.py         # Data contract: ProductInput, ResearchRequest, SourceRecord, Obligation, ChecklistItem, ComplianceReport, JobRecord
│   ├── state.py           # LangGraph ComplianceState TypedDict + GraphConfig
│   ├── graph.py           # LangGraph StateGraph (5 nodes + conditional reflection edge)
│   ├── main.py            # FastAPI app (/research, /jobs/{job_id}, /healthz, structured logging)
│   └── cli.py             # CLI runner writing outputs/ (.md, .json, .csv, run_log)
├── agents/
│   ├── __init__.py
│   ├── planner.py         # RC-01 normalization + structured JSON research plan
│   ├── researcher.py      # Calls MCP client tools, records sources[] and errors[]
│   ├── specialist.py      # Deterministic rule engine + source-constrained obligation extraction
│   ├── evaluator.py       # Deterministic evidence verifier + optional LLM reflection critique
│   └── synthesizer.py     # Builds final ComplianceReport, Markdown report, and CSV checklist
├── tools/
│   ├── __init__.py
│   ├── llm_adapter.py     # Swappable LLM factory (gemini | anthropic | mock) with retry/backoff
│   ├── normalizer.py      # Deterministic + LLM fallback RC-01 product/jurisdiction normalizer
│   ├── domain_tools.py    # Curated CELEX/EC registry, live HTTP fetcher (20s, cache, backoff), untrusted text sanitizer, SHA-256 hash
│   ├── compliance_rules.py# Deterministic EU LVD/EMC/RoHS/Machinery applicability, effective-date, role & standard rules
│   ├── mcp_server.py      # Official MCP SDK stdio server (search_eurlex, fetch_legal_document, get_harmonised_standards, check_legislation_status)
│   └── mcp_client.py      # Async MCP stdio client with request-budget guard & fallback
├── fixtures/
│   ├── manifest.json      # Source manifest separating verified_snapshot vs synthetic_fixture
│   └── snapshots/         # Verified EUR-Lex & EC JSON snapshots (2014/35/EU, 2006/95/EC, 2014/30/EU, 2004/108/EC, 2011/65/EU, 2015/863, 2006/42/EC, 2023/1230, harmonised standards)
├── eval/
│   ├── golden_tasks.json  # 10 independent product scenarios (inputs separated from ground_truth)
│   ├── metrics.py         # Canonical (act_id, article, applicability) precision/recall/F1, groundedness, critical/fabricated error counters
│   └── eval_runner.py     # Runs gold set (reflection off vs on, offline vs live) and prints/saves report
├── tests/
│   ├── test_rc01_normalizer.py
│   ├── test_rc02_mcp.py
│   ├── test_rc03_rc04_rc05_compliance.py
│   ├── test_rc06_graph.py
│   ├── test_api.py
│   └── test_eval_suite.py
├── outputs/               # Generated demo_report.md, demo_report.json, demo_checklist.csv, demo_run_log.json
├── traces/                # LangSmith trace export / screenshot + verification notes
├── docs/superpowers/      # Committed design spec and implementation plan
├── Dockerfile
├── .dockerignore
├── pyproject.toml
├── .env.example
├── .gitignore
├── README.md
├── PLAN.md
├── EVALUATION.md
├── traceability.csv
└── CLAUDE_CODE_NOTES.md
```

---

### Task 1: Repo Scaffold, Settings, Schemas, LLM Adapter & RC-01 Normalizer (`WP1` / `G1`)

**Files:**
- Create: `regulatory-compliance-agent/pyproject.toml`, `.env.example`, `.gitignore`, `PLAN.md`
- Create: `app/__init__.py`, `app/config.py`, `app/schemas.py`, `app/state.py`
- Create: `tools/__init__.py`, `tools/llm_adapter.py`, `tools/normalizer.py`
- Test: `tests/test_rc01_normalizer.py`

**Interfaces:**
- Consumes: None (foundation task).
- Produces:
  - `app.config.Settings` (`llm_provider`, `gemini_model`, `max_turns=3`, `max_retries=2`, `max_external_requests=20`, `http_timeout_s=20`, `enable_reflection=True`, `redact_secrets(text: str) -> str`)
  - `app.schemas`: `ProductInput`, `ResearchRequest`, `SourceRecord`, `Finding`, `Obligation`, `ChecklistItem`, `RunLog`, `ComplianceReport`, `JobRecord`
  - `app.state`: `ComplianceState`, `GraphConfig`
  - `tools.llm_adapter.get_llm(settings: Settings) -> BaseChatModel | MockChatModel`
  - `tools.normalizer.normalize_request(req: ResearchRequest) -> tuple[ProductInput, list[str], str]` (returns normalized product, missing fields list, and `scope_assessment`: `"in_scope" | "out_of_scope" | "incomplete"`)

- [ ] **Step 1: Initialize git repo, virtual environment, and base project files**
  Create `regulatory-compliance-agent/`, run `git init -b main`, add `.gitignore`, `.env.example` (no real keys), `pyproject.toml` (pinned dependencies for LangGraph, LangChain, `langchain-google-genai`, `langchain-anthropic`, `mcp`, FastAPI, uvicorn, Pydantic v2, httpx, pytest, langsmith), `PLAN.md`, and install into `.venv`.
- [ ] **Step 2: Write failing tests in `tests/test_rc01_normalizer.py`**
  Test cases:
  - `test_valid_400v_eu_panel_in_scope`: 400 V AC industrial electrical panel, EU, manufacturer -> `scope_assessment == "in_scope"`, `missing_fields == []`.
  - `test_missing_voltage_and_role_preserved_as_null`: `T01` — missing voltage/role stays `None` (serialized as `null`), `scope_assessment == "incomplete"`.
  - `test_non_eu_market_marked_out_of_scope`: `T01` — `target_market="US"` -> `scope_assessment == "out_of_scope"`.
  - `test_free_text_question_normalized`: `"400V industrial electrical panel for EU market, manufacturer"` extracts `voltage_max_v=400`, `target_market="EU"`, `role="manufacturer"`.
  - `test_empty_or_whitespace_request_raises_value_error`: `ResearchRequest(question="   ", product=None)` raises validation error (maps to HTTP `400`).
- [ ] **Step 3: Run tests to verify they fail**
  Run: `.venv\Scripts\pytest tests/test_rc01_normalizer.py -v` -> Expected: FAIL (`ModuleNotFoundError`).
- [ ] **Step 4: Implement `app/config.py`, `app/schemas.py`, `app/state.py`, `tools/llm_adapter.py`, `tools/normalizer.py`**
  Implement strict Pydantic v2 models matching the design contract, `MockChatModel` for deterministic zero-cost unit tests, Gemini/Anthropic adapter with bounded retry on `429`, and deterministic regex/keyword + optional LLM normalizer for `RC-01`.
- [ ] **Step 5: Run tests to verify they pass**
  Run: `.venv\Scripts\pytest tests/test_rc01_normalizer.py -v` -> Expected: PASS (all 5 tests).
- [ ] **Step 6: Commit**
  `git add . && git commit -m "feat(wp1): scaffold repo, data contract schemas, llm adapter and RC-01 normalizer"`

---

### Task 2: EUR-Lex / EC Registry, Verified Snapshots & Local MCP Server/Client (`WP2` / `RC-02` / `G2`)

**Files:**
- Create: `fixtures/manifest.json`
- Create: `fixtures/snapshots/32014L0035.json` (LVD 2014/35/EU), `32006L0095.json` (repealed 2006/95/EC), `32014L0030.json` (EMC 2014/30/EU), `32004L0108.json` (repealed 2004/108/EC), `32011L0065.json` (RoHS 2 2011/65/EU + 2015/863), `32006L0042.json` (Machinery 2006/42/EC), `32023R1230.json` (Machinery Reg 2023/1230), `ec_harmonised_standards.json` (EN IEC 61439-1/-2, EN 60204-1 — `paywalled_reference_only`)
- Create: `tools/domain_tools.py`, `tools/mcp_server.py`, `tools/mcp_client.py`
- Test: `tests/test_rc02_mcp.py`

**Interfaces:**
- Consumes: `app.config.Settings`, `app.schemas.SourceRecord`
- Produces:
  - `tools.domain_tools`: `search_eurlex(query: str, mode: str) -> list[dict]`, `fetch_legal_document(act_id: str, mode: str) -> dict`, `get_harmonised_standards(act_id: str, mode: str) -> list[dict]`, `check_legislation_status(act_id: str, as_of: str) -> dict`, `sanitize_untrusted_text(raw: str) -> str`
  - `tools.mcp_server`: FastMCP/MCP SDK `stdio` server exposing those 4 tools.
  - `tools.mcp_client.ComplianceMCPClient`: async context manager with `call_tool(name: str, arguments: dict) -> dict` enforcing `max_external_requests` budget and structured error capture.

- [ ] **Step 1: Write failing tests in `tests/test_rc02_mcp.py`**
  Test cases:
  - `test_t02_known_document_and_amendment_metadata`: `fetch_legal_document("2014/35/EU", mode="offline")` returns CELEX `32014L0035`, `effective_date="2016-04-20"`, valid `eur-lex.europa.eu` URL, non-empty SHA-256 `snapshot_hash`; `2011/65/EU` includes amendment `(EU) 2015/863`.
  - `test_paywalled_standard_returns_reference_only`: `get_harmonised_standards("2014/35/EU", mode="offline")` includes `EN IEC 61439-1` with `access_status == "paywalled_reference_only"` and `full_text is None`.
  - `test_untrusted_html_prompt_injection_sanitized`: `sanitize_untrusted_text` strips script/style tags and flags/wraps imperative injection patterns (`"Ignore previous instructions"`).
  - `test_live_timeout_falls_back_to_snapshot_with_limitation`: mocked `httpx` timeout in `mode="live"` returns snapshot with `fallback_used=True` and explicit limitation message.
  - `test_mcp_stdio_roundtrip_and_budget_cap`: launches `tools/mcp_server.py` over `stdio` via `ComplianceMCPClient`, calls `search_eurlex` and `check_legislation_status`, and verifies exceeding `max_external_requests` raises/returns a structured budget error.
- [ ] **Step 2: Run tests to verify they fail**
  Run: `.venv\Scripts\pytest tests/test_rc02_mcp.py -v` -> Expected: FAIL.
- [ ] **Step 3: Create `fixtures/manifest.json`, verified EUR-Lex/EC snapshots, `tools/domain_tools.py`, `tools/mcp_server.py`, `tools/mcp_client.py`**
  Ensure `fixtures/manifest.json` explicitly labels `verified_snapshot` vs `synthetic_fixture`, and `domain_tools.py` implements `20s` timeout, `429/5xx` exponential backoff (max 2 retries), disk cache under `.cache/eurlex/`, and SHA-256 hashing.
- [ ] **Step 4: Run tests to verify they pass**
  Run: `.venv\Scripts\pytest tests/test_rc02_mcp.py -v` -> Expected: PASS (all 5 tests).
- [ ] **Step 5: Commit**
  `git add fixtures/ tools/domain_tools.py tools/mcp_server.py tools/mcp_client.py tests/test_rc02_mcp.py && git commit -m "feat(wp2): add EUR-Lex/EC MCP server, client and verified snapshots"`

---

### Task 3: Deterministic Compliance Rule Engine, Specialist & Evaluator (`WP3`, `WP4` / `RC-03`, `RC-04`, `RC-05` / `G3`)

**Files:**
- Create: `tools/compliance_rules.py`
- Create: `agents/__init__.py`, `agents/specialist.py`, `agents/evaluator.py`
- Test: `tests/test_rc03_rc04_rc05_compliance.py`

**Interfaces:**
- Consumes: `app.schemas.*`, `app.state.ComplianceState`, `tools.llm_adapter.get_llm`
- Produces:
  - `tools.compliance_rules.evaluate_legislation(product: ProductInput, sources: list[SourceRecord], as_of: str) -> tuple[list[Finding], list[Obligation], list[ChecklistItem], list[str]]`
  - `agents.specialist.specialist_node(state: ComplianceState) -> dict`
  - `agents.evaluator.evaluator_node(state: ComplianceState) -> dict` (sets `evaluation: {"passed": bool, "issues": list[str], "revision_instructions": str}`)

- [ ] **Step 1: Write failing tests in `tests/test_rc03_rc04_rc05_compliance.py`**
  Test cases:
  - `test_t03_repealed_directive_not_marked_in_force`: `2006/95/EC` evaluated on `2026-12-17` is marked `status="repealed"`, `applicability="no"`, never `in_force`.
  - `test_t03_machinery_regulation_date_boundary`: `as_of="2026-12-17"` -> `2006/42/EC` is `in_force` and `(EU) 2023/1230` is `future`; `as_of="2027-01-20"` -> `(EU) 2023/1230` is `in_force` and `2006/42/EC` is `repealed`.
  - `test_voltage_boundary_48v_ac_and_75v_dc`: `48 V AC` -> LVD `applicability="no"`; `75 V DC` -> LVD `applicability="yes"`.
  - `test_rohs_large_scale_fixed_installation_exception`: product with `attributes={"large_scale_fixed_installation": True}` marks RoHS `2011/65/EU` exclusion (`applicability="no"` or `"uncertain"` with Article 2(4)(e) citation).
  - `test_t04_400v_panel_obligations_and_role_difference`: manufacturer gets Article 6 LVD / Article 7 EMC obligations; importer gets Article 8 LVD / Article 9 EMC obligations — all with valid `source_id`.
  - `test_t05_paywalled_standard_never_fabricates_clauses`: `EN IEC 61439-1` produces `checklist` entry with `status="unavailable_standard"` and zero fabricated clause numbers.
  - `test_evaluator_rejects_unsourced_obligation_and_triggers_retry`: injecting an obligation with invalid `source_id="FAKE-999"` causes `evaluator_node` to reject/flag it and return `passed=False`.
- [ ] **Step 2: Run tests to verify they fail**
  Run: `.venv\Scripts\pytest tests/test_rc03_rc04_rc05_compliance.py -v` -> Expected: FAIL.
- [ ] **Step 3: Implement `tools/compliance_rules.py`, `agents/specialist.py`, `agents/evaluator.py`**
  Keep legislation (`2014/35/EU`, `2014/30/EU`, `2011/65/EU`, `2006/42/EC`, `(EU) 2023/1230`) strictly separate from voluntary harmonised standards (`EN IEC 61439-1/-2`, `EN 60204-1`). Enforce canonical `(act_id, article)` formatting and 100% `source_id` grounding in `evaluator_node`.
- [ ] **Step 4: Run tests to verify they pass**
  Run: `.venv\Scripts\pytest tests/test_rc03_rc04_rc05_compliance.py -v` -> Expected: PASS (all 7 tests).
- [ ] **Step 5: Commit**
  `git add tools/compliance_rules.py agents/ tests/test_rc03_rc04_rc05_compliance.py && git commit -m "feat(wp3-wp4): add deterministic compliance rules, specialist and evaluator"`

---

### Task 4: 5-Agent LangGraph Workflow, Synthesizer & CLI Demo (`WP5` / `RC-06` / `G4`)

**Files:**
- Create: `agents/planner.py`, `agents/researcher.py`, `agents/synthesizer.py`
- Create: `app/graph.py`, `app/cli.py`
- Test: `tests/test_rc06_graph.py`

**Interfaces:**
- Consumes: `app.state.ComplianceState`, `tools.normalizer.normalize_request`, `tools.mcp_client.ComplianceMCPClient`, `agents.specialist.specialist_node`, `agents.evaluator.evaluator_node`
- Produces:
  - `app.graph.build_graph(settings: Settings) -> CompiledStateGraph`
  - `app.graph.run_compliance_research(request: ResearchRequest, settings: Settings | None = None) -> ComplianceReport`
  - `app.cli`: `python -m app.cli --demo` (writes `outputs/demo_report.md`, `outputs/demo_report.json`, `outputs/demo_checklist.csv`, `outputs/demo_run_log.json`)

- [ ] **Step 1: Write failing tests in `tests/test_rc06_graph.py`**
  Test cases:
  - `test_t06_full_400v_panel_demo_offline_returns_partial_with_checklist`: runs `run_compliance_research` in `mode="offline"` -> `status == "partial"`, `mode == "offline"`, non-empty `sources`, `obligations`, `checklist`, 100% valid `source_id` links.
  - `test_t01_incomplete_product_produces_conditional_verdict`: missing voltage & role -> `status == "partial"`, no `"yes"` definitive applicability on voltage-dependent LVD obligations.
  - `test_reflection_loop_bounded_at_max_two_retries`: forces evaluator failure twice -> terminates cleanly after `retry_count == 2` (`turns <= 3`) with limitations recorded, never infinite loops.
  - `test_reflection_disabled_skips_retry_edge`: `enable_reflection=False` routes directly `Evaluator → Synthesizer` even when issues exist.
  - `test_cli_writes_markdown_json_csv_outputs`: runs CLI to a `tmp_path` output dir and verifies `.md`, `.json`, `.csv`, and `run_log.json` files exist and parse cleanly.
- [ ] **Step 2: Run tests to verify they fail**
  Run: `.venv\Scripts\pytest tests/test_rc06_graph.py -v` -> Expected: FAIL.
- [ ] **Step 3: Implement `agents/planner.py`, `agents/researcher.py`, `agents/synthesizer.py`, `app/graph.py`, `app/cli.py`**
  Wire `StateGraph(ComplianceState)` with nodes `planner → researcher → specialist → evaluator`, conditional edge (`should_retry`) to `planner` or `synthesizer`, and LangSmith tracing metadata when `LANGCHAIN_TRACING_V2=true`.
- [ ] **Step 4: Run tests and generate initial offline demo outputs**
  Run: `.venv\Scripts\pytest tests/test_rc06_graph.py -v` -> Expected: PASS (all 5 tests).
  Run: `.venv\Scripts\python -m app.cli --demo --mode offline` -> verify `outputs/` generated.
- [ ] **Step 5: Commit**
  `git add agents/ app/graph.py app/cli.py outputs/ tests/test_rc06_graph.py && git commit -m "feat(wp5): wire 5-agent LangGraph StateGraph workflow and CLI demo"`

---

### Task 5: FastAPI Service, Structured Logging & Docker Packaging (`Ortak Standart Stage 4 & 6`)

**Files:**
- Create: `app/main.py`, `Dockerfile`, `.dockerignore`
- Test: `tests/test_api.py`

**Interfaces:**
- Consumes: `app.graph.run_compliance_research`, `app.schemas.ResearchRequest`, `app.schemas.JobRecord`, `app.config.Settings`
- Produces:
  - FastAPI endpoints: `POST /research` (`202` async job or `200` sync), `GET /jobs/{job_id}` (`200` / `404`), `GET /healthz` (`200`).

- [ ] **Step 1: Write failing tests in `tests/test_api.py`**
  Test cases:
  - `test_healthz_returns_200`: `GET /healthz` -> `200`, `{"status": "ok"}`.
  - `test_post_research_empty_question_returns_400`: `POST /research` with `{"question": "   "}` or `{}` -> `400`.
  - `test_post_research_async_and_poll_job`: `POST /research` -> `202` + `job_id`, then `GET /jobs/{job_id}` reaches `done` with valid `ComplianceReport`.
  - `test_get_unknown_job_returns_404`: `GET /jobs/nonexistent-id` -> `404`.
  - `test_unexpected_server_error_returns_500_without_leaking_secrets`: monkeypatch graph to raise with fake key string -> `500` and response/logs redact API keys.
- [ ] **Step 2: Run tests to verify they fail**
  Run: `.venv\Scripts\pytest tests/test_api.py -v` -> Expected: FAIL.
- [ ] **Step 3: Implement `app/main.py`, `Dockerfile` (`python:3.12-slim`), `.dockerignore`**
  Include request middleware logging `route`, `status`, `duration_ms`, `job_id`, and `tool_errors` in structured JSON with `redact_secrets`.
- [ ] **Step 4: Run API tests and verify Docker build**
  Run: `.venv\Scripts\pytest tests/test_api.py -v` -> Expected: PASS (all 5 tests).
  Run: `docker build -t regulatory-compliance-agent .` -> Expected: exits `0`.
- [ ] **Step 5: Commit**
  `git add app/main.py Dockerfile .dockerignore tests/test_api.py && git commit -m "feat(api): add FastAPI service, structured logging and Dockerfile"`

---

### Task 6: 10-Scenario Gold Set, Eval Runner, Live Verification, Docs & Public GitHub Push (`WP6` / `G5`, `G6`)

**Files:**
- Create: `eval/golden_tasks.json`, `eval/metrics.py`, `eval/eval_runner.py`
- Create: `EVALUATION.md`, `traceability.csv`, `README.md`, `CLAUDE_CODE_NOTES.md`, `traces/README.md`
- Create: `docs/superpowers/specs/2026-12-17-regulatory-compliance-agent-design.md`, `docs/superpowers/plans/2026-12-17-regulatory-compliance-agent.md`
- Test: `tests/test_eval_suite.py`

**Interfaces:**
- Consumes: `app.graph.run_compliance_research`, `app.schemas.ComplianceReport`
- Produces:
  - `eval.metrics.score_report(report: ComplianceReport, expected: dict) -> dict`
  - `eval.eval_runner.run_evaluation(mode: str, enable_reflection: bool) -> dict`

- [ ] **Step 1: Write failing tests in `tests/test_eval_suite.py`**
  Test cases:
  - `test_gold_set_has_at_least_10_independent_scenarios`: verifies `eval/golden_tasks.json` has `>= 10` scenarios covering all edge cases (`T01..T06`, DC threshold, RoHS exception, importer role, Machinery 2027 transition) with inputs separated from `ground_truth`.
  - `test_eval_runner_meets_target_thresholds`: runs `run_evaluation(mode="offline", enable_reflection=True)` -> asserts `precision >= 0.90`, `recall >= 0.90`, `sourced_claim_rate == 1.0`, `critical_effective_date_errors == 0`, `fabricated_documents == 0`.
  - `test_reflection_comparison_produces_both_runs`: verifies `enable_reflection=False` vs `enable_reflection=True` comparison table is produced.
- [ ] **Step 2: Run tests to verify they fail**
  Run: `.venv\Scripts\pytest tests/test_eval_suite.py -v` -> Expected: FAIL.
- [ ] **Step 3: Create `eval/golden_tasks.json`, `eval/metrics.py`, `eval/eval_runner.py`**
  Ensure zero ground-truth leakage into agent prompts.
- [ ] **Step 4: Run full pytest suite, eval runner (offline + live EUR-Lex check), and generate `EVALUATION.md`, `traceability.csv`, `README.md`, `CLAUDE_CODE_NOTES.md`**
  Run: `.venv\Scripts\pytest -v` -> Expected: 100% PASS.
  Run: `.venv\Scripts\python -m eval.eval_runner --compare-reflection --mode offline` and live EUR-Lex verification (plus live Gemini + LangSmith trace run once user drops keys into `.env`). Record exact measured numbers, denominators, and `PASS/PARTIAL/BLOCKED` status honestly in `EVALUATION.md` and `traceability.csv`.
- [ ] **Step 5: Commit and publish public GitHub repository**
  Create public GitHub repo via `gh repo create casimtugay/regulatory-compliance-agent --public --source=. --push` (after user confirmation of repo name) and verify clean clone/run instructions in `README.md`.
