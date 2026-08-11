"""
Bid / No-Bid Decision Engine (§6)

Scores a tender across four weighted factors:
  - Eligibility (25%): registration, certificates, industry/location match
  - Commercial Viability (25%): BoQ pricing coverage, value feasibility
  - Operational Capacity (20%): deadline feasibility, document readiness
  - Risk (30%): compliance gaps, missing docs, short deadline, supplier dependency

Returns BID / BID_WITH_CONDITIONS / REVIEW_REQUIRED / NO_BID with reasoning
and evidence (Field/Value/Confidence/Source).

Business rules:
  - Never auto-submit / auto-reject — human makes final call
  - No LLM arithmetic — all scoring in code
  - Every factor carries a reason + evidence source
  - Missing data ⇒ REVIEW_REQUIRED / "UNKNOWN — HUMAN VERIFICATION REQUIRED"
  - Mandatory compliance MISSING/EXPIRED hard-gates toward NO_BID or BID_WITH_CONDITIONS
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Optional

from sqlalchemy.orm import Session
from ..models.supplier import SupplierQuote


# ---------------------------------------------------------------------------
# Result data structures
# ---------------------------------------------------------------------------

@dataclass
class Evidence:
    field: str
    value: str
    confidence: float  # 0.0 – 1.0
    source: str        # e.g. "company.certificate[status]", "compliance.check[status]"


@dataclass
class FactorScore:
    name: str
    score: int          # 0 – 100
    weight: int         # percentage (sum across factors = 100)
    reasons: list[str] = field(default_factory=list)
    evidence: list[Evidence] = field(default_factory=list)
    unknowns: list[str] = field(default_factory=list)


@dataclass
class BidDecision:
    tender_id: uuid.UUID
    verdict: str        # BID / BID_WITH_CONDITIONS / REVIEW_REQUIRED / NO_BID
    score: int          # 0 – 100 (weighted composite)
    risk_level: str     # LOW / MEDIUM / HIGH
    factors: list[FactorScore] = field(default_factory=list)
    conditions: list[str] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    unknowns: list[str] = field(default_factory=list)
    formula: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "tender_id": str(self.tender_id),
            "verdict": self.verdict,
            "score": self.score,
            "risk_level": self.risk_level,
            "factors": [
                {
                    "name": f.name,
                    "score": f.score,
                    "weight": f.weight,
                    "weighted": round(f.score * f.weight / 100),
                    "reasons": f.reasons,
                    "evidence": [
                        {"field": e.field, "value": e.value,
                         "confidence": e.confidence, "source": e.source}
                        for e in f.evidence
                    ],
                }
                for f in self.factors
            ],
            "conditions": self.conditions,
            "blockers": self.blockers,
            "unknowns": self.unknowns,
            "formula": self.formula,
            "rule": "Human approval mandatory for final commercial decision (§6)",
        }


# ---------------------------------------------------------------------------
# Verdict constants
# ---------------------------------------------------------------------------

BID = "BID"
BID_WITH_CONDITIONS = "BID_WITH_CONDITIONS"
REVIEW_REQUIRED = "REVIEW_REQUIRED"
NO_BID = "NO_BID"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_list(value: Optional[str]) -> list[str]:
    """Parse a comma-separated or JSON-list string into a clean lowercase list."""
    if not value:
        return []
    try:
        parsed = json.loads(value)
        if isinstance(parsed, list):
            return [str(v).strip().lower() for v in parsed if str(v).strip()]
    except (json.JSONDecodeError, ValueError):
        pass
    return [v.strip().lower() for v in value.split(",") if v.strip()]


def _days_until(target: Optional[date]) -> Optional[int]:
    if target is None:
        return None
    if isinstance(target, datetime):
        target = target.date()
    return (target - date.today()).days


# ---------------------------------------------------------------------------
# Factor 1 — Eligibility (25%)
# ---------------------------------------------------------------------------

def score_eligibility(
    tender: Any,
    company: Any,
    compliance_checks: list[Any],
    compliance_reqs: list[Any],
) -> FactorScore:
    """Is the company eligible to bid? Registration, certs, industry, location."""
    f = FactorScore(name="Eligibility", score=100, weight=25)

    if company is None:
        f.score = 0
        f.reasons.append("No company assigned to this tender")
        f.evidence.append(Evidence(
            field="tender.company_id", value="null",
            confidence=1.0, source="tender.company_id",
        ))
        return f

    # --- Registration ---
    if company.registration_number:
        f.evidence.append(Evidence(
            field="company.registration_number",
            value=company.registration_number,
            confidence=1.0, source="company.registration_number",
        ))
    else:
        f.score -= 15
        f.reasons.append("Company registration number missing")
        f.evidence.append(Evidence(
            field="company.registration_number", value="null",
            confidence=1.0, source="company.registration_number",
        ))

    # --- Certificates status ---
    cert_statuses = [c.status for c in (company.certificates or [])]
    expired_certs = [c for c in (company.certificates or []) if c.status in ("EXPIRED", "MISSING")]
    if expired_certs:
        penalty = min(len(expired_certs) * 10, 30)
        f.score -= penalty
        names = ", ".join(sorted({c.certificate_type for c in expired_certs}))
        f.reasons.append(f"Expired/missing certificates: {names}")
        for c in expired_certs:
            f.evidence.append(Evidence(
                field=f"company.certificate[{c.certificate_type}]",
                value=c.status, confidence=1.0,
                source="company_certificate.status",
            ))
    elif cert_statuses and all(s == "VALID" for s in cert_statuses):
        f.evidence.append(Evidence(
            field="company.certificates", value="all_valid",
            confidence=1.0, source="company_certificate.status",
        ))
    else:
        f.evidence.append(Evidence(
            field="company.certificates",
            value=cert_statuses[0] if cert_statuses else "none",
            confidence=1.0, source="company_certificate.status",
        ))

    # --- Industry match ---
    tender_text = " ".join(filter(None, [
        tender.title or "",
        tender.procurement_category or "",
    ])).lower()
    company_industries = _parse_list(company.industries)
    if company_industries and tender_text:
        matches = [ind for ind in company_industries if ind in tender_text]
        if matches:
            f.evidence.append(Evidence(
                field="company.industries",
                value=", ".join(matches),
                confidence=0.85, source="company.industries vs tender.title/category",
            ))
        else:
            f.score -= 10
            f.reasons.append("No direct industry match between company and tender category")
            f.evidence.append(Evidence(
                field="company.industries",
                value=", ".join(company_industries),
                confidence=0.7, source="company.industries vs tender.title/category",
            ))

    # --- Location match ---
    company_areas = _parse_list(company.areas_of_operation)
    if company_areas and tender.location:
        loc_lower = tender.location.lower()
        if any(a in loc_lower or loc_lower in a for a in company_areas):
            f.evidence.append(Evidence(
                field="company.areas_of_operation",
                value=tender.location,
                confidence=0.8, source="company.areas_of_operation vs tender.location",
            ))
        else:
            f.score -= 5
            f.reasons.append(f"Tender location ({tender.location}) outside company operating areas")
            f.evidence.append(Evidence(
                field="company.areas_of_operation",
                value=", ".join(company_areas),
                confidence=0.7, source="company.areas_of_operation vs tender.location",
            ))

    # --- Compliance (mandatory only) ---
    req_map = {r.id: r for r in compliance_reqs}
    mandatory_missing = []
    for ck in compliance_checks:
        req = req_map.get(ck.requirement_id)
        if req and req.mandatory and ck.status in ("MISSING", "EXPIRED"):
            mandatory_missing.append(req.requirement)
    if mandatory_missing:
        penalty = min(len(mandatory_missing) * 12, 40)
        f.score -= penalty
        f.reasons.append(f"Mandatory compliance missing/expired: {', '.join(mandatory_missing)}")
        for name in mandatory_missing:
            f.evidence.append(Evidence(
                field=f"compliance[{name}]",
                value="MISSING or EXPIRED",
                confidence=1.0, source="compliance_check.status",
            ))

    f.score = max(0, min(100, f.score))
    return f


# ---------------------------------------------------------------------------
# Factor 2 — Commercial Viability (25%)
# ---------------------------------------------------------------------------

def score_commercial(
    tender: Any,
    boq_items: list[Any],
    company: Any,
) -> FactorScore:
    """Can we price this competitively? BoQ coverage, value feasibility."""
    f = FactorScore(name="Commercial Viability", score=100, weight=25)

    # --- BoQ pricing coverage ---
    if boq_items:
        total = len(boq_items)
        priced = sum(1 for b in boq_items if b.status in ("PRICED", "VERIFIED"))
        unpriced = total - priced
        coverage_pct = (priced / total) * 100 if total else 0
        if coverage_pct < 100:
            penalty = int(round((100 - coverage_pct) * 0.4))
            f.score -= penalty
            f.reasons.append(f"{unpriced}/{total} BoQ items not yet priced ({coverage_pct:.0f}% coverage)")
        f.evidence.append(Evidence(
            field="boq.pricing_coverage",
            value=f"{priced}/{total}",
            confidence=0.95, source="boq_item.status",
        ))
    else:
        f.score -= 20
        f.reasons.append("No BoQ items extracted — pricing unknown")
        f.unknowns.append("BoQ not yet extracted from tender documents")
        f.evidence.append(Evidence(
            field="boq.items", value="0",
            confidence=1.0, source="boq_item count",
        ))

    # --- Estimated value feasibility ---
    if tender.estimated_value:
        val = float(tender.estimated_value)
        if val > 10_000_000:
            f.score -= 10
            f.reasons.append(f"High-value tender (NAD {val:,.0f}) — requires significant financial capacity")
        elif val < 10_000:
            f.score -= 5
            f.reasons.append(f"Low-value tender (NAD {val:,.0f}) — overhead may exceed margin")
        f.evidence.append(Evidence(
            field="tender.estimated_value",
            value=f"{tender.estimated_value}",
            confidence=0.9, source="tender.estimated_value",
        ))
    else:
        f.score -= 15
        f.reasons.append("Tender estimated value not provided")
        f.unknowns.append("Estimated value unknown")
        f.evidence.append(Evidence(
            field="tender.estimated_value", value="null",
            confidence=1.0, source="tender.estimated_value",
        ))

    # --- VAT registration check ---
    if tender.estimated_value and float(tender.estimated_value) > 500_000:
        if company and (not company.vat_number or company.vat_status != "ACTIVE"):
            f.score -= 10
            f.reasons.append("Tender > NAD 500k but company VAT not active — may limit eligibility")

    f.score = max(0, min(100, f.score))
    return f


# ---------------------------------------------------------------------------
# Factor 3 — Operational Capacity (20%)
# ---------------------------------------------------------------------------

def score_capacity(
    tender: Any,
    documents: list[Any],
) -> FactorScore:
    """Can we deliver? Deadline feasibility, document readiness."""
    f = FactorScore(name="Operational Capacity", score=100, weight=20)

    # --- Deadline feasibility ---
    days = _days_until(tender.closing_date)
    if days is not None:
        if days < 0:
            f.score -= 50
            f.reasons.append("Closing date has passed")
        elif days < 7:
            f.score -= 35
            f.reasons.append(f"Very short deadline — {days} days to closing")
        elif days < 14:
            f.score -= 15
            f.reasons.append(f"Short deadline — {days} days to closing")
        elif days < 30:
            f.score -= 5
            f.reasons.append(f"Moderate deadline — {days} days to closing")
        else:
            f.evidence.append(Evidence(
                field="tender.closing_date",
                value=f"{days} days remaining",
                confidence=0.95, source="tender.closing_date vs today",
            ))
    else:
        f.score -= 10
        f.reasons.append("Closing date not set — timeline unknown")
        f.unknowns.append("Closing date unknown")

    # --- Document readiness ---
    if documents:
        done = sum(1 for d in documents if d.ocr_status == "DONE")
        total = len(documents)
        if done < total:
            f.score -= 10
            f.reasons.append(f"{total - done}/{total} documents not yet OCR-processed")
        f.evidence.append(Evidence(
            field="documents.ocr_status",
            value=f"{done}/{total} processed",
            confidence=0.9, source="tender_document.ocr_status",
        ))
    else:
        f.score -= 30
        f.reasons.append("No tender documents uploaded — cannot assess scope")
        f.evidence.append(Evidence(
            field="documents", value="0",
            confidence=1.0, source="tender_document count",
        ))

    f.score = max(0, min(100, f.score))
    return f


# ---------------------------------------------------------------------------
# Factor 4 — Risk (30%)
# ---------------------------------------------------------------------------

def score_risk(
    db: Session,
    tender: Any,
    company: Any,
    boq_items: list[Any],
    compliance_checks: list[Any],
    compliance_reqs: list[Any],
    suppliers: list[Any],
) -> FactorScore:
    """Overall risk: compliance, missing docs, supplier dependency, logistics."""
    f = FactorScore(name="Risk", score=100, weight=30)

    # --- Compliance gaps (all requirements, not just mandatory) ---
    req_map = {r.id: r for r in compliance_reqs}
    failing = []
    for ck in compliance_checks:
        if ck.status in ("FAIL", "MISSING", "EXPIRED", "REVIEW_REQUIRED"):
            req = req_map.get(ck.requirement_id)
            name = req.requirement if req else "Unknown"
            failing.append((name, ck.status))
    if failing:
        penalty = min(len(failing) * 15, 45)
        f.score -= penalty
        for name, status in failing:
            f.reasons.append(f"Compliance '{name}': {status}")
            f.evidence.append(Evidence(
                field=f"compliance[{name}]",
                value=status, confidence=1.0,
                source="compliance_check.status",
            ))

    # --- Document gaps ---
    if not tender.submission_method:
        f.score -= 5
        f.reasons.append("Submission method not specified")
        f.evidence.append(Evidence(
            field="tender.submission_method", value="null",
            confidence=1.0, source="tender.submission_method",
        ))

    # --- Supplier dependency (quotes coverage) ---
    if boq_items:
        quoted_items = set()
        supplier_ids = [s.id for s in (suppliers or [])]
        if supplier_ids:
            quoted_items = {
                q.boq_item_id for q in db.query(SupplierQuote).filter(
                    SupplierQuote.supplier_id.in_(supplier_ids),
                    SupplierQuote.boq_item_id.isnot(None),
                ).all()
            }
        boq_ids = {b.id for b in boq_items if b.status == "UNPRICED"}
        unquoted_no_supplier = boq_ids - quoted_items
        if boq_ids and not quoted_items:
            f.score -= 15
            f.reasons.append("No supplier quotes received for unpriced BoQ items")
            f.evidence.append(Evidence(
                field="supplier.quotes", value="0",
                confidence=0.8, source="supplier_quote count for unpriced items",
            ))

    # --- Low estimated value / high-effort risk ---
    if tender.estimated_value and float(tender.estimated_value) > 5_000_000 and len(boq_items) > 50:
        f.score -= 10
        f.reasons.append("Large BoQ (>50 items) on high-value tender — pricing complexity risk")

    f.score = max(0, min(100, f.score))
    return f


# ---------------------------------------------------------------------------
# Verdict logic
# ---------------------------------------------------------------------------

def _determine_verdict(score: int, blockers: list[str], conditions: list[str], unknowns: list[str]) -> str:
    """Map composite score + flags to a verdict.

    Critical blockers always push toward NO_BID or BID_WITH_CONDITIONS.
    Conditions push toward BID_WITH_CONDITIONS even if score is high.
    Unknowns push toward REVIEW_REQUIRED.
    """
    if blockers:
        return NO_BID
    if score >= 70:
        if conditions:
            return BID_WITH_CONDITIONS
        return BID
    if score >= 50:
        return BID_WITH_CONDITIONS
    if score >= 30:
        if unknowns and not conditions:
            return REVIEW_REQUIRED
        return BID_WITH_CONDITIONS
    return NO_BID


def _determine_risk_level(risk_score: int) -> str:
    if risk_score >= 70:
        return "LOW"
    if risk_score >= 40:
        return "MEDIUM"
    return "HIGH"


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def evaluate_bid_decision(
    db: Session,
    tender: Any,
) -> BidDecision:
    """Evaluate all factors and return a BidDecision.

    This function is pure (no DB writes) — safe to call for "what-if" analysis.
    """
    from ..models.company import Company
    from ..models.compliance import ComplianceRequirement, ComplianceCheck
    from ..models.supplier import Supplier

    tender_id = tender.id

    # --- Gather related data ---
    company = None
    if tender.company_id:
        company = db.query(Company).filter(Company.id == tender.company_id).first()

    compliance_reqs = db.query(ComplianceRequirement).filter(
        ComplianceRequirement.tender_id == tender_id
    ).all()
    compliance_checks = db.query(ComplianceCheck).filter(
        ComplianceCheck.tender_id == tender_id
    ).all()

    boq_items = list(tender.boq_items) if tender.boq_items else []
    documents = list(tender.documents) if tender.documents else []

    suppliers = db.query(Supplier).filter(Supplier.owner_id == tender.owner_id).all()

    # --- Score each factor ---
    f_elig = score_eligibility(tender, company, compliance_checks, compliance_reqs)
    f_commercial = score_commercial(tender, boq_items, company)
    f_capacity = score_capacity(tender, documents)
    f_risk = score_risk(db, tender, company, boq_items, compliance_checks, compliance_reqs, suppliers)

    factors = [f_elig, f_commercial, f_capacity, f_risk]

    # --- Weighted composite ---
    composite = sum(f.score * f.weight // 100 for f in factors)
    composite = max(0, min(100, composite))

    # --- Collect conditions / blockers / unknowns ---
    conditions: list[str] = []
    blockers: list[str] = []
    unknowns: list[str] = []

    # Deadline passed = blocker
    days = _days_until(tender.closing_date)
    if days is not None and days < 0:
        blockers.append(f"Closing date passed {abs(days)} days ago")

    # No company = blocker
    if company is None:
        blockers.append("No company assigned — cannot evaluate eligibility")

    # Mandatory compliance MISSING/EXPIRED = blocker or condition
    req_map = {r.id: r for r in compliance_reqs}
    for ck in compliance_checks:
        req = req_map.get(ck.requirement_id)
        if req and req.mandatory and ck.status in ("MISSING", "EXPIRED"):
            blockers.append(f"Mandatory compliance '{req.requirement}': {ck.status}")

    # Collect unknowns from factors
    for f in factors:
        unknowns.extend(getattr(f, "unknowns", []))

    # Conditions: short deadline, partial pricing, etc.
    if days is not None and 0 <= days < 14:
        conditions.append(f"Short deadline — only {days} days to prepare submission")
    if boq_items:
        unpriced = sum(1 for b in boq_items if b.status == "UNPRICED")
        if unpriced > 0:
            conditions.append(f"{unpriced} BoQ items still require pricing")
    if documents:
        unprocessed = sum(1 for d in documents if d.ocr_status != "DONE")
        if unprocessed > 0:
            conditions.append(f"{unprocessed} documents pending OCR processing")

    # --- Cap score when blockers exist ---
    if blockers:
        composite = min(composite, 40)

    # --- Verdict ---
    verdict = _determine_verdict(composite, blockers, conditions, unknowns)
    risk_level = _determine_risk_level(f_risk.score)

    formula = (
        f"composite = eligibility×25% + commercial×25% + capacity×20% + risk×30% "
        f"= {f_elig.score}×25% + {f_commercial.score}×25% + {f_capacity.score}×20% + {f_risk.score}×30% "
        f"= {composite}"
    )

    return BidDecision(
        tender_id=tender_id,
        verdict=verdict,
        score=composite,
        risk_level=risk_level,
        factors=factors,
        conditions=conditions,
        blockers=blockers,
        unknowns=unknowns,
        formula=formula,
    )
