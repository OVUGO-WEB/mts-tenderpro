"""
Logistics & Landed Cost Intelligence — Services (§15 architecture)
Never invent rates — if unavailable, return "Rate unavailable — manual verification required"
Never confuse supplier price with cost to deliver
Supplier Cost → Landed Cost → Risk-Adjusted Cost → Overheads → Margin → VAT → Tender Price
"""
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional, List, Dict
from datetime import datetime
from sqlalchemy.orm import Session
from ..models.logistics import CurrencyRate, LandedCost, RiskReserve
from ..models.tender import BoqItem

def q2(v) -> Decimal:
    return Decimal(str(v)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

# Currency Conversion (§8) — NAD default reporting
DEFAULT_RATES = {
    ("ZAR","NAD"): Decimal("1.00"),  # 1:1 peg, but allow override and risk allowance
    ("USD","NAD"): Decimal("18.50"),
    ("EUR","NAD"): Decimal("19.80"),
    ("GBP","NAD"): Decimal("23.20"),
}

def get_currency_rate(db: Session, base: str, target: str) -> tuple[Optional[Decimal], Optional[str], Optional[datetime]]:
    """Returns (rate, source, timestamp) — never invent, query DB then default, else None"""
    if base == target:
        return Decimal("1"), "1:1", datetime.utcnow()
    # check DB for latest
    rate = db.query(CurrencyRate).filter(CurrencyRate.base_currency==base, CurrencyRate.target_currency==target).order_by(CurrencyRate.timestamp.desc()).first()
    if rate:
        return Decimal(str(rate.rate)), rate.source, rate.timestamp
    # fallback to default table
    key = (base, target)
    if key in DEFAULT_RATES:
        return DEFAULT_RATES[key], "DEFAULT_TABLE (verify)", datetime.utcnow()
    # reverse
    rev = (target, base)
    if rev in DEFAULT_RATES and DEFAULT_RATES[rev] != 0:
        return (Decimal("1") / DEFAULT_RATES[rev]).quantize(Decimal("0.000001")), "DEFAULT_TABLE inverse", datetime.utcnow()
    return None, None, None

def convert_currency(db: Session, amount: Decimal, base: str, target: str = "NAD") -> Dict:
    rate, source, ts = get_currency_rate(db, base, target)
    if rate is None:
        return {"converted": None, "rate": None, "source": None, "error": "Rate unavailable — manual verification required"}
    converted = (amount * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    # currency risk allowance 2-3% suggested (§8)
    risk_allowance = (converted * Decimal("0.03")).quantize(Decimal("0.01")) if base != target else Decimal("0")
    return {"converted": converted, "rate": rate, "source": source, "timestamp": ts, "risk_allowance": risk_allowance, "target": target}

# Fuel Calculator (§5)
def calculate_fuel_cost(
    distance_one_way_km: Decimal,
    consumption_km_l: Decimal,
    fuel_price_per_l: Decimal,
    round_trip: bool = True,
    detour_percent: Decimal = Decimal("0"),
    idle_extra_l: Decimal = Decimal("0"),
) -> Dict:
    if consumption_km_l == 0:
        return {"cost": None, "error": "Consumption cannot be 0"}
    distance = distance_one_way_km * (Decimal("2") if round_trip else Decimal("1"))
    # detour
    distance = distance * (Decimal("1") + detour_percent / Decimal("100"))
    litres = (distance / consumption_km_l) + idle_extra_l
    cost = (litres * fuel_price_per_l).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return {"distance_km": distance, "litres": litres.quantize(Decimal("0.01")), "cost": cost, "method": "Round-trip distance ÷ km/L × fuel price + detour/idle"}

# Transport Calculator (§4)
def calculate_transport(
    mode: str,  # own, hired, courier, freight
    distance_km: Optional[Decimal] = None,
    vehicle_consumption: Optional[Decimal] = None,
    fuel_price: Optional[Decimal] = None,
    hired_quote: Optional[Decimal] = None,
    weight_kg: Optional[Decimal] = None,
    courier_rate_per_kg: Optional[Decimal] = None,
) -> Dict:
    if mode == "own" and distance_km and vehicle_consumption and fuel_price:
        return calculate_fuel_cost(distance_km, vehicle_consumption, fuel_price, round_trip=True)
    if mode == "hired" and hired_quote is not None:
        return {"cost": q2(hired_quote), "method": "Hired transport supplier quote"}
    if mode == "courier" and weight_kg and courier_rate_per_kg:
        cost = (weight_kg * courier_rate_per_kg).quantize(Decimal("0.01"))
        return {"cost": cost, "method": "Courier weight × rate"}
    if mode == "freight" and hired_quote is not None:
        return {"cost": q2(hired_quote), "method": "Freight quote"}
    return {"cost": Decimal("0"), "method": "No transport cost — verify", "warning": "Incomplete transport inputs — manual verification required"}

# Accommodation & Trip Costs (§6)
def calculate_accommodation(
    employees: int,
    nights: int,
    rate_per_night: Decimal,
    meals_per_day: Decimal = Decimal("0"),
    daily_allowance: Decimal = Decimal("0"),
    local_transport: Decimal = Decimal("0"),
) -> Dict:
    accommodation = (Decimal(employees * nights) * rate_per_night).quantize(Decimal("0.01"))
    meals = (Decimal(employees * nights) * meals_per_day).quantize(Decimal("0.01"))
    allowance = (Decimal(employees * nights) * daily_allowance).quantize(Decimal("0.01"))
    total = accommodation + meals + allowance + local_transport
    return {"accommodation": accommodation, "meals": meals, "allowance": allowance, "local_transport": local_transport, "total": q2(total)}

# Import/Border Cost Engine (§7) — configurable, never invent
def calculate_import_cost(
    base_cost: Decimal,
    components: List[Dict]  # each: {name, type: fixed/percentage, amount/percent, source, confidence}
) -> Dict:
    total = Decimal("0")
    breakdown = []
    for c in components:
        if c.get("type") == "fixed":
            amt = q2(c.get("amount", 0))
            breakdown.append({"name": c["name"], "amount": amt, "source": c.get("source"), "method": "fixed", "confidence": c.get("confidence")})
            total += amt
        elif c.get("type") == "percentage":
            pct = Decimal(str(c.get("percent", 0)))
            amt = (base_cost * pct / Decimal("100")).quantize(Decimal("0.01"))
            breakdown.append({"name": c["name"], "amount": amt, "percent": pct, "source": c.get("source"), "method": "percentage", "confidence": c.get("confidence")})
            total += amt
        else:
            breakdown.append({"name": c["name"], "amount": None, "error": "Rate unavailable — manual verification required", "source": c.get("source")})
    return {"breakdown": breakdown, "total": q2(total)}

# Landed Cost (§1, §2) — core
def calculate_landed_cost(
    base_supplier_cost: Decimal,
    transport: Decimal = Decimal("0"),
    fuel: Decimal = Decimal("0"),
    border: Decimal = Decimal("0"),
    import_cost: Decimal = Decimal("0"),
    handling: Decimal = Decimal("0"),
    accommodation: Decimal = Decimal("0"),
    insurance: Decimal = Decimal("0"),
    other: Decimal = Decimal("0"),
    risk_reserve: Decimal = Decimal("0"),
) -> Dict:
    # per spec example: 100k +18k+7.5k+4.5k+6k+3k+2.5k+1.5k+5k =148k
    components = {
        "base": q2(base_supplier_cost),
        "transport": q2(transport),
        "fuel": q2(fuel),
        "border": q2(border),
        "import": q2(import_cost),
        "handling": q2(handling),
        "accommodation": q2(accommodation),
        "insurance": q2(insurance),
        "other": q2(other),
        "risk_reserve": q2(risk_reserve),
    }
    true_landed = sum(components.values(), Decimal("0"))
    # overhead + margin + VAT handled in pricing, but show landed
    return {"components": components, "true_landed_cost": q2(true_landed), "formula": "Base + Transport+Fuel+Border+Import+Handling+Accommodation+Insurance+Other+Risk"}

# Risk Reserve (§9)
def calculate_risk_reserve(
    landed_cost: Decimal,
    reserves: List[Dict]  # each: {name, type, percent/fixed, base_cost?}
) -> Dict:
    total = Decimal("0")
    breakdown = []
    for r in reserves:
        if r["type"] == "percentage":
            base = q2(r.get("base_cost") or landed_cost)
            pct = Decimal(str(r["percent"]))
            amt = (base * pct / Decimal("100")).quantize(Decimal("0.01"))
            breakdown.append({"name": r["name"], "percent": pct, "base": base, "amount": amt})
            total += amt
        elif r["type"] == "fixed":
            amt = q2(r["amount"])
            breakdown.append({"name": r["name"], "amount": amt})
            total += amt
        elif r["type"] == "weighted":
            # risk-weighted: percent * weight
            pct = Decimal(str(r["percent"]))
            weight = Decimal(str(r.get("weight", 1)))
            amt = (landed_cost * pct / Decimal("100") * weight).quantize(Decimal("0.01"))
            breakdown.append({"name": r["name"], "percent": pct, "weight": weight, "amount": amt})
            total += amt
    total_percent = (total / landed_cost * Decimal("100")).quantize(Decimal("0.01")) if landed_cost else Decimal("0")
    risk_adjusted = (landed_cost + total).quantize(Decimal("0.01"))
    return {"breakdown": breakdown, "total_reserve": q2(total), "total_percent": total_percent, "risk_adjusted_cost": risk_adjusted}

# Logistics Risk Score (§10)
def calculate_logistics_risk(
    cross_border_dependency: bool,
    supplier_concentration_percent: Decimal,  # 0-100
    currency_exposure_percent: Decimal,
    lead_time_days: Optional[int],
    distance_km: Optional[Decimal],
    limited_alternatives: bool = False,
    logistics_cost_ratio: Optional[Decimal] = None,  # logistics / tender value
    import_charges_uncertain: bool = False,
    deadline_days_contingency: Optional[int] = None,
) -> Dict:
    score = 0
    reasons = []
    if cross_border_dependency:
        score += 25
        reasons.append("Cross-border dependency")
    if supplier_concentration_percent and supplier_concentration_percent > 60:
        score += 20
        reasons.append(f"Supplier concentration {supplier_concentration_percent}%")
    if currency_exposure_percent and currency_exposure_percent > 50:
        score += 15
        reasons.append(f"Currency exposure {currency_exposure_percent}%")
    if lead_time_days and lead_time_days > 14:
        score += 10
        reasons.append(f"Long lead time {lead_time_days}d")
    if distance_km and distance_km > 800:
        score += 10
        reasons.append(f"Long distance {distance_km}km")
    if limited_alternatives:
        score += 10
        reasons.append("Limited supplier alternatives")
    if logistics_cost_ratio and logistics_cost_ratio > Decimal("30"):
        score += 10
        reasons.append(f"High logistics cost {logistics_cost_ratio}% of tender value")
    if import_charges_uncertain:
        score += 15
        reasons.append("Uncertain import charges")
    if deadline_days_contingency is not None and deadline_days_contingency < 7:
        score += 20
        reasons.append(f"Tight deadline contingency {deadline_days_contingency}d")

    # clamp 0-100
    score = min(score, 100)
    if score >= 75:
        level = "CRITICAL"
    elif score >= 50:
        level = "HIGH"
    elif score >= 25:
        level = "MEDIUM"
    else:
        level = "LOW"

    return {"score": score, "level": level, "reasons": reasons, "formula": "Weighted factors — cross-border 25, concentration 20, currency 15, lead 10, distance 10, alternatives 10, cost ratio 10, import 15, deadline 20"}

# Supplier Dependency Analysis (§11)
def analyze_dependency(
    local_cost: Decimal,
    sa_cost: Decimal,
    supplier_concentration: Decimal,
    currency_exposure: Decimal,
    cross_border_exposure: Decimal,
) -> Dict:
    total = local_cost + sa_cost
    if total == 0:
        return {"local_percent": 0, "sa_percent": 0, "concentration": supplier_concentration, "currency_exposure": currency_exposure, "cross_border": cross_border_exposure}
    local_pct = (local_cost / total * Decimal("100")).quantize(Decimal("0.01"))
    sa_pct = (sa_cost / total * Decimal("100")).quantize(Decimal("0.01"))
    # recommendation
    if sa_pct > 60:
        rec = "BID WITH LOGISTICS CONDITIONS — high SA dependence"
    elif sa_pct > 40:
        rec = "BID WITH CONDITIONS — moderate cross-border"
    else:
        rec = "BID — low dependency"
    return {
        "local_sourcing_percent": local_pct,
        "sa_percent": sa_pct,
        "supplier_concentration": supplier_concentration,
        "currency_exposure": currency_exposure,
        "cross_border_exposure": cross_border_exposure,
        "recommendation": rec,
        "bars": {
            "concentration": f"{supplier_concentration}%",
            "currency": f"{currency_exposure}%",
            "cross_border": f"{cross_border_exposure}%"
        }
    }

# Scenario Analysis (§12) — true landed cost optimisation
def compare_scenarios(scenarios: List[Dict]) -> Dict:
    # each scenario: {name, supplier_cost, transport, import_cost, risk_level, currency, landed_cost?}
    # if landed_cost not provided, sum
    for s in scenarios:
        if "landed_cost" not in s:
            s["landed_cost"] = sum([Decimal(str(s.get("supplier_cost",0))), Decimal(str(s.get("transport",0))), Decimal(str(s.get("import_cost",0))), Decimal(str(s.get("fuel",0))), Decimal(str(s.get("other",0)))])
    # recommend lowest landed cost, but consider risk
    # penalize HIGH/CRITICAL risk with 5/10% premium for conservative decision
    for s in scenarios:
        landed = Decimal(str(s["landed_cost"]))
        risk = s.get("risk_level", "LOW")
        if risk == "HIGH":
            s["risk_adjusted"] = (landed * Decimal("1.05")).quantize(Decimal("0.01"))
        elif risk == "CRITICAL":
            s["risk_adjusted"] = (landed * Decimal("1.10")).quantize(Decimal("0.01"))
        else:
            s["risk_adjusted"] = landed
    recommended = min(scenarios, key=lambda x: x["risk_adjusted"])
    recommended["recommended"] = True
    return {"scenarios": scenarios, "recommended": recommended, "rule": "Optimise for true landed cost, not cheapest catalogue price — risk-adjusted"}

# Full Tender Pricing Chain (§15)
def tender_price_chain(
    landed_cost: Decimal,
    overhead_percent: Decimal = Decimal("0"),
    target_margin_percent: Decimal = Decimal("15"),
    vat_percent: Decimal = Decimal("15"),
) -> Dict:
    overhead = (landed_cost * overhead_percent / Decimal("100")).quantize(Decimal("0.01")) if overhead_percent else Decimal("0")
    cost_with_overhead = (landed_cost + overhead).quantize(Decimal("0.01"))
    # margin: selling = cost / (1 - margin)
    if target_margin_percent >= Decimal("100"):
        raise ValueError("Margin <100")
    selling_excl_vat = (cost_with_overhead / (Decimal("1") - target_margin_percent / Decimal("100"))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    vat = (selling_excl_vat * vat_percent / Decimal("100")).quantize(Decimal("0.01"))
    selling_incl_vat = (selling_excl_vat + vat).quantize(Decimal("0.01"))
    return {
        "landed_cost": landed_cost,
        "overhead": overhead,
        "cost_with_overhead": cost_with_overhead,
        "target_margin_percent": target_margin_percent,
        "selling_excl_vat": selling_excl_vat,
        "vat_percent": vat_percent,
        "vat": vat,
        "selling_incl_vat": selling_incl_vat,
        "chain": "Supplier Cost → Landed Cost → Risk-Adjusted → Overheads → Margin → VAT → Tender Price (§15)"
    }


def seed_currency_rates(db: Session) -> int:
    """Seed DB with default rates so they can be updated via API. Returns count added."""
    from datetime import datetime
    count = 0
    for (base, target), rate in DEFAULT_RATES.items():
        existing = db.query(CurrencyRate).filter(
            CurrencyRate.base_currency == base,
            CurrencyRate.target_currency == target,
        ).first()
        if not existing:
            db.add(CurrencyRate(
                base_currency=base,
                target_currency=target,
                rate=rate,
                source="seed_default",
                timestamp=datetime.utcnow(),
            ))
            count += 1
    if count:
        db.commit()
    return count
