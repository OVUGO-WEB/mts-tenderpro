from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
import uuid
from datetime import date, timedelta, datetime, timezone
from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.tender import Tender
from ..models.compliance import ComplianceRequirement, ComplianceCheck
from ..models.company import Company, CompanyCertificate, CompanyDocument
from ..services.audit import log_audit
from ..services.document_intelligence import analyze_document, auto_update_compliance
from pydantic import BaseModel
from typing import Optional, List

router = APIRouter(prefix="/api/v1", tags=["compliance"])

class RequirementCreate(BaseModel):
    requirement: str
    description: Optional[str]=None
    mandatory: bool=True
    source_page: Optional[int]=None
    source_section: Optional[str]=None

class ComplianceConfirm(BaseModel):
    notes: Optional[str] = None

# Seed default Namibian requirements if none exist for a tender
DEFAULT_REQUIREMENTS = [
    {"requirement":"Tax Clearance Certificate","description":"Valid tax clearance from BIPA/Receiver","mandatory":True},
    {"requirement":"VAT Certificate","description":"VAT registration certificate","mandatory":True},
    {"requirement":"Company Registration (BIPA)","description":"Founding statement / Certificate of Incorporation","mandatory":True},
    {"requirement":"Good Standing Certificate (Social Security)","description":"SSC good standing","mandatory":True},
    {"requirement":"Bank Confirmation Letter","description":"Bank confirmation ≤ 6 months","mandatory":True},
    {"requirement":"Signed Declaration","description":"Declaration of interest / non-collusion","mandatory":True},
    {"requirement":"Experience / References","description":"3 comparable completed contracts","mandatory":False},
]

def ensure_requirements(tender_id: uuid.UUID, db: Session):
    existing=db.query(ComplianceRequirement).filter(ComplianceRequirement.tender_id==tender_id).count()
    if existing==0:
        for r in DEFAULT_REQUIREMENTS:
            req=ComplianceRequirement(tender_id=tender_id, **r)
            db.add(req)
        db.commit()

def evaluate_status(company: Company, req: ComplianceRequirement, db: Session) -> tuple[str, Optional[uuid.UUID], Optional[date]]:
    # Deterministic: check company certificates/documents
    # Map requirement to certificate type
    mapping={
        "Tax Clearance Certificate":"TAX_CLEARANCE",
        "VAT Certificate":"VAT",
        "Company Registration (BIPA)":"BIPA",
        "Good Standing Certificate (Social Security)":"SOCIAL_SECURITY",
        "Bank Confirmation Letter":"BANK_CONFIRMATION",
    }
    cert_type=mapping.get(req.requirement)
    if not cert_type:
        return ("REVIEW_REQUIRED", None, None)
    cert=db.query(CompanyCertificate).filter(CompanyCertificate.company_id==company.id, CompanyCertificate.certificate_type==cert_type).first()
    if not cert:
        # check if document exists with same type
        doc=db.query(CompanyDocument).filter(CompanyDocument.company_id==company.id, CompanyDocument.document_type==cert_type).first()
        if doc:
            return ("PASS", doc.id, None)
        return ("MISSING", None, None)
    # check expiry
    if cert.expiry_date:
        if cert.expiry_date < date.today():
            return ("EXPIRED", cert.document_id, cert.expiry_date)
        if cert.expiry_date <= date.today()+timedelta(days=30):
            return ("EXPIRING", cert.document_id, cert.expiry_date)
    return ("PASS", cert.document_id, cert.expiry_date)

@router.get("/tenders/{tender_id}/compliance", response_model=dict)
def get_compliance(tender_id: uuid.UUID, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    tender=db.query(Tender).filter(Tender.id==tender_id, Tender.owner_id==user.id).first()
    if not tender: raise HTTPException(status_code=404, detail="Tender not found")
    ensure_requirements(tender_id, db)
    reqs=db.query(ComplianceRequirement).filter(ComplianceRequirement.tender_id==tender_id).all()
    # determine company to evaluate — tender.company_id or first company
    company_id=tender.company_id
    if not company_id:
        comp=db.query(Company).filter(Company.owner_id==user.id, Company.is_active==True).first()
        company_id=comp.id if comp else None
    company=db.query(Company).filter(Company.id==company_id).first() if company_id else None
    results=[]
    for r in reqs:
        status, doc_id, expiry = ("REVIEW_REQUIRED", None, None)
        if company:
            status, doc_id, expiry = evaluate_status(company, r, db)
        # upsert check — preserve MANUALLY_CONFIRMED status
        check=db.query(ComplianceCheck).filter(ComplianceCheck.tender_id==tender_id, ComplianceCheck.company_id==company_id, ComplianceCheck.requirement_id==r.id).first() if company_id else None
        if not check and company_id:
            check=ComplianceCheck(tender_id=tender_id, company_id=company_id, requirement_id=r.id, status=status, document_id=doc_id, expiry_date=expiry)
            db.add(check); db.commit(); db.refresh(check)
        elif check:
            # If already manually confirmed, don't overwrite
            if check.status != "MANUALLY_CONFIRMED":
                check.status=status; check.document_id=doc_id; check.expiry_date=expiry
                db.commit()
        results.append({
            "id": str(r.id),
            "requirement": r.requirement,
            "mandatory": r.mandatory,
            "source_page": r.source_page,
            "status": check.status if check else status,
            "expiry_date": (check.expiry_date if check else expiry).isoformat() if (check and check.expiry_date) or expiry else None,
            "document_id": str(check.document_id) if check and check.document_id else (str(doc_id) if doc_id else None),
            "check_id": str(check.id) if check else None,
            "notes": check.notes if check else None,
            "confirmed_by": str(check.confirmed_by) if check and check.confirmed_by else None,
            "confirmed_at": check.confirmed_at.isoformat() if check and check.confirmed_at else None,
        })
    summary={"PASS":0,"FAIL":0,"MISSING":0,"EXPIRED":0,"EXPIRING":0,"REVIEW_REQUIRED":0,"NOT_APPLICABLE":0,"MANUALLY_CONFIRMED":0}
    for x in results: summary[x["status"]]=summary.get(x["status"],0)+1
    # Compliant = all requirements are either PASS or MANUALLY_CONFIRMED (REVIEW_REQUIRED is NOT compliant)
    non_compliant = summary["FAIL"] + summary["MISSING"] + summary["EXPIRED"] + summary["REVIEW_REQUIRED"] + summary["EXPIRING"]
    return {"tender_id":str(tender_id), "company_id":str(company_id) if company_id else None, "company_name":company.registered_name if company else None, "requirements":results, "summary":summary, "total":len(results), "compliant": non_compliant == 0}

@router.post("/tenders/{tender_id}/compliance/requirements", status_code=201)
def add_requirement(tender_id: uuid.UUID, payload: RequirementCreate, request: Request, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    tender=db.query(Tender).filter(Tender.id==tender_id, Tender.owner_id==user.id).first()
    if not tender: raise HTTPException(status_code=404, detail="Tender not found")
    req=ComplianceRequirement(tender_id=tender_id, **payload.model_dump())
    db.add(req); db.commit(); db.refresh(req)
    log_audit(db, user.id, "COMPLIANCE_REQ_ADDED", "compliance_requirements", str(req.id), None, payload.requirement, request_id=getattr(request.state,"request_id",None))
    return {"id":str(req.id), "requirement":req.requirement}

@router.post("/tenders/{tender_id}/compliance/{requirement_id}/confirm", response_model=dict)
def confirm_compliance(tender_id: uuid.UUID, requirement_id: uuid.UUID, payload: ComplianceConfirm, request: Request, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    tender=db.query(Tender).filter(Tender.id==tender_id, Tender.owner_id==user.id).first()
    if not tender: raise HTTPException(status_code=404, detail="Tender not found")

    req=db.query(ComplianceRequirement).filter(ComplianceRequirement.id==requirement_id, ComplianceRequirement.tender_id==tender_id).first()
    if not req: raise HTTPException(status_code=404, detail="Requirement not found")

    company_id=tender.company_id
    if not company_id:
        comp=db.query(Company).filter(Company.owner_id==user.id, Company.is_active==True).first()
        company_id=comp.id if comp else None

    if not company_id:
        raise HTTPException(status_code=400, detail="No company assigned to tender")

    check=db.query(ComplianceCheck).filter(ComplianceCheck.tender_id==tender_id, ComplianceCheck.company_id==company_id, ComplianceCheck.requirement_id==requirement_id).first()
    previous_status = check.status if check else "MISSING"

    if not check:
        check=ComplianceCheck(
            tender_id=tender_id,
            company_id=company_id,
            requirement_id=requirement_id,
            status="MANUALLY_CONFIRMED",
            notes=payload.notes,
            confirmed_by=user.id,
            confirmed_at=datetime.now(timezone.utc),
        )
        db.add(check)
    else:
        check.status="MANUALLY_CONFIRMED"
        check.notes=payload.notes
        check.confirmed_by=user.id
        check.confirmed_at=datetime.now(timezone.utc)

    db.commit(); db.refresh(check)

    log_audit(
        db, user.id,
        "COMPLIANCE_MANUALLY_CONFIRMED",
        entity_type="compliance_checks",
        entity_id=str(check.id),
        previous_value=previous_status,
        new_value="MANUALLY_CONFIRMED",
        source=payload.notes,
        request_id=getattr(request.state, "request_id", None),
    )

    return {
        "id": str(check.id),
        "requirement_id": str(requirement_id),
        "requirement": req.requirement,
        "status": "MANUALLY_CONFIRMED",
        "notes": payload.notes,
        "confirmed_by": str(user.id),
        "confirmed_at": check.confirmed_at.isoformat(),
    }

@router.post("/tenders/{tender_id}/compliance/evaluate", response_model=dict)
def trigger_evaluate(tender_id: uuid.UUID, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    return get_compliance(tender_id, db, user)

@router.get("/tenders/{tender_id}/compliance/analysis-report", response_model=dict)
def get_analysis_report(tender_id: uuid.UUID, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    tender=db.query(Tender).filter(Tender.id==tender_id, Tender.owner_id==user.id).first()
    if not tender: raise HTTPException(status_code=404, detail="Tender not found")

    compliance_data = get_compliance(tender_id, db, user)

    from ..models.tender import TenderDocument, BoqItem
    from ..models.supplier import Supplier, SupplierQuote

    docs = db.query(TenderDocument).filter(TenderDocument.tender_id == tender_id).all()
    boq_items = db.query(BoqItem).filter(BoqItem.tender_id == tender_id).all()
    suppliers = db.query(Supplier).filter(Supplier.owner_id == user.id).all()

    analyzed_docs = 0
    all_suppliers = []
    all_pricing = []
    all_dates = []

    for doc in docs:
        if doc.ocr_status == "DONE":
            analyzed_docs += 1
            analysis = analyze_document(db, tender_id, doc.id)
            all_suppliers.extend(analysis.get("supplier_findings", []))
            all_pricing.extend(analysis.get("pricing_findings", []))
            all_dates.extend(analysis.get("date_findings", []))

    priced_count = sum(1 for item in boq_items if item.status == "PRICED")
    unpriced_count = sum(1 for item in boq_items if item.status == "UNPRICED")
    estimated_total = sum(item.total_price for item in boq_items if item.total_price)

    supplier_ids_with_quotes = set()
    for sup in suppliers:
        quotes = db.query(SupplierQuote).filter(SupplierQuote.supplier_id == sup.id).all()
        if quotes:
            supplier_ids_with_quotes.add(str(sup.id))

    missing_quote_suppliers = [
        {"id": str(s.id), "name": s.company_name}
        for s in suppliers if str(s.id) not in supplier_ids_with_quotes
    ]

    action_items = []
    summary = compliance_data.get("summary", {})
    if summary.get("MISSING", 0) > 0:
        action_items.append({
            "priority": "HIGH",
            "action": f"Resolve {summary['MISSING']} missing compliance requirements",
            "reason": "Required before bid submission",
        })
    if summary.get("EXPIRED", 0) > 0:
        action_items.append({
            "priority": "HIGH",
            "action": f"Renew {summary['EXPIRED']} expired certificates",
            "reason": "Expired documents will fail compliance",
        })
    if unpriced_count > 0:
        action_items.append({
            "priority": "MEDIUM",
            "action": f"Price remaining {unpriced_count} BoQ items",
            "reason": "Cannot submit without full pricing",
        })
    if missing_quote_suppliers:
        action_items.append({
            "priority": "HIGH",
            "action": f"Contact {len(missing_quote_suppliers)} suppliers for RFQ",
            "reason": "No quotes received from these suppliers",
        })

    deadlines = []
    if tender.closing_date:
        days_remaining = (tender.closing_date - date.today()).days
        deadlines.append({
            "event": "Closing Date",
            "date": tender.closing_date.isoformat(),
            "days_remaining": days_remaining,
        })
    if tender.site_visit_date:
        sv_days = (tender.site_visit_date.date() - date.today()).days
        deadlines.append({
            "event": "Site Visit",
            "date": tender.site_visit_date.date().isoformat(),
            "days_remaining": sv_days,
        })
    if tender.clarification_deadline:
        cd_days = (tender.clarification_deadline.date() - date.today()).days
        deadlines.append({
            "event": "Clarification Deadline",
            "date": tender.clarification_deadline.date().isoformat(),
            "days_remaining": cd_days,
        })

    risks = []
    if summary.get("MISSING", 0) > 2:
        risks.append({
            "level": "HIGH",
            "description": f"{summary['MISSING']} compliance requirements missing",
            "mitigation": "Upload documents or manually confirm each requirement",
        })
    if summary.get("EXPIRED", 0) > 0:
        risks.append({
            "level": "HIGH",
            "description": f"{summary['EXPIRED']} certificates expired",
            "mitigation": "Renew expired certificates immediately",
        })
    if unpriced_count > priced_count and len(boq_items) > 0:
        risks.append({
            "level": "MEDIUM",
            "description": f"Majority of BoQ items ({unpriced_count}/{len(boq_items)}) unpriced",
            "mitigation": "Request quotes from suppliers for remaining items",
        })
    if tender.closing_date and (tender.closing_date - date.today()).days < 7:
        risks.append({
            "level": "HIGH",
            "description": "Closing date within 7 days",
            "mitigation": "Prioritize compliance and pricing immediately",
        })

    return {
        "tender_id": str(tender_id),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "compliance": {
            "summary": summary,
            "requirements": compliance_data.get("requirements", []),
        },
        "documents": {
            "total": len(docs),
            "analyzed": analyzed_docs,
            "extracted_data": {
                "suppliers_found": len(all_suppliers),
                "pricing_items_found": len(all_pricing),
                "dates_found": len(all_dates),
            },
        },
        "suppliers": {
            "identified": [s if isinstance(s, dict) else s.to_dict() for s in all_suppliers[:10]],
            "missing_quotes": missing_quote_suppliers,
        },
        "pricing": {
            "boq_items": len(boq_items),
            "priced": priced_count,
            "unpriced": unpriced_count,
            "estimated_total": float(estimated_total) if estimated_total else 0,
        },
        "action_items": action_items,
        "deadlines": deadlines,
        "risks": risks,
    }

@router.get("/compliance/expiring", response_model=dict)
def expiring_docs(db: Session=Depends(get_db), user: User=Depends(get_current_user), days: int=30):
    companies=db.query(Company).filter(Company.owner_id==user.id).all()
    cids=[c.id for c in companies]
    certs=db.query(CompanyCertificate).filter(CompanyCertificate.company_id.in_(cids), CompanyCertificate.expiry_date !=None, CompanyCertificate.expiry_date <= date.today()+timedelta(days=days)).order_by(CompanyCertificate.expiry_date).all()
    items=[]
    for cert in certs:
        comp=next((c for c in companies if c.id==cert.company_id), None)
        days_left=(cert.expiry_date - date.today()).days if cert.expiry_date else None
        status="EXPIRED" if days_left is not None and days_left<0 else "EXPIRING" if days_left is not None and days_left<=30 else "VALID"
        items.append({"company":comp.registered_name if comp else str(cert.company_id), "type":cert.certificate_type, "expiry":cert.expiry_date.isoformat(), "days_left":days_left, "status":status, "id":str(cert.id)})
    return {"days":days, "items":items, "total":len(items)}
