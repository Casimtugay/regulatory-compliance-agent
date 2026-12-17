import pytest
from pydantic import ValidationError

from app.schemas import ProductInput, ResearchRequest
from tools.normalizer import normalize_request


def test_valid_400v_eu_panel_in_scope():
    req = ResearchRequest(
        product=ProductInput(
            name="400 V Industrial Electrical Control Panel",
            intended_use="Power distribution and industrial machine control",
            voltage_min_v=400.0,
            voltage_max_v=400.0,
            voltage_type="AC",
            target_market="EU",
            role="manufacturer",
            as_of="2026-12-17",
        )
    )
    product, missing, scope = normalize_request(req)
    assert scope == "in_scope"
    assert missing == []
    assert product.target_market == "EU"
    assert product.role == "manufacturer"
    assert product.voltage_max_v == 400.0


def test_missing_voltage_and_role_preserved_as_null():
    req = ResearchRequest(
        product=ProductInput(
            name="Industrial Electrical Panel",
            intended_use="Factory automation",
            voltage_min_v=None,
            voltage_max_v=None,
            voltage_type=None,
            target_market="EU",
            role=None,
            as_of="2026-12-17",
        )
    )
    product, missing, scope = normalize_request(req)
    dumped = product.model_dump()
    assert dumped["voltage_min_v"] is None
    assert dumped["voltage_max_v"] is None
    assert dumped["role"] is None
    assert "voltage_range" in missing
    assert "role" in missing
    assert scope == "incomplete"


def test_non_eu_market_marked_out_of_scope():
    req = ResearchRequest(
        product=ProductInput(
            name="400 V Industrial Control Panel",
            intended_use="Factory automation",
            voltage_min_v=400.0,
            voltage_max_v=400.0,
            voltage_type="AC",
            target_market="US",
            role="manufacturer",
            as_of="2026-12-17",
        )
    )
    product, missing, scope = normalize_request(req)
    assert scope == "out_of_scope"
    assert product.target_market == "US"


def test_free_text_question_normalized():
    req = ResearchRequest(
        question="400V AC industrial electrical panel for EU market, manufacturer role, review date 2026-12-17"
    )
    product, missing, scope = normalize_request(req)
    assert scope == "in_scope"
    assert product.voltage_max_v == 400.0
    assert product.voltage_type == "AC"
    assert product.target_market == "EU"
    assert product.role == "manufacturer"
    assert product.as_of == "2026-12-17"


def test_empty_or_whitespace_request_raises_validation_error():
    with pytest.raises(ValidationError):
        ResearchRequest(question="   ", product=None)
    with pytest.raises(ValidationError):
        ResearchRequest(question=None, product=None)
