"""
RFQ Package Router — supplier-scoped quotation packages.

Endpoints:
  POST /api/v1/tenders/{tender_id}/rfqs/generate                  — build packages for matched suppliers
  GET  /api/v1/rfqs/{rfq_id}/package                              — RFQ with recipients + items
  POST /api/v1/rfqs/{rfq_id}/recipients/{rid}/send                — render + log the outbound email
  GET  /api/v1/rfqs/{rfq_id}/recipients/{rid}/xlsx                — download the supplier workbook
  POST /api/v1/rfqs/{rfq_id}/recipients/{rid}/import              — upload + parse a supplier reply
  POST /api/v1/rfqs/{rfq_id}/recipients/{rid}/accept              — accept parsed quotes

Human stays in control: generation and parsing never write prices to the Quote
tables — that only happens on an explicit /accept (§57.10).
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import get_current_user
from ..models.rfq import RFQ, RFQItem, RFQMessage, RFQRecipient, RFQResponse
from ..models.supplier import Supplier
from ..models.tender import Tender
from ..models.user import User
from ..services.audit import log_audit
from ..services.rfq_package import (
    STORAGE_SUBFOLDER,
    accept_response,
    build_recipient_xlsx,
    generate_rfq_package,
    import_response,
    recipient_lines,
    send_recipient,
)
from ..services.storage import storage_provider
from ..core.enterprise_security import scan_file

router = APIRouter(prefix="/api/v1", tags=["rfq-packages"])

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
ALLOWED_REPLY_EXT = {".xlsx", ".xlsm", ".csv"}


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class GenerateRequest(BaseModel):
    due_at: datetime | None = None
    notes: str | None = None
    supplier_ids: list[uuid.UUID] | None = None
    max_suppliers_per_line: int = 3


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_rfq(db: Session, rfq_id: uuid.UUID, user: User) -> RFQ:
    rfq = db.query(RFQ).filter(RFQ.id == rfq_id, RFQ.owner_id == user.id).first()
    if not rfq:
        raise HTTPException(status_code=404, detail="RFQ not found")
    return rfq


def _get_recipient(db: Session, rfq: RFQ, recipient_id: uuid.UUID) -> RFQRecipient:
    recipient = db.query(RFQRecipient).filter(
        RFQRecipient.id == recipient_id, RFQRecipient.rfq_id == rfq.id
    ).first()
    if not recipient:
        raise HTTPException(status_code=404, detail="RFQ recipient not found")
    return recipient


def _recipient_payload(db: Session, recipient: RFQRecipient, *, include_items: bool = True) -> dict[str, Any]:
    supplier = db.query(Supplier).filter(Supplier.id == recipient.supplier_id).first()
    items = db.query(RFQItem).filter(RFQItem.recipient_id == recipient.id).order_by(RFQItem.line_code).all()
    payload: dict[str, Any] = {
        "id": str(recipient.id),
        "supplier_id": str(recipient.supplier_id),
        "supplier_name": supplier.company_name if supplier else None,
        "to_email": recipient.to_email,
        "reply_alias": recipient.reply_alias,
        "status": recipient.status,
        "item_count": len(items),
        "sent_at": recipient.sent_at,
        "replied_at": recipient.replied_at,
        "last_email_id": str(recipient.last_email_id) if recipient.last_email_id else None,
    }
    if include_items:
        payload["items"] = [
            {
                "id": str(i.id),
                "line_code": i.line_code,
                "boq_item_id": str(i.boq_item_id) if i.boq_item_id else None,
                "description": i.description,
                "specification": i.specification,
                "uom": i.uom or i.unit,
                "qty": float(i.qty) if i.qty is not None else (float(i.quantity) if i.quantity is not None else None),
                "quoted_price": float(i.quoted_price) if i.quoted_price is not None else None,
                "is_quoted": i.is_quoted,
            }
            for i in items
        ]
    return payload


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/tenders/{tender_id}/rfqs/generate", status_code=201)
def generate(
    tender_id: uuid.UUID,
    payload: GenerateRequest | None = None,
    request: Request = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Auto-generate an RFQ package with one recipient per matched supplier."""
    tender = db.query(Tender).filter(Tender.id == tender_id, Tender.owner_id == user.id).first()
    if not tender:
        raise HTTPException(status_code=404, detail="Tender not found")

    payload = payload or GenerateRequest()
    try:
        rfq = generate_rfq_package(
            db,
            tender_id,
            owner_id=user.id,
            due_at=payload.due_at,
            notes=payload.notes,
            supplier_ids=payload.supplier_ids,
            max_suppliers_per_line=payload.max_suppliers_per_line,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    recipients = db.query(RFQRecipient).filter(RFQRecipient.rfq_id == rfq.id).all()
    log_audit(
        db, user.id, "RFQ_PACKAGE_GENERATED", "rfqs", str(rfq.id), None,
        f"{rfq.ref} — {len(recipients)} recipients",
        request_id=getattr(getattr(request, "state", None), "request_id", None),
    )
    return {
        "id": str(rfq.id),
        "ref": rfq.ref,
        "rfq_number": rfq.rfq_number,
        "tender_id": str(rfq.tender_id),
        "status": rfq.status,
        "due_at": rfq.due_at,
        "recipient_count": len(recipients),
        "recipients": [_recipient_payload(db, r, include_items=False) for r in recipients],
    }


@router.get("/rfqs/{rfq_id}/package")
def get_package(
    rfq_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """RFQ with all recipients and their line subsets."""
    rfq = _get_rfq(db, rfq_id, user)
    recipients = db.query(RFQRecipient).filter(RFQRecipient.rfq_id == rfq.id).all()
    tender = db.query(Tender).filter(Tender.id == rfq.tender_id).first()
    return {
        "id": str(rfq.id),
        "ref": rfq.ref,
        "rfq_number": rfq.rfq_number,
        "tender_id": str(rfq.tender_id),
        "tender_title": tender.title if tender else None,
        "status": rfq.status,
        "due_at": rfq.due_at,
        "notes": rfq.notes,
        "created_at": rfq.created_at,
        "recipient_count": len(recipients),
        "recipients": [_recipient_payload(db, r) for r in recipients],
    }


@router.post("/rfqs/{rfq_id}/recipients/{recipient_id}/send")
def send(
    rfq_id: uuid.UUID,
    recipient_id: uuid.UUID,
    request: Request = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Render the email + XLSX and log it as an outbound RFQMessage.

    DEVELOPMENT PROVIDER: no SMTP transport is wired — the rendered message is
    persisted so the operator can review/copy it.
    """
    rfq = _get_rfq(db, rfq_id, user)
    recipient = _get_recipient(db, rfq, recipient_id)
    if not recipient.to_email:
        raise HTTPException(status_code=400, detail="Supplier has no email address on file")

    message = send_recipient(db, recipient)
    log_audit(
        db, user.id, "RFQ_RECIPIENT_SENT", "rfq_recipients", str(recipient.id), None,
        message.subject, request_id=getattr(getattr(request, "state", None), "request_id", None),
    )
    return {
        "message_id": str(message.id),
        "recipient_id": str(recipient.id),
        "status": recipient.status,
        "to_email": recipient.to_email,
        "reply_alias": recipient.reply_alias,
        "subject": message.subject,
        "body": message.body,
        "attachments": json.loads(message.attachments_json or "[]"),
        "provider": "DEVELOPMENT PROVIDER — message logged, not transmitted",
    }


@router.get("/rfqs/{rfq_id}/recipients/{recipient_id}/xlsx")
def download_xlsx(
    rfq_id: uuid.UUID,
    recipient_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Download the supplier-scoped quotation workbook."""
    rfq = _get_rfq(db, rfq_id, user)
    recipient = _get_recipient(db, rfq, recipient_id)
    data, filename = build_recipient_xlsx(db, recipient)
    return Response(
        content=data,
        media_type=XLSX_MIME,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/rfqs/{rfq_id}/recipients/{recipient_id}/email")
def preview_email(
    rfq_id: uuid.UUID,
    recipient_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Preview the generated email without sending or logging it."""
    from ..services.rfq_package import generate_email_template, xlsx_filename

    rfq = _get_rfq(db, rfq_id, user)
    recipient = _get_recipient(db, rfq, recipient_id)
    supplier = db.query(Supplier).filter(Supplier.id == recipient.supplier_id).first()
    tender = db.query(Tender).filter(Tender.id == rfq.tender_id).first()
    lines = recipient_lines(db, recipient)
    filename = xlsx_filename(rfq.ref or rfq.rfq_number, supplier.company_name if supplier else "supplier")
    template = generate_email_template(rfq, supplier, lines, tender=tender, attachment_name=filename)
    return {
        "to_email": recipient.to_email,
        "reply_alias": recipient.reply_alias,
        "attachment_name": filename,
        "line_count": len(lines),
        **template,
    }


@router.post("/rfqs/{rfq_id}/recipients/{recipient_id}/import")
async def import_reply(
    rfq_id: uuid.UUID,
    recipient_id: uuid.UUID,
    request: Request = None,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Upload a supplier reply (XLSX/CSV), parse it, and stage the quotes."""
    rfq = _get_rfq(db, rfq_id, user)
    recipient = _get_recipient(db, rfq, recipient_id)

    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_REPLY_EXT:
        raise HTTPException(status_code=400, detail=f"Unsupported file type '{ext}'. Expected .xlsx or .csv")

    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    scan = scan_file(data, file.filename or "reply")
    if not scan["clean"]:
        raise HTTPException(status_code=400, detail=f"File rejected: {scan['reason']}")

    path = storage_provider.save(data, file.filename or f"reply{ext}", subfolder=STORAGE_SUBFOLDER)
    response = import_response(db, recipient, path, attachment_name=file.filename)

    log_audit(
        db, user.id, "RFQ_RESPONSE_IMPORTED", "rfq_responses", str(response.id), None,
        f"{response.attachment_name} — parsed={response.parsed}",
        request_id=getattr(getattr(request, "state", None), "request_id", None),
    )
    rows = json.loads(response.parsed_json or "[]")
    errors = json.loads(response.errors_json or "[]")
    return {
        "response_id": str(response.id),
        "recipient_id": str(recipient.id),
        "recipient_status": recipient.status,
        "attachment_name": response.attachment_name,
        "parsed": response.parsed,
        "parsed_count": len(rows),
        "rows": rows,
        "errors": errors,
        "note": "Quotes are staged only — call /accept to write them to the price tables",
    }


@router.get("/rfqs/{rfq_id}/recipients/{recipient_id}/responses")
def list_responses(
    rfq_id: uuid.UUID,
    recipient_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rfq = _get_rfq(db, rfq_id, user)
    recipient = _get_recipient(db, rfq, recipient_id)
    responses = (
        db.query(RFQResponse)
        .filter(RFQResponse.recipient_id == recipient.id)
        .order_by(RFQResponse.received_at.desc())
        .all()
    )
    return {
        "recipient_id": str(recipient.id),
        "total": len(responses),
        "items": [
            {
                "id": str(r.id),
                "attachment_name": r.attachment_name,
                "received_at": r.received_at,
                "parsed": r.parsed,
                "accepted_at": r.accepted_at,
                "parsed_count": len(json.loads(r.parsed_json or "[]")),
                "errors": json.loads(r.errors_json or "[]"),
            }
            for r in responses
        ],
    }


@router.post("/rfqs/{rfq_id}/recipients/{recipient_id}/accept")
def accept(
    rfq_id: uuid.UUID,
    recipient_id: uuid.UUID,
    response_id: uuid.UUID | None = None,
    request: Request = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Accept parsed quotes for a recipient — writes to Quote / SupplierQuote."""
    rfq = _get_rfq(db, rfq_id, user)
    recipient = _get_recipient(db, rfq, recipient_id)

    q = db.query(RFQResponse).filter(RFQResponse.recipient_id == recipient.id)
    if response_id:
        q = q.filter(RFQResponse.id == response_id)
    response = q.order_by(RFQResponse.received_at.desc()).first()
    if not response:
        raise HTTPException(status_code=404, detail="No imported response found for this recipient")
    if not response.parsed:
        raise HTTPException(status_code=400, detail="Response has no successfully parsed lines to accept")

    result = accept_response(db, recipient, response)
    log_audit(
        db, user.id, "RFQ_QUOTES_ACCEPTED", "rfq_responses", str(response.id), None,
        f"{result['accepted']} quote(s) accepted",
        request_id=getattr(getattr(request, "state", None), "request_id", None),
    )
    return {
        "response_id": str(response.id),
        "recipient_id": str(recipient.id),
        "recipient_status": recipient.status,
        **result,
    }


@router.get("/rfqs/{rfq_id}/recipients/{recipient_id}/messages")
def list_messages(
    rfq_id: uuid.UUID,
    recipient_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rfq = _get_rfq(db, rfq_id, user)
    recipient = _get_recipient(db, rfq, recipient_id)
    messages = (
        db.query(RFQMessage)
        .filter(RFQMessage.recipient_id == recipient.id)
        .order_by(RFQMessage.created_at)
        .all()
    )
    return {
        "recipient_id": str(recipient.id),
        "total": len(messages),
        "items": [
            {
                "id": str(m.id),
                "direction": m.direction,
                "subject": m.subject,
                "body": m.body,
                "status": m.status,
                "provider_id": m.provider_id,
                "attachments": json.loads(m.attachments_json or "[]"),
                "created_at": m.created_at,
            }
            for m in messages
        ],
    }
