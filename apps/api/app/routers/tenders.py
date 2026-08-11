from fastapi import APIRouter, Depends, HTTPException, status, Request, Query, UploadFile, File
from sqlalchemy.orm import Session
from typing import List
import uuid
import hashlib
from datetime import datetime
from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.tender import Tender, TenderDocument
from ..schemas.tender import TenderCreate, TenderUpdate, TenderResponse, VALID_STATUSES
from ..services.storage import storage_provider, compute_hash, validate_file, validate_and_scan, validate_file_content
from ..services.audit import log_audit
from ..core.enterprise_security import rate_limiter, escape_like

router = APIRouter(prefix="/api/v1/tenders", tags=["tenders"])

# workflow validation — allow moving backwards per spec §34, but block invalid states
def validate_transition(old: str, new: str):
    if new not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail=f"Invalid status {new}. Valid: {', '.join(VALID_STATUSES)}")
    # Allow any transition except naive? Spec says allow backwards where necessary — so permit all valid statuses
    return True

@router.post("", response_model=TenderResponse, status_code=201)
def create_tender(payload: TenderCreate, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    # verify company belongs to user if provided
    if payload.company_id:
        from ..models.company import Company
        c = db.query(Company).filter(Company.id==payload.company_id, Company.owner_id==user.id).first()
        if not c:
            raise HTTPException(status_code=400, detail="Company not found or not owned")
    tender = Tender(
        owner_id=user.id,
        company_id=payload.company_id,
        tender_number=payload.tender_number,
        title=payload.title,
        procuring_entity=payload.procuring_entity,
        source=payload.source,
        source_url=payload.source_url,
        publication_date=payload.publication_date,
        closing_date=payload.closing_date,
        closing_time=payload.closing_time,
        submission_method=payload.submission_method,
        submission_address=payload.submission_address,
        estimated_value=payload.estimated_value,
        currency=payload.currency or "NAD",
        procurement_category=payload.procurement_category,
        location=payload.location,
        notes=payload.notes,
        status="DISCOVERED",
    )
    db.add(tender)
    db.commit()
    db.refresh(tender)
    log_audit(db, user.id, "TENDER_CREATED", "tenders", str(tender.id), None, tender.tender_number, request_id=getattr(request.state,"request_id",None))
    return tender

@router.get("", response_model=dict)
def list_tenders(request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user), q: str | None = Query(None), status_filter: str | None = Query(None, alias="status"), company_id: uuid.UUID | None = None, limit: int = 50, offset: int = 0):
    query = db.query(Tender).filter(Tender.owner_id==user.id, Tender.is_archived==False)
    if q:
        escaped_q = escape_like(q)
        query = query.filter((Tender.title.ilike(f"%{escaped_q}%")) | (Tender.tender_number.ilike(f"%{escaped_q}%")) | (Tender.procuring_entity.ilike(f"%{escaped_q}%")))
    if status_filter:
        query = query.filter(Tender.status==status_filter)
    if company_id:
        query = query.filter(Tender.company_id==company_id)
    total = query.count()
    items = query.order_by(Tender.created_at.desc()).offset(offset).limit(limit).all()
    items_resp = [TenderResponse.model_validate(t) for t in items]
    page = offset // limit + 1 if limit else 1
    return {"items": items_resp, "total": total, "page": page, "page_size": limit}

@router.get("/{tender_id}", response_model=TenderResponse)
def get_tender(tender_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tender = db.query(Tender).filter(Tender.id==tender_id, Tender.owner_id==user.id).first()
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")
    return tender

@router.put("/{tender_id}", response_model=TenderResponse)
def update_tender(tender_id: uuid.UUID, payload: TenderUpdate, request: Request, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tender = db.query(Tender).filter(Tender.id==tender_id, Tender.owner_id==user.id).first()
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")
    if payload.status:
        validate_transition(tender.status, payload.status)
    prev_status = tender.status
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(tender, field, value)
    db.commit()
    db.refresh(tender)
    if payload.status and payload.status != prev_status:
        log_audit(db, user.id, "TENDER_STATUS_CHANGED", "tenders", str(tender.id), prev_status, payload.status, request_id=getattr(request.state,"request_id",None))
    return tender

@router.post("/{tender_id}/documents", status_code=201, dependencies=[Depends(rate_limiter)])
async def upload_tender_document(tender_id: uuid.UUID, request: Request, file: UploadFile = File(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tender = db.query(Tender).filter(Tender.id==tender_id, Tender.owner_id==user.id).first()
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")
    try:
        validate_file(file)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    data = await file.read()
    max_mb = settings.max_upload_mb
    if len(data) > max_mb * 1024 * 1024:
        raise HTTPException(status_code=400, detail=f"File too large — max {max_mb}MB")
    try:
        validate_and_scan(data, file.filename or "document")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    try:
        validate_file_content(data, file.filename or "document")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    h = compute_hash(data)
    # duplicate detection
    existing = db.query(TenderDocument).filter(TenderDocument.tender_id==tender_id, TenderDocument.hash_sha256==h).first()
    if existing:
        raise HTTPException(status_code=409, detail="Duplicate document — same file already uploaded")
    storage_path = storage_provider.save(data, file.filename or "document", subfolder=f"tenders/{tender_id}")
    doc = TenderDocument(
        tender_id=tender_id,
        filename=file.filename or "document",
        original_filename=file.filename or "document",
        mime_type=file.content_type or "application/octet-stream",
        size_bytes=len(data),
        hash_sha256=h,
        storage_path=storage_path,
        document_type="TENDER_DOCUMENT",
        version=1,
        ocr_status="PENDING",
        uploaded_by=user.id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    log_audit(db, user.id, "TENDER_DOCUMENT_UPLOADED", "tender_documents", str(doc.id), None, file.filename, request_id=getattr(request.state,"request_id",None))
    # Enqueue OCR job (mock for Phase 1 — real queue in Phase 3)
    # TODO: push to Redis queue worker
    return {"id": str(doc.id), "filename": doc.filename, "mime_type": doc.mime_type, "size_bytes": doc.size_bytes, "hash": doc.hash_sha256, "ocr_status": doc.ocr_status, "storage_path": doc.storage_path}

@router.get("/{tender_id}/documents", response_model=dict)
def list_tender_documents(tender_id: uuid.UUID, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    tender = db.query(Tender).filter(Tender.id==tender_id, Tender.owner_id==user.id).first()
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")
    docs = db.query(TenderDocument).filter(TenderDocument.tender_id==tender_id).order_by(TenderDocument.created_at.desc()).all()
    return {"items": [{"id": str(d.id), "filename": d.filename, "mime_type": d.mime_type, "size_bytes": d.size_bytes, "hash": d.hash_sha256, "ocr_status": d.ocr_status, "created_at": d.created_at} for d in docs], "total": len(docs)}
