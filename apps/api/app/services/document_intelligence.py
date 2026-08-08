"""
Document Intelligence Analyzer (§11, §12)

Analyzes processed documents to extract:
- Compliance requirements found (tax cert, VAT, BIPA, etc.)
- Supplier information (names, contacts, products)
- Pricing/BoQ items
- Key dates (closing, deadlines)
- Suggested actions

Every extraction includes confidence score and source reference.
"""
from __future__ import annotations

import re
import uuid
import logging
from dataclasses import dataclass, field
from typing import Any, Optional
from datetime import date, datetime

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Result data structures
# ---------------------------------------------------------------------------

@dataclass
class ComplianceFinding:
    requirement: str
    keywords_found: list[str]
    confidence: float
    context: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "requirement": self.requirement,
            "keywords_found": self.keywords_found,
            "confidence": self.confidence,
            "context": self.context,
        }


@dataclass
class SupplierFinding:
    name: str
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    products: list[str] = field(default_factory=list)
    confidence: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "contact_email": self.contact_email,
            "contact_phone": self.contact_phone,
            "products": self.products,
            "confidence": self.confidence,
        }


@dataclass
class PricingFinding:
    description: str
    quantity: Optional[float] = None
    unit_price: Optional[float] = None
    total: Optional[float] = None
    currency: str = "NAD"
    confidence: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "description": self.description,
            "quantity": self.quantity,
            "unit_price": self.unit_price,
            "total": self.total,
            "currency": self.currency,
            "confidence": self.confidence,
        }


@dataclass
class DateFinding:
    event: str
    date_str: str
    confidence: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "event": self.event,
            "date_str": self.date_str,
            "confidence": self.confidence,
        }


@dataclass
class DocumentAnalysis:
    document_id: str
    document_filename: str
    compliance_findings: list[ComplianceFinding] = field(default_factory=list)
    supplier_findings: list[SupplierFinding] = field(default_factory=list)
    pricing_findings: list[PricingFinding] = field(default_factory=list)
    date_findings: list[DateFinding] = field(default_factory=list)
    suggested_actions: list[str] = field(default_factory=list)
    raw_text_length: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "document_id": self.document_id,
            "document_filename": self.document_filename,
            "compliance_findings": [f.to_dict() for f in self.compliance_findings],
            "supplier_findings": [f.to_dict() for f in self.supplier_findings],
            "pricing_findings": [f.to_dict() for f in self.pricing_findings],
            "date_findings": [f.to_dict() for f in self.date_findings],
            "suggested_actions": self.suggested_actions,
            "raw_text_length": self.raw_text_length,
        }


# ---------------------------------------------------------------------------
# Compliance keyword patterns (Namibian tender context)
# ---------------------------------------------------------------------------

COMPLIANCE_PATTERNS: list[tuple[str, list[str]]] = [
    ("Tax Clearance Certificate", [
        r"tax\s+clearance", r"tax\s+compliant", r"tax\s+certificate",
        r"good\s+standing\s+tax", r"revenue\s+certificate", r"tax\s+pin",
    ]),
    ("VAT Certificate", [
        r"vat\s+certificate", r"value\s+added\s+tax", r"vat\s+registration",
        r"vat\s+number", r"vat\s+status", r"vat\s+compliant",
    ]),
    ("Company Registration (BIPA)", [
        r"bipa", r"registration\s+certificate", r"incorporated",
        r"founding\s+statement", r"certificate\s+of\s+incorporation",
        r"company\s+registration", r"close\s+corporation", r"pty\s+ltd",
    ]),
    ("Good Standing Certificate (Social Security)", [
        r"social\s+security", r"ssc", r"good\s+standing",
        r"labour\s+certificate", r"workmen", r"compensation",
    ]),
    ("Bank Confirmation Letter", [
        r"bank\s+confirmation", r"bank\s+letter", r"account\s+confirmation",
        r"bank\s+reference", r"financial\s+institution",
    ]),
    ("Signed Declaration", [
        r"declaration", r"non-collusion", r"non\s+collusion",
        r"conflict\s+of\s+interest", r"declaration\s+of\s+interest",
        r"integrity\s+pact", r"oath",
    ]),
    ("Experience / References", [
        r"experience", r"references", r"previous\s+contracts",
        r"track\s+record", r"completed\s+contracts", r"client\s+references",
        r"portfolio",
    ]),
]


# ---------------------------------------------------------------------------
# Supplier patterns
# ---------------------------------------------------------------------------

COMPANY_SUFFIXES = [
    r"Ltd", r"CC", r"Pty", r"Close\s+Corporation",
    r"Incorporated", r"PLC", r"Limited", r"Proprietary",
]

EMAIL_PATTERN = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
PHONE_PATTERN = re.compile(r"(?:\+264|0)[\s-]?\d{2}[\s-]?\d{3,4}[\s-]?\d{3,4}")
NAD_AMOUNT_PATTERN = re.compile(r"NAD\s*[\d,]+\.?\d*", re.IGNORECASE)
QUANTITY_PRICE_PATTERN = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:units?|each|ea|pcs?|no\.?)\s*(?:@|x|×)\s*NAD?\s*([\d,]+\.?\d*)",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Date patterns
# ---------------------------------------------------------------------------

DATE_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("Closing Date", re.compile(r"closing\s+date[:\s]+(\d{4}[-/]\d{2}[-/]\d{2}|\d{2}[-/]\d{2}[-/]\d{4})", re.IGNORECASE)),
    ("Submission Deadline", re.compile(r"submission\s+deadline[:\s]+(\d{4}[-/]\d{2}[-/]\d{2}|\d{2}[-/]\d{2}[-/]\d{4})", re.IGNORECASE)),
    ("Site Visit", re.compile(r"site\s+visit[:\s]+(\d{4}[-/]\d{2}[-/]\d{2}|\d{2}[-/]\d{2}[-/]\d{4})", re.IGNORECASE)),
    ("Clarification Deadline", re.compile(r"clarification\s+deadline[:\s]+(\d{4}[-/]\d{2}[-/]\d{2}|\d{2}[-/]\d{2}[-/]\d{4})", re.IGNORECASE)),
    ("Publication Date", re.compile(r"publication\s+date[:\s]+(\d{4}[-/]\d{2}[-/]\d{2}|\d{2}[-/]\d{2}[-/]\d{4})", re.IGNORECASE)),
]


# ---------------------------------------------------------------------------
# Core analysis function
# ---------------------------------------------------------------------------

def analyze_document(db: Session, tender_id: uuid.UUID, document_id: uuid.UUID) -> dict[str, Any]:
    """Analyze a processed document to extract compliance, supplier, pricing, and date intelligence.

    Args:
        db: Database session
        tender_id: UUID of the tender
        document_id: UUID of the document to analyze

    Returns:
        Structured analysis results with confidence scores
    """
    from ..models.tender import TenderDocument

    doc = db.query(TenderDocument).filter(
        TenderDocument.id == document_id,
        TenderDocument.tender_id == tender_id,
    ).first()

    if not doc:
        return {"error": "Document not found", "document_id": str(document_id)}

    raw_text = _get_document_text(db, doc)
    text_lower = raw_text.lower()

    analysis = DocumentAnalysis(
        document_id=str(doc.id),
        document_filename=doc.filename,
        raw_text_length=len(raw_text),
    )

    analysis.compliance_findings = _extract_compliance(text_lower, raw_text)
    analysis.supplier_findings = _extract_suppliers(raw_text)
    analysis.pricing_findings = _extract_pricing(raw_text)
    analysis.date_findings = _extract_dates(raw_text)
    analysis.suggested_actions = _generate_actions(analysis)

    return analysis.to_dict()


def _get_document_text(db: Session, doc) -> str:
    """Retrieve OCR text from document or run OCR if needed."""
    from ..services.ocr import ocr_provider
    from ..services.storage import storage_provider

    if doc.ocr_status == "DONE":
        try:
            doc_bytes = storage_provider.load(doc.storage_path)
            result = ocr_provider.process_document(doc_bytes, doc.filename, str(doc.id))
            return result.raw_text
        except Exception as e:
            logger.warning(f"Failed to re-process document {doc.id}: {e}")
            return ""

    try:
        doc_bytes = storage_provider.load(doc.storage_path)
        result = ocr_provider.process_document(doc_bytes, doc.filename, str(doc.id))
        doc.ocr_status = "DONE"
        doc.ocr_confidence = result.confidence
        doc.page_count = result.pages
        db.commit()
        return result.raw_text
    except Exception as e:
        logger.warning(f"OCR failed for document {doc.id}: {e}")
        return ""


def _extract_compliance(text_lower: str, raw_text: str) -> list[ComplianceFinding]:
    """Search for compliance keywords in document text."""
    findings = []
    for requirement, patterns in COMPLIANCE_PATTERNS:
        found_keywords = []
        for pattern in patterns:
            matches = re.findall(pattern, text_lower)
            if matches:
                found_keywords.extend(matches[:3])

        if found_keywords:
            context = _extract_context(raw_text, found_keywords[0])
            confidence = min(0.5 + len(found_keywords) * 0.15, 0.95)
            findings.append(ComplianceFinding(
                requirement=requirement,
                keywords_found=list(set(found_keywords)),
                confidence=round(confidence, 2),
                context=context,
            ))

    return findings


def _extract_suppliers(raw_text: str) -> list[SupplierFinding]:
    """Extract supplier/company information from document text."""
    findings = []
    emails = EMAIL_PATTERN.findall(raw_text)
    phones = PHONE_PATTERN.findall(raw_text)

    company_pattern = re.compile(
        r"([A-Z][A-Za-z0-9\s&.,]+?(?:" + "|".join(COMPANY_SUFFIXES) + r"))",
        re.IGNORECASE,
    )
    company_matches = company_pattern.findall(raw_text)

    seen_names = set()
    for match in company_matches[:10]:
        name = match.strip().rstrip(".,;:")
        if len(name) < 4 or name in seen_names:
            continue
        seen_names.add(name)

        nearby_text = _get_nearby_text(raw_text, match)
        nearby_emails = EMAIL_PATTERN.findall(nearby_text)
        nearby_phones = PHONE_PATTERN.findall(nearby_text)

        findings.append(SupplierFinding(
            name=name,
            contact_email=nearby_emails[0] if nearby_emails else (emails[0] if emails else None),
            contact_phone=nearby_phones[0] if nearby_phones else (phones[0] if phones else None),
            confidence=0.6 if (nearby_emails or nearby_phones) else 0.4,
        ))

    return findings


def _extract_pricing(raw_text: str) -> list[PricingFinding]:
    """Extract BoQ/pricing information from document text."""
    findings = []

    amount_matches = NAD_AMOUNT_PATTERN.findall(raw_text)
    for amount_str in amount_matches[:20]:
        numeric_str = re.sub(r"[^\d.]", "", amount_str.replace("NAD", "").replace("nad", "").strip())
        try:
            value = float(numeric_str)
            context = _extract_context(raw_text, amount_str)
            findings.append(PricingFinding(
                description=context[:100],
                total=value,
                currency="NAD",
                confidence=0.5,
            ))
        except ValueError:
            continue

    qty_matches = QUANTITY_PRICE_PATTERN.findall(raw_text)
    for qty_str, price_str in qty_matches[:10]:
        try:
            qty = float(qty_str)
            price = float(price_str.replace(",", ""))
            findings.append(PricingFinding(
                description=f"Qty {qty} @ {price}",
                quantity=qty,
                unit_price=price,
                total=round(qty * price, 2),
                currency="NAD",
                confidence=0.7,
            ))
        except ValueError:
            continue

    return findings


def _extract_dates(raw_text: str) -> list[DateFinding]:
    """Extract key dates from document text."""
    findings = []
    for event_name, pattern in DATE_PATTERNS:
        matches = pattern.findall(raw_text)
        for match in matches[:2]:
            findings.append(DateFinding(
                event=event_name,
                date_str=match,
                confidence=0.7,
            ))
    return findings


def _generate_actions(analysis: DocumentAnalysis) -> list[str]:
    """Generate suggested actions based on analysis results."""
    actions = []

    found_requirements = {f.requirement for f in analysis.compliance_findings}
    all_requirements = [r[0] for r in COMPLIANCE_PATTERNS]
    for req in all_requirements:
        if req not in found_requirements:
            actions.append(f"Upload or confirm {req}")

    if not analysis.supplier_findings:
        actions.append("No suppliers identified — consider adding supplier contacts")

    if not analysis.pricing_findings:
        actions.append("No pricing data extracted — add BoQ items manually")

    if not analysis.date_findings:
        actions.append("No key dates detected — verify closing date manually")

    return actions


def _extract_context(text: str, keyword: str, window: int = 80) -> str:
    """Extract surrounding context for a keyword match."""
    idx = text.lower().find(keyword.lower())
    if idx == -1:
        return ""
    start = max(0, idx - window)
    end = min(len(text), idx + len(keyword) + window)
    return text[start:end].replace("\n", " ").strip()


def _get_nearby_text(text: str, target: str, window: int = 200) -> str:
    """Get text surrounding a target string."""
    idx = text.find(target)
    if idx == -1:
        return ""
    start = max(0, idx - window)
    end = min(len(text), idx + len(target) + window)
    return text[start:end]


def auto_update_compliance(db: Session, tender_id: uuid.UUID, analysis: dict[str, Any]) -> list[dict[str, Any]]:
    """Auto-update compliance checks when requirements are found in documents.

    For each compliance finding with high confidence, update the corresponding
    check status to PASS if not already MANUALLY_CONFIRMED.
    """
    from ..models.compliance import ComplianceRequirement, ComplianceCheck
    from ..models.tender import Tender

    tender = db.query(Tender).filter(Tender.id == tender_id).first()
    if not tender or not tender.company_id:
        return []

    company_id = tender.company_id
    updated = []

    for finding in analysis.get("compliance_findings", []):
        if finding["confidence"] < 0.5:
            continue

        req_name = finding["requirement"]
        req = db.query(ComplianceRequirement).filter(
            ComplianceRequirement.tender_id == tender_id,
            ComplianceRequirement.requirement == req_name,
        ).first()

        if not req:
            continue

        check = db.query(ComplianceCheck).filter(
            ComplianceCheck.tender_id == tender_id,
            ComplianceCheck.company_id == company_id,
            ComplianceCheck.requirement_id == req.id,
        ).first()

        if not check:
            check = ComplianceCheck(
                tender_id=tender_id,
                company_id=company_id,
                requirement_id=req.id,
                status="PASS",
                notes=f"Auto-detected in document (confidence: {finding['confidence']})",
            )
            db.add(check)
            updated.append({"requirement": req_name, "status": "PASS", "source": "document_analysis"})
        elif check.status not in ("MANUALLY_CONFIRMED", "PASS"):
            check.status = "PASS"
            check.notes = f"Auto-detected in document (confidence: {finding['confidence']})"
            updated.append({"requirement": req_name, "status": "PASS", "source": "document_analysis"})

    if updated:
        db.commit()

    return updated
