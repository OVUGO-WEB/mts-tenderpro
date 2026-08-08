"""
Bid / No-Bid Decision Engine — Router (§6)

Endpoints:
  GET  /api/v1/tenders/{tender_id}/bid-decision  — evaluate (no persist)
  POST /api/v1/tenders/{tender_id}/bid-decision  — evaluate + persist to tender record

Both return the full BidDecision dict with factors, conditions, blockers, evidence.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.tender import Tender
from ..services.bid_decision import evaluate_bid_decision, BID, BID_WITH_CONDITIONS, REVIEW_REQUIRED, NO_BID
from ..services.audit import log_audit
from ..services.metrics import metrics, timed

router = APIRouter(prefix="/api/v1", tags=["bid-decision"])


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------

class BidDecisionResponse(BaseModel):
    tender_id: uuid.UUID
    verdict: str
    score: int
    risk_level: str
    factors: list[dict]
    conditions: list[str]
    blockers: list[str]
    unknowns: list[str]
    formula: str
    rule: str
    persisted: bool = False


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/tenders/{tender_id}/bid-decision", response_model=BidDecisionResponse)
def get_bid_decision(
    tender_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Evaluate bid/no-bid decision without persisting to the tender record.

    Use this for "what-if" analysis. The result is deterministic — same inputs
    always produce the same score and verdict.
    """
    tender = db.query(Tender).filter(Tender.id == tender_id, Tender.owner_id == user.id).first()
    if not tender:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found")

    with timed("bid_decision"):
        decision = evaluate_bid_decision(db, tender)
    result = decision.to_dict()
    result["persisted"] = False
    return result


@router.post("/tenders/{tender_id}/bid-decision", response_model=BidDecisionResponse)
def post_bid_decision(
    tender_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Evaluate bid/no-bid decision and persist the result to the tender record.

    Updates:
      - tender.bid_decision (BID / BID_WITH_CONDITIONS / REVIEW_REQUIRED / NO_BID)
      - tender.bid_score   (0-100)
      - tender.risk_score  (LOW / MEDIUM / HIGH)

    Writes an audit log entry with ai_origin="AI".
    """
    tender = db.query(Tender).filter(Tender.id == tender_id, Tender.owner_id == user.id).first()
    if not tender:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tender not found")

    with timed("bid_decision"):
        decision = evaluate_bid_decision(db, tender)

    # Persist
    previous_decision = tender.bid_decision
    previous_score = tender.bid_score

    tender.bid_decision = decision.verdict
    tender.bid_score = decision.score
    tender.risk_score = decision.risk_level

    db.commit()
    db.refresh(tender)

    # Audit
    log_audit(
        db,
        user_id=user.id,
        action="BID_DECISION_EVALUATED",
        entity_type="tenders",
        entity_id=str(tender.id),
        previous_value=f"decision={previous_decision}, score={previous_score}",
        new_value=f"decision={decision.verdict}, score={decision.score}, risk={decision.risk_level}",
        ai_origin="AI",
        request_id=getattr(request.state, "request_id", None),
    )

    result = decision.to_dict()
    result["persisted"] = True
    return result
