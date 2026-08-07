from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
import uuid
from datetime import date
from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.tender import Tender
from ..models.award import TenderAward, Notification
from ..services.audit import log_audit
from pydantic import BaseModel
from typing import Optional

router = APIRouter(prefix="/api/v1", tags=["awards"])

class AwardCreate(BaseModel):
    outcome: str  # AWARDED, LOST, CANCELLED, DISQUALIFIED, WITHDRAWN, NO_DECISION
    awarded_value: Optional[float]=None
    bid_value: Optional[float]=None
    actual_cost: Optional[float]=None
    winning_supplier: Optional[str]=None
    reason_for_loss: Optional[str]=None
    lessons_learned: Optional[str]=None
    award_date: Optional[date]=None

@router.post("/tenders/{tender_id}/award", response_model=dict)
def set_award(tender_id: uuid.UUID, payload: AwardCreate, request: Request, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    tender=db.query(Tender).filter(Tender.id==tender_id, Tender.owner_id==user.id).first()
    if not tender: raise HTTPException(status_code=404, detail="Tender not found")
    existing=db.query(TenderAward).filter(TenderAward.tender_id==tender_id).first()
    profit=None
    margin=None
    if payload.awarded_value is not None and payload.actual_cost is not None:
        profit=payload.awarded_value - payload.actual_cost
        margin= (profit / payload.awarded_value *100) if payload.awarded_value else None
    elif payload.bid_value is not None and payload.actual_cost is not None:
        profit=payload.bid_value - payload.actual_cost
        margin= (profit / payload.bid_value *100) if payload.bid_value else None
    if existing:
        for k,v in payload.model_dump(exclude_unset=True).items():
            setattr(existing, k, v)
        existing.profit=profit
        existing.margin=margin
        db.commit(); db.refresh(existing)
        tender.status=payload.outcome if payload.outcome in ["AWARDED","LOST","CANCELLED","WITHDRAWN"] else tender.status
        db.commit()
        log_audit(db, user.id, "AWARD_UPDATED", "tender_awards", str(existing.id), None, payload.outcome, request_id=getattr(request.state,"request_id",None))
        return {"id":str(existing.id),"outcome":existing.outcome,"profit":float(existing.profit) if existing.profit else None,"margin":float(existing.margin) if existing.margin else None}
    award=TenderAward(tender_id=tender_id, owner_id=user.id, outcome=payload.outcome, awarded_value=payload.awarded_value, bid_value=payload.bid_value, actual_cost=payload.actual_cost, winning_supplier=payload.winning_supplier, reason_for_loss=payload.reason_for_loss, lessons_learned=payload.lessons_learned, award_date=payload.award_date, profit=profit, margin=margin)
    db.add(award)
    tender.status=payload.outcome if payload.outcome in ["AWARDED","LOST","CANCELLED","WITHDRAWN"] else tender.status
    # create notification
    notif=Notification(owner_id=user.id, tender_id=tender_id, type="AWARD", title=f"Tender {tender.tender_number} {payload.outcome}", message=payload.reason_for_loss or payload.lessons_learned)
    db.add(notif)
    db.commit(); db.refresh(award)
    log_audit(db, user.id, "AWARD_CREATED", "tender_awards", str(award.id), None, payload.outcome, request_id=getattr(request.state,"request_id",None))
    return {"id":str(award.id),"outcome":award.outcome,"profit":float(award.profit) if award.profit else None,"margin":float(award.margin) if award.margin else None}

@router.get("/tenders/{tender_id}/award", response_model=dict)
def get_award(tender_id: uuid.UUID, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    award=db.query(TenderAward).filter(TenderAward.tender_id==tender_id).first()
    if not award: raise HTTPException(status_code=404, detail="No award yet")
    # check ownership via tender
    tender=db.query(Tender).filter(Tender.id==tender_id, Tender.owner_id==user.id).first()
    if not tender: raise HTTPException(status_code=404, detail="Tender not found")
    return {"id":str(award.id),"outcome":award.outcome,"awarded_value":float(award.awarded_value) if award.awarded_value else None,"bid_value":float(award.bid_value) if award.bid_value else None,"actual_cost":float(award.actual_cost) if award.actual_cost else None,"profit":float(award.profit) if award.profit else None,"margin":float(award.margin) if award.margin else None,"reason":award.reason_for_loss,"lessons":award.lessons_learned,"award_date":award.award_date.isoformat() if award.award_date else None}

@router.get("/awards", response_model=dict)
def list_awards(db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    awards=db.query(TenderAward).filter(TenderAward.owner_id==user.id).order_by(TenderAward.created_at.desc()).all()
    return {"items":[{"id":str(a.id),"tender_id":str(a.tender_id),"outcome":a.outcome,"profit":float(a.profit) if a.profit else None,"margin":float(a.margin) if a.margin else None,"award_date":a.award_date.isoformat() if a.award_date else None} for a in awards],"total":len(awards)}

@router.get("/notifications", response_model=dict)
def list_notifications(db: Session=Depends(get_db), user: User=Depends(get_current_user), unread_only: bool=Query(False)):
    q=db.query(Notification).filter(Notification.owner_id==user.id)
    if unread_only: q=q.filter(Notification.is_read==False)
    items=q.order_by(Notification.created_at.desc()).limit(50).all()
    return {"items":[{"id":str(n.id),"type":n.type,"title":n.title,"message":n.message,"is_read":n.is_read,"created_at":n.created_at} for n in items],"total":len(items),"unread": sum(1 for i in items if not i.is_read)}

@router.post("/notifications/{nid}/read", response_model=dict)
def mark_read(nid: uuid.UUID, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    n=db.query(Notification).filter(Notification.id==nid, Notification.owner_id==user.id).first()
    if not n: raise HTTPException(status_code=404, detail="Not found")
    n.is_read=True; db.commit()
    return {"id":str(n.id),"is_read":True}
