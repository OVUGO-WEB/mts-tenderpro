from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
import uuid
from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.tender import Tender, TenderDocument, BoqItem
from ..models.compliance import ComplianceRequirement, ComplianceCheck
from ..services.pricing import calculate_line_total
from decimal import Decimal

router = APIRouter(prefix="/api/v1", tags=["submission"])

@router.get("/tenders/{tender_id}/submission-audit", response_model=dict)
def submission_audit(tender_id: uuid.UUID, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    tender=db.query(Tender).filter(Tender.id==tender_id, Tender.owner_id==user.id).first()
    if not tender: raise HTTPException(status_code=404, detail="Tender not found")
    errors=[]
    warnings=[]
    # Document check
    docs=db.query(TenderDocument).filter(TenderDocument.tender_id==tender_id).all()
    if not docs:
        errors.append("No tender documents uploaded — required documents not verified")
    # Forms — check compliance
    reqs=db.query(ComplianceRequirement).filter(ComplianceRequirement.tender_id==tender_id).all()
    checks=db.query(ComplianceCheck).filter(ComplianceCheck.tender_id==tender_id).all()
    missing_mandatory=[c for c in checks if c.status in ("MISSING","EXPIRED") and any(r.id==c.requirement_id and r.mandatory for r in reqs)]
    if missing_mandatory:
        errors.append(f"{len(missing_mandatory)} mandatory compliance items missing/expired")
    elif not reqs:
        warnings.append("Compliance not evaluated — run compliance check")
    # Pricing check
    boqs=db.query(BoqItem).filter(BoqItem.tender_id==tender_id).all()
    if not boqs:
        warnings.append("No BoQ items — pricing not started (add items in BoQ tab)")
    else:
        unpriced=[b for b in boqs if b.unit_price is None]
        if unpriced:
            errors.append(f"{len(unpriced)} BoQ items unpriced — PRICE NOT VERIFIED (cannot READY)")
        # verify totals recalculated
        for b in boqs:
            if b.quantity and b.unit_price:
                expected=float(calculate_line_total(Decimal(str(b.quantity)), Decimal(str(b.unit_price))))
                if b.total_price is not None and abs(float(b.total_price)-expected)>0.01:
                    errors.append(f"BoQ {b.item_number or b.id} total mismatch — OCR total {b.total_price} vs recalculated {expected}")
        # check VAT
    # Tender check
    if not tender.tender_number: errors.append("Tender number missing")
    if not tender.procuring_entity: warnings.append("Procuring entity not set")
    if not tender.closing_date: errors.append("Closing date missing — cannot set submission plan")
    if not tender.submission_method: warnings.append("Submission method not set")
    # Determine readiness
    can_ready=len(errors)==0
    status="READY" if can_ready else "NOT_READY"
    # If tender is READY but errors exist, block
    return {
        "tender_id":str(tender.id),
        "tender_number":tender.tender_number,
        "current_status":tender.status,
        "audit_status":status,
        "can_mark_ready": can_ready,
        "errors": errors,
        "warnings": warnings,
        "checks":{
            "documents": len(docs),
            "compliance_total": len(reqs),
            "compliance_missing": len(missing_mandatory),
            "boq_total": len(boqs),
            "boq_unpriced": len([b for b in boqs if b.unit_price is None]) if boqs else 0,
            "closing_date": tender.closing_date.isoformat() if tender.closing_date else None
        },
        "next_steps": ["Fix errors above","Set tender status to READY","Generate submission package (cover + forms + technical + pricing + declarations)"] if can_ready else ["Fix errors","Re-run audit"],
        "rule": "Final audit blocks READY on critical failures (§27) — human approval mandatory for commercial decisions"
    }

@router.post("/tenders/{tender_id}/readiness", response_model=dict)
def mark_readiness(tender_id: uuid.UUID, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    audit=submission_audit(tender_id, db, user)
    if not audit["can_mark_ready"]:
        raise HTTPException(status_code=400, detail={"message":"Cannot mark READY — fix errors","errors":audit["errors"]})
    tender=db.query(Tender).filter(Tender.id==tender_id, Tender.owner_id==user.id).first()
    tender.status="READY"
    db.commit()
    return {"status":"READY","tender_id":str(tender.id),"message":"Tender marked READY — submission package can be assembled"}
