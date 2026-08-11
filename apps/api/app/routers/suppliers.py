from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
import uuid
from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.supplier import Supplier, SupplierQuote
from ..services.audit import log_audit
from ..core.enterprise_security import escape_like
from pydantic import BaseModel
from typing import Optional, List
from datetime import date

router = APIRouter(prefix="/api/v1/suppliers", tags=["suppliers"])

class SupplierCreate(BaseModel):
    company_name: str
    contact_person: Optional[str]=None
    phone: Optional[str]=None
    email: Optional[str]=None
    whatsapp: Optional[str]=None
    location: Optional[str]=None
    product_categories: Optional[str]=None
    notes: Optional[str]=None
    reliability_score: Optional[int]=None
    response_rate: Optional[str]=None

class SupplierResponse(BaseModel):
    id: uuid.UUID
    company_name: str
    contact_person: Optional[str]
    phone: Optional[str]
    email: Optional[str]
    whatsapp: Optional[str]
    location: Optional[str]
    product_categories: Optional[str]
    reliability_score: Optional[int]
    response_rate: Optional[str]
    is_active: bool
    class Config:
        from_attributes=True

class QuoteCreate(BaseModel):
    product_name: str
    specification: Optional[str]=None
    quantity: Optional[float]=None
    unit: Optional[str]=None
    unit_price: float
    currency: str="NAD"
    vat_inclusive: bool=False
    delivery_cost: Optional[float]=None
    lead_time_days: Optional[int]=None
    supplier_id: Optional[uuid.UUID]=None
    tender_id: Optional[uuid.UUID]=None
    boq_item_id: Optional[uuid.UUID]=None

@router.post("", response_model=SupplierResponse, status_code=201)
def create_supplier(payload: SupplierCreate, request: Request, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    s=Supplier(owner_id=user.id, **payload.model_dump())
    db.add(s); db.commit(); db.refresh(s)
    log_audit(db, user.id, "SUPPLIER_CREATED", "suppliers", str(s.id), None, s.company_name, request_id=getattr(request.state,"request_id",None))
    return s

@router.get("", response_model=dict)
def list_suppliers(request: Request, db: Session=Depends(get_db), user: User=Depends(get_current_user), q: Optional[str]=Query(None), category: Optional[str]=Query(None)):
    query=db.query(Supplier).filter(Supplier.owner_id==user.id, Supplier.is_active==True)
    if q: query=query.filter(Supplier.company_name.ilike(f"%{escape_like(q)}%"))
    if category: query=query.filter(Supplier.product_categories.ilike(f"%{escape_like(category)}%"))
    items=query.order_by(Supplier.created_at.desc()).all()
    return {"items":[SupplierResponse.model_validate(i) for i in items], "total":len(items)}

@router.get("/quotes/search", response_model=dict)
def search_quotes(q: str=Query(..., min_length=2), db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    supplier_ids=[s.id for s in db.query(Supplier).filter(Supplier.owner_id==user.id).all()]
    if not supplier_ids:
        return {"query":q, "items":[]}
    quotes=db.query(SupplierQuote).filter(SupplierQuote.supplier_id.in_(supplier_ids), SupplierQuote.product_name.ilike(f"%{escape_like(q)}%")).order_by(SupplierQuote.created_at.desc()).limit(20).all()
    return {"query":q, "items":[{"product":x.product_name,"price":float(x.unit_price),"supplier_id":str(x.supplier_id),"spec":x.specification} for x in quotes]}

@router.get("/{supplier_id}", response_model=SupplierResponse)
def get_supplier(supplier_id: uuid.UUID, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    s=db.query(Supplier).filter(Supplier.id==supplier_id, Supplier.owner_id==user.id).first()
    if not s: raise HTTPException(status_code=404, detail="Supplier not found")
    return s

@router.put("/{supplier_id}", response_model=SupplierResponse)
def update_supplier(supplier_id: uuid.UUID, payload: SupplierCreate, request: Request, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    s=db.query(Supplier).filter(Supplier.id==supplier_id, Supplier.owner_id==user.id).first()
    if not s: raise HTTPException(status_code=404, detail="Supplier not found")
    for k,v in payload.model_dump(exclude_unset=True).items(): setattr(s,k,v)
    db.commit(); db.refresh(s)
    log_audit(db, user.id, "SUPPLIER_UPDATED", "suppliers", str(s.id), None, s.company_name, request_id=getattr(request.state,"request_id",None))
    return s

@router.delete("/{supplier_id}", status_code=204)
def delete_supplier(supplier_id: uuid.UUID, request: Request, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    s=db.query(Supplier).filter(Supplier.id==supplier_id, Supplier.owner_id==user.id).first()
    if not s: raise HTTPException(status_code=404, detail="Supplier not found")
    s.is_active=False; db.commit()
    log_audit(db, user.id, "SUPPLIER_ARCHIVED", "suppliers", str(s.id), None, None, request_id=getattr(request.state,"request_id",None))
    return None

# Price memory / quotes
@router.post("/quotes", status_code=201)
def create_quote(payload: QuoteCreate, request: Request, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    if not payload.supplier_id:
        raise HTTPException(status_code=400, detail="supplier_id required — create a supplier first")
    sup=db.query(Supplier).filter(Supplier.id==payload.supplier_id, Supplier.owner_id==user.id).first()
    if not sup:
        raise HTTPException(status_code=400, detail="Supplier not found or not owned")
    q=SupplierQuote(
        supplier_id=payload.supplier_id,
        product_name=payload.product_name, specification=payload.specification, quantity=payload.quantity, unit=payload.unit,
        unit_price=payload.unit_price, currency=payload.currency, vat_inclusive=payload.vat_inclusive,
        delivery_cost=payload.delivery_cost, lead_time_days=payload.lead_time_days,
        tender_id=payload.tender_id, boq_item_id=payload.boq_item_id
    )
    db.add(q); db.commit(); db.refresh(q)
    return {"id":str(q.id), "product":q.product_name, "price":float(q.unit_price)}

@router.get("/{supplier_id}/quotes", response_model=dict)
def list_quotes(supplier_id: uuid.UUID, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    sup=db.query(Supplier).filter(Supplier.id==supplier_id, Supplier.owner_id==user.id).first()
    if not sup: raise HTTPException(status_code=404, detail="Supplier not found")
    quotes=db.query(SupplierQuote).filter(SupplierQuote.supplier_id==supplier_id).order_by(SupplierQuote.created_at.desc()).all()
    return {"items":[{"id":str(q.id),"product":q.product_name,"price":float(q.unit_price),"currency":q.currency,"lead_time":q.lead_time_days,"created_at":q.created_at} for q in quotes], "total":len(quotes)}
