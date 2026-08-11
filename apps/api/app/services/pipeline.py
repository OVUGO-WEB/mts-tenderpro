"""
Auto-Pilot Pipeline Orchestrator

Runs the "auto-pilot after upload" chain for a tender:

    ocr_process -> extract_metadata -> extract_boq -> match_suppliers
                -> price_search -> cost_compute -> report_generate

Business rules honoured (§57):
  - Never invent prices. No source => UNKNOWN => RFQ suggested => blocks approval.
  - Every extracted BoQ line stores Evidence (document, page, snippet, confidence).
  - All arithmetic is deterministic Python (services.pricing), never an LLM.
  - Conflicts and gaps are surfaced, never silently resolved.
"""
from __future__ import annotations

import json
import logging
import re
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from ..models.pipeline import (
    PIPELINE_STAGES,
    TRIGGER_STAGES,
    BoqSupplierMatch,
    Evidence,
    PipelineJob,
    PriceMemory,
    Quote,
    TenderReport,
)
from ..models.supplier import Supplier
from ..models.tender import BoqItem, Tender, TenderDocument
from .pricing import calculate_line_total, calculate_vat, NAMIBIA_DEFAULT_VAT_RATE

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Description normalization (§4)
# ---------------------------------------------------------------------------

# Ordered so multi-character/ambiguous forms win before single letters.
UOM_PATTERNS: list[tuple[str, str]] = [
    (r"\bm(?:\^?3|³)\b|\bcubic\s+met(?:er|re)s?\b", "m3"),
    (r"\bm(?:\^?2|²)\b|\bsq(?:uare)?\.?\s*met(?:er|re)s?\b|\bsqm\b", "m2"),
    (r"\blin(?:ear)?\.?\s*met(?:er|re)s?\b|\blm\b", "m"),
    (r"\bkgs?\b|\bkilograms?\b", "kg"),
    (r"\btonnes?\b|\btons?\b", "t"),
    (r"\bgrams?\b|\bgms?\b", "g"),
    (r"\blit(?:er|re)s?\b|\bltrs?\b", "l"),
    (r"\bml\b|\bmillilit(?:er|re)s?\b", "ml"),
    (r"\bmm\b|\bmillimet(?:er|re)s?\b", "mm"),
    (r"\bcm\b|\bcentimet(?:er|re)s?\b", "cm"),
    (r"\bmet(?:er|re)s?\b|\bmtrs?\b", "m"),
    (r"\bpcs?\b|\bpieces?\b|\bea\b|\beach\b|\bunits?\b|\bno\.?\b", "pcs"),
    (r"\brolls?\b", "roll"),
    (r"\bbox(?:es)?\b|\bbxs?\b|\bcartons?\b", "box"),
    (r"\bpacks?\b|\bpkts?\b|\bpackets?\b", "pack"),
    (r"\bbags?\b", "bag"),
    (r"\bsets?\b", "set"),
    (r"\bpairs?\b", "pair"),
    (r"\bdrums?\b", "drum"),
    (r"\bsheets?\b", "sheet"),
    (r"\bhours?\b|\bhrs?\b", "hour"),
    (r"\bdays?\b", "day"),
    (r"\bsums?\b|\blump\s+sum\b|\bls\b", "sum"),
]

FILLER_WORDS: set[str] = {
    "the", "a", "an", "and", "or", "of", "for", "to", "with", "in", "on", "at",
    "by", "as", "is", "are", "be", "shall", "must", "should", "will", "supply",
    "supplied", "supplying", "delivery", "deliver", "delivered", "install",
    "installation", "installed", "including", "include", "included", "inclusive",
    "item", "items", "no", "nos", "approx", "approximately", "etc", "per",
    "quality", "type", "new", "standard", "suitable", "required", "provide",
    "provision", "complete", "all", "any", "such", "each",
}

# Residual unit tokens that must never survive into a canonical name
UOM_TOKENS: set[str] = {
    "mm", "cm", "km", "kg", "gm", "gms", "ml", "ltr", "ltrs", "lts",
    "m2", "m3", "sqm", "cbm", "pcs", "pce", "pces", "ea", "nos", "no",
    "roll", "rolls", "box", "boxes", "pack", "packs", "bag", "bags",
    "set", "sets", "pair", "pairs", "drum", "drums", "sheet", "sheets",
    "hour", "hours", "hrs", "day", "days", "sum", "ton", "tons", "tonne",
    "tonnes", "unit", "units", "each", "litre", "litres", "liter", "liters",
    "meter", "meters", "metre", "metres", "mtr", "mtrs",
}

SPEC_PATTERN = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:mm|cm|m|kg|g|t|l|ml|w|kw|v|amp|a|mpa|bar|mm2|inch|\")\b"
    r"|\b\d+(?:[.,]\d+)?\s*x\s*\d+(?:[.,]\d+)?(?:\s*x\s*\d+(?:[.,]\d+)?)?\b",
    re.IGNORECASE,
)


def normalize_description(desc: str | None) -> tuple[str, str | None, list[str]]:
    """Normalize a BoQ description.

    Returns (canonical_name, uom, specs):
      - canonical_name: lowercased, filler-stripped, token-sorted canonical form
      - uom: detected unit of measure (pcs, m2, m3, kg, l, roll, box, ...) or None
      - specs: list of detected dimensional/spec tokens (e.g. "25mm", "2400 x 1200")
    """
    if not desc or not desc.strip():
        return "", None, []

    raw = desc.strip()
    lowered = raw.lower()

    # 1. Detect UOM (first pattern wins by specificity order)
    uom: str | None = None
    for pattern, canonical in UOM_PATTERNS:
        if re.search(pattern, lowered, flags=re.IGNORECASE):
            uom = canonical
            break

    # 2. Extract specs before stripping
    specs = [
        re.sub(r"\s+", " ", m.group(0).strip().lower())
        for m in SPEC_PATTERN.finditer(raw)
    ]
    # De-duplicate preserving order
    seen: set[str] = set()
    specs = [s for s in specs if not (s in seen or seen.add(s))]

    # 3. Strip UOM tokens, numbers and punctuation from the canonical name.
    #    Digits are removed between two UOM passes so that glued forms such as
    #    "50kg" or "600mm" do not leave orphan unit tokens behind.
    work = lowered
    for _ in range(2):
        for pattern, _canonical in UOM_PATTERNS:
            work = re.sub(pattern, " ", work, flags=re.IGNORECASE)
        work = re.sub(r"\d+(?:[.,]\d+)?", " ", work)
    work = re.sub(r"[^\w\s]", " ", work)
    work = re.sub(r"\s+", " ", work).strip()

    tokens = [
        t for t in work.split()
        if t and t not in FILLER_WORDS and t not in UOM_TOKENS and len(t) > 1
    ]
    canonical = " ".join(sorted(set(tokens)))

    return canonical, uom, specs


def normalized_sku(desc: str | None) -> str:
    """Canonical SKU key used for price memory / quote lookups."""
    canonical, uom, _ = normalize_description(desc)
    return f"{canonical}|{uom}" if uom else canonical


# ---------------------------------------------------------------------------
# Job helpers
# ---------------------------------------------------------------------------

def create_job(
    db: Session,
    tender_id: uuid.UUID,
    stage: str,
    document_id: uuid.UUID | None = None,
    payload: dict[str, Any] | None = None,
    sequence: int = 0,
) -> PipelineJob:
    """Create a pending pipeline job."""
    if stage not in PIPELINE_STAGES:
        raise ValueError(f"Unknown pipeline stage: {stage}")
    job = PipelineJob(
        tender_id=tender_id,
        document_id=document_id,
        stage=stage,
        status="pending",
        sequence=sequence,
        payload_json=json.dumps(payload) if payload else None,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def get_job(db: Session, job_id: uuid.UUID) -> PipelineJob | None:
    return db.query(PipelineJob).filter(PipelineJob.id == job_id).first()


def list_jobs(db: Session, tender_id: uuid.UUID) -> list[PipelineJob]:
    return (
        db.query(PipelineJob)
        .filter(PipelineJob.tender_id == tender_id)
        .order_by(PipelineJob.sequence, PipelineJob.created_at)
        .all()
    )


def trigger_pipeline(
    db: Session,
    tender_id: uuid.UUID,
    document_id: uuid.UUID | None = None,
) -> list[PipelineJob]:
    """Enqueue the full auto-pilot pipeline for a tender."""
    tender = db.query(Tender).filter(Tender.id == tender_id).first()
    if not tender:
        raise ValueError("Tender not found")

    jobs: list[PipelineJob] = []
    for idx, stage in enumerate(TRIGGER_STAGES):
        jobs.append(create_job(db, tender_id, stage, document_id, sequence=idx))
    return jobs


def run_job(db: Session, job_id: uuid.UUID) -> dict[str, Any]:
    """Execute a single pipeline job, recording status transitions and result."""
    job = get_job(db, job_id)
    if not job:
        raise ValueError("Pipeline job not found")

    job.status = "running"
    job.attempts = (job.attempts or 0) + 1
    job.started_at = datetime.utcnow()
    job.error_message = None
    db.commit()

    handlers = {
        "av_scan": job_av_scan,
        "ocr_process": job_ocr_process,
        "extract_metadata": job_extract_metadata,
        "extract_boq": job_extract_boq,
        "match_suppliers": job_match_suppliers,
        "price_search": job_price_search,
        "cost_compute": job_cost_compute,
        "report_generate": job_report_generate,
    }

    try:
        handler = handlers.get(job.stage)
        if handler is None:
            raise ValueError(f"No handler for stage: {job.stage}")
        result = handler(db, job)
        job.status = "completed"
        job.result_json = json.dumps(result, default=str)
        job.completed_at = datetime.utcnow()
        db.commit()
        return result
    except Exception as e:  # noqa: BLE001 — surfaced to caller & persisted
        db.rollback()
        job = get_job(db, job_id)
        if job:
            job.status = "failed"
            job.error_message = str(e)[:2000]
            job.completed_at = datetime.utcnow()
            db.commit()
        logger.warning("Pipeline job %s failed: %s", job_id, e)
        raise


def run_pipeline(db: Session, tender_id: uuid.UUID, stop_on_error: bool = False) -> dict[str, Any]:
    """Run all pending jobs for a tender in sequence."""
    jobs = [j for j in list_jobs(db, tender_id) if j.status in ("pending", "failed")]
    results: list[dict[str, Any]] = []
    for job in jobs:
        try:
            result = run_job(db, job.id)
            results.append({"stage": job.stage, "status": "completed", "result": result})
        except Exception as e:  # noqa: BLE001
            results.append({"stage": job.stage, "status": "failed", "error": str(e)})
            if stop_on_error:
                break
    return {
        "tender_id": str(tender_id),
        "executed": len(results),
        "stages": results,
    }


# ---------------------------------------------------------------------------
# Evidence helper
# ---------------------------------------------------------------------------

def record_evidence(
    db: Session,
    tender_id: uuid.UUID,
    field_name: str,
    value: str | None,
    confidence: float = 0.5,
    document_id: uuid.UUID | None = None,
    boq_item_id: uuid.UUID | None = None,
    page: int | None = None,
    bbox: str | None = None,
    snippet: str | None = None,
) -> Evidence:
    ev = Evidence(
        tender_id=tender_id,
        document_id=document_id,
        boq_item_id=boq_item_id,
        field=field_name,
        value=str(value)[:4000] if value is not None else None,
        confidence=confidence,
        page=page,
        bbox=bbox,
        snippet=snippet[:4000] if snippet else None,
    )
    db.add(ev)
    return ev


# ---------------------------------------------------------------------------
# Stage handlers
# ---------------------------------------------------------------------------

def _documents_for_job(db: Session, job: PipelineJob) -> list[TenderDocument]:
    q = db.query(TenderDocument).filter(TenderDocument.tender_id == job.tender_id)
    if job.document_id:
        q = q.filter(TenderDocument.id == job.document_id)
    return q.all()


def job_av_scan(db: Session, job: PipelineJob) -> dict[str, Any]:
    """Anti-virus / integrity scan of uploaded documents."""
    from .storage import validate_and_scan, storage_provider

    docs = _documents_for_job(db, job)
    clean, flagged = 0, []
    for doc in docs:
        try:
            data = storage_provider.load(doc.storage_path)
            validate_and_scan(data, doc.filename)
            clean += 1
        except Exception as e:  # noqa: BLE001
            flagged.append({"document_id": str(doc.id), "filename": doc.filename, "reason": str(e)})
    db.commit()
    return {"scanned": len(docs), "clean": clean, "flagged": flagged}


def job_ocr_process(db: Session, job: PipelineJob) -> dict[str, Any]:
    """Run OCR over the tender documents and persist status/confidence."""
    from .ocr import ocr_provider
    from .storage import storage_provider

    docs = _documents_for_job(db, job)
    processed: list[dict[str, Any]] = []

    for doc in docs:
        try:
            doc_bytes = storage_provider.load(doc.storage_path)
        except Exception:  # noqa: BLE001
            doc_bytes = b""

        result = ocr_provider.process_document(doc_bytes, doc.filename, str(doc.id))
        doc.ocr_status = result.status
        doc.ocr_confidence = result.confidence
        doc.page_count = result.pages

        for ex in result.extractions:
            record_evidence(
                db,
                tender_id=job.tender_id,
                field_name=ex.field,
                value=ex.value,
                confidence=ex.confidence,
                document_id=doc.id,
                page=ex.page,
                snippet=ex.value,
            )

        processed.append({
            "document_id": str(doc.id),
            "filename": doc.filename,
            "pages": result.pages,
            "confidence": result.confidence,
            "status": result.status,
        })

    db.commit()
    return {
        "documents": len(processed),
        "provider": f"{ocr_provider.name} ({ocr_provider.label})",
        "results": processed,
    }


METADATA_PATTERNS: list[tuple[str, str]] = [
    ("tender_number", r"(?:tender|bid|rfq|rfp)\s*(?:no\.?|number|ref(?:erence)?)?\s*[:#]?\s*([A-Z0-9][A-Z0-9\-/]{4,40})"),
    ("closing_date", r"clos(?:ing|es)\s*(?:date)?\s*[:\-]?\s*(\d{1,2}[\s/\-.][A-Za-z0-9]{2,9}[\s/\-.]\d{2,4})"),
    ("closing_time", r"clos(?:ing|es)\s*(?:time)?\s*[:\-]?\s*(\d{1,2}[:h]\d{2})"),
    ("procuring_entity", r"(?:ministry|municipality|council|authority|agency|corporation)\s+of?\s*[A-Za-z ,]{3,80}"),
    ("site_visit", r"site\s+(?:visit|inspection|meeting)\s*[:\-]?\s*([A-Za-z0-9 ,:/\-]{4,60})"),
    ("submission_method", r"(?:submission|submit)\s*(?:method|via|to)\s*[:\-]?\s*([A-Za-z0-9 ,/\-]{4,80})"),
]


def job_extract_metadata(db: Session, job: PipelineJob) -> dict[str, Any]:
    """Extract tender metadata from OCR text and record evidence.

    Never overwrites values already set on the tender — conflicts are surfaced.
    """
    tender = db.query(Tender).filter(Tender.id == job.tender_id).first()
    if not tender:
        raise ValueError("Tender not found")

    docs = _documents_for_job(db, job)
    found: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []

    for doc in docs:
        text = _document_text(db, doc)
        if not text:
            continue
        for field_name, pattern in METADATA_PATTERNS:
            m = re.search(pattern, text, flags=re.IGNORECASE)
            if not m:
                continue
            value = (m.group(1) if m.groups() else m.group(0)).strip()
            record_evidence(
                db,
                tender_id=job.tender_id,
                field_name=field_name,
                value=value,
                confidence=0.7,
                document_id=doc.id,
                page=1,
                snippet=text[max(0, m.start() - 60):m.end() + 60],
            )
            existing = getattr(tender, field_name, None)
            if existing and str(existing).strip().lower() != value.lower():
                conflicts.append({
                    "field": field_name,
                    "existing": str(existing),
                    "extracted": value,
                    "document": doc.filename,
                    "resolution": "MANUAL_REVIEW",
                })
            found.append({"field": field_name, "value": value, "document": doc.filename})

    db.commit()
    return {
        "documents": len(docs),
        "fields_found": len(found),
        "fields": found,
        "conflicts": conflicts,
        "rule": "Conflicts are surfaced, never silently resolved (§57.3).",
    }


# Matches BoQ-ish lines: "1.2  Cement 42.5N  bags  120"
BOQ_LINE_PATTERN = re.compile(
    r"^\s*(?P<item>\d+(?:[.\-]\d+)*)?[\s.)|\t]+"
    r"(?P<desc>[A-Za-z][^|\t]{3,200}?)"
    r"[\s|\t]+(?P<unit>pcs?|pieces?|each|ea|no|nos|units?|m2|m²|m3|m³|m|mm|cm|kg|g|t|tons?|l|litres?|liters?|ml|rolls?|box(?:es)?|packs?|bags?|sets?|pairs?|sheets?|drums?|hours?|hrs?|days?|sum|ls)"
    r"[\s|\t]+(?P<qty>\d{1,3}(?:[ ,]\d{3})*(?:\.\d+)?)\s*$",
    re.IGNORECASE,
)


def _document_text(db: Session, doc: TenderDocument) -> str:
    """Get OCR text for a document (re-runs the provider; mock returns stub text)."""
    from .ocr import ocr_provider
    from .storage import storage_provider

    try:
        data = storage_provider.load(doc.storage_path)
    except Exception:  # noqa: BLE001
        return ""
    try:
        result = ocr_provider.process_document(data, doc.filename, str(doc.id))
        if result.raw_text and not result.raw_text.startswith("[Mock OCR"):
            return result.raw_text
        # Mock provider: fall back to raw decoded bytes so text fixtures still parse
        return data.decode("utf-8", errors="ignore")
    except Exception as e:  # noqa: BLE001
        logger.warning("OCR text retrieval failed for %s: %s", doc.id, e)
        return ""


def parse_boq_lines(text: str) -> list[dict[str, Any]]:
    """Parse BoQ-like rows out of raw OCR text.

    Returns dicts with item_number, description, unit, quantity, line_no, snippet.
    """
    rows: list[dict[str, Any]] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or len(stripped) < 8:
            continue
        # Normalize pipe/tab-delimited tables to whitespace runs
        candidate = re.sub(r"\s*\|\s*", "  ", stripped)
        m = BOQ_LINE_PATTERN.match(candidate)
        if not m:
            continue
        desc = m.group("desc").strip(" .-|\t")
        if not desc or desc.lower() in ("description", "item description"):
            continue
        qty_raw = m.group("qty").replace(" ", "").replace(",", "")
        try:
            qty = float(qty_raw)
        except ValueError:
            continue
        rows.append({
            "item_number": (m.group("item") or "").strip() or None,
            "description": desc,
            "unit": m.group("unit").strip().lower(),
            "quantity": qty,
            "line_no": line_no,
            "snippet": stripped[:500],
        })
    return rows


def job_extract_boq(db: Session, job: PipelineJob) -> dict[str, Any]:
    """Extract BoQ items from OCR text, creating/updating BoqItem with evidence."""
    docs = _documents_for_job(db, job)
    created = 0
    updated = 0
    parsed_total = 0

    for doc in docs:
        text = _document_text(db, doc)
        if not text:
            continue
        rows = parse_boq_lines(text)
        parsed_total += len(rows)

        for row in rows:
            canonical, uom, specs = normalize_description(row["description"])
            unit = row["unit"] or uom

            existing = None
            if row["item_number"]:
                existing = (
                    db.query(BoqItem)
                    .filter(
                        BoqItem.tender_id == job.tender_id,
                        BoqItem.item_number == row["item_number"],
                    )
                    .first()
                )
            if existing is None:
                existing = (
                    db.query(BoqItem)
                    .filter(
                        BoqItem.tender_id == job.tender_id,
                        BoqItem.description == row["description"],
                    )
                    .first()
                )

            if existing:
                existing.unit = unit or existing.unit
                existing.quantity = row["quantity"]
                existing.source_page = existing.source_page or 1
                existing.confidence = 0.8
                if specs and not existing.specification:
                    existing.specification = ", ".join(specs)
                item = existing
                updated += 1
            else:
                item = BoqItem(
                    tender_id=job.tender_id,
                    item_number=row["item_number"],
                    description=row["description"],
                    specification=", ".join(specs) if specs else None,
                    unit=unit,
                    quantity=row["quantity"],
                    source_page=1,
                    confidence=0.8,
                    status="UNPRICED",
                )
                db.add(item)
                db.flush()
                created += 1

            record_evidence(
                db,
                tender_id=job.tender_id,
                field_name="boq_item",
                value=f"{row['description']} | {unit} | {row['quantity']}",
                confidence=0.8,
                document_id=doc.id,
                boq_item_id=item.id,
                page=1,
                snippet=row["snippet"],
            )

    db.commit()
    return {
        "documents": len(docs),
        "lines_parsed": parsed_total,
        "items_created": created,
        "items_updated": updated,
        "rule": "Every extracted BoQ line carries evidence (§11).",
    }


def _supplier_terms(supplier: Supplier) -> list[str]:
    """Collect all matchable keywords for a supplier."""
    raw_parts: list[str] = []
    for attr in ("product_categories", "notes", "company_name"):
        val = getattr(supplier, attr, None)
        if not val:
            continue
        # product_categories may be JSON list or comma separated
        if attr == "product_categories":
            try:
                parsed = json.loads(val)
                if isinstance(parsed, list):
                    raw_parts.extend(str(p) for p in parsed)
                    continue
                if isinstance(parsed, dict):
                    raw_parts.extend(str(v) for v in parsed.values())
                    continue
            except (ValueError, TypeError):
                pass
        raw_parts.append(str(val))

    terms: set[str] = set()
    for part in raw_parts:
        for token in re.split(r"[,;/|]+|\s+", part.lower()):
            token = re.sub(r"[^\w]", "", token)
            if len(token) > 2 and token not in FILLER_WORDS:
                terms.add(token)
    return sorted(terms)


def job_match_suppliers(db: Session, job: PipelineJob) -> dict[str, Any]:
    """Match suppliers to BoQ items by category/keyword overlap."""
    tender = db.query(Tender).filter(Tender.id == job.tender_id).first()
    if not tender:
        raise ValueError("Tender not found")

    items = db.query(BoqItem).filter(BoqItem.tender_id == job.tender_id).all()
    suppliers = (
        db.query(Supplier)
        .filter(Supplier.owner_id == tender.owner_id, Supplier.is_active.is_(True))
        .all()
    )

    supplier_terms = {s.id: set(_supplier_terms(s)) for s in suppliers}

    # Clear previous matches for this tender (idempotent re-run)
    db.query(BoqSupplierMatch).filter(BoqSupplierMatch.tender_id == job.tender_id).delete()

    total_matches = 0
    unmatched: list[str] = []

    for item in items:
        canonical, uom, specs = normalize_description(item.description)
        item_tokens = set(canonical.split())
        if item.specification:
            spec_canonical, _, _ = normalize_description(item.specification)
            item_tokens |= set(spec_canonical.split())
        if not item_tokens:
            unmatched.append(str(item.id))
            continue

        scored: list[tuple[float, Supplier, list[str]]] = []
        for supplier in suppliers:
            terms = supplier_terms.get(supplier.id, set())
            if not terms:
                continue
            overlap = sorted(item_tokens & terms)
            if not overlap:
                continue
            score = len(overlap) / max(len(item_tokens), 1)
            # Reliability nudge (max +0.1) — never dominates keyword relevance
            if supplier.reliability_score:
                score += (supplier.reliability_score - 3) * 0.02
            scored.append((min(round(score, 4), 1.0), supplier, overlap))

        if not scored:
            unmatched.append(str(item.id))
            continue

        scored.sort(key=lambda t: (-t[0], t[1].company_name))
        for rank, (score, supplier, overlap) in enumerate(scored[:5], start=1):
            db.add(BoqSupplierMatch(
                boq_item_id=item.id,
                tender_id=job.tender_id,
                supplier_id=supplier.id,
                match_score=max(score, 0.0),
                matched_terms=json.dumps(overlap),
                match_reason=f"Matched on: {', '.join(overlap)}",
                rank=rank,
            ))
            total_matches += 1

    db.commit()
    return {
        "boq_items": len(items),
        "suppliers_considered": len(suppliers),
        "matches_created": total_matches,
        "unmatched_items": len(unmatched),
        "unmatched_item_ids": unmatched,
    }


@dataclass
class PriceHit:
    price: float
    currency: str
    source: str          # memory | quote | catalog | osint
    source_ref: str | None
    confidence: float
    status: str          # PRICED | PROVISIONAL | UNKNOWN


def resolve_price(db: Session, sku: str, boq_item_id: uuid.UUID | None = None) -> PriceHit:
    """Price waterfall: memory -> quotes -> catalogs -> osint -> UNKNOWN.

    Never invents a price. An empty waterfall returns UNKNOWN.
    """
    if not sku:
        return PriceHit(0.0, "NAD", "none", None, 0.0, "UNKNOWN")

    # 1. Price memory (fastest, previously confirmed)
    mem = db.query(PriceMemory).filter(PriceMemory.normalized_sku == sku).first()
    if mem:
        age_days = (date.today() - mem.as_of).days if mem.as_of else None
        stale = age_days is not None and age_days > 180
        return PriceHit(
            price=float(mem.last_confirmed_price),
            currency=mem.currency or "NAD",
            source="memory",
            source_ref=mem.source_ref,
            confidence=float(mem.confidence or 0.5),
            status="PROVISIONAL" if stale else "PRICED",
        )

    # 2/3/4. Quotes, catalogs, then OSINT — most recent non-expired first
    today = date.today()
    for kind, status in (("quote", "PRICED"), ("catalog", "PROVISIONAL"), ("osint", "PROVISIONAL")):
        q = (
            db.query(Quote)
            .filter(Quote.normalized_sku == sku, Quote.source_kind == kind)
            .order_by(Quote.quote_date.desc().nullslast(), Quote.created_at.desc())
            .all()
        )
        for quote in q:
            if quote.expiry_date and quote.expiry_date < today:
                continue
            return PriceHit(
                price=float(quote.unit_price),
                currency=quote.currency or "NAD",
                source=kind,
                source_ref=quote.source_ref,
                confidence=float(quote.confidence or 0.5),
                status=status,
            )

    return PriceHit(0.0, "NAD", "none", None, 0.0, "UNKNOWN")


def job_price_search(db: Session, job: PipelineJob) -> dict[str, Any]:
    """Price every BoQ item using the waterfall; flag UNKNOWN for RFQ."""
    items = db.query(BoqItem).filter(BoqItem.tender_id == job.tender_id).all()

    priced = provisional = unknown = 0
    rfq_suggestions: list[dict[str, Any]] = []
    details: list[dict[str, Any]] = []

    for item in items:
        sku = normalized_sku(item.description)
        hit = resolve_price(db, sku, item.id)

        if hit.status == "UNKNOWN":
            unknown += 1
            item.unit_price = None
            item.total_price = None
            item.status = "UNPRICED"
            item.confidence = 0.0

            matches = (
                db.query(BoqSupplierMatch)
                .filter(BoqSupplierMatch.boq_item_id == item.id)
                .order_by(BoqSupplierMatch.rank)
                .all()
            )
            for m in matches:
                m.rfq_suggested = True
            rfq_suggestions.append({
                "boq_item_id": str(item.id),
                "description": item.description,
                "normalized_sku": sku,
                "suggested_supplier_ids": [str(m.supplier_id) for m in matches],
                "reason": "No price source found — RFQ required",
            })
        else:
            item.unit_price = hit.price
            item.confidence = hit.confidence
            item.status = "PRICED" if hit.status == "PRICED" else "NOT_VERIFIED"
            if item.quantity is not None:
                item.total_price = float(
                    calculate_line_total(Decimal(str(item.quantity)), Decimal(str(hit.price)))
                )
            if hit.status == "PRICED":
                priced += 1
            else:
                provisional += 1

            record_evidence(
                db,
                tender_id=job.tender_id,
                field_name="unit_price",
                value=str(hit.price),
                confidence=hit.confidence,
                boq_item_id=item.id,
                snippet=f"source={hit.source} ref={hit.source_ref}",
            )

        details.append({
            "boq_item_id": str(item.id),
            "normalized_sku": sku,
            "price": hit.price if hit.status != "UNKNOWN" else None,
            "source": hit.source,
            "status": hit.status,
            "confidence": hit.confidence,
        })

    db.commit()
    return {
        "items": len(items),
        "priced": priced,
        "provisional": provisional,
        "unknown": unknown,
        "rfq_suggestions": rfq_suggestions,
        "details": details,
        "waterfall": ["memory", "quote", "catalog", "osint"],
        "rule": "Never invent prices — UNKNOWN items require an RFQ (§57.2).",
    }


def job_cost_compute(db: Session, job: PipelineJob) -> dict[str, Any]:
    """Deterministically compute line totals, VAT and delivery for priced items."""
    items = db.query(BoqItem).filter(BoqItem.tender_id == job.tender_id).all()

    subtotal = Decimal("0")
    computed = 0
    skipped = 0
    lines: list[dict[str, Any]] = []

    for item in items:
        if item.unit_price is None or item.quantity is None:
            skipped += 1
            continue
        qty = Decimal(str(item.quantity))
        unit_price = Decimal(str(item.unit_price))
        line_total = calculate_line_total(qty, unit_price)
        item.total_price = float(line_total)
        item.vat_included = False
        subtotal += line_total
        computed += 1
        lines.append({
            "boq_item_id": str(item.id),
            "description": item.description,
            "quantity": float(qty),
            "unit_price": float(unit_price),
            "line_total": float(line_total),
        })

    delivery_cost = _delivery_cost(db, job.tender_id)
    subtotal_with_delivery = subtotal + delivery_cost
    vat_info = calculate_vat(subtotal_with_delivery)

    db.commit()
    return {
        "items_computed": computed,
        "items_skipped_unpriced": skipped,
        "subtotal_excl": float(subtotal),
        "delivery_cost": float(delivery_cost),
        "vat_rate": float(NAMIBIA_DEFAULT_VAT_RATE),
        "vat": float(vat_info["vat"]),
        "grand_total_incl": float(vat_info["incl"]),
        "lines": lines,
        "rule": "All arithmetic is deterministic code, never LLM (§57.7).",
    }


def _delivery_cost(db: Session, tender_id: uuid.UUID) -> Decimal:
    """Sum known logistics delivery cost for a tender, if any."""
    try:
        from ..models.logistics import LandedCost

        rows = db.query(LandedCost).filter(LandedCost.tender_id == tender_id).all()
        total = Decimal("0")
        for r in rows:
            for attr in ("transport_cost", "delivery_cost", "freight_cost"):
                val = getattr(r, attr, None)
                if val:
                    total += Decimal(str(val))
                    break
        return total
    except Exception as e:  # noqa: BLE001
        logger.debug("Delivery cost lookup skipped: %s", e)
        return Decimal("0")


def _build_report_payload(
    db: Session, tender: Any, items: list[Any], docs: list[Any],
    matches: list[Any], jobs: list[Any], evidence_count: int,
) -> dict[str, Any]:
    """Build the JSON payload for the tender report."""
    priced = [i for i in items if i.status == "PRICED"]
    provisional = [i for i in items if i.status == "NOT_VERIFIED"]
    unknown = [i for i in items if i.unit_price is None]

    subtotal = Decimal("0")
    for i in items:
        if i.quantity is not None and i.unit_price is not None:
            subtotal += calculate_line_total(Decimal(str(i.quantity)), Decimal(str(i.unit_price)))
    delivery = _delivery_cost(db, tender.id)
    vat_info = calculate_vat(subtotal + delivery)
    supplier_ids = {str(m.supplier_id) for m in matches}

    return {
        "tender": {
            "id": str(tender.id), "tender_number": tender.tender_number,
            "title": tender.title, "procuring_entity": tender.procuring_entity,
            "closing_date": str(tender.closing_date) if tender.closing_date else None,
            "status": tender.status, "currency": tender.currency,
        },
        "documents": [
            {"id": str(d.id), "filename": d.filename, "pages": d.page_count,
             "ocr_status": d.ocr_status,
             "ocr_confidence": float(d.ocr_confidence) if d.ocr_confidence else None}
            for d in docs
        ],
        "boq": {
            "total_items": len(items), "priced": len(priced),
            "provisional": len(provisional), "unknown": len(unknown),
            "items": [
                {"id": str(i.id), "item_number": i.item_number, "description": i.description,
                 "normalized_sku": normalized_sku(i.description), "unit": i.unit,
                 "quantity": float(i.quantity) if i.quantity is not None else None,
                 "unit_price": float(i.unit_price) if i.unit_price is not None else None,
                 "total_price": float(i.total_price) if i.total_price is not None else None,
                 "status": i.status,
                 "confidence": float(i.confidence) if i.confidence is not None else None}
                for i in items
            ],
        },
        "suppliers": {
            "distinct_matched": len(supplier_ids),
            "matches": [
                {"boq_item_id": str(m.boq_item_id), "supplier_id": str(m.supplier_id),
                 "score": float(m.match_score), "rank": m.rank,
                 "reason": m.match_reason, "rfq_suggested": m.rfq_suggested}
                for m in matches
            ],
        },
        "costing": {
            "subtotal_excl": float(subtotal), "delivery_cost": float(delivery),
            "vat_rate": float(NAMIBIA_DEFAULT_VAT_RATE),
            "vat": float(vat_info["vat"]), "grand_total_incl": float(vat_info["incl"]),
        },
        "gaps": {
            "unknown_prices": [{"boq_item_id": str(i.id), "description": i.description} for i in unknown],
            "rfq_required": len(unknown),
        },
        "evidence_records": evidence_count,
        "pipeline": [
            {"stage": j.stage, "status": j.status, "error": j.error_message,
             "completed_at": str(j.completed_at) if j.completed_at else None}
            for j in jobs
        ],
        "generated_at": datetime.utcnow().isoformat(),
        "rules": [
            "Draft only — human approval mandatory before submission (§57.4/§57.10).",
            "UNKNOWN priced items block approval until resolved.",
        ],
    }, priced, provisional, unknown, vat_info


def _supersede_prior_drafts(db: Session, tender_id: uuid.UUID) -> int:
    """Mark prior DRAFT reports as SUPERSEDED. Returns next version number."""
    prior = (
        db.query(TenderReport)
        .filter(TenderReport.tender_id == tender_id)
        .order_by(TenderReport.version.desc())
        .all()
    )
    for p in prior:
        if p.status == "DRAFT":
            p.status = "SUPERSEDED"
    return (prior[0].version + 1) if prior else 1


def job_report_generate(db: Session, job: PipelineJob) -> dict[str, Any]:
    """Compile the comprehensive auto-pilot draft report."""
    tender = db.query(Tender).filter(Tender.id == job.tender_id).first()
    if not tender:
        raise ValueError("Tender not found")

    items = db.query(BoqItem).filter(BoqItem.tender_id == job.tender_id).all()
    docs = db.query(TenderDocument).filter(TenderDocument.tender_id == job.tender_id).all()
    jobs = list_jobs(db, job.tender_id)
    matches = (
        db.query(BoqSupplierMatch)
        .filter(BoqSupplierMatch.tender_id == job.tender_id)
        .order_by(BoqSupplierMatch.rank)
        .all()
    )
    evidence_count = db.query(Evidence).filter(Evidence.tender_id == job.tender_id).count()

    report_payload, priced, provisional, unknown, vat_info = _build_report_payload(
        db, tender, items, docs, matches, jobs, evidence_count
    )

    summary = (
        f"{len(items)} BoQ items — {len(priced)} priced, {len(provisional)} provisional, "
        f"{len(unknown)} unknown. Grand total (incl VAT): "
        f"{tender.currency} {float(vat_info['incl']):,.2f}."
    )

    next_version = _supersede_prior_drafts(db, job.tender_id)

    report = TenderReport(
        tender_id=job.tender_id,
        version=next_version,
        status="DRAFT",
        report_json=json.dumps(report_payload, default=str),
        summary=summary,
        unknown_count=len(unknown),
        provisional_count=len(provisional),
        priced_count=len(priced),
    )
    db.add(report)
    tender.status = "DRAFT_READY"
    db.commit()
    db.refresh(report)

    return {
        "report_id": str(report.id),
        "version": report.version,
        "summary": summary,
        "unknown_count": report.unknown_count,
        "provisional_count": report.provisional_count,
        "priced_count": report.priced_count,
        "tender_status": tender.status,
    }


# ---------------------------------------------------------------------------
# Status & approval
# ---------------------------------------------------------------------------

def pipeline_status(db: Session, tender_id: uuid.UUID) -> dict[str, Any]:
    """Aggregate pipeline progress for a tender."""
    jobs = list_jobs(db, tender_id)
    completed = sum(1 for j in jobs if j.status == "completed")
    failed = [j for j in jobs if j.status == "failed"]
    running = [j for j in jobs if j.status == "running"]
    pending = [j for j in jobs if j.status == "pending"]

    if not jobs:
        overall = "not_started"
    elif failed:
        overall = "failed"
    elif running:
        overall = "running"
    elif pending:
        overall = "pending"
    else:
        overall = "completed"

    return {
        "tender_id": str(tender_id),
        "overall_status": overall,
        "progress_percent": round(completed / len(jobs) * 100, 1) if jobs else 0.0,
        "total_jobs": len(jobs),
        "completed": completed,
        "failed": len(failed),
        "running": len(running),
        "pending": len(pending),
        "stages": [
            {
                "id": str(j.id),
                "stage": j.stage,
                "status": j.status,
                "sequence": j.sequence,
                "attempts": j.attempts,
                "error_message": j.error_message,
                "started_at": str(j.started_at) if j.started_at else None,
                "completed_at": str(j.completed_at) if j.completed_at else None,
                "result": json.loads(j.result_json) if j.result_json else None,
            }
            for j in jobs
        ],
    }


def latest_report(db: Session, tender_id: uuid.UUID) -> TenderReport | None:
    return (
        db.query(TenderReport)
        .filter(TenderReport.tender_id == tender_id)
        .order_by(TenderReport.version.desc())
        .first()
    )


def approval_blockers(db: Session, tender_id: uuid.UUID) -> list[dict[str, Any]]:
    """Return everything blocking human approval of the draft report."""
    blockers: list[dict[str, Any]] = []

    report = latest_report(db, tender_id)
    if report is None:
        blockers.append({"code": "NO_REPORT", "detail": "No draft report generated yet"})
        return blockers

    if report.status == "APPROVED":
        return blockers

    unknown_items = (
        db.query(BoqItem)
        .filter(BoqItem.tender_id == tender_id, BoqItem.unit_price.is_(None))
        .all()
    )
    for item in unknown_items:
        blockers.append({
            "code": "UNKNOWN_PRICE",
            "boq_item_id": str(item.id),
            "detail": f"No price resolved for: {item.description[:120]}",
        })

    failed_jobs = (
        db.query(PipelineJob)
        .filter(PipelineJob.tender_id == tender_id, PipelineJob.status == "failed")
        .all()
    )
    for j in failed_jobs:
        blockers.append({
            "code": "STAGE_FAILED",
            "stage": j.stage,
            "detail": j.error_message or "Pipeline stage failed",
        })

    return blockers


def approve_report(
    db: Session,
    tender_id: uuid.UUID,
    user_id: uuid.UUID,
    force: bool = False,
) -> dict[str, Any]:
    """Human approval of a draft report. Blocks while UNKNOWN items remain."""
    report = latest_report(db, tender_id)
    if report is None:
        raise ValueError("No draft report to approve")

    blockers = approval_blockers(db, tender_id)
    hard_blockers = [b for b in blockers if b["code"] in ("UNKNOWN_PRICE", "NO_REPORT")]

    if hard_blockers and not force:
        return {
            "approved": False,
            "report_id": str(report.id),
            "blockers": blockers,
            "rule": "All UNKNOWN prices must be resolved before approval (§57.2/§57.10).",
        }

    report.status = "APPROVED"
    report.approved_by = user_id
    report.approved_at = datetime.utcnow()

    tender = db.query(Tender).filter(Tender.id == tender_id).first()
    if tender:
        tender.status = "DRAFT_APPROVED"
    db.commit()

    return {
        "approved": True,
        "report_id": str(report.id),
        "version": report.version,
        "approved_at": str(report.approved_at),
        "forced": bool(hard_blockers and force),
        "blockers": blockers,
        "tender_status": tender.status if tender else None,
    }
