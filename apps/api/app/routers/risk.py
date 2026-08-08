"""
Full Risk Engine Router (§33)

GET  /tenders/{tender_id}/risk — evaluate all risk dimensions (no persist)
POST /tenders/{tender_id}/risk — evaluate + persist overall risk_score + audit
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
from ..services.risk import evaluate_risk
from ..services.audit import log_audit
from ..services.metrics import metrics, timed

router = APIRouter(prefix="/api/v1", tags=["risk"])


# ---------------------------------------------------------------------------
# Response schemas
# ---------------------------------------------------------------------------

class RiskDimensionResponse(BaseModel):
    name: str
    score: int
    weight: int
    level: str
    reasons: list[str]
    evidence: list[dict[str, Any]]


class RiskAssessmentResponse(BaseModel):
    tender_id: str
    overall_score: int
    overall_level: str
    dimensions: list[RiskDimensionResponse]
    top_risks: list[str]
    unknowns: list[str]
    formula: str
    rule: str
    persisted: bool = False


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/tenders/{tender_id}/risk")
def get_risk_assessment(
    tender_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Return full risk assessment (no persistence)."""
    tender = db.query(Tender).filter(
        Tender.id == tender_id,
        Tender.owner_id == user.id,
    ).first()

    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")

    with timed("risk"):
        assessment = evaluate_risk(db, tender)
    result = assessment.to_dict()
    result["persisted"] = False
    return result


@router.post("/tenders/{tender_id}/risk")
def persist_risk_assessment(
    tender_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Evaluate risk and persist overall risk_score to tender."""
    tender = db.query(Tender).filter(
        Tender.id == tender_id,
        Tender.owner_id == user.id,
    ).first()

    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")

    prev_risk = tender.risk_score
    with timed("risk"):
        assessment = evaluate_risk(db, tender)

    # Persist
    tender.risk_score = assessment.overall_level
    db.commit()

    # Audit
    log_audit(
        db, user.id,
        "RISK_ASSESSED",
        "tenders", str(tender.id),
        prev_risk, assessment.overall_level,
        ai_origin="AI",
        request_id=getattr(request.state, "request_id", None),
    )

    result = assessment.to_dict()
    result["persisted"] = True
    return result
