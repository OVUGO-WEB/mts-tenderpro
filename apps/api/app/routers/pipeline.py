"""
Auto-Pilot Pipeline Router

Endpoints:
  POST /api/v1/tenders/{id}/pipeline/trigger  — enqueue (and optionally run) full pipeline
  GET  /api/v1/tenders/{id}/pipeline/status   — stage-by-stage progress
  GET  /api/v1/tenders/{id}/pipeline/report   — latest draft report
  POST /api/v1/tenders/{id}/pipeline/approve  — human approval (blocked while UNKNOWN remain)
  POST /api/v1/tenders/{id}/pipeline/jobs/{job_id}/run — re-run a single stage
"""
from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import get_current_user
from ..models.tender import Tender
from ..models.user import User
from ..services.audit import log_audit
from ..services.pipeline import (
    approval_blockers,
    approve_report,
    latest_report,
    pipeline_status,
    run_job,
    run_pipeline,
    trigger_pipeline,
)

router = APIRouter(prefix="/api/v1", tags=["pipeline"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class TriggerRequest(BaseModel):
    document_id: uuid.UUID | None = None
    run_now: bool = True
    stop_on_error: bool = False


class ApproveRequest(BaseModel):
    force: bool = False
    notes: str | None = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_tender(db: Session, tender_id: uuid.UUID, user: User) -> Tender:
    tender = db.query(Tender).filter(
        Tender.id == tender_id, Tender.owner_id == user.id
    ).first()
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")
    return tender


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/tenders/{tender_id}/pipeline/trigger", status_code=202)
def trigger(
    tender_id: uuid.UUID,
    payload: TriggerRequest | None = None,
    request: Request = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Enqueue the full auto-pilot pipeline for a tender."""
    tender = _get_tender(db, tender_id, user)
    body = payload or TriggerRequest()

    jobs = trigger_pipeline(db, tender_id, body.document_id)

    execution: dict[str, Any] | None = None
    if body.run_now:
        execution = run_pipeline(db, tender_id, stop_on_error=body.stop_on_error)

    log_audit(
        db, user.id,
        "PIPELINE_TRIGGERED",
        "pipeline_jobs", str(tender_id),
        None, f"{len(jobs)} stages enqueued (run_now={body.run_now})",
        ai_origin="AI",
        request_id=getattr(getattr(request, "state", None), "request_id", None),
    )

    return {
        "tender_id": str(tender_id),
        "enqueued": [{"id": str(j.id), "stage": j.stage, "sequence": j.sequence} for j in jobs],
        "execution": execution,
        "status": pipeline_status(db, tender_id),
        "rule": "Auto-pilot produces a DRAFT only — human approval mandatory (§57.4).",
    }


@router.get("/tenders/{tender_id}/pipeline/status")
def status(
    tender_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Get pipeline stage status and overall progress."""
    _get_tender(db, tender_id, user)
    return pipeline_status(db, tender_id)


@router.get("/tenders/{tender_id}/pipeline/report")
def report(
    tender_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Get the latest generated draft report."""
    _get_tender(db, tender_id, user)
    rep = latest_report(db, tender_id)
    if not rep:
        raise HTTPException(status_code=404, detail="No report generated yet — trigger the pipeline first")

    return {
        "report_id": str(rep.id),
        "tender_id": str(rep.tender_id),
        "version": rep.version,
        "status": rep.status,
        "summary": rep.summary,
        "priced_count": rep.priced_count,
        "provisional_count": rep.provisional_count,
        "unknown_count": rep.unknown_count,
        "approved_by": str(rep.approved_by) if rep.approved_by else None,
        "approved_at": str(rep.approved_at) if rep.approved_at else None,
        "created_at": str(rep.created_at),
        "report": json.loads(rep.report_json) if rep.report_json else {},
        "blockers": approval_blockers(db, tender_id),
    }


@router.post("/tenders/{tender_id}/pipeline/approve")
def approve(
    tender_id: uuid.UUID,
    payload: ApproveRequest | None = None,
    request: Request = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Human approval of the draft report — blocked while UNKNOWN prices remain."""
    _get_tender(db, tender_id, user)
    body = payload or ApproveRequest()

    try:
        result = approve_report(db, tender_id, user.id, force=body.force)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    log_audit(
        db, user.id,
        "PIPELINE_REPORT_APPROVED" if result["approved"] else "PIPELINE_APPROVAL_BLOCKED",
        "tender_reports", result["report_id"],
        None, body.notes or ("approved" if result["approved"] else f"{len(result['blockers'])} blockers"),
        ai_origin="HUMAN",
        request_id=getattr(getattr(request, "state", None), "request_id", None),
    )

    if not result["approved"]:
        return {**result, "status_code_hint": 409}
    return result


@router.post("/tenders/{tender_id}/pipeline/jobs/{job_id}/run")
def run_single_job(
    tender_id: uuid.UUID,
    job_id: uuid.UUID,
    request: Request = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Re-run a single pipeline stage (retry after failure)."""
    _get_tender(db, tender_id, user)

    from ..models.pipeline import PipelineJob

    job = db.query(PipelineJob).filter(
        PipelineJob.id == job_id, PipelineJob.tender_id == tender_id
    ).first()
    if not job:
        raise HTTPException(status_code=404, detail="Pipeline job not found")

    try:
        result = run_job(db, job_id)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Stage '{job.stage}' failed: {e}")

    log_audit(
        db, user.id,
        "PIPELINE_JOB_RUN",
        "pipeline_jobs", str(job_id),
        None, f"stage={job.stage}",
        ai_origin="AI",
        request_id=getattr(getattr(request, "state", None), "request_id", None),
    )

    return {"job_id": str(job_id), "stage": job.stage, "status": "completed", "result": result}
