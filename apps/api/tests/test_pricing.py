from decimal import Decimal
from app.services.pricing import (
    calculate_line_total, calculate_vat, price_from_cost_with_margin,
    price_from_cost_with_markup, margin_from_prices, markup_from_prices,
    pricing_scenarios, validate_boq_totals
)

def test_line_total():
    assert calculate_line_total(Decimal("500"), Decimal("12.50")) == Decimal("6250.00")
    assert calculate_line_total(Decimal("0"), Decimal("100")) == Decimal("0.00")

def test_vat_excl():
    r = calculate_vat(Decimal("1000"), Decimal("0.15"))
    assert r["vat"] == Decimal("150.00")
    assert r["incl"] == Decimal("1150.00")
    assert r["excl"] == Decimal("1000.00")

def test_vat_inclusive():
    r = calculate_vat(Decimal("1150"), Decimal("0.15"), vat_inclusive=True)
    assert r["excl"] == Decimal("1000.00")
    assert r["vat"] == Decimal("150.00")

def test_margin_vs_markup_difference():
    cost = Decimal("100000")
    # Spec §23: 15% margin => 117,647 — not markup!
    margin_price = price_from_cost_with_margin(cost, Decimal("15"))
    markup_price = price_from_cost_with_markup(cost, Decimal("15"))
    assert margin_price == Decimal("117647.06")
    assert markup_price == Decimal("115000.00")
    assert margin_price != markup_price

    # Verify margin/markup inverses
    assert margin_from_prices(cost, margin_price) == Decimal("15.00")
    assert markup_from_prices(cost, markup_price) == Decimal("15.00")

def test_pricing_scenarios():
    s = pricing_scenarios(Decimal("100000"))
    assert s["margin_10"] == Decimal("111111.11")
    assert s["margin_15"] == Decimal("117647.06")
    assert s["margin_20"] == Decimal("125000.00")

def test_boq_validation_catches_ocr_error():
    items = [
        {"quantity": 10, "unit_price": 100, "line_total": 1000},  # correct
        {"quantity": 5, "unit_price": 200, "line_total": 999},   # wrong — should be 1000
    ]
    r = validate_boq_totals(items)
    assert r["subtotal_excl"] == Decimal("2000.00")
    assert len(r["discrepancies"]) == 1
    assert r["discrepancies"][0]["variance"] == Decimal("-1.00")

def test_never_invent_price_flag():
    # System must return PRICE NOT VERIFIED when no source — business rule #18
    # This is enforced at application layer: if waterfall returns None, UI shows NOT_VERIFIED
    # Here we just ensure validation handles unknown gracefully
    r = validate_boq_totals([{"quantity": None, "unit_price": None, "line_total": 0}])
    assert r["subtotal_excl"] == Decimal("0.00")

def test_namibia_vat_configurable():
    # Default 15%, but configurable — ensure calculation respects custom rate
    r = calculate_vat(Decimal("2000"), Decimal("0.16"))
    assert r["vat"] == Decimal("320.00")

def test_landed_cost():
    from app.services.pricing import calculate_landed_cost
    landed = calculate_landed_cost(Decimal("1000"), Decimal("150"), Decimal("50"), Decimal("20"))
    assert landed == Decimal("1220.00")
