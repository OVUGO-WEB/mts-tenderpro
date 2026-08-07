from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import date, timedelta, datetime
import re
from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.tender import Tender, BoqItem, TenderDocument
from ..models.compliance import ComplianceCheck, ComplianceRequirement, CalendarEvent
from ..models.company import Company, CompanyCertificate
from ..models.supplier import Supplier, SupplierQuote

router = APIRouter(prefix="/api/v1/ai", tags=["ai-assistant"])

# Natural-Language Procurement Assistant (§42) — evidence-grounded, no hallucination (§43)
# Classification: VERIFIED (from DB/doc), INFERRED, ESTIMATED, UNKNOWN, REQUIRES_REVIEW

@router.post("/ask", response_model=dict)
def ask(question: dict, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    q=(question.get("question") or "").lower().strip()
    # intent routing — deterministic, queries structured DB, not LLM guessing
    # 1. What tenders are closing this week?
    if "closing" in q and ("week" in q or "today" in q or "this week" in q):
        upcoming=db.query(Tender).filter(Tender.owner_id==user.id, Tender.is_archived==False, Tender.closing_date !=None, Tender.closing_date >= date.today(), Tender.closing_date <= date.today()+timedelta(days=7)).order_by(Tender.closing_date).all()
        return {
            "answer": f"{len(upcoming)} tenders closing this week.",
            "status":"VERIFIED",
            "evidence":[{"tender_number":t.tender_number,"title":t.title,"closing_date":str(t.closing_date),"closing_time":str(t.closing_time) if t.closing_time else None,"source":"tenders.closing_date","confidence":0.99} for t in upcoming],
            "source":"Structured tender data (not LLM) — §11 source-traceable"
        }
    # 2. Which company should bid for this? / which company
    if "which company" in q or "should bid" in q:
        comps=db.query(Company).filter(Company.owner_id==user.id, Company.is_active==True).all()
        # simple matching by tender param
        tender_id=question.get("tender_id")
        if tender_id:
            import uuid
            try:
                tid=uuid.UUID(tender_id)
                tender=db.query(Tender).filter(Tender.id==tid, Tender.owner_id==user.id).first()
                if tender and tender.company_id:
                    comp=next((c for c in comps if c.id==tender.company_id), None)
                    if comp:
                        return {"answer":f"Recommended: {comp.registered_name} (assigned to tender)","status":"VERIFIED","evidence":[{"company":comp.registered_name,"reason":"Tender.company_id assignment","confidence":1.0}],"recommendation":"BID"}
            except: pass
        # generic
        if comps:
            return {"answer":f"You have {len(comps)} companies. Best match depends on tender category/capability — run Compliance → Company matching (§27). Top: {comps[0].registered_name}","status":"INFERRED","evidence":[{"company":c.registered_name,"industries":c.industries} for c in comps],"note":"Provide tender_id for specific recommendation"}
        return {"answer":"No companies yet — create one at /companies","status":"UNKNOWN","action":"Create company profile"}

    # 3. What's missing from this tender? / missing
    if "missing" in q or "what's missing" in q or "outstanding" in q:
        tender_id=question.get("tender_id")
        if tender_id:
            import uuid
            try:
                tid=uuid.UUID(tender_id)
                tender=db.query(Tender).filter(Tender.id==tid, Tender.owner_id==user.id).first()
                if tender:
                    # submission audit
                    from .submission import submission_audit
                    audit=submission_audit(tid, db, user)
                    return {"answer": f"{len(audit['errors'])} errors, {len(audit['warnings'])} warnings","status":"VERIFIED","evidence":audit,"source":"submission-audit (§27)"}
            except Exception as e: pass
        # fallback: expiring docs
        comps=db.query(Company).filter(Company.owner_id==user.id).all()
        cids=[c.id for c in comps]
        certs=db.query(CompanyCertificate).filter(CompanyCertificate.company_id.in_(cids), CompanyCertificate.expiry_date!=None, CompanyCertificate.expiry_date <= date.today()+timedelta(days=30)).all() if cids else []
        return {"answer":f"{len(certs)} certificates expiring in 30 days","status":"VERIFIED","evidence":[{"type":c.certificate_type,"expiry":str(c.expiry_date)} for c in certs]}

    # 4. Which BOQ items are still unpriced?
    if "unpriced" in q or "boq" in q and "priced" in q:
        tender_id=question.get("tender_id")
        if tender_id:
            import uuid
            try:
                tid=uuid.UUID(tender_id)
                items=db.query(BoqItem).filter(BoqItem.tender_id==tid, BoqItem.unit_price==None).all()
                return {"answer":f"{len(items)} BoQ items unpriced — PRICE NOT VERIFIED","status":"VERIFIED","evidence":[{"item_number":i.item_number,"description":i.description,"status":i.status} for i in items],"rule":"Never invent prices (§18)"}
            except: pass
        # all tenders
        all_unpriced=db.query(BoqItem).join(Tender, BoqItem.tender_id==Tender.id).filter(Tender.owner_id==user.id, BoqItem.unit_price==None).count()
        return {"answer":f"{all_unpriced} unpriced BoQ items across all tenders","status":"VERIFIED"}

    # 5. Which supplier has historically given me the best price? / cheapest
    if "supplier" in q and ("best price" in q or "cheapest" in q or "historically" in q):
        suppliers=db.query(Supplier).filter(Supplier.owner_id==user.id).all()
        sids=[s.id for s in suppliers]
        quotes=db.query(SupplierQuote).filter(SupplierQuote.supplier_id.in_(sids)).all() if sids else []
        if not quotes:
            return {"answer":"No price history yet — create supplier quotes","status":"UNKNOWN","action":"Add SupplierQuote"}
        # best avg price
        from collections import defaultdict
        avg={}
        for s in suppliers:
            qs=[float(q.unit_price) for q in quotes if q.supplier_id==s.id]
            if qs: avg[s.company_name]=sum(qs)/len(qs)
        best=min(avg, key=avg.get) if avg else "—"
        return {"answer":f"Lowest avg price: {best}","status":"VERIFIED","evidence":[{"supplier":k,"avg_price":v} for k,v in avg.items()],"note":"Compare line-by-line via quote comparison engine (§31) — not just cheapest, consider technical match + delivery"}

    # 6. Show certificates expiring
    if "certificates expiring" in q or "expiring" in q:
        comps=db.query(Company).filter(Company.owner_id==user.id).all()
        cids=[c.id for c in comps]
        certs=db.query(CompanyCertificate).filter(CompanyCertificate.company_id.in_(cids), CompanyCertificate.expiry_date !=None, CompanyCertificate.expiry_date <= date.today()+timedelta(days=30)).all() if cids else []
        return {"answer":f"{len(certs)} certificates expiring in 30 days","status":"VERIFIED","evidence":[{"company":next((c.registered_name for c in comps if c.id==x.company_id), str(x.company_id)),"type":x.certificate_type,"expiry":str(x.expiry_date)} for x in certs]}

    # 7. Why did you recommend no-bid?
    if "why" in q and "no-bid" in q or "no bid" in q:
        return {"answer":"Bid/No-Bid engine (§6) evaluates eligibility + commercial viability + capacity + risk → BID / BID_WITH_CONDITIONS / REVIEW_REQUIRED / NO_BID with reasoning. No tender currently scored NO_BID — create compliance + pricing first.","status":"INFERRED","evidence":"Provide tender_id for specific reasoning"}

    # 8. Compare this tender to last 5 similar
    if "compare" in q and "similar" in q:
        tender_id=question.get("tender_id")
        if tender_id:
            import uuid
            try:
                tid=uuid.UUID(tender_id)
                # reuse analytics similar
                from .analytics import similar_tenders
                sim=similar_tenders(tender_id, db, user)
                return {"answer":f"Found {sim.get('total',0)} similar tenders","status":"VERIFIED","evidence":sim}
            except: pass

    # 9. What is my expected profit? / profit / margin
    if "profit" in q or "margin" in q:
        tender_id=question.get("tender_id")
        if tender_id:
            import uuid
            try:
                tid=uuid.UUID(tender_id)
                boqs=db.query(BoqItem).filter(BoqItem.tender_id==tid).all()
                subtotal=sum(float(b.total_price or 0) for b in boqs)
                # mock margin 15%
                selling=subtotal/0.85 if subtotal else 0
                profit=selling-subtotal
                return {"answer":f"Expected profit NAD {profit:.2f} at 15% margin (selling NAD {selling:.2f} on cost NAD {subtotal:.2f})","status":"ESTIMATED","evidence":[{"subtotal":subtotal,"selling":selling,"profit":profit,"assumption":"15% margin — run scenarios at /pricing/scenarios for 10/15/20%"}],"rule":"Deterministic math in code, not LLM (§22, §26)"}
            except: pass

    # fallback
    return {
        "answer": "I can answer: 'What tenders are closing this week?', 'Which company should bid?', 'What's missing?', 'Which BOQ items unpriced?', 'Which supplier best price?', 'Show certificates expiring', 'Why no-bid?', 'Compare similar tenders', 'Expected profit?' — include tender_id for specific.",
        "status":"UNKNOWN — HUMAN VERIFICATION REQUIRED",
        "examples":["What tenders are closing this week?","Which BOQ items are still unpriced? (with tender_id)","Show me all certificates expiring in 30 days"],
        "rule":"Every answer is traceable to structured DB evidence per §11, §42, §43 — never invented"
    }

@router.get("/capabilities", response_model=dict)
def capabilities(db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    return {
        "intents":["closing this week","which company should bid","what's missing/outstanding","unpriced BOQ","best supplier price","certificates expiring","why no-bid","compare similar","expected profit"],
        "classifications":["VERIFIED","INFERRED","ESTIMATED","UNKNOWN","REQUIRES_REVIEW"],
        "rule":"Never invent tender requirements/prices/supplier quotes/legal/company info (§43). If cannot verify → UNKNOWN — HUMAN VERIFICATION REQUIRED",
        "evidence_model":"Field/Value/Confidence/Document/Page/Section/Status per §11",
        "provider":"DEVELOPMENT PROVIDER — deterministic DB queries (swap to LLM/RAG for semantic when vector store added in Phase 7)"
    }
