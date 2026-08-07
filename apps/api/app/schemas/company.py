from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import date, datetime
import uuid

class CompanyCreate(BaseModel):
    registered_name: str = Field(min_length=1, max_length=300)
    trading_name: Optional[str] = None
    registration_number: Optional[str] = None
    company_type: Optional[str] = None
    date_established: Optional[date] = None
    physical_address: Optional[str] = None
    postal_address: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    tin: Optional[str] = None
    vat_number: Optional[str] = None
    vat_status: Optional[str] = None
    bank_name: Optional[str] = None
    bank_account_name: Optional[str] = None
    bank_account_number: Optional[str] = None  # will be encrypted
    bank_branch: Optional[str] = None
    bank_branch_code: Optional[str] = None
    bank_account_type: Optional[str] = None
    industries: Optional[str] = None
    product_categories: Optional[str] = None
    services: Optional[str] = None
    areas_of_operation: Optional[str] = None

class CompanyUpdate(CompanyCreate):
    pass

class CompanyResponse(BaseModel):
    id: uuid.UUID
    registered_name: str
    trading_name: Optional[str]
    registration_number: Optional[str]
    company_type: Optional[str]
    physical_address: Optional[str]
    contact_email: Optional[str]
    contact_phone: Optional[str]
    tin: Optional[str]
    vat_number: Optional[str]
    is_active: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True

class CompanyListResponse(BaseModel):
    items: List[CompanyResponse]
    total: int
