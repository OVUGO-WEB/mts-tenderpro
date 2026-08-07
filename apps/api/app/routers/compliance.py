from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
import uuid
from datetime import date, timedelta
from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.tender import Tender
from ..models.compliance import ComplianceRequirement, ComplianceCheck
from ..models.company import Company, CompanyCertificate, CompanyDocument
from ..services.audit import log_audit
from pydantic import BaseModel
from typing import Optional, List

router = APIRouter(prefix="/api/v1", tags=["compliance"])

class RequirementCreate(BaseModel):
    requirement: str
    description: Optional[str]=None
    mandatory: bool=True
    source_page: Optional[int]=None
    source_section: Optional[str]=None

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
        # upsert check
        check=db.query(ComplianceCheck).filter(ComplianceCheck.tender_id==tender_id, ComplianceCheck.company_id==company_id, ComplianceCheck.requirement_id==r.id).first() if company_id else None
        if not check and company_id:
            check=ComplianceCheck(tender_id=tender_id, company_id=company_id, requirement_id=r.id, status=status, document_id=doc_id, expiry_date=expiry)
            db.add(check); db.commit(); db.refresh(check)
        elif check:
            check.status=status; check.document_id=doc_id; check.expiry_date=expiry; db.commit()
        results.append({
            "id": str(r.id),
            "requirement": r.requirement,
            "mandatory": r.mandatory,
            "source_page": r.source_page,
            "status": status,
            "expiry_date": expiry.isoformat() if expiry else None,
            "document_id": str(doc_id) if doc_id else None,
            "check_id": str(check.id) if check else None
        })
    summary={"PASS":0,"FAIL":0,"MISSING":0,"EXPIRED":0,"EXPIRING":0,"REVIEW_REQUIRED":0}
    for x in results: summary[x["status"]]=summary.get(x["status"],0)+1
    return {"tender_id":str(tender_id), "company_id":str(company_id) if company_id else None, "company_name":company.registered_name if company else None, "requirements":results, "summary":summary, "total":len(results), "compliant": summary["PASS"]+summary["REVIEW_REQUIRED"]>=len(results)-summary["MISSING"]-summary["EXPIRED"]}

@router.post("/tenders/{tender_id}/compliance/requirements", status_code=201)
def add_requirement(tender_id: uuid.UUID, payload: RequirementCreate, request: Request, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    tender=db.query(Tender).filter(Tender.id==tender_id, Tender.owner_id==user.id).first()
    if not tender: raise HTTPException(status_code=404, detail="Tender not found")
    req=ComplianceRequirement(tender_id=tender_id, **payload.model_dump())
    db.add(req); db.commit(); db.refresh(req)
    log_audit(db, user.id, "COMPLIANCE_REQ_ADDED", "compliance_requirements", str(req.id), None, payload.requirement, request_id=getattr(request.state,"request_id",None))
    return {"id":str(req.id), "requirement":req.requirement}

@router.post("/tenders/{tender_id}/compliance/evaluate", response_model=dict)
def trigger_evaluate(tender_id: uuid.UUID, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    return get_compliance(tender_id, db, user)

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
