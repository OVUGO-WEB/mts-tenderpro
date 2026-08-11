from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from ..core.enterprise_security import escape_like
from decimal import Decimal
from pydantic import BaseModel
import uuid
from datetime import datetime
from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.logistics import LogisticsRoute, VehicleProfile, CurrencyRate, LandedCost, RiskReserve, LogisticsScenario
from ..models.tender import Tender, BoqItem
from ..services.logistics import (
    q2, convert_currency, calculate_fuel_cost, calculate_transport, calculate_accommodation,
    calculate_import_cost, calculate_landed_cost, calculate_risk_reserve, calculate_logistics_risk,
    analyze_dependency, compare_scenarios, tender_price_chain, get_currency_rate
)
from ..services.audit import log_audit

router = APIRouter(prefix="/api/v1/logistics", tags=["logistics"])

# --- Currency ---
class CurrencyConvertReq(BaseModel):
    amount: float
    base: str
    target: str = "NAD"

class CurrencyRateReq(BaseModel):
    base_currency: str
    target_currency: str
    rate: float
    source: Optional[str] = None

@router.post("/currency/convert")
def currency_convert(req: CurrencyConvertReq, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    result = convert_currency(db, Decimal(str(req.amount)), req.base, req.target)
    return result

@router.get("/currency/rates")
def list_rates(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rates = db.query(CurrencyRate).order_by(CurrencyRate.timestamp.desc()).limit(20).all()
    return {"items": [{"id": str(r.id), "base": r.base_currency, "target": r.target_currency, "rate": float(r.rate), "source": r.source, "timestamp": r.timestamp} for r in rates]}

@router.post("/currency/rates", status_code=201)
def create_rate(req: CurrencyRateReq, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    r = CurrencyRate(base_currency=req.base_currency, target_currency=req.target_currency, rate=req.rate, source=req.source, is_manual_override=True)
    db.add(r); db.commit(); db.refresh(r)
    log_audit(db, user.id, "CURRENCY_RATE_CREATED", "currency_rates", str(r.id), None, f"{req.base_currency}->{req.target_currency} {req.rate}")
    return {"id": str(r.id), "rate": float(r.rate)}

# --- Routes ---
class RouteCreate(BaseModel):
    name: str
    origin_country: str
    origin_city: str
    origin_address: Optional[str] = None
    destination_country: str
    destination_city: str
    destination_address: Optional[str] = None
    distance_km: Optional[float] = None
    border_crossing: Optional[str] = None
    transport_mode: str = "road"
    lead_time_days: Optional[int] = None

@router.get("/routes")
def list_routes(q: Optional[str] = Query(None), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    query = db.query(LogisticsRoute).filter(LogisticsRoute.owner_id == user.id, LogisticsRoute.is_active == True)
    if q:
        query = query.filter(LogisticsRoute.name.ilike(f"%{escape_like(q)}%"))
    routes = query.order_by(LogisticsRoute.created_at.desc()).all()
    return {"items": [{"id": str(r.id), "name": r.name, "origin": f"{r.origin_city}, {r.origin_country}", "destination": f"{r.destination_city}, {r.destination_country}", "distance_km": float(r.distance_km) if r.distance_km else None, "border": r.border_crossing, "mode": r.transport_mode, "lead_time_days": r.lead_time_days} for r in routes]}

@router.post("/routes", status_code=201)
def create_route(req: RouteCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    r = LogisticsRoute(owner_id=user.id, **req.model_dump())
    db.add(r); db.commit(); db.refresh(r)
    log_audit(db, user.id, "ROUTE_CREATED", "logistics_routes", str(r.id), None, req.name)
    return {"id": str(r.id), "name": r.name}

@router.get("/routes/presets")
def route_presets():
    # Helpful presets, not hard-coded engine — configurable
    return {"presets": [
        {"name": "Johannesburg → Windhoek", "origin_country": "ZA", "origin_city": "Johannesburg", "destination_country": "NA", "destination_city": "Windhoek", "distance_km": 1500, "border_crossing": "Noordoewer / Vioolsdrif", "transport_mode": "road", "lead_time_days": 3},
        {"name": "Pretoria → Windhoek", "origin_country": "ZA", "origin_city": "Pretoria", "destination_country": "NA", "destination_city": "Windhoek", "distance_km": 1200, "border_crossing": "Noordoewer", "transport_mode": "road", "lead_time_days": 2},
        {"name": "Cape Town → Windhoek", "origin_country": "ZA", "origin_city": "Cape Town", "destination_country": "NA", "destination_city": "Windhoek", "distance_km": 1800, "border_crossing": "Noordoewer", "transport_mode": "road", "lead_time_days": 4},
        {"name": "Upington → Windhoek", "origin_country": "ZA", "origin_city": "Upington", "destination_country": "NA", "destination_city": "Windhoek", "distance_km": 900, "border_crossing": "Nakop / Ariamsvlei", "transport_mode": "road", "lead_time_days": 2},
        {"name": "Durban → Windhoek (Sea+Road)", "origin_country": "ZA", "origin_city": "Durban", "destination_country": "NA", "destination_city": "Windhoek", "distance_km": 2200, "border_crossing": "Walvis Bay Port", "transport_mode": "sea", "lead_time_days": 7},
    ]}

# --- Vehicle Profiles ---
class VehicleCreate(BaseModel):
    name: str
    fuel_consumption_km_l: Optional[float] = None
    fuel_type: Optional[str] = None
    capacity_kg: Optional[float] = None
    capacity_m3: Optional[float] = None

@router.get("/vehicles")
def list_vehicles(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    vs = db.query(VehicleProfile).filter(VehicleProfile.owner_id == user.id).all()
    return {"items": [{"id": str(v.id), "name": v.name, "consumption": float(v.fuel_consumption_km_l) if v.fuel_consumption_km_l else None, "fuel_type": v.fuel_type} for v in vs]}

@router.post("/vehicles", status_code=201)
def create_vehicle(req: VehicleCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    v = VehicleProfile(owner_id=user.id, **req.model_dump())
    db.add(v); db.commit(); db.refresh(v)
    return {"id": str(v.id), "name": v.name}

# --- Fuel ---
class FuelReq(BaseModel):
    distance_one_way_km: float
    consumption_km_l: float
    fuel_price_per_l: float
    round_trip: bool = True
    detour_percent: float = 0
    idle_extra_l: float = 0

@router.post("/fuel/calculate")
def fuel_calc(req: FuelReq, user: User = Depends(get_current_user)):
    return calculate_fuel_cost(Decimal(str(req.distance_one_way_km)), Decimal(str(req.consumption_km_l)), Decimal(str(req.fuel_price_per_l)), req.round_trip, Decimal(str(req.detour_percent)), Decimal(str(req.idle_extra_l)))

# --- Transport ---
class TransportReq(BaseModel):
    mode: str
    distance_km: Optional[float] = None
    vehicle_consumption: Optional[float] = None
    fuel_price: Optional[float] = None
    hired_quote: Optional[float] = None
    weight_kg: Optional[float] = None
    courier_rate_per_kg: Optional[float] = None

@router.post("/transport/calculate")
def transport_calc(req: TransportReq, user: User = Depends(get_current_user)):
    return calculate_transport(req.mode, Decimal(str(req.distance_km)) if req.distance_km else None, Decimal(str(req.vehicle_consumption)) if req.vehicle_consumption else None, Decimal(str(req.fuel_price)) if req.fuel_price else None, Decimal(str(req.hired_quote)) if req.hired_quote else None, Decimal(str(req.weight_kg)) if req.weight_kg else None, Decimal(str(req.courier_rate_per_kg)) if req.courier_rate_per_kg else None)

# --- Accommodation ---
class AccomReq(BaseModel):
    employees: int
    nights: int
    rate_per_night: float
    meals_per_day: float = 0
    daily_allowance: float = 0
    local_transport: float = 0

@router.post("/accommodation/calculate")
def accom_calc(req: AccomReq, user: User = Depends(get_current_user)):
    return calculate_accommodation(req.employees, req.nights, Decimal(str(req.rate_per_night)), Decimal(str(req.meals_per_day)), Decimal(str(req.daily_allowance)), Decimal(str(req.local_transport)))

# --- Import/Border ---
class ImportReq(BaseModel):
    base_cost: float
    components: List[dict]  # {name, type: fixed/percentage, amount/percent, source, confidence}

@router.post("/import/calculate")
def import_calc(req: ImportReq, user: User = Depends(get_current_user)):
    return calculate_import_cost(Decimal(str(req.base_cost)), req.components)

# --- Landed Cost ---
class LandedReq(BaseModel):
    base_supplier_cost: float
    transport: float = 0
    fuel: float = 0
    border: float = 0
    import_cost: float = 0
    handling: float = 0
    accommodation: float = 0
    insurance: float = 0
    other: float = 0
    risk_reserve: float = 0

@router.post("/landed/calculate")
def landed_calc(req: LandedReq, user: User = Depends(get_current_user)):
    return calculate_landed_cost(Decimal(str(req.base_supplier_cost)), Decimal(str(req.transport)), Decimal(str(req.fuel)), Decimal(str(req.border)), Decimal(str(req.import_cost)), Decimal(str(req.handling)), Decimal(str(req.accommodation)), Decimal(str(req.insurance)), Decimal(str(req.other)), Decimal(str(req.risk_reserve)))

# --- Risk Reserve ---
class RiskReserveReq(BaseModel):
    landed_cost: float
    reserves: List[dict]  # {name, type, percent/amount, base_cost, weight}

@router.post("/risk-reserve/calculate")
def risk_reserve_calc(req: RiskReserveReq, user: User = Depends(get_current_user)):
    return calculate_risk_reserve(Decimal(str(req.landed_cost)), req.reserves)

# --- Risk Score ---
class RiskScoreReq(BaseModel):
    cross_border_dependency: bool = False
    supplier_concentration_percent: float = 0
    currency_exposure_percent: float = 0
    lead_time_days: Optional[int] = None
    distance_km: Optional[float] = None
    limited_alternatives: bool = False
    logistics_cost_ratio: Optional[float] = None
    import_charges_uncertain: bool = False
    deadline_days_contingency: Optional[int] = None

@router.post("/risk-score")
def risk_score(req: RiskScoreReq, user: User = Depends(get_current_user)):
    return calculate_logistics_risk(req.cross_border_dependency, Decimal(str(req.supplier_concentration_percent)), Decimal(str(req.currency_exposure_percent)), req.lead_time_days, Decimal(str(req.distance_km)) if req.distance_km else None, req.limited_alternatives, Decimal(str(req.logistics_cost_ratio)) if req.logistics_cost_ratio else None, req.import_charges_uncertain, req.deadline_days_contingency)

# --- Dependency ---
class DependencyReq(BaseModel):
    local_cost: float
    sa_cost: float
    supplier_concentration: float
    currency_exposure: float
    cross_border_exposure: float

@router.post("/dependency")
def dependency(req: DependencyReq, user: User = Depends(get_current_user)):
    return analyze_dependency(Decimal(str(req.local_cost)), Decimal(str(req.sa_cost)), Decimal(str(req.supplier_concentration)), Decimal(str(req.currency_exposure)), Decimal(str(req.cross_border_exposure)))

# --- Scenarios ---
class ScenarioReq(BaseModel):
    scenarios: List[dict]  # each with supplier_cost, transport, import_cost, fuel, other, risk_level

@router.post("/scenarios/compare")
def scenario_compare(req: ScenarioReq, user: User = Depends(get_current_user)):
    return compare_scenarios(req.scenarios)

# --- Tender Price Chain ---
class PriceChainReq(BaseModel):
    landed_cost: float
    overhead_percent: float = 0
    target_margin_percent: float = 15
    vat_percent: float = 15

@router.post("/price-chain")
def price_chain(req: PriceChainReq, user: User = Depends(get_current_user)):
    return tender_price_chain(Decimal(str(req.landed_cost)), Decimal(str(req.overhead_percent)), Decimal(str(req.target_margin_percent)), Decimal(str(req.vat_percent)))

# --- BoQ Integration: Store Landed Cost for BoQ Item (§2) ---
class BoQLandedReq(BaseModel):
    boq_item_id: uuid.UUID
    base_supplier_cost: float
    base_currency: str = "NAD"
    transport: float = 0
    fuel: float = 0
    border: float = 0
    import_cost: float = 0
    handling: float = 0
    accommodation: float = 0
    insurance: float = 0
    other: float = 0
    risk_reserve: float = 0
    route_id: Optional[uuid.UUID] = None
    supplier_id: Optional[uuid.UUID] = None
    vehicle_profile_id: Optional[uuid.UUID] = None

@router.post("/boq/landed", status_code=201)
def store_boq_landed(req: BoQLandedReq, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    boq = db.query(BoqItem).filter(BoqItem.id == req.boq_item_id).first()
    if not boq:
        raise HTTPException(status_code=404, detail="BoQ item not found")
    tender = db.query(Tender).filter(Tender.id == boq.tender_id, Tender.owner_id == user.id).first()
    if not tender:
        raise HTTPException(status_code=403, detail="Not owner of tender")
    # currency conversion if needed
    base_cost = Decimal(str(req.base_supplier_cost))
    converted = base_cost
    rate_used = None
    source = None
    if req.base_currency != "NAD":
        conv = convert_currency(db, base_cost, req.base_currency, "NAD")
        if conv.get("converted") is None:
            raise HTTPException(status_code=400, detail="Rate unavailable — manual verification required")
        converted = conv["converted"]
        rate_used = conv["rate"]
        source = conv["source"]
    # calculate landed
    landed = calculate_landed_cost(converted, Decimal(str(req.transport)), Decimal(str(req.fuel)), Decimal(str(req.border)), Decimal(str(req.import_cost)), Decimal(str(req.handling)), Decimal(str(req.accommodation)), Decimal(str(req.insurance)), Decimal(str(req.other)), Decimal(str(req.risk_reserve)))
    # upsert
    existing = db.query(LandedCost).filter(LandedCost.boq_item_id == req.boq_item_id).first()
    if existing:
        for k, v in {
            "base_supplier_cost": base_cost, "base_currency": req.base_currency, "converted_cost_nad": converted, "exchange_rate_used": rate_used, "exchange_source": source,
            "transport_cost": req.transport, "fuel_cost": req.fuel, "border_cost": req.border, "import_cost": req.import_cost,
            "handling_cost": req.handling, "accommodation_cost": req.accommodation, "insurance_cost": req.insurance, "other_cost": req.other, "risk_reserve": req.risk_reserve,
            "true_landed_cost": landed["true_landed_cost"], "route_id": req.route_id, "supplier_id": req.supplier_id, "vehicle_profile_id": req.vehicle_profile_id,
            "tender_id": boq.tender_id, "owner_id": user.id
        }.items():
            setattr(existing, k, v)
        db.commit(); db.refresh(existing)
        lc = existing
    else:
        lc = LandedCost(
            boq_item_id=req.boq_item_id, tender_id=boq.tender_id, owner_id=user.id,
            base_supplier_cost=base_cost, base_currency=req.base_currency, converted_cost_nad=converted, exchange_rate_used=rate_used, exchange_source=source,
            transport_cost=req.transport, fuel_cost=req.fuel, border_cost=req.border, import_cost=req.import_cost,
            handling_cost=req.handling, accommodation_cost=req.accommodation, insurance_cost=req.insurance, other_cost=req.other, risk_reserve=req.risk_reserve,
            true_landed_cost=landed["true_landed_cost"], route_id=req.route_id, supplier_id=req.supplier_id, vehicle_profile_id=req.vehicle_profile_id
        )
        db.add(lc); db.commit(); db.refresh(lc)
    # update BoQ item pricing to reflect landed cost for tender pricing
    boq.unit_price = float(lc.true_landed_cost) / float(boq.quantity) if boq.quantity and boq.quantity != 0 else float(lc.true_landed_cost)
    boq.total_price = float(lc.true_landed_cost)
    boq.status = "PRICED"
    db.commit()
    log_audit(db, user.id, "LANDED_COST_STORED", "landed_costs", str(lc.id), None, f"BoQ {boq.item_number} landed {lc.true_landed_cost}")
    return {"id": str(lc.id), "boq_item_id": str(lc.boq_item_id), "true_landed_cost": float(lc.true_landed_cost), "converted": float(converted), "rate": float(rate_used) if rate_used else None}

@router.get("/boq/{boq_item_id}/landed")
def get_boq_landed(boq_item_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    lc = db.query(LandedCost).filter(LandedCost.boq_item_id == boq_item_id).first()
    if not lc:
        raise HTTPException(status_code=404, detail="No landed cost yet")
    # check ownership
    tender = db.query(Tender).filter(Tender.id == lc.tender_id, Tender.owner_id == user.id).first()
    if not tender:
        raise HTTPException(status_code=403, detail="Not owner")
    return {
        "id": str(lc.id), "boq_item_id": str(lc.boq_item_id), "base": float(lc.base_supplier_cost), "base_currency": lc.base_currency, "converted": float(lc.converted_cost_nad),
        "transport": float(lc.transport_cost), "fuel": float(lc.fuel_cost), "border": float(lc.border_cost), "import": float(lc.import_cost), "handling": float(lc.handling_cost), "accommodation": float(lc.accommodation_cost), "insurance": float(lc.insurance_cost), "other": float(lc.other_cost), "risk_reserve": float(lc.risk_reserve),
        "true_landed_cost": float(lc.true_landed_cost), "rate": float(lc.exchange_rate_used) if lc.exchange_rate_used else None, "source": lc.exchange_source
    }

# --- Tender Logistics Summary (§14 Dashboard) ---
@router.get("/tender/{tender_id}/summary")
def tender_logistics_summary(tender_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tender = db.query(Tender).filter(Tender.id == tender_id, Tender.owner_id == user.id).first()
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")
    boqs = db.query(BoqItem).filter(BoqItem.tender_id == tender_id).all()
    landed_costs = db.query(LandedCost).filter(LandedCost.tender_id == tender_id).all()
    # aggregate
    total_base = sum(float(lc.base_supplier_cost) for lc in landed_costs) if landed_costs else sum(float(b.unit_price or 0) * float(b.quantity or 0) for b in boqs)
    total_transport = sum(float(lc.transport_cost) for lc in landed_costs)
    total_fuel = sum(float(lc.fuel_cost) for lc in landed_costs)
    total_border = sum(float(lc.border_cost) for lc in landed_costs)
    total_import = sum(float(lc.import_cost) for lc in landed_costs)
    total_handling = sum(float(lc.handling_cost) for lc in landed_costs)
    total_accom = sum(float(lc.accommodation_cost) for lc in landed_costs)
    total_insurance = sum(float(lc.insurance_cost) for lc in landed_costs)
    total_other = sum(float(lc.other_cost) for lc in landed_costs)
    total_risk = sum(float(lc.risk_reserve) for lc in landed_costs)
    true_landed = sum(float(lc.true_landed_cost) for lc in landed_costs) if landed_costs else total_base
    # add risk reserves at tender level
    reserves = db.query(RiskReserve).filter(RiskReserve.tender_id == tender_id).all()
    reserve_total = sum(float(r.computed_amount) for r in reserves)
    risk_adjusted = true_landed + reserve_total
    # dependency analysis
    sa_cost = sum(float(lc.converted_cost_nad) for lc in landed_costs if lc.base_currency == "ZAR") if landed_costs else 0
    local_cost = true_landed - sa_cost
    sa_percent = (sa_cost / true_landed * 100) if true_landed else 0
    # risk score
    risk = calculate_logistics_risk(
        cross_border_dependency=sa_cost > 0,
        supplier_concentration_percent=Decimal(str(78 if sa_percent>50 else 30)),  # mock until real supplier count
        currency_exposure_percent=Decimal(str(sa_percent)),
        lead_time_days=7,
        distance_km=Decimal("1500") if sa_cost else None,
        limited_alternatives=sa_percent > 60,
        logistics_cost_ratio=Decimal(str((true_landed - total_base)/ true_landed *100)) if true_landed and total_base else None,
        import_charges_uncertain=total_import==0 and sa_cost>0,
        deadline_days_contingency=6
    )
    return {
        "tender_id": str(tender.id),
        "tender_number": tender.tender_number,
        "landed_cost": true_landed,
        "risk_adjusted_cost": risk_adjusted,
        "breakdown": {
            "base": total_base, "transport": total_transport, "fuel": total_fuel, "border": total_border, "import": total_import,
            "handling": total_handling, "accommodation": total_accom, "insurance": total_insurance, "other": total_other, "risk_reserve": total_risk, "extra_reserves": reserve_total
        },
        "dependency": {"local": local_cost, "sa": sa_cost, "sa_percent": sa_percent, "local_percent": 100-sa_percent},
        "risk": risk,
        "warning": f"{sa_percent:.0f}% of materials depend on South African supplier. Delivery deadline allows only 6 days contingency." if sa_percent>60 else None,
        "items_count": len(boqs), "landed_count": len(landed_costs)
    }

# --- Risk Reserves CRUD ---
class RiskCreate(BaseModel):
    tender_id: uuid.UUID
    name: str
    risk_type: str
    calculation_type: str = "percentage"  # fixed, percentage, weighted
    amount: Optional[float] = None
    percent: Optional[float] = None
    base_cost: Optional[float] = None
    weight: Optional[float] = None

@router.get("/risk-reserves")
def list_reserves(tender_id: uuid.UUID = Query(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    reserves = db.query(RiskReserve).filter(RiskReserve.tender_id == tender_id, RiskReserve.owner_id == user.id).all()
    return {"items": [{"id": str(r.id), "name": r.name, "type": r.risk_type, "calc": r.calculation_type, "amount": float(r.amount) if r.amount else None, "percent": float(r.percent) if r.percent else None, "computed": float(r.computed_amount)} for r in reserves]}

@router.post("/risk-reserves", status_code=201)
def create_reserve(req: RiskCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tender = db.query(Tender).filter(Tender.id == req.tender_id, Tender.owner_id == user.id).first()
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")
    # compute
    base = Decimal(str(req.base_cost)) if req.base_cost else None
    # get tender landed total as fallback
    landed_sum = db.query(LandedCost).filter(LandedCost.tender_id == req.tender_id).all()
    fallback_base = sum(Decimal(str(lc.true_landed_cost)) for lc in landed_sum) if landed_sum else Decimal("0")
    use_base = base if base is not None else fallback_base
    if req.calculation_type == "percentage" and req.percent is not None:
        computed = (use_base * Decimal(str(req.percent)) / Decimal("100")).quantize(Decimal("0.01"))
    elif req.calculation_type == "fixed" and req.amount is not None:
        computed = Decimal(str(req.amount))
    elif req.calculation_type == "weighted" and req.percent is not None:
        w = Decimal(str(req.weight or 1))
        computed = (use_base * Decimal(str(req.percent)) / Decimal("100") * w).quantize(Decimal("0.01"))
    else:
        computed = Decimal("0")
    r = RiskReserve(owner_id=user.id, tender_id=req.tender_id, name=req.name, risk_type=req.risk_type, calculation_type=req.calculation_type, amount=req.amount, percent=req.percent, base_cost=float(use_base) if use_base else None, computed_amount=float(computed))
    db.add(r); db.commit(); db.refresh(r)
    return {"id": str(r.id), "computed": float(computed)}

# --- Scenarios ---
class ScenarioCreate(BaseModel):
    tender_id: uuid.UUID
    name: str
    supplier_id: Optional[uuid.UUID] = None
    route_id: Optional[uuid.UUID] = None
    notes: Optional[str] = None

@router.get("/scenarios")
def list_scenarios(tender_id: uuid.UUID = Query(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    scens = db.query(LogisticsScenario).filter(LogisticsScenario.tender_id == tender_id, LogisticsScenario.owner_id == user.id).all()
    return {"items": [{"id": str(s.id), "name": s.name, "landed": float(s.total_landed_cost), "risk": s.risk_level, "recommended": s.is_recommended, "notes": s.notes} for s in scens]}

@router.post("/scenarios", status_code=201)
def create_scenario(req: ScenarioCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    s = LogisticsScenario(owner_id=user.id, tender_id=req.tender_id, name=req.name, supplier_id=req.supplier_id, route_id=req.route_id, notes=req.notes, total_landed_cost=0)
    db.add(s); db.commit(); db.refresh(s)
    return {"id": str(s.id), "name": s.name}
