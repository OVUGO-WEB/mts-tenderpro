from fastapi import APIRouter, Depends, HTTPException, status, Request, Query
from sqlalchemy.orm import Session
from typing import List
import uuid
import base64
import json
from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.company import Company
from ..schemas.company import CompanyCreate, CompanyResponse
from ..services.audit import log_audit

router = APIRouter(prefix="/api/v1/companies", tags=["companies"])

def encrypt_value(val: str | None) -> str | None:
    if not val:
        return None
    # Simple base64 for Phase 1 — in production use Fernet with ENCRYPTION_KEY
    return base64.b64encode(val.encode()).decode()

def decrypt_value(val: str | None) -> str | None:
    if not val:
        return None
    try:
        return base64.b64decode(val.encode()).decode()
    except:
        return val

@router.post("", response_model=CompanyResponse, status_code=201)
def create_company(payload: CompanyCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    company = Company(
        owner_id=user.id,
        registered_name=payload.registered_name,
        trading_name=payload.trading_name,
        registration_number=payload.registration_number,
        company_type=payload.company_type,
        date_established=payload.date_established,
        physical_address=payload.physical_address,
        postal_address=payload.postal_address,
        contact_email=payload.contact_email,
        contact_phone=payload.contact_phone,
        tin=payload.tin,
        vat_number=payload.vat_number,
        vat_status=payload.vat_status,
        bank_name=payload.bank_name,
        bank_account_name=payload.bank_account_name,
        bank_account_number_encrypted=encrypt_value(payload.bank_account_number),
        bank_branch=payload.bank_branch,
        bank_branch_code=payload.bank_branch_code,
        bank_account_type=payload.bank_account_type,
        industries=payload.industries,
        product_categories=payload.product_categories,
        services=payload.services,
        areas_of_operation=payload.areas_of_operation,
    )
    db.add(company)
    db.commit()
    db.refresh(company)
    log_audit(db, user.id, "COMPANY_CREATED", "companies", str(company.id), None, company.registered_name, request_id=getattr(request.state,"request_id",None))
    return company

@router.get("", response_model=dict)
def list_companies(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user), q: str | None = Query(None), limit: int = 50, offset: int = 0):
    query = db.query(Company).filter(Company.owner_id == user.id, Company.is_active==True)
    if q:
        query = query.filter(Company.registered_name.ilike(f"%{q}%"))
    total = query.count()
    items = query.order_by(Company.created_at.desc()).offset(offset).limit(limit).all()
    items_resp = [CompanyResponse.model_validate(c) for c in items]
    return {"items": items_resp, "total": total, "limit": limit, "offset": offset}

@router.get("/{company_id}", response_model=CompanyResponse)
def get_company(company_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    company = db.query(Company).filter(Company.id==company_id, Company.owner_id==user.id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return company

@router.put("/{company_id}", response_model=CompanyResponse)
def update_company(company_id: uuid.UUID, payload: CompanyCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    company = db.query(Company).filter(Company.id==company_id, Company.owner_id==user.id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    prev = company.registered_name
    for field, value in payload.model_dump().items():
        if field == "bank_account_number":
            if value:
                setattr(company, "bank_account_number_encrypted", encrypt_value(value))
        elif hasattr(company, field):
            setattr(company, field, value)
    db.commit()
    db.refresh(company)
    log_audit(db, user.id, "COMPANY_UPDATED", "companies", str(company.id), prev, company.registered_name, request_id=getattr(request.state,"request_id",None))
    return company

@router.delete("/{company_id}", status_code=204)
def delete_company(company_id: uuid.UUID, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    company = db.query(Company).filter(Company.id==company_id, Company.owner_id==user.id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    company.is_active = False
    db.commit()
    log_audit(db, user.id, "COMPANY_ARCHIVED", "companies", str(company.id), None, None, request_id=getattr(request.state,"request_id",None))
    return None
