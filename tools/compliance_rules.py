"""Deterministic EU regulatory compliance rule engine (RC-03, RC-04, RC-05)."""

from __future__ import annotations

from datetime import date
from typing import Any

from app.schemas import ChecklistItem, Finding, LegislationStatus, Obligation, ProductInput


def _compute_legislation_status(
    effective_date: str | None,
    repeal_date: str | None,
    as_of: str,
) -> LegislationStatus:
    check = date.fromisoformat(as_of)
    eff = date.fromisoformat(effective_date) if effective_date else None
    rep = date.fromisoformat(repeal_date) if repeal_date else None
    if rep and check >= rep:
        return "repealed"
    if eff and check < eff:
        return "future"
    if eff and check >= eff:
        return "in_force"
    return "unknown"


def _in_lvd_voltage_range(product: ProductInput) -> str:
    """Return 'yes', 'no', or 'uncertain' for Directive 2014/35/EU voltage bounds."""
    v_min = product.voltage_min_v
    v_max = product.voltage_max_v
    v_type = product.voltage_type
    if v_min is None and v_max is None:
        return "uncertain"
    lo = v_min if v_min is not None else v_max
    hi = v_max if v_max is not None else v_min
    assert lo is not None and hi is not None

    if v_type is None:
        return "uncertain"
    if v_type == "AC":
        return "yes" if (hi >= 50.0 and lo <= 1000.0) else "no"
    if v_type == "DC":
        return "yes" if (hi >= 75.0 and lo <= 1500.0) else "no"
    # AC/DC: applicable if overlaps either band
    in_ac = hi >= 50.0 and lo <= 1000.0
    in_dc = hi >= 75.0 and lo <= 1500.0
    return "yes" if (in_ac or in_dc) else "no"


def evaluate_legislation(
    product: ProductInput,
    sources: list[dict[str, Any]],
    as_of: str,
) -> tuple[list[Finding], list[Obligation], list[ChecklistItem], list[str]]:
    """Deterministically derive findings, article-level obligations, checklist, and limitations."""
    findings: list[Finding] = []
    obligations: list[Obligation] = []
    checklist: list[ChecklistItem] = []
    limitations: list[str] = []

    ob_counter = 1
    f_counter = 1

    def next_ob_id() -> str:
        nonlocal ob_counter
        val = f"OB-{ob_counter:03d}"
        ob_counter += 1
        return val

    def next_f_id() -> str:
        nonlocal f_counter
        val = f"F-{f_counter:03d}"
        f_counter += 1
        return val

    # Out-of-scope market guard
    if product.target_market is not None and product.target_market != "EU":
        findings.append(
            Finding(
                id=next_f_id(),
                category="scope",
                summary=f"Target market '{product.target_market}' is outside EU scope (v1 covers EU only).",
                verdict="out_of_scope",
                source_ids=[],
                rule_trace="RC-01: target_market != 'EU'",
            )
        )
        limitations.append(
            f"Product target market is '{product.target_market}'; EU regulatory obligations are not evaluated as applicable."
        )
        return findings, obligations, checklist, limitations

    role = product.role
    missing_role = role is None
    unsupported_role = role in ("distributor", "authorized_representative")
    missing_voltage = product.voltage_min_v is None and product.voltage_max_v is None
    conditional_input = missing_role or unsupported_role or missing_voltage

    if missing_role:
        limitations.append("Economic operator role is missing (null); role-specific obligations are conditional/uncertain.")
    elif unsupported_role:
        limitations.append(
            f"Role '{role}' is outside v1 primary manufacturer/importer article mapping; obligations are marked conditional/uncertain and manufacturer-only duties are not assigned."
        )
    if missing_voltage:
        limitations.append("Voltage rating is missing (null); electrical compliance obligations are conditional/uncertain.")

    legislation_sources = [s for s in sources if s.get("source_type") == "legislation"]
    standard_sources = [s for s in sources if s.get("source_type") == "harmonised_standard"]

    applicable_act_ids: set[str] = set()

    for src in legislation_sources:
        act_id = src.get("act_id", "")
        src_id = src["id"]
        eff_date = src.get("effective_date")
        rep_date = src.get("repeal_date")
        superseded_by = src.get("superseded_by")
        leg_status = _compute_legislation_status(eff_date, rep_date, as_of)

        # Handle repealed or not-yet-in-force legislation strictly (RC-03)
        if leg_status == "repealed":
            ob_id = next_ob_id()
            obligations.append(
                Obligation(
                    id=ob_id,
                    act_id=act_id,
                    article="Article 1",
                    applicability="no",
                    rationale=(
                        f"{act_id} was repealed on {rep_date} and superseded by {superseded_by}; "
                        f"not in force on {as_of}."
                    ),
                    status="repealed",
                    effective_date=eff_date,
                    source_id=src_id,
                )
            )
            findings.append(
                Finding(
                    id=next_f_id(),
                    category="effective_date",
                    summary=f"{act_id} is repealed as of {rep_date} (superseded by {superseded_by}).",
                    verdict="not_applicable_repealed",
                    source_ids=[src_id],
                    rule_trace=f"RC-03: as_of({as_of}) >= repeal_date({rep_date})",
                )
            )
            continue

        if leg_status == "future":
            ob_id = next_ob_id()
            obligations.append(
                Obligation(
                    id=ob_id,
                    act_id=act_id,
                    article="Article 54",
                    applicability="no",
                    rationale=f"{act_id} does not enter into application until {eff_date} (after as_of={as_of}).",
                    status="future",
                    effective_date=eff_date,
                    source_id=src_id,
                )
            )
            findings.append(
                Finding(
                    id=next_f_id(),
                    category="effective_date",
                    summary=f"{act_id} is not yet applicable on {as_of} (application date: {eff_date}).",
                    verdict="not_yet_applicable",
                    source_ids=[src_id],
                    rule_trace=f"RC-03: as_of({as_of}) < effective_date({eff_date})",
                )
            )
            continue

        # --- LVD 2014/35/EU ---
        if act_id == "2014/35/EU":
            lvd_app = _in_lvd_voltage_range(product)
            if lvd_app == "no":
                obligations.append(
                    Obligation(
                        id=next_ob_id(),
                        act_id=act_id,
                        article="Article 1",
                        applicability="no",
                        rationale=(
                            f"Voltage ({product.voltage_min_v}-{product.voltage_max_v} V {product.voltage_type}) "
                            "is outside LVD thresholds (50-1000 V AC / 75-1500 V DC)."
                        ),
                        status=leg_status,
                        effective_date=eff_date,
                        source_id=src_id,
                    )
                )
                continue

            eff_app = "uncertain" if (lvd_app == "uncertain" or conditional_input) else "yes"
            if eff_app == "yes":
                applicable_act_ids.add(act_id)
            else:
                limitations.append("LVD applicability is conditional due to missing voltage rating or operator role.")

            role_article = "Article 8" if role == "importer" else "Article 6"
            role_label = role or "manufacturer/importer (unspecified)"
            ob_id = next_ob_id()
            obligations.append(
                Obligation(
                    id=ob_id,
                    act_id=act_id,
                    article=role_article,
                    applicability=eff_app,
                    rationale=(
                        f"LVD {role_article} obligations for {role_label}: safety objectives (Annex I), "
                        "technical documentation (Annex III), conformity assessment, EU DoC, and CE marking."
                    ),
                    status=leg_status,
                    effective_date=eff_date,
                    source_id=src_id,
                )
            )
            checklist.append(
                ChecklistItem(
                    obligation_id=ob_id,
                    evidence_needed=(
                        "LVD Technical Documentation (Annex III), electrical safety test report, "
                        "EU Declaration of Conformity (Article 15 / Annex IV), and CE marking (Article 16)."
                    ),
                    status="required" if eff_app == "yes" else "conditional",
                )
            )
            if role in (None, "manufacturer"):
                ob_doc = next_ob_id()
                obligations.append(
                    Obligation(
                        id=ob_doc,
                        act_id=act_id,
                        article="Article 15",
                        applicability=eff_app,
                        rationale="Draw up EU Declaration of Conformity following Annex IV model structure.",
                        status=leg_status,
                        effective_date=eff_date,
                        source_id=src_id,
                    )
                )
                checklist.append(
                    ChecklistItem(
                        obligation_id=ob_doc,
                        evidence_needed="Signed EU Declaration of Conformity (2014/35/EU Annex IV) retained for 10 years.",
                        status="required" if eff_app == "yes" else "conditional",
                    )
                )

        # --- EMC 2014/30/EU ---
        elif act_id == "2014/30/EU":
            eff_app = "uncertain" if conditional_input else "yes"
            if eff_app == "yes":
                applicable_act_ids.add(act_id)
            role_article = "Article 9" if role == "importer" else "Article 7"
            ob_id = next_ob_id()
            obligations.append(
                Obligation(
                    id=ob_id,
                    act_id=act_id,
                    article=role_article,
                    applicability=eff_app,
                    rationale=(
                        f"EMC {role_article} obligations for {role or 'unspecified role'}: "
                        "essential electromagnetic compatibility requirements (Annex I), technical documentation, EU DoC, CE marking."
                    ),
                    status=leg_status,
                    effective_date=eff_date,
                    source_id=src_id,
                )
            )
            checklist.append(
                ChecklistItem(
                    obligation_id=ob_id,
                    evidence_needed="EMC assessment / test report (Annex II/III) and EU DoC coverage for 2014/30/EU.",
                    status="required" if eff_app == "yes" else "conditional",
                )
            )

        # --- RoHS 2 2011/65/EU ---
        elif act_id == "2011/65/EU":
            if product.attributes.get("large_scale_fixed_installation"):
                obligations.append(
                    Obligation(
                        id=next_ob_id(),
                        act_id=act_id,
                        article="Article 2(4)(e)",
                        applicability="no",
                        rationale="Excluded under RoHS 2 Article 2(4)(e) as a large-scale fixed installation.",
                        status=leg_status,
                        effective_date=eff_date,
                        source_id=src_id,
                    )
                )
                findings.append(
                    Finding(
                        id=next_f_id(),
                        category="exception",
                        summary="RoHS 2 (2011/65/EU) large-scale fixed installation exclusion applies (Article 2(4)(e)).",
                        verdict="excluded",
                        source_ids=[src_id],
                        rule_trace="RC-03: attributes.large_scale_fixed_installation == True",
                    )
                )
                continue

            eff_app = "uncertain" if conditional_input else "yes"
            if eff_app == "yes":
                applicable_act_ids.add(act_id)
            role_article = "Article 9" if role == "importer" else "Article 7"
            ob_id = next_ob_id()
            obligations.append(
                Obligation(
                    id=ob_id,
                    act_id=act_id,
                    article=role_article,
                    applicability=eff_app,
                    rationale=(
                        f"RoHS 2 {role_article} obligations (including Annex II amended by (EU) 2015/863): "
                        "restricted substance compliance (Article 4), Module A technical documentation, EU DoC, CE marking."
                    ),
                    status=leg_status,
                    effective_date=eff_date,
                    source_id=src_id,
                )
            )
            checklist.append(
                ChecklistItem(
                    obligation_id=ob_id,
                    evidence_needed="RoHS material declarations / EN IEC 63000 technical documentation and EU DoC coverage.",
                    status="required" if eff_app == "yes" else "conditional",
                )
            )

        # --- Machinery 2006/42/EC or (EU) 2023/1230 ---
        elif act_id in ("2006/42/EC", "(EU) 2023/1230"):
            is_machinery = bool(product.attributes.get("is_machinery_related"))
            if not is_machinery:
                obligations.append(
                    Obligation(
                        id=next_ob_id(),
                        act_id=act_id,
                        article="Article 1(2)(k)" if act_id == "2006/42/EC" else "Article 2",
                        applicability="no",
                        rationale=(
                            f"Standalone low-voltage switchgear/controlgear panel is excluded from {act_id} "
                            "unless placed on the market as machinery or a safety component."
                        ),
                        status=leg_status,
                        effective_date=eff_date,
                        source_id=src_id,
                    )
                )
                continue

            eff_app = "uncertain" if (conditional_input or role != "manufacturer") else "yes"
            if eff_app == "yes":
                applicable_act_ids.add(act_id)
            art = "Article 5" if act_id == "2006/42/EC" else "Article 10"
            ob_id = next_ob_id()
            obligations.append(
                Obligation(
                    id=ob_id,
                    act_id=act_id,
                    article=art,
                    applicability=eff_app,
                    rationale=f"{act_id} {art} manufacturer obligations for machinery / machine electrical control.",
                    status=leg_status,
                    effective_date=eff_date,
                    source_id=src_id,
                )
            )
            checklist.append(
                ChecklistItem(
                    obligation_id=ob_id,
                    evidence_needed=f"Machinery risk assessment, technical file, instructions, and DoC under {act_id}.",
                    status="required" if eff_app == "yes" else "conditional",
                )
            )

    # Voluntary harmonised standards: kept strictly separate from binding legislation (RC-04 / RC-05)
    for st in standard_sources:
        linked_act = st.get("act_id", "")
        if linked_act and linked_act not in applicable_act_ids and not product.attributes.get("requests_harmonised_standards"):
            continue
        st_id = st["id"]
        access = st.get("access_status", "paywalled_reference_only")
        findings.append(
            Finding(
                id=next_f_id(),
                category="harmonised_standard",
                summary=(
                    f"Voluntary harmonised standard reference {st_id} ({st.get('title', '')}) "
                    f"under {linked_act}; access_status={access}. Full clauses are not fabricated."
                ),
                verdict="voluntary_reference_only",
                source_ids=[st_id],
                rule_trace="RC-04/RC-05: separate voluntary harmonised standard; no fabricated clauses",
            )
        )
        checklist.append(
            ChecklistItem(
                obligation_id=f"STD-{st_id}",
                evidence_needed=(
                    f"Voluntary harmonised standard {st_id} (linked to {linked_act}): "
                    "official text is paywalled (access_status=paywalled_reference_only); obtain official copy for clause-level testing."
                ),
                status="unavailable_standard",
            )
        )
        if access == "paywalled_reference_only":
            limitations.append(
                f"Standard {st_id} full text is paywalled; only official EC reference and access status are reported (no clause text fabricated)."
            )

    return findings, obligations, checklist, limitations
