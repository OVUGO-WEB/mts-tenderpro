from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
import uuid
from datetime import date, datetime
from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.tender import Tender, BoqItem
from ..models.supplier import Supplier
from ..models.rfq import RFQ, RFQItem, RFQRecipient
from ..services.audit import log_audit
from pydantic import BaseModel
from typing import Optional, List

router = APIRouter(prefix="/api/v1", tags=["rfqs"])

class RFQCreate(BaseModel):
    supplier_id: uuid.UUID
    tender_id: uuid.UUID
    boq_item_ids: List[uuid.UUID] = []
    required_by: Optional[date]=None
    quote_deadline: Optional[date]=None
    vat_required: bool=True
    delivery_required: bool=True
    warranty_required: Optional[str]=None
    notes: Optional[str]=None

class QuoteUpdate(BaseModel):
    quoted_price: Optional[float]=None
    quoted_vat: Optional[float]=None
    quoted_delivery: Optional[float]=None
    quoted_lead_time: Optional[int]=None

def gen_rfq_number(db: Session) -> str:
    count=db.query(RFQ).count()+1
    return f"RFQ-{date.today().year}-{count:04d}"

@router.post("/rfqs", status_code=201)
def create_rfq(payload: RFQCreate, request: Request, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    tender=db.query(Tender).filter(Tender.id==payload.tender_id, Tender.owner_id==user.id).first()
    if not tender: raise HTTPException(status_code=404, detail="Tender not found")
    sup=db.query(Supplier).filter(Supplier.id==payload.supplier_id, Supplier.owner_id==user.id).first()
    if not sup: raise HTTPException(status_code=404, detail="Supplier not found")
    rfq=RFQ(owner_id=user.id, tender_id=payload.tender_id, supplier_id=payload.supplier_id, rfq_number=gen_rfq_number(db), required_by=payload.required_by, quote_deadline=payload.quote_deadline, vat_required=payload.vat_required, delivery_required=payload.delivery_required, warranty_required=payload.warranty_required, notes=payload.notes)
    db.add(rfq); db.flush()
    # add items
    for bid in payload.boq_item_ids:
        boq=db.query(BoqItem).filter(BoqItem.id==bid, BoqItem.tender_id==payload.tender_id).first()
        if boq:
            item=RFQItem(rfq_id=rfq.id, boq_item_id=boq.id, description=boq.description, specification=boq.specification, quantity=float(boq.quantity) if boq.quantity else None, unit=boq.unit)
            db.add(item)
    # if no boq ids, create empty placeholder to allow manual
    if not payload.boq_item_ids:
        # ensure at least tender context
        pass
    db.commit(); db.refresh(rfq)
    log_audit(db, user.id, "RFQ_CREATED", "rfqs", str(rfq.id), None, rfq.rfq_number, request_id=getattr(request.state,"request_id",None))
    return {"id":str(rfq.id), "rfq_number":rfq.rfq_number, "supplier":sup.company_name, "status":rfq.status}

@router.get("/rfqs", response_model=dict)
def list_rfqs(db: Session=Depends(get_db), user: User=Depends(get_current_user), tender_id: Optional[uuid.UUID]=None, supplier_id: Optional[uuid.UUID]=None):
    q=db.query(RFQ).filter(RFQ.owner_id==user.id)
    if tender_id: q=q.filter(RFQ.tender_id==tender_id)
    if supplier_id: q=q.filter(RFQ.supplier_id==supplier_id)
    items=q.order_by(RFQ.created_at.desc()).all()
    return {"items":[{"id":str(r.id),"rfq_number":r.rfq_number,"supplier_id":str(r.supplier_id),"tender_id":str(r.tender_id),"status":r.status,"quote_deadline":r.quote_deadline.isoformat() if r.quote_deadline else None,"created_at":r.created_at} for r in items], "total":len(items)}

@router.get("/rfqs/{rfq_id}", response_model=dict)
def get_rfq(rfq_id: uuid.UUID, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    rfq=db.query(RFQ).filter(RFQ.id==rfq_id, RFQ.owner_id==user.id).first()
    if not rfq: raise HTTPException(status_code=404, detail="RFQ not found")
    items=db.query(RFQItem).filter(RFQItem.rfq_id==rfq_id).all()
    sup=db.query(Supplier).filter(Supplier.id==rfq.supplier_id).first() if rfq.supplier_id else None
    recipients=db.query(RFQRecipient).filter(RFQRecipient.rfq_id==rfq_id).all()
    return {
        "id":str(rfq.id),
        "rfq_number":rfq.rfq_number,
        "ref":rfq.ref,
        "tender_id":str(rfq.tender_id),
        "supplier":sup.company_name if sup else (str(rfq.supplier_id) if rfq.supplier_id else None),
        "status":rfq.status,
        "due_at":rfq.due_at,
        "notes":rfq.notes,
        "items":[{"id":str(i.id),"line_code":i.line_code,"recipient_id":str(i.recipient_id) if i.recipient_id else None,"description":i.description,"quantity":float(i.quantity) if i.quantity else None,"unit":i.unit,"quoted_price":float(i.quoted_price) if i.quoted_price else None,"is_quoted":i.is_quoted} for i in items],
        "recipient_count":len(recipients),
        "recipients":[{
            "id":str(r.id),
            "supplier_id":str(r.supplier_id),
            "supplier_name":(db.query(Supplier).filter(Supplier.id==r.supplier_id).first() or Supplier()).company_name,
            "to_email":r.to_email,
            "reply_alias":r.reply_alias,
            "status":r.status,
            "item_count":db.query(RFQItem).filter(RFQItem.recipient_id==r.id).count(),
            "sent_at":r.sent_at,
            "replied_at":r.replied_at,
        } for r in recipients],
    }

@router.post("/rfqs/{rfq_id}/send", response_model=dict)
def send_rfq(rfq_id: uuid.UUID, request: Request, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    rfq=db.query(RFQ).filter(RFQ.id==rfq_id, RFQ.owner_id==user.id).first()
    if not rfq: raise HTTPException(status_code=404, detail="RFQ not found")
    rfq.status="SENT"; rfq.sent_at=datetime.utcnow(); db.commit()
    log_audit(db, user.id, "RFQ_SENT", "rfqs", str(rfq.id), None, rfq.rfq_number, request_id=getattr(request.state,"request_id",None))
    # generate messages (not auto-sent — requires human approval per spec §20)
    sup=db.query(Supplier).filter(Supplier.id==rfq.supplier_id).first()
    items=db.query(RFQItem).filter(RFQItem.rfq_id==rfq_id).all()
    tender=db.query(Tender).filter(Tender.id==rfq.tender_id).first()
    msg=f"Hello {sup.contact_person or sup.company_name}, please quote urgently for {len(items)} items for tender {tender.tender_number} closing {tender.closing_date}. Include VAT, delivery, lead time. RFQ {rfq.rfq_number}. Reply by {rfq.quote_deadline}."
    email=f"Subject: RFQ {rfq.rfq_number} — {tender.title}\nTo: {sup.email}\n\n{msg}\n\nItems:\n" + "\n".join([f"- {it.description} qty {it.quantity} {it.unit or ''}" for it in items])
    return {"status":"SENT","rfq_number":rfq.rfq_number,"whatsapp_message":msg,"email_draft":email, "note":"Human approval required before sending per spec §20 — copy/paste to WhatsApp/Email"}

@router.put("/rfqs/{rfq_id}/items/{item_id}", response_model=dict)
def update_quote(rfq_id: uuid.UUID, item_id: uuid.UUID, payload: QuoteUpdate, request: Request, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    rfq=db.query(RFQ).filter(RFQ.id==rfq_id, RFQ.owner_id==user.id).first()
    if not rfq: raise HTTPException(status_code=404, detail="RFQ not found")
    item=db.query(RFQItem).filter(RFQItem.id==item_id, RFQItem.rfq_id==rfq_id).first()
    if not item: raise HTTPException(status_code=404, detail="RFQ item not found")
    if payload.quoted_price is not None: item.quoted_price=payload.quoted_price; item.is_quoted=True
    if payload.quoted_vat is not None: item.quoted_vat=payload.quoted_vat
    if payload.quoted_delivery is not None: item.quoted_delivery=payload.quoted_delivery
    if payload.quoted_lead_time is not None: item.quoted_lead_time=payload.quoted_lead_time
    db.commit(); db.refresh(item)
    # if all items quoted, mark rfq replied
    remaining=db.query(RFQItem).filter(RFQItem.rfq_id==rfq_id, RFQItem.is_quoted==False).count()
    if remaining==0: rfq.status="REPLIED"; db.commit()
    return {"id":str(item.id),"quoted_price":float(item.quoted_price) if item.quoted_price else None,"is_quoted":item.is_quoted,"rfq_status":rfq.status}
