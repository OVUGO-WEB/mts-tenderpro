"""
Addendum Version Intelligence Router (§13)

Endpoints:
  GET  /tenders/{id}/versions         — list all document versions
  GET  /tenders/{id}/versions/{v}     — get specific version
  POST /tenders/{id}/versions/compare  — compare two versions
  GET  /tenders/{id}/addenda           — list all addenda
  POST /tenders/{id}/addenda/detect    — detect addenda from uploaded docs
  POST /tenders/{id}/addenda/{aid}/rerun — trigger re-run (compliance/pricing/risk)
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
from ..models.tender import Tender, TenderDocument, BoqItem
from ..models.versions import TenderDocumentVersion, TenderAddendum
from ..services.addendum import (
    compare_versions,
    compare_boq_items,
    determine_addendum_type,
    create_version_snapshot,
    ChangeDetail,
)
from ..services.audit import log_audit

router = APIRouter(prefix="/api/v1", tags=["versions"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class CompareRequest(BaseModel):
    from_version: int = 1
    to_version: int = 2
    document_id: str | None = None


class RerunRequest(BaseModel):
    compliance: bool = True
    pricing: bool = True
    risk: bool = True


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/tenders/{tender_id}/versions")
def list_versions(
    tender_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """List all document versions for a tender."""
    tender = db.query(Tender).filter(Tender.id == tender_id, Tender.owner_id == user.id).first()
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")

    versions = db.query(TenderDocumentVersion).filter(
        TenderDocumentVersion.tender_id == tender_id
    ).order_by(TenderDocumentVersion.version.desc()).all()

    return {
        "tender_id": str(tender_id),
        "versions": [
            {
                "id": str(v.id),
                "document_id": str(v.document_id),
                "version": v.version,
                "filename": v.filename,
                "change_type": v.change_type,
                "change_summary": v.change_summary,
                "page_count": v.page_count,
                "detected_at": str(v.detected_at),
                "detected_by": v.detected_by,
            }
            for v in versions
        ],
        "count": len(versions),
    }


@router.get("/tenders/{tender_id}/versions/{version_id}")
def get_version(
    tender_id: uuid.UUID,
    version_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Get a specific version with evidence."""
    tender = db.query(Tender).filter(Tender.id == tender_id, Tender.owner_id == user.id).first()
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")

    version = db.query(TenderDocumentVersion).filter(
        TenderDocumentVersion.id == version_id,
        TenderDocumentVersion.tender_id == tender_id,
    ).first()

    if not version:
        raise HTTPException(status_code=404, detail="Version not found")

    import json
    evidence = json.loads(version.evidence_json) if version.evidence_json else {}

    return {
        "id": str(version.id),
        "tender_id": str(version.tender_id),
        "document_id": str(version.document_id),
        "version": version.version,
        "filename": version.filename,
        "hash_sha256": version.hash_sha256,
        "document_type": version.document_type,
        "evidence": evidence,
        "page_count": version.page_count,
        "ocr_confidence": float(version.ocr_confidence) if version.ocr_confidence else None,
        "change_type": version.change_type,
        "change_summary": version.change_summary,
        "detected_at": str(version.detected_at),
        "detected_by": version.detected_by,
        "notes": version.notes,
    }


@router.post("/tenders/{tender_id}/versions/compare")
def compare_tender_versions(
    tender_id: uuid.UUID,
    payload: CompareRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Compare two versions and return detected changes."""
    tender = db.query(Tender).filter(Tender.id == tender_id, Tender.owner_id == user.id).first()
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")

    # Fetch versions
    v_from = db.query(TenderDocumentVersion).filter(
        TenderDocumentVersion.tender_id == tender_id,
        TenderDocumentVersion.version == payload.from_version,
    ).first()

    v_to = db.query(TenderDocumentVersion).filter(
        TenderDocumentVersion.tender_id == tender_id,
        TenderDocumentVersion.version == payload.to_version,
    ).first()

    if not v_from or not v_to:
        raise HTTPException(status_code=404, detail="Version not found")

    # Compare evidence
    import json
    evidence_from = json.loads(v_from.evidence_json) if v_from.evidence_json else {}
    evidence_to = json.loads(v_to.evidence_json) if v_to.evidence_json else {}

    result = compare_versions(
        tender_id=tender_id,
        from_evidence=evidence_from,
        to_evidence=evidence_to,
        from_version=payload.from_version,
        to_version=payload.to_version,
        source_document=v_to.filename,
    )

    # Compare BoQ items (current state — full comparison requires version snapshots)
    current_boq = db.query(BoqItem).filter(BoqItem.tender_id == tender_id).all()
    boq_result = compare_boq_items(
        tender_id=tender_id,
        old_items=current_boq,
        new_items=current_boq,
        source_document=v_to.filename,
    )

    # Merge results (note: BoQ diff is limited without per-version snapshots)
    result.changes.extend(boq_result.changes)
    result.requires_compliance_rerun = result.requires_compliance_rerun or boq_result.requires_compliance_rerun
    result.requires_pricing_rerun = result.requires_pricing_rerun or boq_result.requires_pricing_rerun
    result.requires_risk_rerun = result.requires_risk_rerun or boq_result.requires_risk_rerun
    result.note = "BoQ comparison requires version snapshots for accurate diff. Currently shows current state only."

    return result.to_dict()


@router.get("/tenders/{tender_id}/addenda")
def list_addenda(
    tender_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """List all detected addenda for a tender."""
    tender = db.query(Tender).filter(Tender.id == tender_id, Tender.owner_id == user.id).first()
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")

    addenda = db.query(TenderAddendum).filter(
        TenderAddendum.tender_id == tender_id
    ).order_by(TenderAddendum.addendum_number).all()

    return {
        "tender_id": str(tender_id),
        "addenda": [
            {
                "id": str(a.id),
                "addendum_number": a.addendum_number,
                "title": a.title,
                "description": a.description,
                "change_type": a.change_type,
                "field_changed": a.field_changed,
                "old_value": a.old_value,
                "new_value": a.new_value,
                "is_conflict": a.is_conflict,
                "conflict_details": a.conflict_details,
                "resolution": a.resolution,
                "action_required": a.action_required,
                "compliance_rerun": a.compliance_rerun,
                "pricing_rerun": a.pricing_rerun,
                "risk_rerun": a.risk_rerun,
                "notified": a.notified,
                "confidence": float(a.confidence) if a.confidence else None,
                "detected_at": str(a.detected_at),
                "detected_by": a.detected_by,
            }
            for a in addenda
        ],
        "count": len(addenda),
        "rule": "Conflicts surfaced, never silently resolved (§13). Re-run compliance/pricing/risk on relevant changes.",
    }


@router.post("/tenders/{tender_id}/addenda/detect")
def detect_addenda(
    tender_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Analyze uploaded documents and detect potential addenda.

    Creates version snapshots and identifies changes from existing tender data.
    """
    tender = db.query(Tender).filter(Tender.id == tender_id, Tender.owner_id == user.id).first()
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")

    documents = db.query(TenderDocument).filter(TenderDocument.tender_id == tender_id).all()
    if not documents:
        raise HTTPException(status_code=400, detail="No documents to analyze")

    detected = []
    for doc in documents:
        addendum_type = determine_addendum_type(doc)

        if addendum_type != "INITIAL":
            # Check if already recorded
            existing = db.query(TenderAddendum).filter(
                TenderAddendum.document_id == doc.id,
                TenderAddendum.tender_id == tender_id,
            ).first()

            if not existing:
                # Count existing addenda
                count = db.query(TenderAddendum).filter(
                    TenderAddendum.tender_id == tender_id
                ).count()

                addendum = TenderAddendum(
                    tender_id=tender_id,
                    document_id=doc.id,
                    addendum_number=count + 1,
                    title=f"Addendum {count + 1}: {doc.filename}",
                    description=f"Detected {addendum_type.lower()} document",
                    change_type="NEW_DOCUMENT",
                    source_document=doc.filename,
                    confidence=0.85,
                    action_required="REVIEW",
                    detected_by="AI",
                )
                db.add(addendum)
                detected.append(addendum)

                # Create version snapshot
                version_count = db.query(TenderDocumentVersion).filter(
                    TenderDocumentVersion.document_id == doc.id,
                ).count()

                snapshot = TenderDocumentVersion(
                    tender_id=tender_id,
                    document_id=doc.id,
                    version=version_count + 1,
                    filename=doc.filename,
                    hash_sha256=doc.hash_sha256,
                    document_type=doc.document_type,
                    page_count=doc.page_count,
                    ocr_confidence=doc.ocr_confidence,
                    file_size_bytes=doc.size_bytes,
                    change_type=addendum_type,
                    change_summary=f"Detected {addendum_type.lower()}: {doc.filename}",
                    detected_by="AI",
                )
                db.add(snapshot)

    db.commit()

    # Audit
    log_audit(
        db, user.id,
        "ADDENDA_DETECTED",
        "tenders", str(tender.id),
        None, f"{len(detected)} addenda detected",
        ai_origin="AI",
        request_id=getattr(request.state, "request_id", None),
    )

    return {
        "tender_id": str(tender.id),
        "detected": len(detected),
        "addenda": [
            {
                "id": str(a.id),
                "title": a.title,
                "change_type": a.change_type,
                "action_required": a.action_required,
            }
            for a in detected
        ],
        "rule": "Conflicts surfaced, never silently resolved (§13).",
    }


@router.post("/tenders/{tender_id}/addenda/{addendum_id}/rerun")
def rerun_addendum(
    tender_id: uuid.UUID,
    addendum_id: uuid.UUID,
    payload: RerunRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Trigger re-run of compliance, pricing, and/or risk for an addendum."""
    tender = db.query(Tender).filter(Tender.id == tender_id, Tender.owner_id == user.id).first()
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")

    addendum = db.query(TenderAddendum).filter(
        TenderAddendum.id == addendum_id,
        TenderAddendum.tender_id == tender_id,
    ).first()

    if not addendum:
        raise HTTPException(status_code=404, detail="Addendum not found")

    results = {}

    if payload.compliance:
        addendum.compliance_rerun = True
        results["compliance"] = "re-run triggered"

    if payload.pricing:
        addendum.pricing_rerun = True
        results["pricing"] = "re-run triggered"

    if payload.risk:
        addendum.risk_rerun = True
        from ..services.risk import evaluate_risk
        risk_result = evaluate_risk(db, tender)
        tender.risk_score = risk_result.overall_level
        results["risk"] = {
            "level": risk_result.overall_level,
            "score": risk_result.overall_score,
        }

    import json as _json
    addendum.notified = True
    db.commit()

    # Audit
    log_audit(
        db, user.id,
        "ADDENDA_RERUN",
        "tender_addenda", str(addendum.id),
        None, _json.dumps(results) if results else "no re-runs",
        ai_origin="AI",
        request_id=getattr(request.state, "request_id", None),
    )

    return {
        "addendum_id": str(addendum_id),
        "results": results,
        "rule": "Auto re-run compliance/pricing/risk (§13).",
    }
