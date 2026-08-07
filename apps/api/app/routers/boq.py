from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from typing import List, Optional
import uuid
from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.tender import Tender, BoqItem
from ..services.audit import log_audit
from ..services.pricing import calculate_line_total, calculate_vat
from pydantic import BaseModel
from decimal import Decimal

router = APIRouter(prefix="/api/v1", tags=["boq"])

class BoqCreate(BaseModel):
    item_number: Optional[str]=None
    description: str
    specification: Optional[str]=None
    unit: Optional[str]=None
    quantity: Optional[float]=None
    unit_price: Optional[float]=None
    vat_included: Optional[bool]=None
    source_page: Optional[int]=None
    confidence: Optional[float]=None

class BoqUpdate(BaseModel):
    item_number: Optional[str]=None
    description: Optional[str]=None
    specification: Optional[str]=None
    unit: Optional[str]=None
    quantity: Optional[float]=None
    unit_price: Optional[float]=None
    vat_included: Optional[bool]=None
    status: Optional[str]=None

class BoqResponse(BaseModel):
    id: uuid.UUID
    tender_id: uuid.UUID
    item_number: Optional[str]
    description: str
    specification: Optional[str]
    unit: Optional[str]
    quantity: Optional[float]
    unit_price: Optional[float]
    total_price: Optional[float]
    status: str
    source_page: Optional[int]
    confidence: Optional[float]
    class Config:
        from_attributes=True

@router.get("/tenders/{tender_id}/boq", response_model=dict)
def list_boq(tender_id: uuid.UUID, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    tender=db.query(Tender).filter(Tender.id==tender_id, Tender.owner_id==user.id).first()
    if not tender: raise HTTPException(status_code=404, detail="Tender not found")
    items=db.query(BoqItem).filter(BoqItem.tender_id==tender_id).order_by(BoqItem.item_number, BoqItem.created_at).all()
    total_excl=sum(float(i.total_price or 0) for i in items)
    # calculate totals deterministically
    subtotal=Decimal("0")
    for i in items:
        if i.quantity and i.unit_price:
            subtotal+=calculate_line_total(Decimal(str(i.quantity)), Decimal(str(i.unit_price)))
    vat_info=calculate_vat(subtotal)
    return {
        "items":[BoqResponse.model_validate(i) for i in items],
        "total":len(items),
        "unpriced": len([i for i in items if i.unit_price is None]),
        "subtotal_excl": float(subtotal),
        "vat": float(vat_info["vat"]),
        "grand_total": float(vat_info["incl"])
    }

@router.post("/tenders/{tender_id}/boq", response_model=BoqResponse, status_code=201)
def create_boq_item(tender_id: uuid.UUID, payload: BoqCreate, request: Request, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    tender=db.query(Tender).filter(Tender.id==tender_id, Tender.owner_id==user.id).first()
    if not tender: raise HTTPException(status_code=404, detail="Tender not found")
    total=None
    if payload.quantity and payload.unit_price:
        total=float(calculate_line_total(Decimal(str(payload.quantity)), Decimal(str(payload.unit_price))))
    item=BoqItem(tender_id=tender_id, item_number=payload.item_number, description=payload.description, specification=payload.specification, unit=payload.unit, quantity=payload.quantity, unit_price=payload.unit_price, total_price=total, vat_included=payload.vat_included, source_page=payload.source_page, confidence=payload.confidence, status="UNPRICED" if payload.unit_price is None else "PRICED")
    db.add(item); db.commit(); db.refresh(item)
    log_audit(db, user.id, "BOQ_ITEM_CREATED", "boq_items", str(item.id), None, payload.description[:100], request_id=getattr(request.state,"request_id",None))
    return item

@router.put("/tenders/{tender_id}/boq/{item_id}", response_model=BoqResponse)
def update_boq_item(tender_id: uuid.UUID, item_id: uuid.UUID, payload: BoqUpdate, request: Request, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    tender=db.query(Tender).filter(Tender.id==tender_id, Tender.owner_id==user.id).first()
    if not tender: raise HTTPException(status_code=404, detail="Tender not found")
    item=db.query(BoqItem).filter(BoqItem.id==item_id, BoqItem.tender_id==tender_id).first()
    if not item: raise HTTPException(status_code=404, detail="BoQ item not found")
    prev_price=item.unit_price
    for k,v in payload.model_dump(exclude_unset=True).items():
        setattr(item,k,v)
    # recalculate total deterministically
    if item.quantity and item.unit_price:
        item.total_price=float(calculate_line_total(Decimal(str(item.quantity)), Decimal(str(item.unit_price))))
        item.status="PRICED"
    elif item.unit_price is None:
        item.status="UNPRICED"
        item.total_price=None
    db.commit(); db.refresh(item)
    if prev_price != item.unit_price:
        log_audit(db, user.id, "BOQ_PRICE_UPDATED", "boq_items", str(item.id), str(prev_price), str(item.unit_price), request_id=getattr(request.state,"request_id",None))
    return item

@router.delete("/tenders/{tender_id}/boq/{item_id}", status_code=204)
def delete_boq_item(tender_id: uuid.UUID, item_id: uuid.UUID, request: Request, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    tender=db.query(Tender).filter(Tender.id==tender_id, Tender.owner_id==user.id).first()
    if not tender: raise HTTPException(status_code=404, detail="Tender not found")
    item=db.query(BoqItem).filter(BoqItem.id==item_id, BoqItem.tender_id==tender_id).first()
    if not item: raise HTTPException(status_code=404, detail="BoQ item not found")
    db.delete(item); db.commit()
    log_audit(db, user.id, "BOQ_ITEM_DELETED", "boq_items", str(item_id), None, None, request_id=getattr(request.state,"request_id",None))
    return None

@router.post("/tenders/{tender_id}/boq/bulk", response_model=dict)
def bulk_boq(tender_id: uuid.UUID, payload: List[BoqCreate], request: Request, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    tender=db.query(Tender).filter(Tender.id==tender_id, Tender.owner_id==user.id).first()
    if not tender: raise HTTPException(status_code=404, detail="Tender not found")
    created=[]
    for p in payload:
        total=float(calculate_line_total(Decimal(str(p.quantity)), Decimal(str(p.unit_price)))) if p.quantity and p.unit_price else None
        item=BoqItem(tender_id=tender_id, item_number=p.item_number, description=p.description, specification=p.specification, unit=p.unit, quantity=p.quantity, unit_price=p.unit_price, total_price=total, status="UNPRICED" if p.unit_price is None else "PRICED")
        db.add(item); created.append(item)
    db.commit()
    for c in created: db.refresh(c)
    log_audit(db, user.id, "BOQ_BULK_CREATED", "boq_items", str(tender_id), None, f"{len(created)} items", request_id=getattr(request.state,"request_id",None))
    return {"created": len(created), "items":[BoqResponse.model_validate(i) for i in created]}
