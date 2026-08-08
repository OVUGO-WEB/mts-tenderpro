"""
Scanner / Camera Capture Router (§35 Camera Scanner, §8 Preprocessing)

Endpoints:
  POST /api/v1/scanner/upload            — upload a scanner/camera capture with auto-preprocessing
  POST /api/v1/scanner/preprocess        — preprocess raw bytes, return quality report (no persistence)
  POST /api/v1/scanner/assess            — quality + edge assessment only (live capture feedback)
  POST /api/v1/scanner/documents/{id}/preprocess — reprocess an already-stored document image
  GET  /api/v1/scanner/supported-formats — capability + settings report

Business rules:
  - Original capture is always stored; preprocessing produces a derived copy (§57.6)
  - Poor-quality captures are surfaced, never silently accepted (§57.3)
  - Every upload is malware scanned, hashed (SHA256) and deduplicated
"""
from __future__ import annotations

import base64
import binascii
import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import settings
from ..core.enterprise_security import rate_limiter
from ..database import get_db
from ..dependencies import get_current_user
from ..models.tender import Tender, TenderDocument
from ..models.user import User
from ..services.audit import log_audit
from ..services.ocr_enhanced import (
    assess_quality,
    detect_blur,
    detect_document_edges_full,
    perspective_correct,
    preprocess_document,
    supported_formats,
)
from ..services.storage import compute_hash, storage_provider, validate_and_scan

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/scanner", tags=["scanner"])

SCANNER_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp"}
SCANNER_MIME = {
    "image/jpeg", "image/jpg", "image/png", "image/tiff", "image/bmp", "image/webp",
}


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class PreprocessOptions(BaseModel):
    deskew: bool | None = None
    denoise: bool = True
    contrast: bool = True
    binarize: bool = False
    crop: bool = False
    corners: list[list[int]] | None = Field(
        default=None, description="Optional 4 corner points [[x,y],...] for manual perspective correction"
    )


class Base64PreprocessRequest(PreprocessOptions):
    image_base64: str = Field(..., description="Raw or data-URL base64 encoded image")
    filename: str = Field(default="capture.png")
    return_image: bool = Field(default=True, description="Include the processed image as base64")


class Base64AssessRequest(BaseModel):
    image_base64: str
    filename: str = Field(default="capture.png")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _decode_base64_image(payload: str) -> bytes:
    if not payload:
        raise HTTPException(status_code=400, detail="image_base64 is required")
    raw = payload.split(",", 1)[1] if payload.startswith("data:") else payload
    try:
        data = base64.b64decode(raw, validate=False)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid base64 image: {exc}")
    if not data:
        raise HTTPException(status_code=400, detail="Decoded image is empty")
    _check_size(data)
    return data


def _check_size(data: bytes) -> None:
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(data) > max_bytes:
        raise HTTPException(status_code=400, detail=f"Capture too large — max {settings.max_upload_mb}MB")


def _validate_capture(filename: str, content_type: str | None, data: bytes) -> None:
    ext = Path(filename or "").suffix.lower()
    if ext and ext not in SCANNER_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Unsupported scanner format: {ext}")
    if content_type and content_type not in SCANNER_MIME and content_type != "application/octet-stream":
        raise HTTPException(status_code=400, detail=f"Unsupported content type: {content_type}")
    _check_size(data)
    try:
        validate_and_scan(data, filename or "capture.png")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


def _get_tender(db: Session, tender_id: uuid.UUID, user: User) -> Tender:
    tender = db.query(Tender).filter(Tender.id == tender_id, Tender.owner_id == user.id).first()
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")
    return tender


def _apply(data: bytes, opts: PreprocessOptions):
    """Run manual perspective correction (if corners given) then the chain."""
    corrected = data
    manual_corners = None
    if opts.corners:
        if len(opts.corners) != 4:
            raise HTTPException(status_code=400, detail="corners must contain exactly 4 [x,y] points")
        corrected = perspective_correct(data, opts.corners)
        manual_corners = [(int(p[0]), int(p[1])) for p in opts.corners]

    result = preprocess_document(
        corrected,
        deskew_enabled=opts.deskew,
        denoise=opts.denoise,
        contrast=opts.contrast,
        binarize=opts.binarize,
        crop=opts.crop and not opts.corners,
    )
    if manual_corners:
        result.corners = manual_corners
        result.applied.insert(0, "manual_perspective_correct")
    return result


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/supported-formats", response_model=dict)
def get_supported_formats(user: User = Depends(get_current_user)):
    """Formats, capabilities and active OCR settings for the scanner client."""
    return supported_formats()


@router.post("/assess", response_model=dict)
def assess_capture(payload: Base64AssessRequest, user: User = Depends(get_current_user)):
    """Fast quality + edge feedback for a live camera frame (no persistence)."""
    data = _decode_base64_image(payload.image_base64)
    quality = assess_quality(data)
    if not quality.get("ok"):
        raise HTTPException(status_code=400, detail=quality.get("error", "Image could not be decoded"))
    return {
        "filename": payload.filename,
        "size_bytes": len(data),
        "quality": quality,
        "edges": detect_document_edges_full(data).to_dict(),
        "blur_score": detect_blur(data),
        "blur_threshold": settings.ocr_blur_threshold,
    }


@router.post("/preprocess", response_model=dict, dependencies=[Depends(rate_limiter)])
def preprocess_capture(payload: Base64PreprocessRequest, user: User = Depends(get_current_user)):
    """Preprocess a base64 capture and return the enhanced image + quality report."""
    data = _decode_base64_image(payload.image_base64)
    _validate_capture(payload.filename, None, data)

    before = assess_quality(data)
    if not before.get("ok"):
        raise HTTPException(status_code=400, detail=before.get("error", "Image could not be decoded"))

    result = _apply(data, payload)
    after = assess_quality(result.data)

    return {
        "filename": payload.filename,
        "size_bytes_before": len(data),
        "size_bytes_after": len(result.data),
        "preprocessing": result.to_dict(),
        "quality_before": before,
        "quality_after": after,
        "improvement": after.get("score", 0) - before.get("score", 0),
        "image_base64": base64.b64encode(result.data).decode() if payload.return_image else None,
        "note": "Preview only — nothing persisted. Use /scanner/upload to attach to a tender.",
    }


@router.post("/upload", status_code=201, response_model=dict, dependencies=[Depends(rate_limiter)])
async def upload_capture(
    request: Request,
    tender_id: uuid.UUID = Form(...),
    file: UploadFile = File(...),
    page_number: int = Form(1),
    source: str = Form("camera"),
    preprocess: bool = Form(True),
    deskew: bool | None = Form(None),
    denoise: bool = Form(True),
    contrast: bool = Form(True),
    binarize: bool = Form(False),
    crop: bool = Form(True),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Upload a scanner/camera capture, auto-preprocess it, and attach to a tender.

    Both the original and the enhanced image are stored — the enhanced copy is
    registered as the tender document used for OCR.
    """
    tender = _get_tender(db, tender_id, user)

    filename = file.filename or f"scan_page_{page_number}.png"
    data = await file.read()
    _validate_capture(filename, file.content_type, data)

    quality_before = assess_quality(data)
    if not quality_before.get("ok"):
        raise HTTPException(status_code=400, detail=quality_before.get("error", "Image could not be decoded"))

    original_hash = compute_hash(data)
    duplicate = db.query(TenderDocument).filter(
        TenderDocument.tender_id == tender_id,
        TenderDocument.hash_sha256 == original_hash,
    ).first()
    if duplicate:
        raise HTTPException(status_code=409, detail="Duplicate capture — this page was already uploaded")

    subfolder = f"tenders/{tender_id}/scans"
    original_path = storage_provider.save(data, f"original_{filename}", subfolder=subfolder)

    if preprocess and settings.ocr_preprocess:
        result = _apply(
            data,
            PreprocessOptions(
                deskew=deskew, denoise=denoise, contrast=contrast, binarize=binarize, crop=crop
            ),
        )
        processed = result.data
        preprocessing = result.to_dict()
    else:
        processed = data
        preprocessing = {"applied": [], "skipped": ["preprocessing_disabled"], "ok": True}

    quality_after = assess_quality(processed)
    processed_hash = compute_hash(processed)
    stored_name = Path(filename).stem + ".png"
    storage_path = storage_provider.save(processed, stored_name, subfolder=subfolder)

    doc = TenderDocument(
        tender_id=tender_id,
        filename=stored_name,
        original_filename=filename,
        mime_type="image/png",
        size_bytes=len(processed),
        hash_sha256=original_hash,
        storage_path=storage_path,
        document_type="SCANNED_CAPTURE",
        version=1,
        page_count=1,
        ocr_status="PENDING",
        uploaded_by=user.id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    log_audit(
        db, user.id,
        "SCANNER_CAPTURE_UPLOADED",
        "tender_documents", str(doc.id),
        None,
        f"{filename} via {source} (page {page_number}) — quality {quality_before.get('score')} → {quality_after.get('score')}",
        request_id=getattr(request.state, "request_id", None),
    )

    return {
        "id": str(doc.id),
        "tender_id": str(tender_id),
        "filename": doc.filename,
        "original_filename": doc.original_filename,
        "page_number": page_number,
        "source": source,
        "size_bytes": doc.size_bytes,
        "hash": original_hash,
        "processed_hash": processed_hash,
        "original_path": original_path,
        "storage_path": doc.storage_path,
        "ocr_status": doc.ocr_status,
        "preprocessing": preprocessing,
        "quality_before": quality_before,
        "quality_after": quality_after,
        "requires_recapture": bool(quality_after.get("requires_recapture")),
        "note": "Original capture retained alongside the enhanced copy — evidence preserved (§42).",
    }


@router.post("/documents/{document_id}/preprocess", response_model=dict, dependencies=[Depends(rate_limiter)])
def preprocess_existing_document(
    document_id: uuid.UUID,
    payload: PreprocessOptions,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Re-run preprocessing on an already-stored document image."""
    doc = (
        db.query(TenderDocument)
        .join(Tender, Tender.id == TenderDocument.tender_id)
        .filter(TenderDocument.id == document_id, Tender.owner_id == user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    ext = Path(doc.filename or "").suffix.lower()
    if ext and ext not in SCANNER_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Preprocessing supports image documents only — got {ext}")

    try:
        data = storage_provider.load(doc.storage_path)
    except Exception as exc:
        raise HTTPException(status_code=404, detail=f"Stored file unavailable: {exc}")

    before = assess_quality(data)
    if not before.get("ok"):
        raise HTTPException(status_code=400, detail=before.get("error", "Stored file is not a readable image"))

    result = _apply(data, payload)
    after = assess_quality(result.data)

    new_path = storage_provider.save(
        result.data,
        Path(doc.filename).stem + "_enhanced.png",
        subfolder=f"tenders/{doc.tender_id}/scans",
    )
    doc.storage_path = new_path
    doc.mime_type = "image/png"
    doc.size_bytes = len(result.data)
    doc.ocr_status = "PENDING"
    db.commit()
    db.refresh(doc)

    log_audit(
        db, user.id,
        "SCANNER_DOCUMENT_PREPROCESSED",
        "tender_documents", str(doc.id),
        f"quality {before.get('score')}",
        f"quality {after.get('score')} — {', '.join(result.applied) or 'no-op'}",
        request_id=getattr(request.state, "request_id", None),
    )

    return {
        "id": str(doc.id),
        "storage_path": new_path,
        "preprocessing": result.to_dict(),
        "quality_before": before,
        "quality_after": after,
        "improvement": after.get("score", 0) - before.get("score", 0),
        "ocr_status": doc.ocr_status,
    }
