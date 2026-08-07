from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from datetime import date, datetime, timedelta
import uuid
from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.tender import Tender
from ..models.compliance import CalendarEvent
from ..models.company import CompanyCertificate, Company
from pydantic import BaseModel
from typing import Optional

router = APIRouter(prefix="/api/v1/calendar", tags=["calendar"])

class EventCreate(BaseModel):
    title: str
    event_type: str
    event_date: datetime
    tender_id: Optional[uuid.UUID]=None
    location: Optional[str]=None
    notes: Optional[str]=None

@router.post("", status_code=201)
def create_event(payload: EventCreate, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    ev=CalendarEvent(owner_id=user.id, **payload.model_dump())
    db.add(ev); db.commit(); db.refresh(ev)
    return {"id":str(ev.id),"title":ev.title,"event_type":ev.event_type,"event_date":ev.event_date}

@router.get("", response_model=dict)
def list_events(db: Session=Depends(get_db), user: User=Depends(get_current_user), from_date: Optional[date]=Query(None), to_date: Optional[date]=Query(None), upcoming_days: int=Query(30)):
    q=db.query(CalendarEvent).filter(CalendarEvent.owner_id==user.id)
    # also auto-generate from tenders closing dates
    tenders=db.query(Tender).filter(Tender.owner_id==user.id, Tender.is_archived==False, Tender.closing_date !=None).all()
    auto=[]
    for t in tenders:
        dt=datetime.combine(t.closing_date, t.closing_time or datetime.min.time())
        days_left=(t.closing_date - date.today()).days
        auto.append({"id":str(t.id), "title":f"Closing: {t.tender_number} — {t.title}", "event_type":"CLOSING", "event_date":dt, "tender_id":str(t.id), "location":t.submission_address, "days_left":days_left, "is_tender":True})
    # auto expiry
    companies=db.query(Company).filter(Company.owner_id==user.id).all()
    cids=[c.id for c in companies]
    certs=db.query(CompanyCertificate).filter(CompanyCertificate.company_id.in_(cids), CompanyCertificate.expiry_date !=None).all() if cids else []
    for cert in certs:
        days_left=(cert.expiry_date - date.today()).days
        if -7 <= days_left <= 30:
            comp=next((c for c in companies if c.id==cert.company_id), None)
            auto.append({"id":str(cert.id), "title":f"Expiry: {cert.certificate_type} — {comp.registered_name if comp else ''}", "event_type":"EXPIRY", "event_date":datetime.combine(cert.expiry_date, datetime.min.time()), "days_left":days_left, "is_tender":False})
    # DB events
    db_events=q.order_by(CalendarEvent.event_date).all()
    for ev in db_events:
        auto.append({"id":str(ev.id), "title":ev.title, "event_type":ev.event_type, "event_date":ev.event_date, "tender_id":str(ev.tender_id) if ev.tender_id else None, "is_tender":False})
    # filter upcoming
    upcoming=[e for e in auto if e["event_date"].date() >= date.today() and e["event_date"].date() <= date.today()+timedelta(days=upcoming_days)]
    upcoming=sorted(upcoming, key=lambda x: x["event_date"])
    auto_sorted=sorted(auto, key=lambda x: x["event_date"])
    return {"upcoming":upcoming, "all":auto_sorted, "total":len(auto), "upcoming_total":len(upcoming)}

@router.get("/countdown/{tender_id}", response_model=dict)
def countdown(tender_id: uuid.UUID, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    from fastapi import HTTPException
    t=db.query(Tender).filter(Tender.id==tender_id, Tender.owner_id==user.id).first()
    if not t or not t.closing_date: raise HTTPException(status_code=404, detail="Tender not found or no closing date")
    now=datetime.utcnow().date()
    days_left=(t.closing_date - now).days
    urgent=days_left<=2
    return {"tender_id":str(t.id), "closing_date":t.closing_date.isoformat(), "closing_time":t.closing_time.isoformat() if t.closing_time else None, "days_left":days_left, "urgent":urgent, "display": f"{max(days_left,0)} DAYS" + (f" — {t.closing_time}" if t.closing_time else "")}
