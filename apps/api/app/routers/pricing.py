from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from decimal import Decimal, InvalidOperation
from typing import List, Optional
from ..dependencies import get_current_user
from ..models.user import User
from ..services.pricing import (
    calculate_line_total, calculate_vat, price_from_cost_with_margin,
    price_from_cost_with_markup, margin_from_prices, markup_from_prices,
    pricing_scenarios, validate_boq_totals, quantize
)

router = APIRouter(prefix="/api/v1/pricing", tags=["pricing"])

class VatRequest(BaseModel):
    amount: float
    vat_rate: float = 0.15
    vat_inclusive: bool = False

class MarginRequest(BaseModel):
    cost: float
    margin_percent: float

class MarkupRequest(BaseModel):
    cost: float
    markup_percent: float

class BoqLine(BaseModel):
    quantity: float
    unit_price: float
    line_total: Optional[float] = 0

class BoqValidateRequest(BaseModel):
    items: List[BoqLine]

@router.post("/vat")
def calc_vat(req: VatRequest, user: User = Depends(get_current_user)):
    r = calculate_vat(Decimal(str(req.amount)), Decimal(str(req.vat_rate)), req.vat_inclusive)
    return {k: float(v) for k,v in r.items()}

@router.post("/margin")
def calc_margin(req: MarginRequest, user: User = Depends(get_current_user)):
    if req.margin_percent >= 100:
        raise HTTPException(status_code=400, detail="Margin must be < 100%")
    selling = price_from_cost_with_margin(Decimal(str(req.cost)), Decimal(str(req.margin_percent)))
    return {"cost": req.cost, "margin_percent": req.margin_percent, "selling_price": float(selling), "explanation": f"cost / (1 - margin) = {req.cost} / {1 - req.margin_percent/100:.4f}"}

@router.post("/markup")
def calc_markup(req: MarkupRequest, user: User = Depends(get_current_user)):
    selling = price_from_cost_with_markup(Decimal(str(req.cost)), Decimal(str(req.markup_percent)))
    return {"cost": req.cost, "markup_percent": req.markup_percent, "selling_price": float(selling)}

@router.post("/scenarios")
def scenarios(cost: float = 100000, user: User = Depends(get_current_user)):
    r = pricing_scenarios(Decimal(str(cost)))
    return {k: float(v) for k,v in r.items()}

@router.post("/validate-boq")
def validate_boq(req: BoqValidateRequest, user: User = Depends(get_current_user)):
    items = [{"quantity": i.quantity, "unit_price": i.unit_price, "line_total": i.line_total} for i in req.items]
    r = validate_boq_totals(items)
    # convert Decimals to floats for JSON
    def conv(d):
        if isinstance(d, Decimal):
            return float(d)
        if isinstance(d, list):
            return [conv(x) for x in d]
        if isinstance(d, dict):
            return {k: conv(v) for k,v in d.items()}
        return d
    return conv(r)

@router.get("/explainer")
def explainer(user: User = Depends(get_current_user)):
    return {
        "markup_vs_margin": {
            "markup": "(selling - cost) / cost — e.g. 20% markup on 100 = 120",
            "margin": "(selling - cost) / selling — e.g. 20% margin on 100 cost => 125 (because 25/125 = 20%)",
            "rule": "Never confuse markup and margin — system distinguishes correctly (§26, §23).",
            "example_cost_100k": {
                "10% margin": "111,111 (100k / 0.9)",
                "15% margin": "117,647 (100k / 0.85)",
                "20% margin": "125,000 (100k / 0.8)",
            }
        },
        "vat": "Namibia 15% — Price excluding VAT, VAT amount, Price including VAT — configurable & versioned, not hard-coded (§24)",
        "landed_cost": "Purchase + VAT + Transport + Insurance + Handling + Other = Landed Cost; Landed + Margin + Risk = Selling (§22)",
        "never_invent": "If no reliable price, show PRICE NOT VERIFIED (§18)"
    }
