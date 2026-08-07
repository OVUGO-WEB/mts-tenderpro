from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import date, time, datetime
import uuid

class TenderCreate(BaseModel):
    tender_number: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=1000)
    procuring_entity: Optional[str] = None
    source: Optional[str] = None
    source_url: Optional[str] = None
    publication_date: Optional[date] = None
    closing_date: Optional[date] = None
    closing_time: Optional[time] = None
    submission_method: Optional[str] = None
    submission_address: Optional[str] = None
    estimated_value: Optional[float] = None
    currency: str = "NAD"
    procurement_category: Optional[str] = None
    location: Optional[str] = None
    company_id: Optional[uuid.UUID] = None
    notes: Optional[str] = None

class TenderUpdate(BaseModel):
    tender_number: Optional[str] = None
    title: Optional[str] = None
    procuring_entity: Optional[str] = None
    source: Optional[str] = None
    closing_date: Optional[date] = None
    closing_time: Optional[time] = None
    status: Optional[str] = None
    bid_decision: Optional[str] = None
    company_id: Optional[uuid.UUID] = None
    notes: Optional[str] = None

VALID_STATUSES = ["DISCOVERED","SCREENING","REVIEWING","BID_NO_BID","DOCUMENT_ANALYSIS","RFQS_SENT","PRICING","COMPLIANCE","INTERNAL_REVIEW","READY","SUBMITTED","AWAITING_AWARD","AWARDED","LOST","CANCELLED","WITHDRAWN"]

class TenderResponse(BaseModel):
    id: uuid.UUID
    tender_number: str
    title: str
    procuring_entity: Optional[str]
    source: Optional[str]
    closing_date: Optional[date]
    closing_time: Optional[time]
    submission_method: Optional[str]
    estimated_value: Optional[float]
    currency: str
    status: str
    bid_decision: Optional[str]
    bid_score: Optional[int]
    risk_score: Optional[str]
    company_id: Optional[uuid.UUID]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class TenderListResponse(BaseModel):
    items: List[TenderResponse]
    total: int
    page: int
    page_size: int
