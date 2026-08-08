"""
Company-to-Tender Matching Router (§27)

GET /tenders/{tender_id}/company-match — returns ranked company matches with scoring
"""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.tender import Tender
from ..models.company import Company
from ..models.supplier import Supplier
from ..services.company_matching import evaluate_company_matches
from ..services.audit import log_audit
from ..services.metrics import metrics, timed

router = APIRouter(prefix="/api/v1", tags=["company-matching"])


# ---------------------------------------------------------------------------
# Response schemas
# ---------------------------------------------------------------------------

class CompanyMatchFactorResponse(BaseModel):
    name: str
    score: int
    weight: int
    weighted: int
    reasons: list[str]
    evidence: list[dict[str, Any]]


class CompanyMatchResponse(BaseModel):
    company_id: str
    company_name: str
    match_percentage: int
    factors: list[CompanyMatchFactorResponse]
    strengths: list[str]
    gaps: list[str]
    unknowns: list[str]
    formula: str
    is_recommended: bool


class CompanyMatchListResponse(BaseModel):
    tender_id: str
    assigned_company_id: str | None
    companies: list[CompanyMatchResponse]
    count: int
    rule: str


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------

@router.get("/tenders/{tender_id}/company-match", response_model=CompanyMatchListResponse)
def get_company_matches(
    tender_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Return ranked company matches for a tender with explainable scores.

    Scores all active companies owned by the user against the tender across
    industry, capability, location, compliance, and registration factors.
    """
    # Fetch tender (scoped to user)
    tender = db.query(Tender).filter(
        Tender.id == tender_id,
        Tender.owner_id == user.id,
    ).first()

    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")

    # Fetch all active companies owned by user
    companies = db.query(Company).filter(
        Company.owner_id == user.id,
        Company.is_active == True,
    ).all()

    # Fetch BoQ items for capability matching
    boq_items = list(tender.boq_items) if tender.boq_items else []

    # Evaluate matches
    with timed("company_match"):
        result = evaluate_company_matches(
            tender=tender,
            companies=companies,
            boq_items=boq_items,
            assigned_company_id=tender.company_id,
        )

    # Audit
    log_audit(
        db, user.id,
        "COMPANY_MATCH_EVALUATED",
        "tenders", str(tender.id),
        None, f"{len(result.companies)} companies scored",
        ai_origin="AI",
        request_id=getattr(request.state, "request_id", None),
    )

    return result.to_dict()
