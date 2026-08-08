"""
RFQ Package Service — supplier-scoped quotation packages.

For each supplier matched to a tender's BoQ lines we generate:
  1. An RFQ recipient row holding only that supplier's relevant lines
  2. A locked XLSX workbook (Quote / Instructions / _meta sheets)
  3. An email subject + body referencing the workbook

When the supplier replies, the workbook (or a CSV export of it) is parsed back
by the hidden Line ID column so quotes bind to the exact RFQ item they answer.

Business rules honoured here:
  - Never invent prices: rows without a numeric unit price are skipped, not guessed
  - Every accepted quote carries an ``evidence_ref`` pointing at the source file
  - Financial values are parsed/validated in code, never by an LLM
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Iterable

from openpyxl import Workbook, load_workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Protection, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from sqlalchemy.orm import Session

from ..models.pipeline import BoqSupplierMatch, Quote
from ..models.rfq import RFQ, RFQItem, RFQMessage, RFQRecipient, RFQResponse
from ..models.supplier import Supplier, SupplierQuote
from ..models.tender import BoqItem, Tender
from .storage import storage_provider

# ---------------------------------------------------------------------------
# Workbook layout
# ---------------------------------------------------------------------------

QUOTE_SHEET = "Quote"
INSTRUCTIONS_SHEET = "Instructions"
META_SHEET = "_meta"

# (header, locked?) — locked columns are read-only for the supplier
QUOTE_COLUMNS: list[tuple[str, bool]] = [
    ("Line ID", True),
    ("Item No", True),
    ("Description", True),
    ("Spec", True),
    ("UOM", True),
    ("Qty", True),
    ("Brand/Model", False),
    ("Unit Price NAD", False),
    ("Lead time (days)", False),
    ("Validity (days)", False),
    ("In stock Y/N", False),
    ("Comments", False),
]
QUOTE_HEADERS: list[str] = [h for h, _ in QUOTE_COLUMNS]
INPUT_COLUMNS: list[str] = [h for h, locked in QUOTE_COLUMNS if not locked]
HEADER_ROW = 1
FIRST_DATA_ROW = 2

# Workbook protection password (workbook integrity, not a secret)
SHEET_PASSWORD = "mts-tenderpro"

NAVY = "0D2A54"
ZEBRA = "F4F6FA"
INPUT_FILL = "FFFDF2"
WARN_FILL = "FFE5E5"

COLUMN_WIDTHS = {
    "Line ID": 38, "Item No": 10, "Description": 46, "Spec": 30, "UOM": 8,
    "Qty": 10, "Brand/Model": 22, "Unit Price NAD": 16, "Lead time (days)": 16,
    "Validity (days)": 15, "In stock Y/N": 14, "Comments": 34,
}

DEFAULT_DUE_DAYS = 5
STORAGE_SUBFOLDER = "rfq"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _checksum(rfq_id: Any, supplier_id: Any, line_ids: Iterable[Any]) -> str:
    """Stable integrity hash binding a workbook to its RFQ/supplier/line set."""
    payload = f"{rfq_id}|{supplier_id}|" + "|".join(sorted(str(i) for i in line_ids))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def generate_ref(db: Session, tender: Tender | None = None) -> str:
    """Human-facing unique RFQ reference, e.g. RFQP-2026-0007."""
    year = date.today().year
    prefix = f"RFQP-{year}-"
    existing = {r for (r,) in db.query(RFQ.ref).filter(RFQ.ref.isnot(None)).all()}
    seq = db.query(RFQ).count() + 1
    while f"{prefix}{seq:04d}" in existing:
        seq += 1
    return f"{prefix}{seq:04d}"


def _rfq_number(db: Session) -> str:
    base = f"RFQ-{date.today().year}-"
    existing = {n for (n,) in db.query(RFQ.rfq_number).all()}
    seq = db.query(RFQ).count() + 1
    while f"{base}{seq:04d}" in existing:
        seq += 1
    return f"{base}{seq:04d}"


def _reply_alias(rfq_ref: str, recipient_id: uuid.UUID) -> str:
    token = str(recipient_id).replace("-", "")[:12]
    return f"rfq+{rfq_ref.lower()}.{token}@tenderpro.local"


def _to_float(value: Any) -> float | None:
    """Parse a supplier-typed price/number. Returns None when not numeric."""
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    text = re.sub(r"(?i)\b(nad|n\$|zar|r)\b", "", text)
    text = text.replace("N$", "").replace("R", "").replace(" ", "").replace("\u00a0", "")
    # 1.234,56 -> 1234.56 ; 1,234.56 -> 1234.56
    if "," in text and "." in text:
        text = text.replace(",", "") if text.rfind(".") > text.rfind(",") else text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".") if len(text.split(",")[-1]) in (1, 2) else text.replace(",", "")
    text = re.sub(r"[^0-9.\-]", "", text)
    if not text or text in ("-", ".", "-."):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _to_int(value: Any) -> int | None:
    f = _to_float(value)
    return int(f) if f is not None else None


def _to_bool(value: Any) -> bool | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in ("y", "yes", "true", "1", "in stock", "instock"):
        return True
    if text in ("n", "no", "false", "0", "out of stock"):
        return False
    return None


# ---------------------------------------------------------------------------
# XLSX generation
# ---------------------------------------------------------------------------

def build_supplier_xlsx(
    rfq_id: Any,
    supplier_id: Any,
    lines: list[dict[str, Any]],
    *,
    rfq_ref: str | None = None,
    tender_title: str | None = None,
    supplier_name: str | None = None,
    due_at: datetime | date | None = None,
) -> bytes:
    """Build a locked quotation workbook containing only ``lines``.

    ``lines`` items accept: line_id, line_code/item_no, description, spec, uom, qty.
    Returns the raw .xlsx bytes.
    """
    wb = Workbook()

    # ---------------- Quote sheet ----------------
    ws = wb.active
    ws.title = QUOTE_SHEET

    header_font = Font(bold=True, color="FFFFFF", size=11)
    header_fill = PatternFill("solid", fgColor=NAVY)
    thin = Side(style="thin", color="D0D7E2")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    zebra_fill = PatternFill("solid", fgColor=ZEBRA)
    input_fill = PatternFill("solid", fgColor=INPUT_FILL)

    for col_idx, (header, _locked) in enumerate(QUOTE_COLUMNS, start=1):
        cell = ws.cell(row=HEADER_ROW, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.border = border
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(col_idx)].width = COLUMN_WIDTHS.get(header, 16)
    ws.row_dimensions[HEADER_ROW].height = 28

    line_ids: list[str] = []
    for offset, line in enumerate(lines):
        row = FIRST_DATA_ROW + offset
        line_id = str(line.get("line_id") or line.get("id") or uuid.uuid4())
        line_ids.append(line_id)
        values = [
            line_id,
            line.get("line_code") or line.get("item_no") or "",
            line.get("description") or "",
            line.get("spec") or line.get("specification") or "",
            line.get("uom") or line.get("unit") or "",
            line.get("qty") if line.get("qty") is not None else line.get("quantity"),
        ]
        for col_idx, value in enumerate(values, start=1):
            cell = ws.cell(row=row, column=col_idx, value=value)
            cell.protection = Protection(locked=True)
            cell.border = border
            cell.alignment = Alignment(vertical="top", wrap_text=col_idx in (3, 4))
            if offset % 2 == 1:
                cell.fill = zebra_fill
        for col_idx in range(len(values) + 1, len(QUOTE_COLUMNS) + 1):
            cell = ws.cell(row=row, column=col_idx, value=None)
            cell.protection = Protection(locked=False)
            cell.border = border
            cell.fill = input_fill
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        ws.cell(row=row, column=QUOTE_HEADERS.index("Unit Price NAD") + 1).number_format = "#,##0.00"
        ws.row_dimensions[row].height = 30

    last_row = max(FIRST_DATA_ROW + len(lines) - 1, FIRST_DATA_ROW)

    # Hidden Line ID column (supplier never edits it, but it survives round-trip)
    ws.column_dimensions["A"].hidden = True

    # Freeze headers + autofilter over the visible range
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = f"A{HEADER_ROW}:{get_column_letter(len(QUOTE_COLUMNS))}{last_row}"

    # In stock Y/N dropdown
    stock_col = get_column_letter(QUOTE_HEADERS.index("In stock Y/N") + 1)
    dv = DataValidation(type="list", formula1='"Y,N"', allow_blank=True, showDropDown=False)
    dv.error = "Enter Y or N"
    dv.errorTitle = "Invalid value"
    dv.prompt = "Is this item currently in stock?"
    ws.add_data_validation(dv)
    dv.add(f"{stock_col}{FIRST_DATA_ROW}:{stock_col}{last_row}")

    # Non-negative price validation
    price_col = get_column_letter(QUOTE_HEADERS.index("Unit Price NAD") + 1)
    price_dv = DataValidation(type="decimal", operator="greaterThanOrEqual", formula1="0", allow_blank=True)
    price_dv.error = "Unit price must be a non-negative number"
    price_dv.errorTitle = "Invalid price"
    ws.add_data_validation(price_dv)
    price_dv.add(f"{price_col}{FIRST_DATA_ROW}:{price_col}{last_row}")

    lead_col = get_column_letter(QUOTE_HEADERS.index("Lead time (days)") + 1)
    lead_dv = DataValidation(type="whole", operator="greaterThanOrEqual", formula1="0", allow_blank=True)
    lead_dv.error = "Lead time must be a whole number of days"
    lead_dv.errorTitle = "Invalid lead time"
    ws.add_data_validation(lead_dv)
    lead_dv.add(f"{lead_col}{FIRST_DATA_ROW}:{lead_col}{last_row}")

    # Conditional formatting: highlight un-priced / zero-priced rows
    warn = PatternFill("solid", bgColor=WARN_FILL)
    ws.conditional_formatting.add(
        f"{price_col}{FIRST_DATA_ROW}:{price_col}{last_row}",
        CellIsRule(operator="equal", formula=['""'], fill=warn),
    )
    ws.conditional_formatting.add(
        f"{price_col}{FIRST_DATA_ROW}:{price_col}{last_row}",
        CellIsRule(operator="lessThanOrEqual", formula=["0"], fill=warn),
    )

    # Lock everything except the input cells
    ws.protection.sheet = True
    ws.protection.password = SHEET_PASSWORD
    ws.protection.formatCells = False
    ws.protection.selectLockedCells = False
    ws.protection.autoFilter = False

    # ---------------- Instructions sheet ----------------
    ins = wb.create_sheet(INSTRUCTIONS_SHEET)
    ins.column_dimensions["A"].width = 4
    ins.column_dimensions["B"].width = 110
    title = ins.cell(row=1, column=2, value=f"RFQ {rfq_ref or ''} — Quotation Instructions".strip())
    title.font = Font(bold=True, size=14, color=NAVY)

    due_text = ""
    if due_at is not None:
        due_text = due_at.strftime("%Y-%m-%d %H:%M") if isinstance(due_at, datetime) else due_at.strftime("%Y-%m-%d")

    body_lines = [
        f"Supplier: {supplier_name or ''}",
        f"Tender: {tender_title or ''}",
        f"Quotes due by: {due_text or 'see covering email'} (Africa/Windhoek)",
        "",
        "How to complete this workbook:",
        "1. Open the 'Quote' sheet. Only the yellow input columns are editable.",
        "2. Complete Brand/Model, Unit Price NAD, Lead time, Validity, In stock and Comments per line.",
        "3. Quote in NAD, VAT EXCLUSIVE. State VAT and delivery separately in Comments.",
        "4. Enter numbers only in Unit Price NAD (no currency symbols, no thousands separators).",
        "5. Leave a line blank if you cannot supply it — do not delete rows or columns.",
        "6. Do not edit the hidden 'Line ID' column or the '_meta' sheet; they bind your quote to our system.",
        "7. Save the file with the same name and reply to the sender's email with it attached.",
        "",
        "Notes:",
        "- Prices with no value are treated as 'not quoted' and are excluded from evaluation.",
        "- Lead time is in calendar days from order confirmation.",
        "- Validity is the number of days your quoted price remains firm.",
        "- Partial quotations are accepted; quote only what you can supply.",
        "",
        "Questions: reply to this email. Do not phone through prices — we require them in writing.",
    ]
    for offset, text in enumerate(body_lines):
        cell = ins.cell(row=3 + offset, column=2, value=text)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        if text.endswith(":"):
            cell.font = Font(bold=True)
    ins.protection.sheet = True
    ins.protection.password = SHEET_PASSWORD

    # ---------------- Hidden metadata sheet ----------------
    meta = wb.create_sheet(META_SHEET)
    checksum = _checksum(rfq_id, supplier_id, line_ids)
    meta_rows = [
        ("key", "value"),
        ("rfq_id", str(rfq_id)),
        ("supplier_id", str(supplier_id)),
        ("rfq_ref", rfq_ref or ""),
        ("checksum", checksum),
        ("line_count", len(lines)),
        ("generated_at", datetime.utcnow().isoformat()),
        ("schema_version", "1"),
    ]
    for r, (k, v) in enumerate(meta_rows, start=1):
        meta.cell(row=r, column=1, value=k)
        meta.cell(row=r, column=2, value=v)
    meta.column_dimensions["A"].width = 18
    meta.column_dimensions["B"].width = 70
    meta.sheet_state = "hidden"
    meta.protection.sheet = True
    meta.protection.password = SHEET_PASSWORD

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def xlsx_filename(rfq_ref: str, supplier_name: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9]+", "-", supplier_name or "supplier").strip("-")[:40] or "supplier"
    return f"{rfq_ref}_{safe}.xlsx"


# ---------------------------------------------------------------------------
# Email template
# ---------------------------------------------------------------------------

def generate_email_template(
    rfq: RFQ,
    supplier: Supplier,
    lines: list[dict[str, Any]],
    *,
    tender: Tender | None = None,
    attachment_name: str | None = None,
) -> dict[str, str]:
    """Return {"subject", "body"} for a recipient's covering email."""
    ref = rfq.ref or rfq.rfq_number
    tender_title = (tender.title if tender else None) or "our current tender"
    tender_number = tender.tender_number if tender else None

    due_at = rfq.due_at or (
        datetime.combine(rfq.quote_deadline, datetime.min.time()) if rfq.quote_deadline else None
    )
    due_text = due_at.strftime("%d %B %Y at %H:%M") if due_at else "as soon as possible"

    subject = f"RFQ {ref} — {tender_title}"
    if tender_number:
        subject = f"RFQ {ref} — {tender_number} — {tender_title}"
    subject = subject[:250]

    greeting = supplier.contact_person or supplier.company_name or "Supplier"

    item_lines = []
    for idx, line in enumerate(lines, start=1):
        qty = line.get("qty") if line.get("qty") is not None else line.get("quantity")
        uom = line.get("uom") or line.get("unit") or ""
        qty_text = f"{qty:g} {uom}".strip() if isinstance(qty, (int, float)) else (uom or "-")
        item_lines.append(f"  {idx}. {line.get('description') or ''} — {qty_text}".rstrip())

    attachment_text = attachment_name or xlsx_filename(str(ref), supplier.company_name or "supplier")

    body = f"""Dear {greeting},

We are preparing a bid for {tender_title}{f' ({tender_number})' if tender_number else ''} and would like to invite {supplier.company_name} to quote on the items below.

Reference: {ref}
Quotes required by: {due_text} (Africa/Windhoek)
Currency: NAD, VAT exclusive (state VAT and delivery separately)
Items requested: {len(lines)}

{chr(10).join(item_lines) if item_lines else '  (see attached workbook)'}

Please complete the attached workbook "{attachment_text}" and reply to this email with it attached. Only the highlighted input columns are editable — please do not delete or reorder rows, as each line is linked to our system.

For every line we need: Brand/Model, Unit Price NAD, Lead time (days), Validity (days), In stock (Y/N) and any comments. If you cannot supply a line, please leave it blank rather than deleting it.

{f'Notes: {rfq.notes}{chr(10)}' if rfq.notes else ''}Thank you for your assistance.

Kind regards
MTS TenderPro — Procurement
"""
    return {"subject": subject, "body": body}


# ---------------------------------------------------------------------------
# Package generation
# ---------------------------------------------------------------------------

def _line_payload(item: RFQItem) -> dict[str, Any]:
    qty = item.qty if item.qty is not None else item.quantity
    return {
        "line_id": str(item.id),
        "line_code": item.line_code,
        "description": item.description,
        "spec": item.specification,
        "uom": item.uom or item.unit,
        "qty": float(qty) if qty is not None else None,
    }


def recipient_lines(db: Session, recipient: RFQRecipient) -> list[dict[str, Any]]:
    items = (
        db.query(RFQItem)
        .filter(RFQItem.recipient_id == recipient.id)
        .order_by(RFQItem.line_code)
        .all()
    )
    return [_line_payload(i) for i in items]


def generate_rfq_package(
    db: Session,
    tender_id: uuid.UUID,
    *,
    owner_id: uuid.UUID | None = None,
    due_at: datetime | None = None,
    notes: str | None = None,
    supplier_ids: list[uuid.UUID] | None = None,
    max_suppliers_per_line: int = 3,
) -> RFQ:
    """Create one RFQ for the tender with a recipient per matched supplier.

    Supplier→line assignment comes from ``boq_supplier_matches`` (produced by the
    auto-pilot match_suppliers stage). If no matches exist, all active suppliers
    of the tender owner receive every BoQ line so the operator is never blocked.
    """
    tender = db.query(Tender).filter(Tender.id == tender_id).first()
    if not tender:
        raise ValueError("Tender not found")

    boq_items = db.query(BoqItem).filter(BoqItem.tender_id == tender_id).order_by(BoqItem.item_number).all()
    if not boq_items:
        raise ValueError("Tender has no BoQ items to request quotes for")

    boq_by_id = {i.id: i for i in boq_items}

    matches = (
        db.query(BoqSupplierMatch)
        .filter(BoqSupplierMatch.tender_id == tender_id)
        .order_by(BoqSupplierMatch.rank)
        .all()
    )

    # supplier_id -> ordered list of BoqItem
    assignment: dict[uuid.UUID, list[BoqItem]] = {}
    for m in matches:
        if max_suppliers_per_line and m.rank and m.rank > max_suppliers_per_line:
            continue
        item = boq_by_id.get(m.boq_item_id)
        if item is None:
            continue
        assignment.setdefault(m.supplier_id, [])
        if item not in assignment[m.supplier_id]:
            assignment[m.supplier_id].append(item)

    if not assignment:
        fallback = db.query(Supplier).filter(Supplier.is_active.is_(True))
        if tender.owner_id:
            fallback = fallback.filter(Supplier.owner_id == tender.owner_id)
        for supplier in fallback.all():
            assignment[supplier.id] = list(boq_items)

    if supplier_ids:
        wanted = set(supplier_ids)
        assignment = {sid: items for sid, items in assignment.items() if sid in wanted}

    if not assignment:
        raise ValueError("No matched suppliers available for this tender")

    ref = generate_ref(db, tender)
    rfq = RFQ(
        owner_id=owner_id or tender.owner_id,
        tender_id=tender_id,
        supplier_id=None,
        rfq_number=_rfq_number(db),
        ref=ref,
        status="draft",
        due_at=due_at or (datetime.utcnow() + timedelta(days=DEFAULT_DUE_DAYS)),
        quote_deadline=(due_at.date() if due_at else (date.today() + timedelta(days=DEFAULT_DUE_DAYS))),
        notes=notes,
    )
    db.add(rfq)
    db.flush()

    suppliers = {
        s.id: s for s in db.query(Supplier).filter(Supplier.id.in_(list(assignment.keys()))).all()
    }

    for supplier_id, items in assignment.items():
        supplier = suppliers.get(supplier_id)
        if supplier is None:
            continue
        recipient = RFQRecipient(
            rfq_id=rfq.id,
            supplier_id=supplier_id,
            to_email=supplier.email,
            status="draft",
        )
        db.add(recipient)
        db.flush()
        recipient.reply_alias = _reply_alias(ref, recipient.id)

        for seq, item in enumerate(items, start=1):
            db.add(RFQItem(
                rfq_id=rfq.id,
                recipient_id=recipient.id,
                boq_item_id=item.id,
                line_code=item.item_number or f"L{seq:03d}",
                description=item.description,
                specification=item.specification,
                quantity=float(item.quantity) if item.quantity is not None else None,
                unit=item.unit,
                qty=float(item.quantity) if item.quantity is not None else None,
                uom=item.unit,
            ))

    db.commit()
    db.refresh(rfq)
    return rfq


def build_recipient_xlsx(db: Session, recipient: RFQRecipient) -> tuple[bytes, str]:
    """Build the XLSX for a recipient; returns (bytes, filename)."""
    rfq = db.query(RFQ).filter(RFQ.id == recipient.rfq_id).first()
    supplier = db.query(Supplier).filter(Supplier.id == recipient.supplier_id).first()
    tender = db.query(Tender).filter(Tender.id == rfq.tender_id).first() if rfq else None
    lines = recipient_lines(db, recipient)
    ref = (rfq.ref or rfq.rfq_number) if rfq else "RFQ"
    data = build_supplier_xlsx(
        recipient.rfq_id,
        recipient.supplier_id,
        lines,
        rfq_ref=ref,
        tender_title=tender.title if tender else None,
        supplier_name=supplier.company_name if supplier else None,
        due_at=rfq.due_at if rfq else None,
    )
    return data, xlsx_filename(ref, supplier.company_name if supplier else "supplier")


# ---------------------------------------------------------------------------
# Sending (DEVELOPMENT PROVIDER — logs to RFQMessage, no SMTP transport)
# ---------------------------------------------------------------------------

def send_recipient(db: Session, recipient: RFQRecipient) -> RFQMessage:
    """Render + persist the outbound email and its XLSX attachment.

    DEVELOPMENT PROVIDER: no SMTP call is made. The message is stored with
    status="sent" so the operator can copy it out or wire a real provider later.
    """
    rfq = db.query(RFQ).filter(RFQ.id == recipient.rfq_id).first()
    supplier = db.query(Supplier).filter(Supplier.id == recipient.supplier_id).first()
    tender = db.query(Tender).filter(Tender.id == rfq.tender_id).first() if rfq else None
    lines = recipient_lines(db, recipient)

    data, filename = build_recipient_xlsx(db, recipient)
    path = storage_provider.save(data, filename, subfolder=STORAGE_SUBFOLDER)

    template = generate_email_template(rfq, supplier, lines, tender=tender, attachment_name=filename)

    message = RFQMessage(
        recipient_id=recipient.id,
        direction="out",
        subject=template["subject"],
        body=template["body"],
        attachments_json=json.dumps([{"filename": filename, "path": path, "size": len(data)}]),
        provider_id=f"dev-{uuid.uuid4().hex[:16]}",
        status="sent",
    )
    db.add(message)
    db.flush()

    recipient.status = "sent"
    recipient.sent_at = datetime.utcnow()
    recipient.last_email_id = message.id
    if rfq and rfq.status in ("draft", "DRAFT"):
        rfq.status = "sent"
        rfq.sent_at = datetime.utcnow()

    db.commit()
    db.refresh(message)
    return message


# ---------------------------------------------------------------------------
# Response parsing
# ---------------------------------------------------------------------------

def _normalize_header(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value or "").lower())


_HEADER_ALIASES: dict[str, str] = {
    _normalize_header("Line ID"): "line_id",
    "lineid": "line_id",
    "id": "line_id",
    _normalize_header("Item No"): "line_code",
    "itemno": "line_code",
    "itemnumber": "line_code",
    _normalize_header("Description"): "description",
    _normalize_header("Spec"): "spec",
    "specification": "spec",
    _normalize_header("UOM"): "uom",
    "unit": "uom",
    _normalize_header("Qty"): "qty",
    "quantity": "qty",
    _normalize_header("Brand/Model"): "brand_model",
    "brand": "brand_model",
    "model": "brand_model",
    _normalize_header("Unit Price NAD"): "unit_price",
    "unitprice": "unit_price",
    "price": "unit_price",
    "unitpricenad": "unit_price",
    _normalize_header("Lead time (days)"): "lead_time_days",
    "leadtime": "lead_time_days",
    "leadtimedays": "lead_time_days",
    _normalize_header("Validity (days)"): "validity_days",
    "validity": "validity_days",
    "validitydays": "validity_days",
    _normalize_header("In stock Y/N"): "in_stock",
    "instock": "in_stock",
    "instockyn": "in_stock",
    _normalize_header("Comments"): "comments",
    "comment": "comments",
    "notes": "comments",
}


def _map_headers(header_row: list[Any]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for idx, raw in enumerate(header_row):
        key = _HEADER_ALIASES.get(_normalize_header(raw))
        if key and key not in mapping:
            mapping[key] = idx
    return mapping


def _read_rows(attachment_url: str) -> tuple[list[list[Any]], dict[str, str]]:
    """Return (rows, meta) from an XLSX or CSV reply file."""
    path = Path(attachment_url)
    if not path.exists():
        raise FileNotFoundError(f"Attachment not found: {attachment_url}")

    if path.suffix.lower() == ".csv":
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        return [list(r) for r in csv.reader(io.StringIO(text))], {}

    wb = load_workbook(path, data_only=True)
    meta: dict[str, str] = {}
    if META_SHEET in wb.sheetnames:
        for row in wb[META_SHEET].iter_rows(min_row=2, values_only=True):
            if row and row[0]:
                meta[str(row[0])] = "" if row[1] is None else str(row[1])
    sheet = wb[QUOTE_SHEET] if QUOTE_SHEET in wb.sheetnames else wb[wb.sheetnames[0]]
    rows = [list(r) for r in sheet.iter_rows(values_only=True)]
    return rows, meta


def parse_rfq_response(attachment_url: str, *, expected_line_ids: set[str] | None = None) -> dict[str, Any]:
    """Parse a supplier reply file into normalized quote rows.

    Rows are matched by the hidden Line ID. Rows without a Line ID or without a
    numeric unit price are reported as errors/skips — never guessed.
    Returns {"meta", "rows", "errors", "parsed_count", "skipped_count"}.
    """
    errors: list[dict[str, Any]] = []
    parsed: list[dict[str, Any]] = []

    try:
        raw_rows, meta = _read_rows(attachment_url)
    except FileNotFoundError as exc:
        return {"meta": {}, "rows": [], "errors": [{"row": None, "error": str(exc)}],
                "parsed_count": 0, "skipped_count": 0}
    except Exception as exc:  # unreadable/corrupt workbook
        return {"meta": {}, "rows": [], "errors": [{"row": None, "error": f"Unreadable file: {exc}"}],
                "parsed_count": 0, "skipped_count": 0}

    if not raw_rows:
        return {"meta": meta, "rows": [], "errors": [{"row": None, "error": "File is empty"}],
                "parsed_count": 0, "skipped_count": 0}

    # Locate the header row (first row that maps a Line ID or Unit Price column)
    header_idx = None
    mapping: dict[str, int] = {}
    for idx, row in enumerate(raw_rows[:10]):
        candidate = _map_headers(row)
        if "line_id" in candidate or "unit_price" in candidate:
            header_idx, mapping = idx, candidate
            break
    if header_idx is None:
        return {"meta": meta, "rows": [], "errors": [{"row": None, "error": "No recognizable header row (expected 'Line ID' / 'Unit Price NAD')"}],
                "parsed_count": 0, "skipped_count": 0}

    if "line_id" not in mapping:
        errors.append({"row": header_idx + 1, "error": "Missing 'Line ID' column — cannot map rows to RFQ items"})
        return {"meta": meta, "rows": [], "errors": errors, "parsed_count": 0, "skipped_count": 0}

    skipped = 0
    seen: set[str] = set()

    def cell(row: list[Any], key: str) -> Any:
        idx = mapping.get(key)
        if idx is None or idx >= len(row):
            return None
        return row[idx]

    for offset, row in enumerate(raw_rows[header_idx + 1:], start=header_idx + 2):
        if not any(c not in (None, "") for c in row):
            continue
        line_id = cell(row, "line_id")
        line_id = str(line_id).strip() if line_id not in (None, "") else ""
        if not line_id:
            errors.append({"row": offset, "error": "Missing Line ID — row ignored"})
            skipped += 1
            continue
        try:
            line_id = str(uuid.UUID(line_id))
        except (ValueError, AttributeError, TypeError):
            errors.append({"row": offset, "line_id": line_id, "error": "Line ID is not a valid identifier"})
            skipped += 1
            continue
        if expected_line_ids is not None and line_id not in expected_line_ids:
            errors.append({"row": offset, "line_id": line_id, "error": "Line ID does not belong to this RFQ recipient"})
            skipped += 1
            continue
        if line_id in seen:
            errors.append({"row": offset, "line_id": line_id, "error": "Duplicate Line ID — first occurrence kept"})
            skipped += 1
            continue

        unit_price = _to_float(cell(row, "unit_price"))
        if unit_price is None:
            errors.append({"row": offset, "line_id": line_id, "error": "No unit price supplied — line not quoted"})
            skipped += 1
            continue
        if unit_price < 0:
            errors.append({"row": offset, "line_id": line_id, "error": "Negative unit price rejected"})
            skipped += 1
            continue

        seen.add(line_id)
        parsed.append({
            "line_id": line_id,
            "line_code": (str(cell(row, "line_code")).strip() if cell(row, "line_code") not in (None, "") else None),
            "description": (str(cell(row, "description")).strip() if cell(row, "description") not in (None, "") else None),
            "uom": (str(cell(row, "uom")).strip() if cell(row, "uom") not in (None, "") else None),
            "qty": _to_float(cell(row, "qty")),
            "brand_model": (str(cell(row, "brand_model")).strip() if cell(row, "brand_model") not in (None, "") else None),
            "unit_price": unit_price,
            "currency": "NAD",
            "lead_time_days": _to_int(cell(row, "lead_time_days")),
            "validity_days": _to_int(cell(row, "validity_days")),
            "in_stock": _to_bool(cell(row, "in_stock")),
            "comments": (str(cell(row, "comments")).strip() if cell(row, "comments") not in (None, "") else None),
            "row": offset,
        })

    return {
        "meta": meta,
        "rows": parsed,
        "errors": errors,
        "parsed_count": len(parsed),
        "skipped_count": skipped,
    }


def import_response(
    db: Session,
    recipient: RFQRecipient,
    attachment_url: str,
    *,
    attachment_name: str | None = None,
) -> RFQResponse:
    """Persist a supplier reply file and its parse outcome (no Quote writes yet)."""
    expected = {
        str(row[0]) for row in db.query(RFQItem.id).filter(RFQItem.recipient_id == recipient.id).all()
    }

    result = parse_rfq_response(attachment_url, expected_line_ids=expected)

    response = RFQResponse(
        recipient_id=recipient.id,
        attachment_url=attachment_url,
        attachment_name=attachment_name or Path(attachment_url).name,
        parsed=result["parsed_count"] > 0,
        parsed_json=json.dumps(result["rows"], default=str),
        errors_json=json.dumps(result["errors"], default=str),
    )
    db.add(response)
    db.flush()

    db.add(RFQMessage(
        recipient_id=recipient.id,
        direction="in",
        subject=f"Response received: {response.attachment_name}",
        body=f"Parsed {result['parsed_count']} line(s), {result['skipped_count']} skipped, {len(result['errors'])} issue(s).",
        attachments_json=json.dumps([{"filename": response.attachment_name, "path": attachment_url}]),
        status="received",
    ))

    recipient.status = "replied" if result["parsed_count"] > 0 else recipient.status
    recipient.replied_at = datetime.utcnow()

    db.commit()
    db.refresh(response)
    return response


def accept_response(db: Session, recipient: RFQRecipient, response: RFQResponse) -> dict[str, Any]:
    """Write parsed rows into Quote + SupplierQuote with evidence back-references."""
    from .pipeline import normalized_sku  # local import avoids a heavy import cycle

    rows: list[dict[str, Any]] = json.loads(response.parsed_json or "[]")
    if not rows:
        return {"accepted": 0, "quotes": [], "note": "Nothing to accept — no priced lines parsed"}

    rfq = db.query(RFQ).filter(RFQ.id == recipient.rfq_id).first()
    items = {str(i.id): i for i in db.query(RFQItem).filter(RFQItem.recipient_id == recipient.id).all()}

    created: list[dict[str, Any]] = []
    today = date.today()

    for row in rows:
        item = items.get(row["line_id"])
        if item is None:
            continue
        description = row.get("description") or item.description
        uom = row.get("uom") or item.uom or item.unit
        unit_price = float(row["unit_price"])
        validity = row.get("validity_days")
        expiry = today + timedelta(days=int(validity)) if validity else None
        evidence_ref = f"rfq:{rfq.ref or rfq.rfq_number}#line={item.line_code or row['line_id']};file={response.attachment_name}"

        quote = Quote(
            supplier_id=recipient.supplier_id,
            normalized_sku=normalized_sku(description),
            description=description,
            unit_price=unit_price,
            currency=row.get("currency") or "NAD",
            uom=uom,
            source_kind="rfq_response",
            source_ref=response.attachment_url,
            rfq_response_id=response.id,
            evidence_ref=evidence_ref,
            quote_date=today,
            expiry_date=expiry,
            confidence=0.95,
        )
        db.add(quote)

        db.add(SupplierQuote(
            supplier_id=recipient.supplier_id,
            tender_id=rfq.tender_id if rfq else None,
            boq_item_id=item.boq_item_id,
            product_name=description[:500],
            specification=item.specification,
            quantity=float(item.qty) if item.qty is not None else (float(item.quantity) if item.quantity is not None else None),
            unit=uom,
            unit_price=unit_price,
            currency=row.get("currency") or "NAD",
            vat_inclusive=False,
            lead_time_days=row.get("lead_time_days"),
            valid_until=expiry,
            source_type="SUPPLIER_QUOTE",
            source_kind="rfq_response",
            rfq_response_id=response.id,
            evidence_ref=evidence_ref,
            confidence=0.95,
            notes=row.get("comments"),
        ))

        item.quoted_price = unit_price
        item.quoted_lead_time = row.get("lead_time_days")
        item.is_quoted = True

        created.append({
            "line_id": row["line_id"],
            "line_code": item.line_code,
            "description": description,
            "unit_price": unit_price,
            "currency": row.get("currency") or "NAD",
            "evidence_ref": evidence_ref,
        })

    response.accepted_at = datetime.utcnow()
    recipient.status = "imported"
    db.commit()

    return {"accepted": len(created), "quotes": created}
