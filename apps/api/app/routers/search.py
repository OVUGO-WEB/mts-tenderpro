from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_
from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.tender import Tender, TenderDocument, BoqItem
from ..models.supplier import Supplier, SupplierQuote
from ..core.enterprise_security import escape_like

router = APIRouter(prefix="/api/v1/search", tags=["search"])

@router.get("", response_model=dict)
def search(q: str=Query(..., min_length=2), db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    # Full-text + semantic placeholder — Postgres FTS (§54)
    # For now: ilike across tenders, docs, BoQ, suppliers, quotes
    escaped_q = escape_like(q)
    tenders=db.query(Tender).filter(Tender.owner_id==user.id, or_(Tender.title.ilike(f"%{escaped_q}%"), Tender.tender_number.ilike(f"%{escaped_q}%"), Tender.procuring_entity.ilike(f"%{escaped_q}%"))).limit(10).all()
    boqs=db.query(BoqItem).join(Tender, BoqItem.tender_id==Tender.id).filter(Tender.owner_id==user.id, BoqItem.description.ilike(f"%{escaped_q}%")).limit(10).all()
    suppliers=db.query(Supplier).filter(Supplier.owner_id==user.id, Supplier.company_name.ilike(f"%{escaped_q}%")).limit(5).all()
    quotes=db.query(SupplierQuote).join(Supplier, SupplierQuote.supplier_id==Supplier.id).filter(Supplier.owner_id==user.id, SupplierQuote.product_name.ilike(f"%{escaped_q}%")).limit(10).all()
    return {
        "query": q,
        "tenders": [{"id":str(t.id),"tender_number":t.tender_number,"title":t.title,"entity":t.procuring_entity,"status":t.status} for t in tenders],
        "boq": [{"id":str(b.id),"tender_id":str(b.tender_id),"description":b.description,"quantity":float(b.quantity) if b.quantity else None,"price":float(b.unit_price) if b.unit_price else None} for b in boqs],
        "suppliers": [{"id":str(s.id),"company":s.company_name,"location":s.location} for s in suppliers],
        "quotes": [{"product":qq.product_name,"price":float(qq.unit_price),"supplier":str(qq.supplier_id)} for qq in quotes],
        "note": "Postgres full-text + semantic (§54) — add OpenSearch only when demonstrated (§30). Tender similarity via /analytics/similar"
    }
