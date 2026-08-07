from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import date, timedelta
from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.tender import Tender
from ..models.company import Company, CompanyCertificate

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])

@router.get("/stats")
def dashboard_stats(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    total_tenders = db.query(Tender).filter(Tender.owner_id==user.id, Tender.is_archived==False).count()
    by_status = db.query(Tender.status, func.count(Tender.id)).filter(Tender.owner_id==user.id).group_by(Tender.status).all()
    total_value = db.query(func.coalesce(func.sum(Tender.estimated_value),0)).filter(Tender.owner_id==user.id, Tender.is_archived==False).scalar()
    companies = db.query(Company).filter(Company.owner_id==user.id, Company.is_active==True).count()
    closing_today = db.query(Tender).filter(Tender.owner_id==user.id, Tender.closing_date==date.today()).count()
    closing_week = db.query(Tender).filter(Tender.owner_id==user.id, Tender.closing_date != None, Tender.closing_date <= date.today() + timedelta(days=7), Tender.closing_date >= date.today()).count()
    # expiring docs
    expiring_soon = db.query(CompanyCertificate).join(Company, CompanyCertificate.company_id==Company.id).filter(Company.owner_id==user.id, CompanyCertificate.expiry_date != None, CompanyCertificate.expiry_date <= date.today()+timedelta(days=30)).count()
    return {
        "total_tenders": total_tenders,
        "by_status": {k:v for k,v in by_status},
        "total_value": float(total_value or 0),
        "companies": companies,
        "closing_today": closing_today,
        "closing_week": closing_week,
        "expiring_documents_30d": expiring_soon,
        "currency": "NAD",
        "timezone": "Africa/Windhoek",
    }
