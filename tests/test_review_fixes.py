from datetime import datetime, timezone
from unittest.mock import patch

from fastapi.testclient import TestClient

from agents.evaluator import evaluator_node
from agents.synthesizer import _determine_status, synthesizer_node
from app.config import Settings
from app.graph import run_compliance_research
from app.main import create_app
from app.schemas import ProductInput, ResearchRequest, SourceRecord
from tools.compliance_rules import evaluate_legislation
from tools.domain_tools import fetch_legal_document
from tools.mcp_client import ComplianceMCPClient
from tools.normalizer import normalize_request


def test_fix1_distributor_does_not_receive_manufacturer_obligations():
    doc = fetch_legal_document("2014/35/EU", mode="offline")
    sources = [{**doc, "id": doc["celex"], "source_type": "legislation"}]
    dist = ProductInput(
        name="400 V Panel",
        intended_use="Power distribution",
        voltage_min_v=400,
        voltage_max_v=400,
        voltage_type="AC",
        target_market="EU",
        role="distributor",
    )
    _, obligations, checklist, limitations = evaluate_legislation(dist, sources, "2026-12-17")
    assert all(
        not (o.article in ("Article 6", "Article 15") and o.applicability == "yes")
        for o in obligations
    )
    assert any("distributor" in lim.lower() for lim in limitations)


def test_fix2_live_mode_with_snapshot_source_origin_is_partial():
    sources = [
        SourceRecord(
            id="32014L0035",
            title="LVD",
            url="https://eur-lex.europa.eu/",
            locator="CELEX:32014L0035",
            snapshot_hash="a" * 64,
            source_type="legislation",
            origin="live",
        ),
        SourceRecord(
            id="EN IEC 61439-1",
            title="Switchgear",
            url="https://single-market-economy.ec.europa.eu/",
            locator="OJ-LVD",
            snapshot_hash="b" * 64,
            source_type="harmonised_standard",
            access_status="paywalled_reference_only",
            origin="verified_snapshot",
        ),
    ]
    status = _determine_status(
        mode="live",
        scope="in_scope",
        sources=sources,
        limitations=["Live EC page fetch failed; using verified reference snapshot."],
        errors=[],
    )
    assert status == "partial"


def test_fix3_incomplete_product_with_role_does_not_waste_retries_or_mismatch_checklist():
    req = ResearchRequest(
        product=ProductInput(
            name="Industrial Panel",
            intended_use="Factory automation",
            voltage_min_v=None,
            voltage_max_v=None,
            target_market="EU",
            role="manufacturer",
            as_of="2026-12-17",
        ),
        mode="offline",
        enable_reflection=True,
    )
    report = run_compliance_research(req, settings=Settings(llm_provider="mock"))
    assert report.run_log.turns == 1
    assert all(ob.applicability != "yes" for ob in report.obligations)
    assert all(c.status != "required" for c in report.checklist)


def test_fix4_vac_vdc_and_us_ce_query_normalization():
    p1, _, scope1 = normalize_request(
        ResearchRequest(question="400 VAC industrial panel EU manufacturer")
    )
    assert p1.voltage_max_v == 400.0
    assert p1.voltage_type == "AC"
    assert scope1 == "in_scope"

    p2, _, scope2 = normalize_request(
        ResearchRequest(question="75 VDC servo drive EU manufacturer")
    )
    assert p2.voltage_max_v == 75.0
    assert p2.voltage_type == "DC"
    assert scope2 == "in_scope"

    p3, _, scope3 = normalize_request(
        ResearchRequest(question="400 V AC panel for US market, needs CE marking?")
    )
    assert p3.target_market == "US"
    assert scope3 == "out_of_scope"


def test_fix5_langsmith_api_key_and_limitations_redacted():
    fake_ls = "lsv2_pt_SUPER_SECRET_KEY_987654321"
    cfg = Settings(llm_provider="mock", langsmith_api_key=fake_ls)
    assert "[REDACTED]" in cfg.redact_secrets(f"error using {fake_ls}")

    state = {
        "product": ProductInput(name="400 V Panel", target_market="EU", role="manufacturer").model_dump(),
        "as_of": "2026-12-17",
        "scope_assessment": "in_scope",
        "mode": "offline",
        "sources": [],
        "findings": [],
        "obligations": [],
        "checklist": [],
        "limitations": [f"Upstream error leaked {fake_ls}"],
        "errors": [],
        "tool_calls": [],
    }
    out = synthesizer_node(state, settings=cfg)
    assert fake_ls not in out["markdown_report"]
    assert all(fake_ls not in lim for lim in out["final_report"]["limitations"])


def test_fix6_mcp_client_carries_prior_request_count_and_env_overrides():
    cfg = Settings(max_external_requests=5, http_timeout_s=7)
    client = ComplianceMCPClient(settings=cfg, initial_request_count=5)
    assert client.request_count == 5


def test_fix7_invalid_as_of_and_whitespace_product_return_400():
    app = create_app(Settings(llm_provider="mock", default_mode="offline"))
    client = TestClient(app, raise_server_exceptions=False)

    r1 = client.post(
        "/research",
        json={"question": "400 V AC panel EU manufacturer", "as_of": "not-a-date", "sync": True},
    )
    assert r1.status_code == 400

    r2 = client.post("/research", json={"product": {"name": "   "}})
    assert r2.status_code == 400
