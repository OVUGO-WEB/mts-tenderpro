from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import date, timedelta, datetime
from ..core.enterprise_security import escape_like
import re
from collections import Counter
from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.tender import Tender, BoqItem
from ..models.supplier import Supplier, SupplierQuote

router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])

@router.get("/overview", response_model=dict)
def overview(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tenders=db.query(Tender).filter(Tender.owner_id==user.id).all()
    total=len(tenders)
    by_status=Counter(t.status for t in tenders)
    by_entity=Counter(t.procuring_entity for t in tenders if t.procuring_entity)
    total_value=sum(float(t.estimated_value or 0) for t in tenders)
    avg_value= total_value/total if total else 0
    # award tracking mock — since no awards yet, use status as proxy
    won=by_status.get("AWARDED",0)
    lost=by_status.get("LOST",0)
    submitted=by_status.get("SUBMITTED",0)+won+lost
    win_rate= (won / submitted *100) if submitted else 0
    # seasonality — by month
    by_month=Counter(t.created_at.month for t in tenders if t.created_at)
    return {
        "total_tenders": total,
        "by_status": dict(by_status),
        "by_entity": dict(by_entity.most_common(10)),
        "total_value": total_value,
        "avg_value": avg_value,
        "currency":"NAD",
        "win_rate": round(win_rate,1),
        "won": won, "lost": lost, "submitted": submitted,
        "by_month": dict(by_month),
        "note": "Historical evidence (§41) — distinguishes evidence from prediction. As you record AWARDED/LOST + actual cost/profit (§40), win patterns emerge: 'Your win rate is highest on supply tenders below NAD X with margins Y-Z%'."
    }

@router.get("/suppliers", response_model=dict)
def supplier_analytics(db: Session = Depends(get_db), user: User=Depends(get_current_user)):
    suppliers=db.query(Supplier).filter(Supplier.owner_id==user.id).all()
    sids=[s.id for s in suppliers]
    quotes=db.query(SupplierQuote).filter(SupplierQuote.supplier_id.in_(sids)).all() if sids else []
    by_supplier=Counter(q.supplier_id for q in quotes)
    # competitiveness — avg price per product
    perf=[]
    for s in suppliers:
        qs=[q for q in quotes if q.supplier_id==s.id]
        avg_price=sum(float(q.unit_price) for q in qs)/len(qs) if qs else None
        perf.append({"supplier_id":str(s.id),"company":s.company_name,"quotes":len(qs),"avg_price":avg_price,"reliability":s.reliability_score,"response":s.response_rate,"location":s.location})
    perf=sorted(perf, key=lambda x: x["quotes"], reverse=True)
    return {"suppliers": perf, "total_quotes": len(quotes), "insight":"Historical price competitiveness + response speed inform ranking (§19). Future RFQs auto-rank by technical match + price + delivery + location."}

@router.get("/pricing/history", response_model=dict)
def pricing_history(q: str=Query(..., min_length=2), db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    # search verified price history
    suppliers=db.query(Supplier).filter(Supplier.owner_id==user.id).all()
    sids=[s.id for s in suppliers]
    quotes=db.query(SupplierQuote).filter(SupplierQuote.supplier_id.in_(sids), SupplierQuote.product_name.ilike(f"%{escape_like(q)}%")).order_by(SupplierQuote.created_at.desc()).limit(20).all() if sids else []
    # price trend — simple avg over time
    trend=[]
    for qq in quotes:
        trend.append({"product":qq.product_name,"price":float(qq.unit_price),"date":qq.created_at.date().isoformat() if qq.created_at else None,"supplier":str(qq.supplier_id)})
    avg= sum(float(x.unit_price) for x in quotes)/len(quotes) if quotes else None
    return {"query":q, "avg_price":avg, "count":len(quotes), "trend":trend, "note":"Price memory (§21): Unknown Item → Supplier Search → Verified Price → Price Memory → Future Tender Automatic Match. Every price stores Product/Normalized/Supplier/Price/Currency/VAT/Date/Spec/Qty/LeadTime/Confidence/VerifiedBy/Tender."}

@router.get("/similar", response_model=dict)
def similar_tenders(tender_id: str=Query(..., description="Tender ID to find similar"), db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    import uuid
    try: tid=uuid.UUID(tender_id)
    except: return {"error":"Invalid tender_id"}
    base=db.query(Tender).filter(Tender.id==tid, Tender.owner_id==user.id).first()
    if not base: return {"error":"Tender not found"}
    all_tenders=db.query(Tender).filter(Tender.owner_id==user.id, Tender.id!=tid).all()
    # naive similarity: title token overlap + category + entity + BoQ description
    base_tokens=set(re.findall(r'\w+', (base.title or "").lower()))
    base_boq=set((b.description or "").lower() for b in db.query(BoqItem).filter(BoqItem.tender_id==tid).all())
    scored=[]
    for t in all_tenders:
        tokens=set(re.findall(r'\w+', (t.title or "").lower()))
        jaccard= len(base_tokens & tokens)/len(base_tokens | tokens) if base_tokens|tokens else 0
        bonus=0
        if base.procurement_category and t.procurement_category==base.procurement_category: bonus+=0.2
        if base.procuring_entity and t.procuring_entity==base.procuring_entity: bonus+=0.15
        t_boq=set((b.description or "").lower() for b in db.query(BoqItem).filter(BoqItem.tender_id==t.id).all())
        boq_overlap= len(base_boq & t_boq)/len(base_boq|t_boq) if base_boq|t_boq else 0
        score= round((jaccard*0.6 + boq_overlap*0.4 + bonus)*100,1)
        if score>15:
            scored.append({"id":str(t.id),"tender_number":t.tender_number,"title":t.title,"procuring_entity":t.procuring_entity,"status":t.status,"score":score,"matching":f"Title {round(jaccard*100)}% + BoQ {round(boq_overlap*100)}% + category/entity bonus"})
    scored=sorted(scored, key=lambda x: x["score"], reverse=True)[:10]
    return {"base":str(base.id),"base_title":base.title,"similar":scored, "total":len(scored)}
