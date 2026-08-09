"""
AI Tender Assistant — contextual, evidence-driven procurement intelligence (§42, §43)

Design:
  1. `gather_tender_context` reads structured DB state for the active tender
     (compliance, BoQ, documents, suppliers, risk, bid decision, addenda).
  2. `build_evidence` turns that context into citation records
     (Field / Value / Confidence / Document / Page / Section) — §11.
  3. `resolve_provider` picks the LLM provider: BYOK (ai_providers) → env
     OPENAI_API_KEY → built-in free OpenCode key → none.
  4. `ask_assistant` composes the answer. Structured evidence always drives the
     answer; the LLM only narrates it. If no provider is available the
     deterministic narration is returned — never a guess.

Non-negotiable: no invented prices, dates or requirements. Financial totals come
from the deterministic engines (services/pricing.py, services/risk.py), never the LLM.
"""
from __future__ import annotations

import base64
import json
import os
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Optional

from sqlalchemy.orm import Session

from ..core.secrets import unseal_secret
from ..models.company import Company, CompanyCertificate
from ..models.compliance import ComplianceCheck, ComplianceRequirement
from ..models.providers import AIProvider, AIPrompt, Secret
from ..models.rfq import RFQ
from ..models.supplier import Supplier, SupplierQuote
from ..models.tender import BoqItem, Tender, TenderDocument
from ..models.versions import TenderAddendum

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SUPPORT_PHONE = "+264 81 692 8097"
CONFIDENCE_THRESHOLD = 0.65
VAT_RATE = 0.15
TIMEZONE = "Africa/Windhoek"
CURRENCY = "NAD"

TENDER_LIFECYCLE = [
    "DISCOVERED", "SCREENING", "REVIEWING", "BID_NO_BID", "DOCUMENT_ANALYSIS",
    "RFQS_SENT", "PRICING", "COMPLIANCE", "INTERNAL_REVIEW", "READY",
    "SUBMITTED", "AWAITING_AWARD", "AWARDED", "LOST",
]

NAMIBIA_REQUIREMENTS = [
    "Tax Clearance Certificate (Namibia Revenue Agency)",
    "VAT Registration Certificate (15% VAT)",
    "BIPA Registration / Good Standing Certificate",
    "Social Security Commission Good Standing",
    "Bank Confirmation Letter",
    "Affidavit / Declaration of Interest",
    "Certificate of Company Registration",
]

FALLBACK_MESSAGE = (
    "I'm not confident enough to answer that from verified records, and I won't guess. "
    f"Please call {SUPPORT_PHONE} (Mon-Fri, 08:00-17:00 {TIMEZONE}) for human assistance."
)

SYSTEM_PROMPT = """You are TenderPro AI — the contextual procurement intelligence assistant for a Namibia-only B2B tender platform.

KNOWLEDGE BASE:
- Full app capabilities: compliance matrix, BoQ pricing, supplier matching, RFQ generation, risk assessment, bid/no-bid decisions, document OCR, addendum tracking
- Namibia procurement rules: BIPA registration, Tax Clearance, VAT 15%, Social Security, Bank Confirmation
- Tender lifecycle: DISCOVERED → SCREENING → REVIEWING → BID_NO_BID → DOCUMENT_ANALYSIS → RFQS_SENT → PRICING → COMPLIANCE → INTERNAL_REVIEW → READY → SUBMITTED → AWAITING_AWARD → AWARDED/LOST

RULES:
1. Every answer MUST cite structured evidence (document name, page, field, DB record)
2. Never invent prices, dates, or facts. Say "UNKNOWN — need source document" if unavailable
3. For active tender context: reference specific compliance gaps, unpriced BoQ items, missing documents
4. Calculations: reference backend computations only, never compute yourself
5. If confidence < 0.65, suggest calling +264 81 692 8097
6. Be concise, structured, Namibia-specific (NAD, Africa/Windhoek)

SUGGESTED QUESTIONS (based on context):
- "What's missing?" → compliance + pricing gaps
- "Should we bid?" → bid recommendation with reasoning
- "Which items aren't priced?" → unpriced BoQ items
- "Who should I contact?" → supplier ranking
- "What's the risk?" → risk assessment summary
"""


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class Citation:
    """Evidence citation — §11 Field/Value/Confidence/Document/Page/Section."""
    field: str
    value: str
    source: str
    confidence: float = 0.9
    document: Optional[str] = None
    page: Optional[int] = None
    section: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "field": self.field,
            "value": self.value,
            "source": self.source,
            "confidence": round(float(self.confidence), 4),
            "document": self.document,
            "page": self.page,
            "section": self.section,
        }


@dataclass
class AssistantAnswer:
    answer: str
    intent: str
    status: str  # VERIFIED / INFERRED / ESTIMATED / UNKNOWN / REQUIRES_REVIEW
    confidence: float
    citations: list[Citation] = field(default_factory=list)
    follow_ups: list[str] = field(default_factory=list)
    fallback: bool = False
    provider: str = "deterministic"
    tender_id: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "answer": self.answer,
            "intent": self.intent,
            "status": self.status,
            "confidence": round(float(self.confidence), 4),
            "citations": [c.to_dict() for c in self.citations],
            "sources": [c.to_dict() for c in self.citations],
            "follow_ups": self.follow_ups,
            "fallback": self.fallback,
            "provider": self.provider,
            "tender_id": self.tender_id,
            "support_phone": SUPPORT_PHONE if self.fallback else None,
            "currency": CURRENCY,
            "timezone": TIMEZONE,
            "rule": "Every answer is traceable to structured DB evidence (§11, §42, §43) — never invented",
        }


# ---------------------------------------------------------------------------
# Provider resolution (BYOK → env → free tier → none)
# ---------------------------------------------------------------------------

FREE_TIER_BASE_URL = "https://opencode.ai/zen/v1"
FREE_TIER_MODEL = "opencode/grok-code-fast-1"


def _decrypt_provider_key(db: Session, provider: AIProvider) -> Optional[str]:
    """Decrypt a BYOK provider key. Returns None if unavailable/undecryptable."""
    if not provider.secret_id:
        return None
    secret = db.query(Secret).filter(Secret.id == provider.secret_id).first()
    if not secret:
        return None
    try:
        ct = base64.b64decode(secret.enc_payload)
        iv = base64.b64decode(secret.iv)
        return unseal_secret(ct, iv, secret.version)
    except Exception:
        return None


def resolve_provider(db: Session) -> dict[str, Any]:
    """Resolve the AI provider by priority: BYOK → OPENAI_API_KEY → free tier → none.

    Returns a dict: {source, kind, model, base_url, api_key, available, setup_hint}
    The api_key is never included in API responses.
    """
    # 1. BYOK — active default provider in ai_providers
    try:
        provider = (
            db.query(AIProvider)
            .filter(AIProvider.is_active == True, AIProvider.is_default == True)  # noqa: E712
            .first()
        )
        if provider is None:
            provider = (
                db.query(AIProvider)
                .filter(AIProvider.is_active == True)  # noqa: E712
                .order_by(AIProvider.created_at.desc())
                .first()
            )
    except Exception:
        provider = None

    if provider is not None:
        key = _decrypt_provider_key(db, provider)
        if key:
            return {
                "source": "byok",
                "kind": provider.kind,
                "model": provider.model,
                "base_url": provider.base_url,
                "api_key": key,
                "available": True,
                "name": provider.name,
            }

    # 2. Explicit AI_PROVIDER selection
    preferred = os.environ.get("AI_PROVIDER", "").strip().lower()

    # 3. OpenAI
    env_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if env_key and preferred in ("", "openai"):
        return {
            "source": "env",
            "kind": "openai",
            "model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
            "base_url": os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
            "api_key": env_key,
            "available": True,
            "name": "OpenAI (env)",
        }

    # 4. Google Gemini
    google_key = os.environ.get("GOOGLE_API_KEY", "").strip()
    if google_key and preferred in ("", "google", "gemini"):
        return {
            "source": "env",
            "kind": "google",
            "model": os.environ.get("GOOGLE_MODEL", "gemini-1.5-flash"),
            "base_url": os.environ.get("GOOGLE_BASE_URL", "https://generativelanguage.googleapis.com/v1beta"),
            "api_key": google_key,
            "available": True,
            "name": "Google Gemini (env)",
        }

    # 5. Built-in free tier (OpenCode)
    free_key = os.environ.get("OPENCODE_API_KEY", "").strip()
    if free_key:
        return {
            "source": "free_tier",
            "kind": "openai_compatible",
            "model": os.environ.get("OPENCODE_MODEL", FREE_TIER_MODEL),
            "base_url": os.environ.get("OPENCODE_BASE_URL", FREE_TIER_BASE_URL),
            "api_key": free_key,
            "available": True,
            "name": "OpenCode free tier",
        }

    # 6. None — deterministic narration only
    return {
        "source": "none",
        "kind": None,
        "model": None,
        "base_url": None,
        "api_key": None,
        "available": False,
        "name": "deterministic (no LLM configured)",
        "setup_hint": (
            "No AI provider configured. Add one under Settings → Providers (BYOK), "
            "or set OPENAI_API_KEY / GOOGLE_API_KEY in the environment. "
            "Answers remain available from structured database evidence."
        ),
    }


def provider_status(db: Session) -> dict[str, Any]:
    """Public (key-free) view of the resolved provider."""
    p = resolve_provider(db)
    return {
        "source": p["source"],
        "kind": p["kind"],
        "model": p["model"],
        "available": p["available"],
        "name": p["name"],
        "setup_hint": p.get("setup_hint"),
    }


def get_system_prompt(db: Session) -> str:
    """Return the active system prompt (DB override → built-in)."""
    try:
        prompt = db.query(AIPrompt).filter(AIPrompt.is_default == True).first()  # noqa: E712
        if prompt and prompt.content and prompt.content.strip():
            return prompt.content
    except Exception:
        pass
    return SYSTEM_PROMPT


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _f(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _days_until(target: Optional[date]) -> Optional[int]:
    if target is None:
        return None
    if isinstance(target, datetime):
        target = target.date()
    return (target - date.today()).days


def _coerce_uuid(value: Any) -> Optional[uuid.UUID]:
    if value is None:
        return None
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        return None


def get_tender(db: Session, tender_id: Any, user_id: Any) -> Optional[Tender]:
    """Fetch a tender scoped to the owner (RBAC §57)."""
    tid = _coerce_uuid(tender_id)
    if tid is None:
        return None
    return (
        db.query(Tender)
        .filter(Tender.id == tid, Tender.owner_id == user_id)
        .first()
    )


# ---------------------------------------------------------------------------
# Context gathering
# ---------------------------------------------------------------------------

def gather_tender_context(db: Session, tender: Tender) -> dict[str, Any]:
    """Read the complete structured state of a tender. No LLM, no guessing."""
    tid = tender.id

    boq_items = db.query(BoqItem).filter(BoqItem.tender_id == tid).all()
    unpriced = [b for b in boq_items if b.unit_price is None]
    priced = [b for b in boq_items if b.unit_price is not None]
    boq_subtotal = sum(_f(b.total_price) for b in priced)

    documents = db.query(TenderDocument).filter(TenderDocument.tender_id == tid).all()
    ocr_pending = [d for d in documents if d.ocr_status in ("PENDING", "PROCESSING")]
    ocr_failed = [d for d in documents if d.ocr_status in ("FAILED", "REQUIRES_REVIEW")]

    requirements = (
        db.query(ComplianceRequirement)
        .filter(ComplianceRequirement.tender_id == tid)
        .all()
    )
    checks = db.query(ComplianceCheck).filter(ComplianceCheck.tender_id == tid).all()
    check_by_req = {c.requirement_id: c for c in checks}

    compliance_rows: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []
    for req in requirements:
        chk = check_by_req.get(req.id)
        status = chk.status if chk else "MISSING"
        row = {
            "requirement": req.requirement,
            "mandatory": bool(req.mandatory),
            "status": status,
            "source_page": req.source_page,
            "source_section": req.source_section,
            "expiry_date": str(chk.expiry_date) if chk and chk.expiry_date else None,
        }
        compliance_rows.append(row)
        if status in ("MISSING", "FAIL", "EXPIRED", "REVIEW_REQUIRED"):
            gaps.append(row)

    company = None
    certificates: list[CompanyCertificate] = []
    if tender.company_id:
        company = db.query(Company).filter(Company.id == tender.company_id).first()
        certificates = (
            db.query(CompanyCertificate)
            .filter(CompanyCertificate.company_id == tender.company_id)
            .all()
        )
    expiring_certs = [
        c for c in certificates
        if c.expiry_date is not None and (_days_until(c.expiry_date) or 999) <= 30
    ]

    suppliers = db.query(Supplier).filter(
        Supplier.owner_id == tender.owner_id, Supplier.is_active == True  # noqa: E712
    ).all()
    quotes = db.query(SupplierQuote).filter(SupplierQuote.tender_id == tid).all()
    rfqs = db.query(RFQ).filter(RFQ.tender_id == tid).all()
    rfqs_awaiting = [r for r in rfqs if r.status in ("SENT", "DELIVERED", "PARTIAL", "OVERDUE")]

    try:
        addenda = db.query(TenderAddendum).filter(TenderAddendum.tender_id == tid).all()
    except Exception:
        addenda = []
    unresolved_addenda = [a for a in addenda if a.action_required not in ("NONE", None)]

    days_left = _days_until(tender.closing_date)

    return {
        "tender": {
            "id": str(tid),
            "tender_number": tender.tender_number,
            "title": tender.title,
            "procuring_entity": tender.procuring_entity,
            "status": tender.status,
            "closing_date": str(tender.closing_date) if tender.closing_date else None,
            "closing_time": str(tender.closing_time) if tender.closing_time else None,
            "days_until_closing": days_left,
            "estimated_value": _f(tender.estimated_value) if tender.estimated_value else None,
            "currency": tender.currency or CURRENCY,
            "location": tender.location,
            "procurement_category": tender.procurement_category,
            "bid_decision": tender.bid_decision,
            "bid_score": tender.bid_score,
            "risk_score": tender.risk_score,
        },
        "company": {
            "id": str(company.id),
            "registered_name": company.registered_name,
            "registration_number": company.registration_number,
            "vat_number": company.vat_number,
            "industries": company.industries,
        } if company else None,
        "boq": {
            "total_items": len(boq_items),
            "priced_items": len(priced),
            "unpriced_items": len(unpriced),
            "subtotal_excl_vat": round(boq_subtotal, 2),
            "unpriced": [
                {
                    "item_number": b.item_number,
                    "description": b.description,
                    "unit": b.unit,
                    "quantity": _f(b.quantity) if b.quantity is not None else None,
                    "status": b.status,
                    "source_page": b.source_page,
                }
                for b in unpriced[:25]
            ],
        },
        "compliance": {
            "total_requirements": len(requirements),
            "checks_recorded": len(checks),
            "gaps": gaps,
            "gap_count": len(gaps),
            "rows": compliance_rows,
            "mandatory_gaps": [g for g in gaps if g["mandatory"]],
        },
        "documents": {
            "total": len(documents),
            "ocr_pending": len(ocr_pending),
            "ocr_failed": len(ocr_failed),
            "items": [
                {
                    "filename": d.original_filename,
                    "document_type": d.document_type,
                    "pages": d.page_count,
                    "ocr_status": d.ocr_status,
                    "ocr_confidence": _f(d.ocr_confidence) if d.ocr_confidence else None,
                }
                for d in documents[:25]
            ],
        },
        "certificates": {
            "total": len(certificates),
            "expiring_30d": [
                {"type": c.certificate_type, "expiry_date": str(c.expiry_date), "status": c.status}
                for c in expiring_certs
            ],
        },
        "suppliers": {
            "total_active": len(suppliers),
            "quotes_for_tender": len(quotes),
            "rfqs_sent": len(rfqs),
            "rfqs_awaiting_reply": len(rfqs_awaiting),
        },
        "addenda": {
            "total": len(addenda),
            "unresolved": len(unresolved_addenda),
            "items": [
                {
                    "addendum_number": a.addendum_number,
                    "title": a.title,
                    "change_type": a.change_type,
                    "field_changed": a.field_changed,
                    "old_value": a.old_value,
                    "new_value": a.new_value,
                    "action_required": a.action_required,
                }
                for a in unresolved_addenda[:10]
            ],
        },
    }


def gather_portfolio_context(db: Session, user_id: Any) -> dict[str, Any]:
    """Portfolio-wide context used when no tender is selected."""
    tenders = (
        db.query(Tender)
        .filter(Tender.owner_id == user_id, Tender.is_archived == False)  # noqa: E712
        .all()
    )
    closing_soon = [
        t for t in tenders
        if t.closing_date is not None and 0 <= (_days_until(t.closing_date) or 999) <= 7
    ]
    companies = db.query(Company).filter(Company.owner_id == user_id).all()
    suppliers = db.query(Supplier).filter(Supplier.owner_id == user_id).all()

    unpriced_total = (
        db.query(BoqItem)
        .join(Tender, BoqItem.tender_id == Tender.id)
        .filter(Tender.owner_id == user_id, BoqItem.unit_price == None)  # noqa: E711
        .count()
    )

    ready_count = sum(1 for t in tenders if t.status == "ready")
    submitted_count = sum(1 for t in tenders if t.status == "submitted")

    return {
        "tender": None,
        "portfolio": {
            "active_tenders": len(tenders),
            "ready_tenders": ready_count,
            "submitted_tenders": submitted_count,
            "closing_within_7_days": [
                {
                    "tender_number": t.tender_number,
                    "title": t.title,
                    "closing_date": str(t.closing_date),
                    "days_left": _days_until(t.closing_date),
                }
                for t in sorted(closing_soon, key=lambda x: x.closing_date)
            ],
            "companies": len(companies),
            "suppliers": len(suppliers),
            "unpriced_boq_items": unpriced_total,
        },
    }


def build_context(db: Session, tender_id: Any, user_id: Any) -> dict[str, Any]:
    """Resolve tender context if a tender is selected, else portfolio context."""
    if tender_id:
        tender = get_tender(db, tender_id, user_id)
        if tender is None:
            return {"error": "TENDER_NOT_FOUND", "tender": None}
        ctx = gather_tender_context(db, tender)
        ctx["scope"] = "tender"
        return ctx
    ctx = gather_portfolio_context(db, user_id)
    ctx["scope"] = "portfolio"
    return ctx


# ---------------------------------------------------------------------------
# Evidence construction
# ---------------------------------------------------------------------------

def build_evidence(context: dict[str, Any]) -> list[Citation]:
    """Turn a gathered context into citation records."""
    cites: list[Citation] = []

    t = context.get("tender")
    if t:
        cites.append(Citation(
            field="tender.status", value=str(t["status"]),
            source="tenders.status", confidence=1.0,
        ))
        if t.get("closing_date"):
            cites.append(Citation(
                field="tender.closing_date",
                value=f"{t['closing_date']} ({t.get('days_until_closing')} days left)",
                source="tenders.closing_date", confidence=1.0,
            ))
        compliance = context.get("compliance", {})
        cites.append(Citation(
            field="compliance.gap_count", value=str(compliance.get("gap_count", 0)),
            source="compliance_checks", confidence=1.0,
        ))
        boq = context.get("boq", {})
        cites.append(Citation(
            field="boq.unpriced_items", value=str(boq.get("unpriced_items", 0)),
            source="boq_items.unit_price IS NULL", confidence=1.0,
        ))
        for doc in context.get("documents", {}).get("items", [])[:5]:
            cites.append(Citation(
                field="document.ocr_status", value=str(doc["ocr_status"]),
                source="tender_documents", confidence=doc.get("ocr_confidence") or 0.9,
                document=doc["filename"], page=doc.get("pages"),
            ))
        for gap in compliance.get("gaps", [])[:8]:
            cites.append(Citation(
                field="compliance.requirement", value=f"{gap['requirement']} — {gap['status']}",
                source="compliance_requirements", confidence=1.0,
                page=gap.get("source_page"), section=gap.get("source_section"),
            ))
    else:
        p = context.get("portfolio", {})
        cites.append(Citation(
            field="portfolio.active_tenders", value=str(p.get("active_tenders", 0)),
            source="tenders (owner scope)", confidence=1.0,
        ))
        cites.append(Citation(
            field="portfolio.unpriced_boq_items", value=str(p.get("unpriced_boq_items", 0)),
            source="boq_items", confidence=1.0,
        ))

    return cites


# ---------------------------------------------------------------------------
# Intent classification
# ---------------------------------------------------------------------------

INTENTS = [
    "tenders", "missing", "bid_decision", "unpriced", "suppliers", "risk",
    "compliance", "deadline", "documents", "pricing", "addenda",
    "capabilities", "unknown",
]

_INTENT_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("tenders", ("how many tenders", "my tenders", "active tenders", "tender count", "tender list", "show tenders", "show me", "my pipeline", "pipeline status", "overview", "portfolio", "dashboard", "tenders")),
    ("search", ("search", "find", "internet", "web", "look up", "google", "discover", "current tenders", "namibian tenders", "govt tenders", "opportunities")),
    ("deadline", ("deadline", "closing", "due date", "how long", "days left", "when is it due", "when does it close", "expiring")),
    ("suppliers", ("supplier", "who should i contact", "who do i contact", "vendor", "rfq", "quote from")),
    ("compliance", ("compliance", "certificate", "tax clearance", "bipa", "social security", "good standing", "expiring")),
    ("pricing", ("price", "pricing", "margin", "profit", "cost", "vat", "total", "how much")),
    ("risk", ("risk", "how risky", "danger", "exposure")),
    ("missing", ("missing", "outstanding", "what's left", "whats left", "gaps", "to do", "todo", "what do i need")),
    ("documents", ("document", "ocr", "upload", "scan", "attachment")),
    ("addenda", ("addendum", "addenda", "amendment", "what changed", "changed since")),
    ("bid_decision", ("should we bid", "should i bid", "bid or not", "no-bid", "no bid", "bid decision", "worth bidding")),
    ("unpriced", ("unpriced", "not priced", "aren't priced", "arent priced", "still to price", "which items need pricing")),
    ("capabilities", ("what can you do", "help", "capabilities", "how do i use", "what is this", "who are you")),
]


def classify_intent(question: str) -> str:
    """Deterministic keyword intent routing."""
    q = (question or "").lower().strip()
    if not q:
        return "unknown"
    for intent, keywords in _INTENT_KEYWORDS:
        for kw in keywords:
            if kw in q:
                return intent
    return "unknown"


# ---------------------------------------------------------------------------
# Suggested questions
# ---------------------------------------------------------------------------

def generate_suggestions(context: dict[str, Any]) -> list[dict[str, str]]:
    """Context-aware suggested questions, most urgent first."""
    suggestions: list[dict[str, str]] = []

    if not context.get("tender"):
        p = context.get("portfolio", {})
        if p.get("closing_within_7_days"):
            suggestions.append({"question": "What tenders are closing this week?", "reason": "Deadlines within 7 days"})
        if p.get("unpriced_boq_items"):
            suggestions.append({"question": "Which items aren't priced?", "reason": f"{p['unpriced_boq_items']} unpriced BoQ items across tenders"})
        suggestions.append({"question": "What can you do?", "reason": "Assistant capabilities"})
        suggestions.append({"question": "Which suppliers should I contact?", "reason": "Supplier ranking"})
        return suggestions[:6]

    compliance = context.get("compliance", {})
    boq = context.get("boq", {})
    docs = context.get("documents", {})
    t = context.get("tender", {})
    addenda = context.get("addenda", {})
    certs = context.get("certificates", {})

    if compliance.get("gap_count"):
        suggestions.append({"question": "What's missing?", "reason": f"{compliance['gap_count']} compliance gap(s)"})
    if boq.get("unpriced_items"):
        suggestions.append({"question": "Which items aren't priced?", "reason": f"{boq['unpriced_items']} unpriced BoQ item(s)"})
    if not t.get("bid_decision"):
        suggestions.append({"question": "Should we bid?", "reason": "No bid decision recorded yet"})
    if boq.get("unpriced_items") or context.get("suppliers", {}).get("rfqs_sent", 0) == 0:
        suggestions.append({"question": "Who should I contact?", "reason": "Supplier ranking for unpriced items"})
    suggestions.append({"question": "What's the risk?", "reason": "Risk assessment summary"})
    if addenda.get("unresolved"):
        suggestions.append({"question": "What changed in the addenda?", "reason": f"{addenda['unresolved']} unresolved addendum change(s)"})
    if docs.get("ocr_pending") or docs.get("ocr_failed"):
        suggestions.append({"question": "Which documents still need OCR?", "reason": "Documents pending or failed OCR"})
    if certs.get("expiring_30d"):
        suggestions.append({"question": "Which certificates are expiring?", "reason": f"{len(certs['expiring_30d'])} certificate(s) expiring in 30 days"})
    days = t.get("days_until_closing")
    if days is not None and days <= 14:
        suggestions.append({"question": "How long until closing?", "reason": f"Closes in {days} day(s)"})

    # De-duplicate preserving order
    seen: set[str] = set()
    unique: list[dict[str, str]] = []
    for s in suggestions:
        if s["question"] not in seen:
            seen.add(s["question"])
            unique.append(s)
    return unique[:6]


def _follow_ups_for(intent: str, context: dict[str, Any]) -> list[str]:
    pool = [s["question"] for s in generate_suggestions(context)]
    asked = {
        "missing": "What's missing?",
        "unpriced": "Which items aren't priced?",
        "bid_decision": "Should we bid?",
        "suppliers": "Who should I contact?",
        "risk": "What's the risk?",
    }.get(intent)
    return [q for q in pool if q != asked][:3]


# ---------------------------------------------------------------------------
# Deterministic answer composition (per intent)
# ---------------------------------------------------------------------------

def _answer_missing(ctx: dict[str, Any]) -> tuple[str, str, float]:
    compliance = ctx.get("compliance", {})
    boq = ctx.get("boq", {})
    docs = ctx.get("documents", {})
    lines: list[str] = []

    gaps = compliance.get("gaps", [])
    if gaps:
        lines.append(f"Compliance: {len(gaps)} gap(s) —")
        for g in gaps[:8]:
            flag = "MANDATORY" if g["mandatory"] else "optional"
            lines.append(f"  • {g['requirement']} [{g['status']}, {flag}]")
    else:
        lines.append("Compliance: no recorded gaps." if compliance.get("total_requirements")
                     else "Compliance: UNKNOWN — no requirements extracted yet. Upload and OCR the tender document.")

    if boq.get("unpriced_items"):
        lines.append(f"Pricing: {boq['unpriced_items']} of {boq['total_items']} BoQ item(s) unpriced.")
    elif boq.get("total_items"):
        lines.append(f"Pricing: all {boq['total_items']} BoQ item(s) priced (subtotal {CURRENCY} {boq['subtotal_excl_vat']:,.2f} excl. VAT).")
    else:
        lines.append("Pricing: UNKNOWN — no BoQ items captured. Import the BoQ from the tender document.")

    if docs.get("total", 0) == 0:
        lines.append("Documents: none uploaded — UNKNOWN, need source document.")
    elif docs.get("ocr_pending") or docs.get("ocr_failed"):
        lines.append(f"Documents: {docs.get('ocr_pending', 0)} pending OCR, {docs.get('ocr_failed', 0)} failed/needs review.")

    if ctx.get("certificates", {}).get("expiring_30d"):
        expiring = ctx["certificates"]["expiring_30d"]
        lines.append(f"Certificates: {len(expiring)} expiring within 30 days — " + ", ".join(c["type"] for c in expiring[:5]))

    status = "VERIFIED" if (compliance.get("total_requirements") or boq.get("total_items")) else "UNKNOWN"
    confidence = 0.92 if status == "VERIFIED" else 0.4
    return "\n".join(lines), status, confidence


def _answer_bid_decision(ctx: dict[str, Any]) -> tuple[str, str, float]:
    t = ctx.get("tender", {})
    compliance = ctx.get("compliance", {})
    boq = ctx.get("boq", {})
    lines: list[str] = []

    if t.get("bid_decision"):
        lines.append(f"Recorded decision: {t['bid_decision']} (score {t.get('bid_score')}/100).")
        status, confidence = "VERIFIED", 0.9
    else:
        lines.append("No bid decision recorded yet — run the Bid/No-Bid engine on the Tender → Decision tab.")
        status, confidence = "INFERRED", 0.55

    mandatory_gaps = compliance.get("mandatory_gaps", [])
    if mandatory_gaps:
        lines.append(f"Blocker: {len(mandatory_gaps)} mandatory compliance requirement(s) unmet — " +
                     ", ".join(g["requirement"] for g in mandatory_gaps[:5]))
    if boq.get("unpriced_items"):
        lines.append(f"Condition: {boq['unpriced_items']} BoQ item(s) unpriced — commercial viability cannot be confirmed.")
    days = t.get("days_until_closing")
    if days is not None:
        lines.append(f"Timing: closes {t.get('closing_date')} ({days} day(s) left, {TIMEZONE}).")
    if t.get("risk_score"):
        lines.append(f"Risk: {t['risk_score']}.")
    lines.append("Human approval is mandatory for the final commercial decision (§6).")
    return "\n".join(lines), status, confidence


def _answer_unpriced(ctx: dict[str, Any]) -> tuple[str, str, float]:
    boq = ctx.get("boq")
    if boq is None:
        p = ctx.get("portfolio", {})
        return (f"{p.get('unpriced_boq_items', 0)} unpriced BoQ item(s) across all active tenders. "
                "Select a tender for the line-by-line list."), "VERIFIED", 0.9
    if not boq.get("total_items"):
        return ("UNKNOWN — no BoQ items captured for this tender. Import the BoQ from the tender "
                "document before pricing."), "UNKNOWN", 0.4
    if not boq.get("unpriced_items"):
        return (f"All {boq['total_items']} BoQ item(s) are priced. Subtotal {CURRENCY} "
                f"{boq['subtotal_excl_vat']:,.2f} excl. VAT (VAT 15% applied by the pricing engine)."), "VERIFIED", 0.95

    lines = [f"{boq['unpriced_items']} of {boq['total_items']} BoQ item(s) unpriced:"]
    for item in boq["unpriced"]:
        qty = f"{item['quantity']:g} {item['unit'] or ''}".strip() if item["quantity"] is not None else "qty UNKNOWN"
        page = f", p.{item['source_page']}" if item.get("source_page") else ""
        lines.append(f"  • {item['item_number'] or '—'} {item['description'][:80]} ({qty}{page})")
    lines.append("Prices are never invented — send RFQs or record a supplier quote (§18).")
    return "\n".join(lines), "VERIFIED", 0.95


def _answer_suppliers(ctx: dict[str, Any]) -> tuple[str, str, float]:
    s = ctx.get("suppliers")
    if s is None:
        p = ctx.get("portfolio", {})
        return (f"{p.get('suppliers', 0)} supplier(s) on record. Select a tender to rank suppliers "
                "against its BoQ items."), "VERIFIED", 0.8
    boq = ctx.get("boq", {})
    lines = [
        f"{s['total_active']} active supplier(s) on record.",
        f"RFQs for this tender: {s['rfqs_sent']} sent, {s['rfqs_awaiting_reply']} awaiting reply.",
        f"Quotes captured for this tender: {s['quotes_for_tender']}.",
    ]
    if boq.get("unpriced_items"):
        lines.append(f"Next action: send RFQs for the {boq['unpriced_items']} unpriced item(s) "
                     "via Tender → Suppliers → Generate RFQ (Email/WhatsApp).")
    if s["total_active"] == 0:
        return ("UNKNOWN — no suppliers on record. Add suppliers under Suppliers before ranking.",
                "UNKNOWN", 0.4)
    return "\n".join(lines), "VERIFIED", 0.9


def _answer_risk(db: Session, ctx: dict[str, Any], tender: Optional[Tender]) -> tuple[str, str, float]:
    if tender is None:
        return ("Select a tender to get a risk assessment. Risk is computed per tender across "
                "compliance, pricing, delivery and commercial dimensions."), "UNKNOWN", 0.4
    try:
        from .risk import evaluate_risk
        assessment = evaluate_risk(db, tender)
        lines = [f"Overall risk: {assessment.overall_level} ({assessment.overall_score}/100)."]
        for d in assessment.dimensions:
            lines.append(f"  • {d.name}: {d.level} ({d.score})")
        if assessment.top_risks:
            lines.append("Top risks: " + "; ".join(assessment.top_risks[:4]))
        if assessment.unknowns:
            lines.append("Unknowns: " + "; ".join(assessment.unknowns[:4]))
        lines.append("Computed by the deterministic risk engine (§33), not by the language model.")
        return "\n".join(lines), "VERIFIED", 0.9
    except Exception:
        t = ctx.get("tender", {})
        if t.get("risk_score"):
            return f"Recorded risk score: {t['risk_score']} (from the last evaluation).", "VERIFIED", 0.7
        return ("UNKNOWN — risk has not been evaluated. Run Tender → Risk to compute it.",
                "UNKNOWN", 0.4)


def _answer_compliance(ctx: dict[str, Any]) -> tuple[str, str, float]:
    compliance = ctx.get("compliance")
    if compliance is None:
        return ("Select a tender to see its compliance matrix. Namibian baseline: "
                + "; ".join(NAMIBIA_REQUIREMENTS)), "INFERRED", 0.7
    if not compliance.get("total_requirements"):
        return ("UNKNOWN — no compliance requirements extracted. Upload and OCR the tender document, "
                "then run Tender → Compliance. Namibian baseline: " + "; ".join(NAMIBIA_REQUIREMENTS[:5])), "UNKNOWN", 0.45
    lines = [f"Compliance matrix: {compliance['total_requirements']} requirement(s), "
             f"{compliance['checks_recorded']} check(s) recorded, {compliance['gap_count']} gap(s)."]
    for row in compliance.get("rows", [])[:12]:
        page = f" (p.{row['source_page']})" if row.get("source_page") else ""
        lines.append(f"  • {row['requirement']}: {row['status']}{page}")
    expiring = ctx.get("certificates", {}).get("expiring_30d", [])
    if expiring:
        lines.append("Expiring within 30 days: " + ", ".join(f"{c['type']} ({c['expiry_date']})" for c in expiring))
    return "\n".join(lines), "VERIFIED", 0.92


def _answer_deadline(ctx: dict[str, Any]) -> tuple[str, str, float]:
    t = ctx.get("tender")
    if t is None:
        p = ctx.get("portfolio", {})
        closing = p.get("closing_within_7_days", [])
        if not closing:
            return "No tenders closing within the next 7 days.", "VERIFIED", 0.9
        lines = [f"{len(closing)} tender(s) closing within 7 days:"]
        for c in closing:
            lines.append(f"  • {c['tender_number']} — {c['title'][:60]} closes {c['closing_date']} ({c['days_left']} day(s))")
        return "\n".join(lines), "VERIFIED", 0.95
    if not t.get("closing_date"):
        return ("UNKNOWN — no closing date captured for this tender. Need the source document to confirm.",
                "UNKNOWN", 0.35)
    time_part = f" at {t['closing_time']}" if t.get("closing_time") else ""
    return (f"Closes {t['closing_date']}{time_part} {TIMEZONE} — {t['days_until_closing']} day(s) remaining. "
            f"Current status: {t['status']}."), "VERIFIED", 0.98


def _answer_documents(ctx: dict[str, Any]) -> tuple[str, str, float]:
    docs = ctx.get("documents")
    if docs is None:
        return "Select a tender to review its documents and OCR status.", "UNKNOWN", 0.4
    if not docs.get("total"):
        return ("UNKNOWN — no documents uploaded for this tender. Upload the tender pack to enable "
                "OCR extraction, compliance detection and BoQ import."), "UNKNOWN", 0.4
    lines = [f"{docs['total']} document(s): {docs['ocr_pending']} pending OCR, {docs['ocr_failed']} failed/needs review."]
    for d in docs["items"]:
        conf = f", confidence {d['ocr_confidence']:.2f}" if d.get("ocr_confidence") else ""
        pages = f", {d['pages']} page(s)" if d.get("pages") else ""
        lines.append(f"  • {d['filename']} [{d['document_type'] or 'UNCLASSIFIED'}] — "
                     f"{d['ocr_status']}{pages}{conf}")
    return "\n".join(lines), "VERIFIED", 0.93


def _answer_pricing(ctx: dict[str, Any]) -> tuple[str, str, float]:
    boq = ctx.get("boq")
    if boq is None:
        return ("Select a tender to see its pricing position. All totals are computed by the "
                "deterministic pricing engine — VAT 15%, NAD."), "INFERRED", 0.6
    if not boq.get("total_items"):
        return ("UNKNOWN — no BoQ captured, so no pricing exists. Import the BoQ first.",
                "UNKNOWN", 0.4)
    lines = [
        f"BoQ: {boq['priced_items']} of {boq['total_items']} item(s) priced.",
        f"Subtotal (excl. VAT): {CURRENCY} {boq['subtotal_excl_vat']:,.2f}.",
    ]
    if boq.get("unpriced_items"):
        lines.append(f"{boq['unpriced_items']} item(s) unpriced — the subtotal is INCOMPLETE and must not be "
                     "used as a tender price.")
        status, confidence = "REQUIRES_REVIEW", 0.7
    else:
        status, confidence = "VERIFIED", 0.9
    lines.append("Margin, landed cost and VAT (15%) are applied by the pricing/logistics engines "
                 "(Tender → Pricing, Tender → Logistics) — never estimated here (§22, §26).")
    return "\n".join(lines), status, confidence


def _answer_addenda(ctx: dict[str, Any]) -> tuple[str, str, float]:
    a = ctx.get("addenda")
    if a is None:
        return "Select a tender to review its addenda and version history.", "UNKNOWN", 0.4
    if not a.get("total"):
        return ("No addenda detected for this tender. Re-run Tender → Documents → Detect Addenda "
                "after uploading a new version."), "VERIFIED", 0.85
    lines = [f"{a['total']} addendum record(s), {a['unresolved']} requiring action:"]
    for item in a.get("items", []):
        lines.append(f"  • #{item['addendum_number']} {item['title'][:60]} — {item['change_type']}"
                     f" ({item['field_changed'] or 'n/a'}: {item['old_value']} → {item['new_value']})"
                     f" [{item['action_required']}]")
    return "\n".join(lines), "VERIFIED", 0.9


def _answer_capabilities(ctx: dict[str, Any]) -> tuple[str, str, float]:
    lines = [
        "I answer from your structured records — never from guesses. I can help with:",
        "  • Compliance matrix and gaps (Namibian: Tax Clearance, VAT 15%, BIPA, Social Security, Bank Confirmation)",
        "  • BoQ pricing status and unpriced items",
        "  • Supplier ranking, RFQ status and quotes",
        "  • Risk assessment (compliance / pricing / delivery / commercial)",
        "  • Bid vs no-bid reasoning",
        "  • Document OCR status and addendum changes",
        "  • Deadlines and calendar (Africa/Windhoek)",
        f"If I cannot verify something I will say UNKNOWN and point you at {SUPPORT_PHONE}.",
    ]
    return "\n".join(lines), "VERIFIED", 0.95


def _answer_search(ctx: dict[str, Any]) -> tuple[str, str, float]:
    return (
        "I'll search the web for that. See the answer below (powered by online search).",
        "VERIFIED",
        0.8,
    )


def _answer_tenders(ctx: dict[str, Any]) -> tuple[str, str, float]:
    p = ctx.get("portfolio", {})
    active = p.get("active_tenders", 0)
    ready = p.get("ready_tenders", 0)
    submitted = p.get("submitted_tenders", 0)
    unpriced = p.get("unpriced_boq_items", 0)
    lines = [
        f"Portfolio overview:",
        f"  • Active tenders: {active}",
        f"  • Ready for submission: {ready}",
        f"  • Submitted: {submitted}",
        f"  • Unpriced BoQ items: {unpriced}",
    ]
    if active == 0 and ready == 0 and submitted == 0:
        lines.append("")
        lines.append("You have no tenders yet. Upload a tender document or add an opportunity to begin.")
        return "\n".join(lines), "VERIFIED", 0.95
    status, confidence = "VERIFIED", 0.9
    if unpriced:
        lines.append(f"{unpriced} BoQ item(s) still need pricing — visit Tender → Pricing.")
        status, confidence = "REQUIRES_REVIEW", 0.7
    return "\n".join(lines), status, confidence


def compose_answer(
    db: Session,
    intent: str,
    context: dict[str, Any],
    tender: Optional[Tender] = None,
) -> tuple[str, str, float]:
    """Deterministic answer for an intent. Returns (text, status, confidence)."""
    if intent == "tenders":
        return _answer_tenders(context)
    if intent == "search":
        return _answer_search(context)
    if intent == "missing":
        return _answer_missing(context)
    if intent == "bid_decision":
        return _answer_bid_decision(context)
    if intent == "unpriced":
        return _answer_unpriced(context)
    if intent == "suppliers":
        return _answer_suppliers(context)
    if intent == "risk":
        return _answer_risk(db, context, tender)
    if intent == "compliance":
        return _answer_compliance(context)
    if intent == "deadline":
        return _answer_deadline(context)
    if intent == "documents":
        return _answer_documents(context)
    if intent == "pricing":
        return _answer_pricing(context)
    if intent == "addenda":
        return _answer_addenda(context)
    if intent == "capabilities":
        return _answer_capabilities(context)

    suggestions = ", ".join(f'"{s["question"]}"' for s in generate_suggestions(context)[:4])
    return (
        "I could not map that to verified data. Try: " + (suggestions or '"What can you do?"'),
        "UNKNOWN",
        0.3,
    )


# ---------------------------------------------------------------------------
# LLM narration (optional layer over deterministic facts)
# ---------------------------------------------------------------------------

def build_llm_messages(
    system_prompt: str,
    question: str,
    context: dict[str, Any],
    deterministic_answer: str,
    citations: list[Citation],
) -> list[dict[str, str]]:
    """Build the chat payload. Facts are supplied; the LLM only rephrases them."""
    facts = json.dumps(context, default=str, ensure_ascii=False)[:12000]
    cite_lines = "\n".join(
        f"- {c.field} = {c.value} (source: {c.source}"
        + (f", document: {c.document}" if c.document else "")
        + (f", page: {c.page}" if c.page else "")
        + ")"
        for c in citations
    )
    user = (
        f"QUESTION: {question}\n\n"
        f"VERIFIED FACTS (JSON from the database — the ONLY permitted source):\n{facts}\n\n"
        f"CITATIONS:\n{cite_lines}\n\n"
        f"DETERMINISTIC ANSWER (computed by the backend — do not contradict or recompute):\n"
        f"{deterministic_answer}\n\n"
        "Rewrite the deterministic answer concisely for a Namibian procurement operator. "
        "Do not add any fact that is not in the verified facts. Do not perform arithmetic."
    )
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user},
    ]


def call_llm(provider: dict[str, Any], messages: list[dict[str, str]], timeout: int = 20) -> tuple[Optional[str], Optional[str]]:
    """Call an OpenAI-compatible chat completions endpoint.

    Returns (text, error). On success error is None. On failure text is None
    and error describes the reason (``rate_limited``, ``http_4xx``, ``timeout``,
    ``unavailable``).
    """
    import time
    if not provider.get("available") or not provider.get("api_key"):
        return None, "unavailable"
    if os.environ.get("DISABLE_AI_OUTBOUND", "").lower() == "true":
        return None, "disabled"

    base_url = (provider.get("base_url") or "https://api.openai.com/v1").rstrip("/")
    model = provider.get("model") or "gpt-4o-mini"
    fallback_model = os.environ.get("OPENAI_FALLBACK_MODEL", "").strip()
    rate_limited = False

    try:
        import httpx

        # --- Anthropic ---
        if provider.get("kind") == "anthropic":
            system = next((m["content"] for m in messages if m["role"] == "system"), "")
            user_msgs = [m for m in messages if m["role"] != "system"]
            for attempt in range(3):
                resp = httpx.post(
                    f"{base_url}/v1/messages",
                    headers={
                        "x-api-key": provider["api_key"],
                        "anthropic-version": "2023-06-01",
                        "content-type": "application/json",
                    },
                    json={"model": model, "max_tokens": 900, "system": system, "messages": user_msgs},
                    timeout=timeout,
                )
                if resp.status_code == 429:
                    rate_limited = True
                    if attempt < 2:
                        time.sleep(min(2 ** attempt, 8))
                        continue
                    break
                if resp.status_code != 200:
                    return None, f"http_{resp.status_code}"
                blocks = resp.json().get("content", [])
                return "".join(b.get("text", "") for b in blocks).strip() or None, None
            return None, "rate_limited" if rate_limited else "http_error"

        # --- Google Gemini ---
        if provider.get("kind") == "google":
            # Convert OpenAI-format messages to Gemini format
            system_instruction = next((m["content"] for m in messages if m["role"] == "system"), "")
            gemini_contents = []
            for m in messages:
                if m["role"] == "system":
                    continue
                role = "user" if m["role"] == "user" else "model"
                gemini_contents.append({"role": role, "parts": [{"text": m["content"]}]})
            for attempt in range(3):
                resp = httpx.post(
                    f"{base_url}/models/{model}:generateContent?key={provider['api_key']}",
                    headers={"Content-Type": "application/json"},
                    json={
                        "contents": gemini_contents,
                        "systemInstruction": {"parts": [{"text": system_instruction}]} if system_instruction else None,
                        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 900},
                    },
                    timeout=timeout,
                )
                if resp.status_code == 429:
                    rate_limited = True
                    if attempt < 2:
                        time.sleep(min(2 ** attempt, 8))
                        continue
                    break
                if resp.status_code != 200:
                    return None, f"http_{resp.status_code}"
                data = resp.json()
                candidates = data.get("candidates", [])
                if not candidates:
                    return None, "empty"
                parts = candidates[0].get("content", {}).get("parts", [])
                text = "".join(p.get("text", "") for p in parts).strip()
                return text or None, None
            return None, "rate_limited" if rate_limited else "http_error"

        # --- OpenAI (default) ---
        for attempt in range(3):
            resp = httpx.post(
                f"{base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {provider['api_key']}",
                    "Content-Type": "application/json",
                },
                json={"model": model, "messages": messages, "temperature": 0.1, "max_tokens": 900},
                timeout=timeout,
            )
            if resp.status_code == 429:
                rate_limited = True
                if attempt < 2:
                    time.sleep(min(2 ** attempt, 8))
                    continue
                break
            if resp.status_code != 200:
                return None, f"http_{resp.status_code}"
            choices = resp.json().get("choices", [])
            if not choices:
                return None, "empty"
            return (choices[0].get("message", {}).get("content") or "").strip() or None, None
        # Primary failed — try fallback model if configured
        if fallback_model and fallback_model != model:
            for attempt in range(2):
                try:
                    resp = httpx.post(
                        f"{base_url}/chat/completions",
                        headers={
                            "Authorization": f"Bearer {provider['api_key']}",
                            "Content-Type": "application/json",
                        },
                        json={"model": fallback_model, "messages": messages, "temperature": 0.1, "max_tokens": 900},
                        timeout=timeout,
                    )
                    if resp.status_code == 429:
                        if attempt < 1:
                            time.sleep(2)
                            continue
                        break
                    if resp.status_code == 200:
                        choices = resp.json().get("choices", [])
                        if choices:
                            return (choices[0].get("message", {}).get("content") or "").strip() or None, None
                except Exception:
                    break
        return None, "rate_limited" if rate_limited else "http_error"
    except Exception:
        # Try fallback on unexpected error
        if fallback_model and fallback_model != model:
            try:
                import httpx
                resp = httpx.post(
                    f"{base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {provider['api_key']}",
                        "Content-Type": "application/json",
                    },
                    json={"model": fallback_model, "messages": messages, "temperature": 0.1, "max_tokens": 900},
                    timeout=timeout,
                )
                if resp.status_code == 200:
                    choices = resp.json().get("choices", [])
                    if choices:
                        return (choices[0].get("message", {}).get("content") or "").strip() or None, None
            except Exception:
                pass
        return None, "error"


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def ask_assistant(
    db: Session,
    user: Any,
    tender_id: Any,
    question: str,
    use_llm: bool = True,
) -> dict[str, Any]:
    """Answer a question using structured evidence from the database.

    The deterministic engines produce the facts and the confidence; the LLM (if
    configured) only rewrites the narration. Below CONFIDENCE_THRESHOLD the answer
    is replaced by the human-handoff fallback.
    """
    question = (question or "").strip()
    if not question:
        return AssistantAnswer(
            answer="Ask me a question about your tenders, compliance, pricing or suppliers.",
            intent="unknown", status="UNKNOWN", confidence=0.0,
            follow_ups=["What's missing?", "Should we bid?", "What's the risk?"],
            fallback=False,
        ).to_dict()

    tender = get_tender(db, tender_id, user.id) if tender_id else None
    if tender_id and tender is None:
        return AssistantAnswer(
            answer="Tender not found, or you do not have access to it (RBAC §57).",
            intent="unknown", status="UNKNOWN", confidence=0.0,
            fallback=False, tender_id=str(tender_id),
        ).to_dict()

    context = gather_tender_context(db, tender) if tender else gather_portfolio_context(db, user.id)
    context["scope"] = "tender" if tender else "portfolio"

    intent = classify_intent(question)
    citations = build_evidence(context)
    text, status, confidence = compose_answer(db, intent, context, tender)

    provider = resolve_provider(db)
    provider_label = provider["source"]

    if use_llm and provider["available"] and status != "UNKNOWN":
        messages = build_llm_messages(get_system_prompt(db), question, context, text, citations)
        narrated, llm_error = call_llm(provider, messages)
        if narrated:
            text = narrated
        else:
            if llm_error == "rate_limited":
                text = (
                    f"{text}\n\n⚠️ AI provider rate-limited (429 Too Many Requests). "
                    "Your OpenAI key may have hit its rate limit or has no credits. "
                    "Add billing at https://platform.openai.com/account/billing or try again shortly."
                )
            elif llm_error in ("timeout", "error"):
                text = f"{text}\n\n⚠️ AI provider temporarily unavailable ({llm_error}). Using structured data."
            provider_label = f"{provider['source']}:{llm_error or 'unavailable'}→deterministic"

    fallback = confidence < CONFIDENCE_THRESHOLD
    if fallback and not text.startswith(("You have no tenders", "Portfolio overview:")):
        text = f"{text}\n\n{FALLBACK_MESSAGE}"

    answer = AssistantAnswer(
        answer=text,
        intent=intent,
        status=status,
        confidence=confidence,
        citations=citations,
        follow_ups=_follow_ups_for(intent, context),
        fallback=fallback,
        provider=provider_label,
        tender_id=str(tender.id) if tender else None,
    )
    return answer.to_dict()


__all__ = [
    "SYSTEM_PROMPT",
    "SUPPORT_PHONE",
    "CONFIDENCE_THRESHOLD",
    "FALLBACK_MESSAGE",
    "NAMIBIA_REQUIREMENTS",
    "TENDER_LIFECYCLE",
    "Citation",
    "AssistantAnswer",
    "ask_assistant",
    "build_context",
    "build_evidence",
    "build_llm_messages",
    "call_llm",
    "classify_intent",
    "compose_answer",
    "gather_portfolio_context",
    "gather_tender_context",
    "generate_suggestions",
    "get_system_prompt",
    "get_tender",
    "provider_status",
    "resolve_provider",
]
