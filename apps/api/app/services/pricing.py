"""
MTS TenderPro — Pricing Intelligence (Deterministic)
Spec §15-24, §26, §32 — Never LLM arithmetic. All calculations in code.

- VAT-aware (Namibia 15% standard, but configurable & versioned — not hard-coded)
- NEVER invent prices — if no reliable source, return PRICE NOT VERIFIED
- Margin vs Markup correctly distinguished
- Landed cost = purchase + VAT + transport + insurance + handling + ...
- Selling = landed + margin + risk allowance
"""
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

NAMIBIA_DEFAULT_VAT_RATE = Decimal("0.15")  # configurable, versioned via settings/tax_config

def quantize(n: Decimal) -> Decimal:
    return n.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

def calculate_line_total(quantity: Decimal, unit_price: Decimal) -> Decimal:
    """quantity × unit_price = line_total — never trust OCR total"""
    return quantize(quantity * unit_price)

def calculate_vat(amount_excl: Decimal, vat_rate: Decimal = NAMIBIA_DEFAULT_VAT_RATE, vat_inclusive: bool = False) -> dict:
    """
    Returns {excl, vat, incl}
    If vat_inclusive=True, amount_excl is actually inclusive — derive excl.
    """
    if vat_inclusive:
        excl = quantize(amount_excl / (Decimal("1") + vat_rate))
        vat = quantize(amount_excl - excl)
        incl = quantize(amount_excl)
        return {"excl": excl, "vat": vat, "incl": incl}
    else:
        vat = quantize(amount_excl * vat_rate)
        incl = quantize(amount_excl + vat)
        return {"excl": quantize(amount_excl), "vat": vat, "incl": incl}

def calculate_landed_cost(
    purchase_cost: Decimal,
    vat_amount: Decimal = Decimal("0"),
    transport: Decimal = Decimal("0"),
    insurance: Decimal = Decimal("0"),
    handling: Decimal = Decimal("0"),
    other_costs: Decimal = Decimal("0"),
) -> Decimal:
    return quantize(purchase_cost + vat_amount + transport + insurance + handling + other_costs)

def calculate_margin_vs_markup():
    """
    Educational — system clearly distinguishes:
    markup = (selling - cost) / cost
    margin = (selling - cost) / selling
    """
    pass

def price_from_cost_with_margin(cost: Decimal, margin_percent: Decimal) -> Decimal:
    """
    margin_percent e.g. 15 for 15%
    selling = cost / (1 - margin)
    Example §23: Cost 100,000 with 15% margin => 117,647
    """
    if margin_percent >= Decimal("100"):
        raise ValueError("Margin must be < 100%")
    m = margin_percent / Decimal("100")
    selling = cost / (Decimal("1") - m)
    return quantize(selling)

def price_from_cost_with_markup(cost: Decimal, markup_percent: Decimal) -> Decimal:
    """
    markup_percent e.g. 20 for 20%
    selling = cost * (1 + markup)
    """
    m = markup_percent / Decimal("100")
    return quantize(cost * (Decimal("1") + m))

def margin_from_prices(cost: Decimal, selling: Decimal) -> Decimal:
    if selling == 0:
        return Decimal("0")
    return quantize((selling - cost) / selling * Decimal("100"))

def markup_from_prices(cost: Decimal, selling: Decimal) -> Decimal:
    if cost == 0:
        return Decimal("0")
    return quantize((selling - cost) / cost * Decimal("100"))

def pricing_scenarios(cost: Decimal) -> dict:
    """§23 examples: 10%, 15%, 20% margin"""
    return {
        "cost": quantize(cost),
        "margin_10": price_from_cost_with_margin(cost, Decimal("10")),
        "margin_15": price_from_cost_with_margin(cost, Decimal("15")),
        "margin_20": price_from_cost_with_margin(cost, Decimal("20")),
        "markup_10": price_from_cost_with_markup(cost, Decimal("10")),
        "markup_15": price_from_cost_with_markup(cost, Decimal("15")),
        "markup_20": price_from_cost_with_markup(cost, Decimal("20")),
    }

def validate_boq_totals(items: list[dict]) -> dict:
    """
    Recalculate all Quantity × Unit Price, Subtotal, VAT, Grand Total.
    Never trust OCR totals without recalculating (§36).
    items = [{"quantity": Decimal, "unit_price": Decimal, "line_total": Decimal}, ...]
    """
    recalculated = []
    subtotal_excl = Decimal("0")
    for it in items:
        q = Decimal(str(it.get("quantity") or 0))
        p = Decimal(str(it.get("unit_price") or 0))
        expected = calculate_line_total(q, p)
        given = Decimal(str(it.get("line_total") or 0))
        recalculated.append({
            "quantity": q,
            "unit_price": p,
            "expected_total": expected,
            "given_total": given,
            "match": expected == quantize(given),
            "variance": quantize(given - expected)
        })
        subtotal_excl += expected
    subtotal_excl = quantize(subtotal_excl)
    vat_info = calculate_vat(subtotal_excl)
    return {
        "lines": recalculated,
        "subtotal_excl": subtotal_excl,
        "vat": vat_info["vat"],
        "grand_total": vat_info["incl"],
        "discrepancies": [r for r in recalculated if not r["match"]]
    }
