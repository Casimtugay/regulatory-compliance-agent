from app.schemas import ProductInput
from tools.compliance_rules import evaluate_legislation
from tools.domain_tools import fetch_legal_document, get_harmonised_standards
from agents.evaluator import evaluator_node


def _build_sources(act_ids: list[str], include_standards: bool = True) -> list[dict]:
    sources: list[dict] = []
    for act_id in act_ids:
        doc = fetch_legal_document(act_id, mode="offline")
        sources.append(
            {
                "id": doc["celex"],
                "act_id": doc["act_id"],
                "title": doc["title"],
                "url": doc["url"],
                "retrieved_at": doc["retrieved_at"],
                "locator": doc["locator"],
                "snapshot_hash": doc["snapshot_hash"],
                "source_type": "legislation",
                "access_status": "full_text",
                "origin": doc["origin"],
                "effective_date": doc["effective_date"],
                "repeal_date": doc["repeal_date"],
                "superseded_by": doc["superseded_by"],
                "articles": doc["articles"],
            }
        )
    if include_standards:
        for st in get_harmonised_standards(mode="offline"):
            sources.append(
                {
                    "id": st["standard_id"],
                    "act_id": st["linked_act_id"],
                    "title": st["title"],
                    "url": st["url"],
                    "retrieved_at": st["retrieved_at"],
                    "locator": st["locator"],
                    "snapshot_hash": st["snapshot_hash"],
                    "source_type": "harmonised_standard",
                    "access_status": st["access_status"],
                    "origin": st["origin"],
                }
            )
    return sources


def test_t03_repealed_directive_not_marked_in_force():
    product = ProductInput(
        name="400 V Industrial Panel",
        intended_use="Power distribution",
        voltage_min_v=400,
        voltage_max_v=400,
        voltage_type="AC",
        target_market="EU",
        role="manufacturer",
        as_of="2026-12-17",
    )
    sources = _build_sources(["2006/95/EC", "2014/35/EU"], include_standards=False)
    findings, obligations, checklist, limitations = evaluate_legislation(product, sources, "2026-12-17")
    repealed_obs = [o for o in obligations if o.act_id == "2006/95/EC"]
    assert all(o.status == "repealed" and o.applicability == "no" for o in repealed_obs)
    assert any(o.act_id == "2014/35/EU" and o.status == "in_force" and o.applicability == "yes" for o in obligations)


def test_t03_machinery_regulation_date_boundary():
    product = ProductInput(
        name="400 V Industrial CNC Machine Control Unit",
        intended_use="CNC machine electrical control",
        voltage_min_v=400,
        voltage_max_v=400,
        voltage_type="AC",
        target_market="EU",
        role="manufacturer",
        attributes={"is_machinery_related": True},
    )
    sources = _build_sources(["2006/42/EC", "(EU) 2023/1230"], include_standards=False)

    _, obs_2026, _, _ = evaluate_legislation(product, sources, "2026-12-17")
    by_act_2026 = {o.act_id: o for o in obs_2026}
    assert by_act_2026["2006/42/EC"].status == "in_force"
    assert by_act_2026["2006/42/EC"].applicability == "yes"
    assert by_act_2026["(EU) 2023/1230"].status == "future"
    assert by_act_2026["(EU) 2023/1230"].applicability == "no"

    _, obs_2027, _, _ = evaluate_legislation(product, sources, "2027-01-20")
    by_act_2027 = {o.act_id: o for o in obs_2027}
    assert by_act_2027["2006/42/EC"].status == "repealed"
    assert by_act_2027["2006/42/EC"].applicability == "no"
    assert by_act_2027["(EU) 2023/1230"].status == "in_force"
    assert by_act_2027["(EU) 2023/1230"].applicability == "yes"


def test_voltage_boundary_48v_ac_and_75v_dc():
    sources = _build_sources(["2014/35/EU"], include_standards=False)

    p_48ac = ProductInput(
        name="48 V AC Sensor Module",
        intended_use="Industrial sensing",
        voltage_min_v=48,
        voltage_max_v=48,
        voltage_type="AC",
        target_market="EU",
        role="manufacturer",
    )
    _, obs_48, _, _ = evaluate_legislation(p_48ac, sources, "2026-12-17")
    assert all(o.applicability == "no" for o in obs_48 if o.act_id == "2014/35/EU")

    p_75dc = ProductInput(
        name="75 V DC Power Supply",
        intended_use="Industrial DC bus",
        voltage_min_v=75,
        voltage_max_v=75,
        voltage_type="DC",
        target_market="EU",
        role="manufacturer",
    )
    _, obs_75, _, _ = evaluate_legislation(p_75dc, sources, "2026-12-17")
    assert any(o.act_id == "2014/35/EU" and o.applicability == "yes" for o in obs_75)


def test_rohs_large_scale_fixed_installation_exception():
    sources = _build_sources(["2011/65/EU"], include_standards=False)
    product = ProductInput(
        name="400 V Substation Switchboard",
        intended_use="Part of large-scale fixed installation",
        voltage_min_v=400,
        voltage_max_v=400,
        voltage_type="AC",
        target_market="EU",
        role="manufacturer",
        attributes={"large_scale_fixed_installation": True},
    )
    _, obs, _, _ = evaluate_legislation(product, sources, "2026-12-17")
    rohs_obs = [o for o in obs if o.act_id == "2011/65/EU"]
    assert any(o.article == "Article 2(4)(e)" and o.applicability == "no" for o in rohs_obs)


def test_t04_400v_panel_obligations_and_role_difference():
    sources = _build_sources(["2014/35/EU", "2014/30/EU", "2011/65/EU"], include_standards=True)
    mfg = ProductInput(
        name="400 V Industrial Electrical Panel",
        intended_use="Power distribution",
        voltage_min_v=400,
        voltage_max_v=400,
        voltage_type="AC",
        target_market="EU",
        role="manufacturer",
    )
    imp = mfg.model_copy(update={"role": "importer"})

    _, obs_mfg, _, _ = evaluate_legislation(mfg, sources, "2026-12-17")
    _, obs_imp, _, _ = evaluate_legislation(imp, sources, "2026-12-17")

    mfg_keys = {(o.act_id, o.article) for o in obs_mfg if o.applicability == "yes"}
    imp_keys = {(o.act_id, o.article) for o in obs_imp if o.applicability == "yes"}

    assert ("2014/35/EU", "Article 6") in mfg_keys
    assert ("2014/30/EU", "Article 7") in mfg_keys
    assert ("2014/35/EU", "Article 8") in imp_keys
    assert ("2014/30/EU", "Article 9") in imp_keys
    assert all(o.source_id for o in obs_mfg + obs_imp)


def test_t05_paywalled_standard_never_fabricates_clauses():
    sources = _build_sources(["2014/35/EU"], include_standards=True)
    product = ProductInput(
        name="400 V Industrial Electrical Panel",
        intended_use="Switchgear assembly",
        voltage_min_v=400,
        voltage_max_v=400,
        voltage_type="AC",
        target_market="EU",
        role="manufacturer",
        attributes={"requests_harmonised_standards": True},
    )
    _, obs, checklist, limitations = evaluate_legislation(product, sources, "2026-12-17")
    assert any(c.status == "unavailable_standard" and "EN IEC 61439-1" in c.evidence_needed for c in checklist)
    assert all(not o.act_id.startswith("EN ") for o in obs)
    assert any("paywall" in lim.lower() or "61439" in lim for lim in limitations)


def test_evaluator_rejects_unsourced_obligation_and_triggers_retry():
    state = {
        "product": {"name": "400 V Panel", "target_market": "EU", "role": "manufacturer"},
        "as_of": "2026-12-17",
        "scope_assessment": "in_scope",
        "sources": [{"id": "32014L0035", "act_id": "2014/35/EU", "source_type": "legislation"}],
        "obligations": [
            {
                "id": "OB-FAKE",
                "act_id": "2014/35/EU",
                "article": "Article 6",
                "applicability": "yes",
                "rationale": "Test",
                "status": "in_force",
                "effective_date": "2016-04-20",
                "source_id": "FAKE-999",
            }
        ],
        "checklist": [],
        "limitations": [],
        "retry_count": 0,
        "enable_reflection": True,
    }
    update = evaluator_node(state)
    assert update["evaluation"]["passed"] is False
    assert any("FAKE-999" in issue or "source_id" in issue for issue in update["evaluation"]["issues"])
    assert len(update["obligations"]) == 0
