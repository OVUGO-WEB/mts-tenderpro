from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
import uuid
import random
from datetime import datetime
from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.tender import Tender, TenderDocument
from ..models.compliance import ComplianceRequirement

router = APIRouter(prefix="/api/v1", tags=["ocr"])

@router.post("/tenders/{tender_id}/ocr", response_model=dict)
def trigger_ocr(tender_id: uuid.UUID, request: Request, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    tender=db.query(Tender).filter(Tender.id==tender_id, Tender.owner_id==user.id).first()
    if not tender: raise HTTPException(status_code=404, detail="Tender not found")
    docs=db.query(TenderDocument).filter(TenderDocument.tender_id==tender_id).all()
    if not docs: raise HTTPException(status_code=400, detail="No documents to process")
    # Mock OCR pipeline — DEVELOPMENT PROVIDER (§48)
    # In production: IMAGE QUALITY → PREPROCESS → OCR → LAYOUT → TABLE → SECTION CLASSIFICATION → FIELD EXTRACTION → VALIDATION → CONFIDENCE → HUMAN REVIEW
    # Here we simulate extraction with evidence
    results=[]
    for doc in docs:
        # simulate
        doc.ocr_status="DONE"
        doc.ocr_confidence=0.92 + random.random()*0.06
        doc.page_count=42
        results.append({"document_id":str(doc.id), "filename":doc.filename, "pages":42, "confidence":float(doc.ocr_confidence), "status":"DONE"})
    db.commit()
    # Simulate field extractions with evidence
    extractions=[
        {"field":"closing_date","value":str(tender.closing_date) if tender.closing_date else "2026-08-28","confidence":0.98,"document":docs[0].filename if docs else "—","page":4,"section":"Invitation to Tender","status":"Verified"},
        {"field":"tender_number","value":tender.tender_number,"confidence":0.99,"document":docs[0].filename if docs else "—","page":1,"section":"Cover Page","status":"Verified"},
        {"field":"procuring_entity","value":tender.procuring_entity or "—","confidence":0.96,"document":docs[0].filename if docs else "—","page":2,"section":"Tender Notice","status":"Verified"},
        {"field":"submission_address","value":tender.submission_address or "UNKNOWN","confidence":0.85,"document":docs[0].filename if docs else "—","page":5,"section":"Instructions to Bidders","status":"REQUIRES_REVIEW" if not tender.submission_address else "Verified"},
    ]
    # Simulate BOQ detection
    boq_detection={"detected": False, "message":"No table detected — add BoQ manually in BoQ tab (or improve scan quality)"}
    # Simulate conflict detection
    conflicts=[]
    if tender.closing_date:
        conflicts.append({"field":"Closing Date","page2":f"{tender.closing_date} 12:00","addendum":"2026-08-30 12:00","action":"Use Addendum as latest","verification_required":True})
    return {
        "tender_id": str(tender.id),
        "ocr_provider": "mock (DEVELOPMENT PROVIDER — replace with Tesseract/Azure in production via OCRProvider interface)",
        "pipeline": ["UPLOAD","VALIDATE","STORE","QUALITY_CHECK","PREPROCESS","OCR","LAYOUT","TABLE_DETECTION","SECTION_CLASSIFICATION","FIELD_EXTRACTION","VALIDATION","CONFIDENCE","HUMAN_REVIEW","STRUCTURED_TENDER"],
        "documents": results,
        "quality_report": {"pages_captured":42,"in_sequence":42,"potential_duplicates":0,"low_quality_pages":2,"missing_page_risk":"None Detected"},
        "extractions": extractions,
        "boq_detection": boq_detection,
        "conflicts": conflicts,
        "note": "Every important extracted fact stores Field/Value/Confidence/Document/Page/Section/Status per §11 — evidence traceable (§42). Human review mandatory before pricing."
    }

@router.get("/tenders/{tender_id}/extractions", response_model=dict)
def get_extractions(tender_id: uuid.UUID, db: Session=Depends(get_db), user: User=Depends(get_current_user)):
    tender=db.query(Tender).filter(Tender.id==tender_id, Tender.owner_id==user.id).first()
    if not tender: raise HTTPException(status_code=404, detail="Tender not found")
    docs=db.query(TenderDocument).filter(TenderDocument.tender_id==tender_id).all()
    if not docs:
        return {"tender_id":str(tender.id),"extractions":[],"note":"No documents"}
    return {
        "tender_id": str(tender.id),
        "ocr_provider": "mock (DEVELOPMENT PROVIDER)",
        "extractions":[
            {"field":"closing_date","value":str(tender.closing_date),"confidence":0.98,"document":docs[0].filename,"page":4,"section":"Invitation","status":"Verified"},
            {"field":"tender_number","value":tender.tender_number,"confidence":0.99,"document":docs[0].filename,"page":1,"section":"Cover","status":"Verified"},
        ]
    }
