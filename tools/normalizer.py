"""RC-01 product and jurisdiction normalizer."""

from __future__ import annotations

import re
from datetime import date

from app.schemas import ProductInput, ResearchRequest, ScopeAssessment


EU_ALIASES = {
    "eu",
    "ab",
    "european union",
    "avrupa birliği",
    "avrupa birligi",
    "eea",
}

NON_EU_MARKETS = {
    "us": "US",
    "usa": "US",
    "united states": "US",
    "abd": "US",
    "uk": "UK",
    "united kingdom": "UK",
    "china": "CN",
    "japan": "JP",
    "canada": "CA",
    "turkey": "TR",
    "türkiye": "TR",
    "turkiye": "TR",
}

NON_ELECTRICAL_KEYWORDS = (
    "food",
    "gıda",
    "cosmetic",
    "kozmetik",
    "toy",
    "oyuncak",
    "pharmaceutical",
    "ilaç",
    "textile",
    "tekstil",
    "medical device",
    "tıbbi cihaz",
)


def _extract_from_question(question: str) -> ProductInput:
    """Deterministically extract structured fields from a free-text product query."""
    text = question.strip()
    lower = text.lower()

    # Voltage extraction: e.g. "50-1000 V AC", "400V AC", "400 V", "24V DC"
    v_min: float | None = None
    v_max: float | None = None
    v_type: str | None = None

    range_match = re.search(
        r"(\d+(?:\.\d+)?)\s*[-–to]+\s*(\d+(?:\.\d+)?)\s*(?:v(?:ac/dc|ac|dc)\b|(?:v|volt|volts)\b(?:\s*(ac/dc|ac|dc)\b)?)",
        lower,
    )
    single_match = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:v(ac/dc|ac|dc)\b|(?:v|volt|volts)\b(?:\s*(ac/dc|ac|dc)\b)?)",
        lower,
    )

    if range_match:
        v_min = float(range_match.group(1))
        v_max = float(range_match.group(2))
        matched_str = range_match.group(0)
        if "ac/dc" in matched_str:
            v_type = "AC/DC"
        elif "dc" in matched_str:
            v_type = "DC"
        elif "ac" in matched_str:
            v_type = "AC"
    elif single_match:
        val = float(single_match.group(1))
        v_min = val
        v_max = val
        unit_type = single_match.group(2) or single_match.group(3)
        if unit_type:
            v_type = unit_type.upper()

    if v_type is None and v_max is not None:
        if re.search(r"\bac/dc\b", lower):
            v_type = "AC/DC"
        elif re.search(r"\bdc\b", lower):
            v_type = "DC"
        elif re.search(r"\bac\b", lower) or "three-phase" in lower or "3-phase" in lower or "panel" in lower or "pano" in lower:
            v_type = "AC"

    # Market extraction
    target_market: str | None = None
    for alias in EU_ALIASES:
        if re.search(rf"\b{re.escape(alias)}\b", lower):
            target_market = "EU"
            break
    if target_market is None:
        for alias, code in NON_EU_MARKETS.items():
            if re.search(rf"\b{re.escape(alias)}\b", lower):
                target_market = code
                break

    # Role extraction
    role: str | None = None
    if any(k in lower for k in ("manufacturer", "üretici", "uretici")):
        role = "manufacturer"
    elif any(k in lower for k in ("importer", "ithalatçı", "ithalatci")):
        role = "importer"
    elif any(k in lower for k in ("distributor", "dağıtıcı", "dagitici")):
        role = "distributor"
    elif any(k in lower for k in ("authorized representative", "yetkili temsilci")):
        role = "authorized_representative"

    # Date extraction (YYYY-MM-DD)
    date_match = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
    as_of = date_match.group(1) if date_match else None

    # Special domain attributes
    attributes: dict[str, object] = {}
    if any(k in lower for k in ("machinery", "machine", "makine", "cnc", "conveyor")):
        attributes["is_machinery_related"] = True
    if any(k in lower for k in ("large-scale fixed installation", "large scale fixed installation", "büyük ölçekli sabit")):
        attributes["large_scale_fixed_installation"] = True
    if any(k in lower for k in ("en 61439", "61439-1", "61439-2", "60204-1", "harmonised standard", "standart")):
        attributes["requests_harmonised_standards"] = True

    return ProductInput(
        name=text[:120],
        intended_use=text,
        voltage_min_v=v_min,
        voltage_max_v=v_max,
        voltage_type=v_type,  # type: ignore[arg-type]
        target_market=target_market,
        role=role,  # type: ignore[arg-type]
        as_of=as_of,
        attributes=attributes,
    )


def normalize_request(
    req: ResearchRequest,
) -> tuple[ProductInput, list[str], ScopeAssessment]:
    """Normalize ResearchRequest into ProductInput, preserving missing fields as None."""
    extracted = _extract_from_question(req.question) if req.question else ProductInput()
    base = req.product.model_copy(deep=True) if req.product else ProductInput()

    merged_attrs = {**extracted.attributes, **base.attributes}
    raw_market = base.target_market or extracted.target_market
    normalized_market: str | None = None
    if raw_market:
        m_low = raw_market.strip().lower()
        if m_low in EU_ALIASES:
            normalized_market = "EU"
        elif m_low in NON_EU_MARKETS:
            normalized_market = NON_EU_MARKETS[m_low]
        else:
            normalized_market = raw_market.strip().upper()

    v_min = base.voltage_min_v if base.voltage_min_v is not None else extracted.voltage_min_v
    v_max = base.voltage_max_v if base.voltage_max_v is not None else extracted.voltage_max_v
    if v_min is not None and v_max is None:
        v_max = v_min
    if v_max is not None and v_min is None:
        v_min = v_max

    product = ProductInput(
        name=base.name or extracted.name,
        intended_use=base.intended_use or extracted.intended_use,
        voltage_min_v=v_min,
        voltage_max_v=v_max,
        voltage_type=base.voltage_type or extracted.voltage_type,
        target_market=normalized_market,
        role=base.role or extracted.role,
        as_of=req.as_of or base.as_of or extracted.as_of or date.today().isoformat(),
        attributes=merged_attrs,
    )

    missing: list[str] = []
    if not product.name:
        missing.append("name")
    if not product.intended_use:
        missing.append("intended_use")
    if product.voltage_min_v is None and product.voltage_max_v is None:
        missing.append("voltage_range")
    if product.voltage_type is None:
        missing.append("voltage_type")
    if product.target_market is None:
        missing.append("target_market")
    if product.role is None:
        missing.append("role")

    combined_text = f"{product.name or ''} {product.intended_use or ''}".lower()

    # Scope check: EU market + industrial low-voltage electrical equipment
    if product.target_market is not None and product.target_market != "EU":
        scope: ScopeAssessment = "out_of_scope"
    elif any(kw in combined_text for kw in NON_ELECTRICAL_KEYWORDS):
        scope = "out_of_scope"
    elif product.voltage_max_v is not None and (
        (product.voltage_type == "AC" and product.voltage_max_v > 1000.0)
        or (product.voltage_type == "DC" and product.voltage_max_v > 1500.0)
    ):
        scope = "out_of_scope"
    elif any(f in missing for f in ("voltage_range", "target_market", "role")):
        scope = "incomplete"
    else:
        scope = "in_scope"

    return product, missing, scope
