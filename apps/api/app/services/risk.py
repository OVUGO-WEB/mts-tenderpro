"""
Full Risk Engine (§33)

Scores a tender across four risk dimensions:
  - Compliance Risk (30%): missing docs, expired certs, ambiguous specs
  - Pricing Risk (30%): BoQ coverage, margin pressure, high-value complexity
  - Delivery Risk (25%): lead time, logistics cost, supplier dependency
  - Commercial Risk (15%): guarantees, warranty, penalties, capital exposure

Returns overall risk (LOW/MEDIUM/HIGH/CRITICAL) + per-dimension breakdown
with reasons and evidence.

Business rules:
  - All scoring in code (no LLM arithmetic)
  - Every dimension score includes reasons and evidence sources
  - Missing data surfaces as unknowns, not fabricated
  - Scale: 0 (no risk) to 100 (maximum risk) — ascending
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
class RiskEvidence:
    field: str
    value: str
    confidence: float
    source: str


@dataclass
class RiskDimension:
    name: str                  # Compliance, Pricing, Delivery, Commercial
    score: int                 # 0 – 100 (higher = more risk)
    weight: int                # percentage (sum = 100)
    level: str                 # LOW / MEDIUM / HIGH / CRITICAL
    reasons: list[str] = field(default_factory=list)
    evidence: list[RiskEvidence] = field(default_factory=list)
    unknowns: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "score": self.score,
            "weight": self.weight,
            "level": self.level,
            "reasons": self.reasons,
            "evidence": [
                {"field": e.field, "value": e.value,
                 "confidence": e.confidence, "source": e.source}
                for e in self.evidence
            ],
        }


@dataclass
class RiskAssessment:
    tender_id: uuid.UUID
    overall_score: int          # 0 – 100
    overall_level: str          # LOW / MEDIUM / HIGH / CRITICAL
    dimensions: list[RiskDimension] = field(default_factory=list)
    top_risks: list[str] = field(default_factory=list)
    unknowns: list[str] = field(default_factory=list)
    formula: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "tender_id": str(self.tender_id),
            "overall_score": self.overall_score,
            "overall_level": self.overall_level,
            "dimensions": [d.to_dict() for d in self.dimensions],
            "top_risks": self.top_risks,
            "unknowns": self.unknowns,
            "formula": self.formula,
            "rule": "Risk assessment is advisory — human verification required for final commercial decision (§33)",
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_list(value: Optional[str]) -> list[str]:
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


def _risk_level(score: int) -> str:
    if score >= 75:
        return "CRITICAL"
    if score >= 50:
        return "HIGH"
    if score >= 25:
        return "MEDIUM"
    return "LOW"


# ---------------------------------------------------------------------------
# Dimension 1 — Compliance Risk (30%)
# ---------------------------------------------------------------------------

def score_compliance_risk(
    company: Any,
    compliance_checks: list[Any],
    compliance_reqs: list[Any],
    documents: list[Any],
) -> RiskDimension:
    """Missing docs, expired certificates, ambiguous specifications."""
    d = RiskDimension(name="Compliance", score=0, weight=30, level="LOW")

    if company is None:
        d.score = 75
        d.level = "HIGH"
        d.reasons.append("No company assigned — compliance cannot be verified")
        d.evidence.append(RiskEvidence(
            field="tender.company_id", value="null",
            confidence=1.0, source="tender.company_id",
        ))
        return d

    # --- Certificate status ---
    certs = company.certificates or []
    expired = [c for c in certs if c.status in ("EXPIRED", "MISSING")]
    expiring = [c for c in certs if c.status == "EXPIRING"]

    if expired:
        d.score += min(len(expired) * 20, 40)
        names = ", ".join(sorted({c.certificate_type for c in expired}))
        d.reasons.append(f"Expired/missing certificates: {names}")
        for c in expired:
            d.evidence.append(RiskEvidence(
                field=f"company.certificate[{c.certificate_type}]",
                value=c.status, confidence=1.0,
                source="company_certificate.status",
            ))

    if expiring:
        d.score += min(len(expiring) * 10, 20)
        names = ", ".join(sorted({c.certificate_type for c in expiring}))
        d.reasons.append(f"Certificates expiring soon: {names}")

    # --- Compliance check failures ---
    req_map = {r.id: r for r in compliance_reqs}
    failing = []
    for ck in compliance_checks:
        if ck.status in ("FAIL", "MISSING", "EXPIRED", "REVIEW_REQUIRED"):
            req = req_map.get(ck.requirement_id)
            name = req.requirement if req else "Unknown"
            failing.append((name, ck.status))

    if failing:
        d.score += min(len(failing) * 15, 35)
        for name, status in failing:
            d.reasons.append(f"Compliance '{name}': {status}")
            d.evidence.append(RiskEvidence(
                field=f"compliance[{name}]", value=status,
                confidence=1.0, source="compliance_check.status",
            ))

    # --- Missing critical documents ---
    if not documents:
        d.score += 20
        d.reasons.append("No tender documents uploaded — scope and specs unknown")
        d.evidence.append(RiskEvidence(
            field="documents", value="0",
            confidence=1.0, source="tender_document count",
        ))
    else:
        unprocessed = sum(1 for doc in documents if doc.ocr_status != "DONE")
        if unprocessed > 0:
            d.score += min(unprocessed * 5, 15)
            d.reasons.append(f"{unprocessed} documents not yet processed — specs may be ambiguous")

    d.score = min(d.score, 100)
    d.level = _risk_level(d.score)
    return d


# ---------------------------------------------------------------------------
# Dimension 2 — Pricing Risk (30%)
# ---------------------------------------------------------------------------

def score_pricing_risk(
    tender: Any,
    boq_items: list[Any],
    suppliers: list[Any],
) -> RiskDimension:
    """BoQ coverage gaps, margin pressure, high-value complexity."""
    d = RiskDimension(name="Pricing", score=0, weight=30, level="LOW")

    if not boq_items:
        d.score = 60
        d.level = "HIGH"
        d.reasons.append("No BoQ items extracted — pricing completely unknown")
        d.unknowns.append("BoQ not yet extracted from tender documents")
        d.evidence.append(RiskEvidence(
            field="boq.items", value="0",
            confidence=1.0, source="boq_item count",
        ))
        return d

    # --- Unpriced items ---
    total = len(boq_items)
    priced = sum(1 for b in boq_items if b.status in ("PRICED", "VERIFIED"))
    unpriced = total - priced
    coverage = (priced / total) * 100 if total else 0

    if coverage < 100:
        gap_penalty = int(round((100 - coverage) * 0.4))
        d.score += gap_penalty
        d.reasons.append(f"{unpriced}/{total} BoQ items not yet priced ({coverage:.0f}% coverage)")
        d.evidence.append(RiskEvidence(
            field="boq.pricing_coverage",
            value=f"{priced}/{total}",
            confidence=0.95, source="boq_item.status",
        ))

    # --- Supplier quotes coverage ---
    if unpriced > 0:
        quoted_items = set()
        supplier_ids = [s.id for s in (suppliers or [])]
        if supplier_ids:
            quoted_items = {
                q.boq_item_id for q in db.query(SupplierQuote).filter(
                    SupplierQuote.supplier_id.in_(supplier_ids),
                    SupplierQuote.boq_item_id.isnot(None),
                ).all()
            }
        boq_unpriced_ids = {b.id for b in boq_items if b.status == "UNPRICED"}
        if boq_unpriced_ids and not quoted_items:
            d.score += 15
            d.reasons.append("No supplier quotes received for unpriced BoQ items")
            d.evidence.append(RiskEvidence(
                field="supplier.quotes", value="0",
                confidence=0.8, source="supplier_quote count for unpriced items",
            ))

    # --- High-value complexity ---
    if tender.estimated_value:
        val = float(tender.estimated_value)
        if val > 10_000_000:
            d.score += 20
            d.reasons.append(f"Very high value (NAD {val:,.0f}) — significant financial exposure")
        elif val > 5_000_000:
            d.score += 10
            d.reasons.append(f"High value (NAD {val:,.0f}) — requires careful pricing")
        elif val < 10_000:
            d.score += 5
            d.reasons.append(f"Low value (NAD {val:,.0f}) — overhead may exceed margin")

        # Large BoQ on high-value tender
        if val > 5_000_000 and len(boq_items) > 50:
            d.score += 10
            d.reasons.append("Large BoQ (>50 items) on high-value tender — pricing complexity risk")

        d.evidence.append(RiskEvidence(
            field="tender.estimated_value",
            value=f"{tender.estimated_value}",
            confidence=0.9, source="tender.estimated_value",
        ))
    else:
        d.score += 15
        d.reasons.append("Tender estimated value not provided")
        d.unknowns.append("Estimated value unknown")

    d.score = min(d.score, 100)
    d.level = _risk_level(d.score)
    return d


# ---------------------------------------------------------------------------
# Dimension 3 — Delivery Risk (25%)
# ---------------------------------------------------------------------------

def score_delivery_risk(
    tender: Any,
    boq_items: list[Any],
) -> RiskDimension:
    """Lead time pressure, logistics cost, delivery location challenges."""
    d = RiskDimension(name="Delivery", score=0, weight=25, level="LOW")

    # --- Deadline pressure ---
    days = _days_until(tender.closing_date)
    if days is not None:
        if days < 0:
            d.score += 40
            d.reasons.append(f"Closing date passed {abs(days)} days ago")
        elif days < 7:
            d.score += 35
            d.reasons.append(f"Very short deadline — only {days} days to closing")
        elif days < 14:
            d.score += 20
            d.reasons.append(f"Short deadline — {days} days to closing")
        elif days < 30:
            d.score += 10
            d.reasons.append(f"Moderate deadline — {days} days to closing")

        d.evidence.append(RiskEvidence(
            field="tender.closing_date",
            value=f"{days} days remaining" if days >= 0 else f"expired {abs(days)} days ago",
            confidence=0.95, source="tender.closing_date vs today",
        ))
    else:
        d.score += 10
        d.reasons.append("Closing date not set — timeline unknown")
        d.unknowns.append("Closing date unknown")

    # --- Submission method unknown ---
    if not tender.submission_method:
        d.score += 5
        d.reasons.append("Submission method not specified — delivery logistics unclear")

    # --- Delivery location (remote = higher risk) ---
    if tender.location:
        loc_lower = tender.location.lower()
        remote_regions = ["kunene", "kavango", "zambezi", "omaheke", "hardap", "karas", "ǁkaras"]
        if any(r in loc_lower for r in remote_regions):
            d.score += 10
            d.reasons.append(f"Remote delivery location ({tender.location}) — logistics complexity")
        d.evidence.append(RiskEvidence(
            field="tender.location", value=tender.location,
            confidence=0.8, source="tender.location",
        ))

    # --- BoQ item count (complexity) ---
    if len(boq_items) > 50:
        d.score += 10
        d.reasons.append(f"Large BoQ ({len(boq_items)} items) — delivery coordination complexity")
    elif len(boq_items) > 20:
        d.score += 5
        d.reasons.append(f"Moderate BoQ ({len(boq_items)} items)")

    d.score = min(d.score, 100)
    d.level = _risk_level(d.score)
    return d


# ---------------------------------------------------------------------------
# Dimension 4 — Commercial Risk (15%)
# ---------------------------------------------------------------------------

def score_commercial_risk(
    tender: Any,
    company: Any,
    boq_items: list[Any],
) -> RiskDimension:
    """Guarantees, warranty, penalties, capital exposure."""
    d = RiskDimension(name="Commercial", score=0, weight=15, level="LOW")

    # --- Capital exposure from tender value ---
    if tender.estimated_value:
        val = float(tender.estimated_value)
        if val > 20_000_000:
            d.score += 30
            d.reasons.append(f"Very high capital exposure (NAD {val:,.0f})")
        elif val > 10_000_000:
            d.score += 20
            d.reasons.append(f"High capital exposure (NAD {val:,.0f})")
        elif val > 5_000_000:
            d.score += 10
            d.reasons.append(f"Significant capital exposure (NAD {val:,.0f})")

    # --- Company VAT status (affects commercial viability) ---
    if tender.estimated_value and float(tender.estimated_value) > 500_000:
        if company and (not company.vat_number or company.vat_status != "ACTIVE"):
            d.score += 15
            d.reasons.append("Tender > NAD 500k but company VAT not active — commercial risk")

    # --- BoQ total unknowns (unpriced = unknown margin) ---
    if boq_items:
        unpriced = sum(1 for b in boq_items if b.status == "UNPRICED")
        if unpriced > 0:
            pct = (unpriced / len(boq_items)) * 100
            if pct > 50:
                d.score += 15
                d.reasons.append(f"{pct:.0f}% of BoQ unpriced — margin cannot be verified")
            elif pct > 20:
                d.score += 8
                d.reasons.append(f"{pct:.0f}% of BoQ unpriced — partial margin visibility")

    # --- Missing submission address ---
    if not tender.submission_address and tender.submission_method:
        method_lower = (tender.submission_method or "").lower()
        if "physical" in method_lower or "hand" in method_lower or "tender box" in method_lower:
            d.score += 10
            d.reasons.append("Physical submission required but address not specified")

    d.score = min(d.score, 100)
    d.level = _risk_level(d.score)
    return d


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def evaluate_risk(db: Session, tender: Any) -> RiskAssessment:
    """Evaluate all risk dimensions and return a RiskAssessment.

    Pure function (no DB writes).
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

    # --- Score each dimension ---
    d_compliance = score_compliance_risk(company, compliance_checks, compliance_reqs, documents)
    d_pricing = score_pricing_risk(tender, boq_items, suppliers)
    d_delivery = score_delivery_risk(tender, boq_items)
    d_commercial = score_commercial_risk(tender, company, boq_items)

    dimensions = [d_compliance, d_pricing, d_delivery, d_commercial]

    # --- Weighted composite ---
    overall = sum(d.score * d.weight // 100 for d in dimensions)
    overall = max(0, min(100, overall))

    # --- Top risks (highest-scoring dimensions) ---
    sorted_dims = sorted(dimensions, key=lambda d: d.score, reverse=True)
    top_risks = [f"{d.name}: {d.level} ({d.score})" for d in sorted_dims if d.score >= 25]

    # --- Collect unknowns ---
    unknowns = []
    for d in dimensions:
        for r in d.reasons:
            if "unknown" in r.lower():
                unknowns.append(r)

    formula = (
        f"overall = compliance×30% + pricing×30% + delivery×25% + commercial×15% "
        f"= {d_compliance.score}×30% + {d_pricing.score}×30% + "
        f"{d_delivery.score}×25% + {d_commercial.score}×15% = {overall}"
    )

    return RiskAssessment(
        tender_id=tender_id,
        overall_score=overall,
        overall_level=_risk_level(overall),
        dimensions=dimensions,
        top_risks=top_risks,
        unknowns=list(set(unknowns)),
        formula=formula,
    )
