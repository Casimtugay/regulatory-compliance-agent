# Regulatory Compliance Agent

Multi-agent **LangGraph + MCP + FastAPI** research system that determines applicable European Union (EU) legislation, article-level obligations, and compliance evidence checklists for **low-voltage industrial electrical equipment** (v1 reference demo: *400 V industrial electrical control panel, EU market, manufacturer role*).

Built to apply the principles of Andrew Ng's *DeepLearning.AI Agentic AI* course (**Task Decomposition, Reflection, Tool Use / MCP, Multi-Agent Workflows, Evals & Systematic Error Analysis**) while satisfying both the individual `RC/01–05` specification and the team's Common Agentic AI Project Standard.

> **Disclaimer:** This is an automated research prototype based on official EUR-Lex and European Commission references. It is **not** legal advice, certification, or an automatic EU Declaration of Conformity (DoC).

---

## Architecture

```mermaid
flowchart LR
    U[User / FastAPI / CLI] --> P[Planner Agent<br/>RC-01 Normalize & Plan]
    P --> R[Researcher Agent<br/>MCP Client → EUR-Lex/EC MCP Server]
    R --> S[Specialist Agent<br/>RC-03/04/05 Deterministic Rules + Extraction]
    S --> E[Evaluator Agent<br/>Citation & Effective-Date Gate + Reflection]
    E -->|Issues & retry < 2| P
    E -->|Passed or budget reached| Y[Synthesizer Agent<br/>RC-06 JSON / Markdown / CSV]
    Y --> O[ComplianceReport + RunLog]
```

### Key Design Choices & Trade-offs
- **Hybrid Deterministic Core + LLM Orchestration:** Critical applicability rules (LVD 50–1000 V AC / 75–1500 V DC, repealed directives like `2006/95/EC`, Machinery Regulation `(EU) 2023/1230` transition on `2027-01-20`, RoHS `Article 2(4)(e)` large-scale fixed installation exclusion, and paywalled standard abstention) are enforced deterministically so critical effective-date errors and fabricated clauses stay at **0**.
- **Swappable Free-Tier LLM Adapter:** Defaults to `gemini-2.5-flash` (Google AI Studio free tier) via `LLM_PROVIDER=gemini | anthropic | mock`, allowing one-line switching to Claude API or zero-cost offline testing.
- **Local `stdio` MCP Server (`tools/mcp_server.py`):** Exposes `search_eurlex`, `fetch_legal_document`, `get_harmonised_standards`, and `check_legislation_status` over the official Python MCP SDK with 20s timeout, bounded backoff on `429/5xx`, local cache, prompt-injection sanitization, and verified EUR-Lex snapshot fallback.
- **Honest Mode/Status Reporting:** Offline or mock runs never claim `status: "complete"` — live EUR-Lex verification is required for `complete`.

---

## Repository Structure

```text
regulatory-compliance-agent/
├── app/            # FastAPI (main.py), LangGraph (graph.py, state.py), Pydantic (schemas.py), config.py, cli.py
├── agents/         # planner.py, researcher.py, specialist.py, evaluator.py, synthesizer.py
├── tools/          # mcp_server.py, mcp_client.py, domain_tools.py, compliance_rules.py, normalizer.py, llm_adapter.py
├── eval/           # golden_tasks.json (10 scenarios), eval_runner.py, metrics.py
├── fixtures/       # manifest.json + verified EUR-Lex & EC reference snapshots
├── outputs/        # Demo report (.md, .json, .csv, run_log.json)
├── traces/         # LangSmith trace instructions and captured trace artifacts
├── tests/          # Unit, MCP integration, FastAPI, acceptance (T01-T06), and eval tests
├── Dockerfile
├── pyproject.toml
├── .env.example
├── PLAN.md
├── EVALUATION.md
├── traceability.csv
└── CLAUDE_CODE_NOTES.md
```

---

## Quick Start (Local)

### 1. Setup & Install
```bash
git clone https://github.com/casimtugay/regulatory-compliance-agent.git
cd regulatory-compliance-agent
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate
pip install -e ".[dev]"
```

### 2. Configure Environment
Copy `.env.example` to `.env` and fill in your free keys (never commit `.env`):
```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-google-ai-studio-key
GEMINI_MODEL=gemini-2.5-flash
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=your-langsmith-key
LANGCHAIN_PROJECT=regulatory-compliance-agent
```

### 3. Run Reference Demo (CLI)
```bash
# Reproducible offline snapshot demo:
python -m app.cli --demo --mode offline

# Live EUR-Lex + Gemini 2.5 Flash + LangSmith trace demo:
python -m app.cli --demo --mode live
```
Outputs are saved to `outputs/demo_report.md`, `outputs/demo_report.json`, `outputs/demo_checklist.csv`, and `outputs/demo_run_log.json`.

### 4. Run FastAPI Server & Optional Streamlit UI
```bash
uvicorn app.main:app --host 127.0.0.1 --port 8089
# In a second terminal (after `pip install -e ".[ui]"`):
streamlit run app/ui.py --server.port 8501
```
Endpoints:
- `GET /healthz` → `200` liveness check
- `POST /research` → `202` async job (`job_id`) or `200` with `sync: true` (`400` on empty input)
- `GET /jobs/{job_id}` → `queued | running | done | failed` + `result` (`404` on unknown ID)
- Swagger UI: `http://127.0.0.1:8089/docs` | Streamlit UI: `http://127.0.0.1:8501`

### 5. Run with Docker
```bash
docker build -t regulatory-compliance-agent .
docker run --rm -p 8000:8000 --env-file .env regulatory-compliance-agent
```

### 6. Run Tests & Evaluation Suite
```bash
pytest -v
python -m eval.eval_runner --compare-reflection --mode offline
```

See [EVALUATION.md](EVALUATION.md) for measured precision/recall, reflection comparison, and live vs. offline verification results, and [traceability.csv](traceability.csv) for full `RC-01..RC-06` requirement-to-test mapping.
