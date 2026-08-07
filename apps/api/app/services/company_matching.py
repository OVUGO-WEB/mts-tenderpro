"""
Company-to-Tender Matching Engine (§27)

Scores all active companies against a tender across five weighted factors:
  - Industry Match (30%): company industries vs tender title/category
  - Capability Match (25%): company products/services vs BoQ item descriptions
  - Location Match (15%): company areas_of_operation vs tender location
  - Compliance Readiness (20%): company certificate statuses
  - Registration Completeness (10%): registration, tax, VAT fields

Returns ranked companies with match % and explainability (reasons + evidence).

Business rules:
  - All scoring in code (no LLM arithmetic)
  - Every match score includes reasons and evidence sources
  - Missing data surfaces as unknowns, not fabricated
  - Recommended = highest match % (human decides final assignment)
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from typing import Any, Optional


# ---------------------------------------------------------------------------
# Result data structures
# ---------------------------------------------------------------------------

@dataclass
class MatchEvidence:
    field: str
    value: str
    confidence: float
    source: str


@dataclass
class MatchFactor:
    name: str
    score: int          # 0 – 100
    weight: int         # percentage (sum = 100)
    reasons: list[str] = field(default_factory=list)
    evidence: list[MatchEvidence] = field(default_factory=list)


@dataclass
class CompanyMatch:
    company_id: uuid.UUID
    company_name: str
    match_percentage: int   # 0 – 100 (weighted composite)
    factors: list[MatchFactor] = field(default_factory=list)
    strengths: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    unknowns: list[str] = field(default_factory=list)
    formula: str = ""
    is_recommended: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "company_id": str(self.company_id),
            "company_name": self.company_name,
            "match_percentage": self.match_percentage,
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
            "strengths": self.strengths,
            "gaps": self.gaps,
            "unknowns": self.unknowns,
            "formula": self.formula,
            "is_recommended": self.is_recommended,
        }


@dataclass
class CompanyMatchResult:
    tender_id: uuid.UUID
    companies: list[CompanyMatch] = field(default_factory=list)
    assigned_company_id: Optional[uuid.UUID] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "tender_id": str(self.tender_id),
            "assigned_company_id": str(self.assigned_company_id) if self.assigned_company_id else None,
            "companies": [c.to_dict() for c in self.companies],
            "count": len(self.companies),
            "rule": "Human approval mandatory for final company assignment (§27)",
        }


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


def _tokenize(text: str) -> set[str]:
    """Extract meaningful lowercase tokens from text (len >= 3)."""
    return {w for w in text.lower().split() if len(w) >= 3}


# ---------------------------------------------------------------------------
# Factor 1 — Industry Match (30%)
# ---------------------------------------------------------------------------

def score_industry_match(company: Any, tender: Any) -> MatchFactor:
    """Compare company industries against tender title + procurement category."""
    f = MatchFactor(name="Industry Match", score=100, weight=30)

    company_industries = _parse_list(company.industries)
    tender_text = " ".join(filter(None, [
        tender.title or "",
        tender.procurement_category or "",
    ])).lower()

    if not company_industries:
        f.score -= 50
        f.reasons.append("Company has no industries defined")
        f.evidence.append(MatchEvidence(
            field="company.industries", value="null",
            confidence=1.0, source="company.industries",
        ))
        return f

    if not tender_text.strip():
        f.score -= 20
        f.reasons.append("Tender title/category empty — cannot assess industry fit")
        f.evidence.append(MatchEvidence(
            field="tender.title+category", value="empty",
            confidence=1.0, source="tender.title, tender.procurement_category",
        ))
        return f

    # Direct substring match
    matches = [ind for ind in company_industries if ind in tender_text]

    # Token-level overlap for partial matches
    tender_tokens = _tokenize(tender_text)
    industry_tokens = set()
    for ind in company_industries:
        industry_tokens.update(_tokenize(ind))
    token_overlap = tender_tokens & industry_tokens

    if matches:
        confidence = min(0.95, 0.7 + len(matches) * 0.05)
        f.evidence.append(MatchEvidence(
            field="company.industries",
            value=", ".join(matches),
            confidence=confidence,
            source="company.industries vs tender.title/category",
        ))
    elif token_overlap:
        f.score -= 15
        f.reasons.append(f"Partial industry overlap: {', '.join(sorted(token_overlap)[:5])}")
        f.evidence.append(MatchEvidence(
            field="company.industries",
            value=", ".join(sorted(token_overlap)[:5]),
            confidence=0.6,
            source="token overlap between company.industries and tender",
        ))
    else:
        f.score -= 50
        f.reasons.append("No industry alignment between company and tender category")
        f.evidence.append(MatchEvidence(
            field="company.industries",
            value=", ".join(company_industries),
            confidence=0.8,
            source="company.industries vs tender.title/category",
        ))

    f.score = max(0, min(100, f.score))
    return f


# ---------------------------------------------------------------------------
# Factor 2 — Capability Match (25%)
# ---------------------------------------------------------------------------

def score_capability_match(company: Any, boq_items: list[Any]) -> MatchFactor:
    """Compare company products/services against BoQ item descriptions."""
    f = MatchFactor(name="Capability Match", score=100, weight=25)

    company_capabilities = _parse_list(company.product_categories) + _parse_list(company.services)
    capabilities_notes = (company.capabilities_notes or "").lower()

    if not boq_items:
        f.score -= 30
        f.reasons.append("No BoQ items extracted — cannot assess capability fit")
        f.evidence.append(MatchEvidence(
            field="boq.items", value="0",
            confidence=1.0, source="boq_item count",
        ))
        return f

    if not company_capabilities and not capabilities_notes:
        f.score -= 40
        f.reasons.append("Company has no products/services/capabilities defined")
        f.evidence.append(MatchEvidence(
            field="company.product_categories+services", value="null",
            confidence=1.0, source="company.product_categories, company.services",
        ))
        return f

    # Build capability token set
    cap_tokens = set()
    for cap in company_capabilities:
        cap_tokens.update(_tokenize(cap))
    cap_tokens.update(_tokenize(capabilities_notes))

    # Match each BoQ item against capabilities
    matched_items = 0
    total_items = len(boq_items)
    matched_descriptions = []

    for item in boq_items:
        desc_tokens = _tokenize(item.description or "")
        spec_tokens = _tokenize(item.specification or "")
        item_tokens = desc_tokens | spec_tokens
        if item_tokens & cap_tokens:
            matched_items += 1
            if len(matched_descriptions) < 3:
                matched_descriptions.append((item.description or "")[:60])

    coverage = (matched_items / total_items) * 100 if total_items else 0

    if coverage >= 70:
        f.evidence.append(MatchEvidence(
            field="boq.capability_coverage",
            value=f"{matched_items}/{total_items} items match",
            confidence=0.85,
            source="boq_item.description/specification vs company capabilities",
        ))
    elif coverage >= 40:
        f.score -= 20
        f.reasons.append(f"Partial capability coverage — {matched_items}/{total_items} BoQ items align")
        f.evidence.append(MatchEvidence(
            field="boq.capability_coverage",
            value=f"{matched_items}/{total_items}",
            confidence=0.7,
            source="boq_item.description/specification vs company capabilities",
        ))
    elif coverage > 0:
        f.score -= 35
        f.reasons.append(f"Low capability coverage — only {matched_items}/{total_items} BoQ items align")
        f.evidence.append(MatchEvidence(
            field="boq.capability_coverage",
            value=f"{matched_items}/{total_items}",
            confidence=0.6,
            source="boq_item.description/specification vs company capabilities",
        ))
    else:
        f.score -= 50
        f.reasons.append("No capability overlap with BoQ items")
        f.evidence.append(MatchEvidence(
            field="boq.capability_coverage",
            value="0",
            confidence=0.7,
            source="boq_item.description/specification vs company capabilities",
        ))

    if matched_descriptions:
        f.evidence.append(MatchEvidence(
            field="boq.matched_samples",
            value="; ".join(matched_descriptions),
            confidence=0.8,
            source="sample matched BoQ descriptions",
        ))

    f.score = max(0, min(100, f.score))
    return f


# ---------------------------------------------------------------------------
# Factor 3 — Location Match (15%)
# ---------------------------------------------------------------------------

def score_location_match(company: Any, tender: Any) -> MatchFactor:
    """Compare company areas_of_operation against tender location."""
    f = MatchFactor(name="Location Match", score=100, weight=15)

    company_areas = _parse_list(company.areas_of_operation)
    tender_location = (tender.location or "").strip()

    if not company_areas:
        f.score -= 30
        f.reasons.append("Company has no areas of operation defined")
        f.evidence.append(MatchEvidence(
            field="company.areas_of_operation", value="null",
            confidence=1.0, source="company.areas_of_operation",
        ))
        return f

    if not tender_location:
        f.score -= 20
        f.reasons.append("Tender location not specified")
        f.evidence.append(MatchEvidence(
            field="tender.location", value="null",
            confidence=1.0, source="tender.location",
        ))
        return f

    loc_lower = tender_location.lower()

    # Direct match
    for area in company_areas:
        if area in loc_lower or loc_lower in area:
            f.evidence.append(MatchEvidence(
                field="company.areas_of_operation",
                value=f"{area} ↔ {tender_location}",
                confidence=0.9,
                source="company.areas_of_operation vs tender.location",
            ))
            return f

    # Token-level overlap
    area_tokens = set()
    for area in company_areas:
        area_tokens.update(_tokenize(area))
    loc_tokens = _tokenize(loc_lower)
    overlap = area_tokens & loc_tokens

    if overlap:
        f.score -= 15
        f.reasons.append(f"Partial location overlap: {', '.join(overlap)}")
        f.evidence.append(MatchEvidence(
            field="company.areas_of_operation",
            value=", ".join(company_areas),
            confidence=0.6,
            source="token overlap with tender.location",
        ))
    else:
        f.score -= 40
        f.reasons.append(f"Tender location ({tender_location}) outside company operating areas")
        f.evidence.append(MatchEvidence(
            field="company.areas_of_operation",
            value=", ".join(company_areas),
            confidence=0.8,
            source="company.areas_of_operation vs tender.location",
        ))

    f.score = max(0, min(100, f.score))
    return f


# ---------------------------------------------------------------------------
# Factor 4 — Compliance Readiness (20%)
# ---------------------------------------------------------------------------

def score_compliance_readiness(company: Any) -> MatchFactor:
    """Assess company certificate readiness for bidding."""
    f = MatchFactor(name="Compliance Readiness", score=100, weight=20)

    certs = company.certificates or []

    if not certs:
        f.score -= 40
        f.reasons.append("No company certificates on file")
        f.evidence.append(MatchEvidence(
            field="company.certificates", value="0",
            confidence=1.0, source="company_certificate count",
        ))
        return f

    expired = [c for c in certs if c.status in ("EXPIRED", "MISSING")]
    expiring = [c for c in certs if c.status == "EXPIRING"]
    valid = [c for c in certs if c.status == "VALID"]

    if expired:
        penalty = min(len(expired) * 45, 80)
        f.score -= penalty
        names = ", ".join(sorted({c.certificate_type for c in expired}))
        f.reasons.append(f"Expired/missing certificates: {names}")
        for c in expired:
            f.evidence.append(MatchEvidence(
                field=f"company.certificate[{c.certificate_type}]",
                value=c.status,
                confidence=1.0,
                source="company_certificate.status",
            ))

    if expiring:
        penalty = min(len(expiring) * 8, 20)
        f.score -= penalty
        names = ", ".join(sorted({c.certificate_type for c in expiring}))
        f.reasons.append(f"Certificates expiring soon: {names}")
        for c in expiring:
            f.evidence.append(MatchEvidence(
                field=f"company.certificate[{c.certificate_type}]",
                value=c.status,
                confidence=1.0,
                source="company_certificate.status",
            ))

    if valid and not expired:
        f.evidence.append(MatchEvidence(
            field="company.certificates",
            value=f"{len(valid)} valid",
            confidence=1.0,
            source="company_certificate.status",
        ))

    f.score = max(0, min(100, f.score))
    return f


# ---------------------------------------------------------------------------
# Factor 5 — Registration Completeness (10%)
# ---------------------------------------------------------------------------

def score_registration(company: Any) -> MatchFactor:
    """Check essential registration fields for bidding eligibility."""
    f = MatchFactor(name="Registration Completeness", score=100, weight=10)

    missing = []

    if not company.registration_number:
        missing.append("registration number")
        f.score -= 25

    if not company.tin:
        missing.append("tax identification number")
        f.score -= 25

    if not company.vat_number:
        missing.append("VAT number")
        f.score -= 20
    elif company.vat_status and company.vat_status.upper() != "ACTIVE":
        f.score -= 10
        missing.append(f"VAT status is '{company.vat_status}' (not active)")

    if not company.bank_account_number_encrypted:
        missing.append("bank account")
        f.score -= 15

    if missing:
        f.reasons.append(f"Missing registration fields: {', '.join(missing)}")
    else:
        f.evidence.append(MatchEvidence(
            field="company.registration",
            value="complete",
            confidence=1.0,
            source="company.registration_number, tin, vat_number, bank_account",
        ))

    f.score = max(0, min(100, f.score))
    return f


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def evaluate_company_matches(
    tender: Any,
    companies: list[Any],
    boq_items: list[Any],
    assigned_company_id: Optional[uuid.UUID] = None,
) -> CompanyMatchResult:
    """Score all companies against a tender and return ranked matches.

    Pure function — no DB writes. Safe for "what-if" analysis.
    """
    result = CompanyMatchResult(
        tender_id=tender.id,
        assigned_company_id=assigned_company_id,
    )

    if not companies:
        return result

    for company in companies:
        # Score each factor
        f_industry = score_industry_match(company, tender)
        f_capability = score_capability_match(company, boq_items)
        f_location = score_location_match(company, tender)
        f_compliance = score_compliance_readiness(company)
        f_registration = score_registration(company)

        factors = [f_industry, f_capability, f_location, f_compliance, f_registration]

        # Weighted composite
        composite = sum(f.score * f.weight // 100 for f in factors)
        composite = max(0, min(100, composite))

        # Collect strengths, gaps, unknowns
        strengths = []
        gaps = []
        unknowns = []

        for f in factors:
            if f.score >= 70:
                strengths.append(f"{f.name}: {f.score}%")
            elif f.score < 50:
                gaps.append(f"{f.name}: {f.score}%")
            for r in f.reasons:
                if "no " in r.lower() or "missing" in r.lower() or "not " in r.lower():
                    if r not in gaps:
                        gaps.append(r)
                elif r not in strengths:
                    strengths.append(r)

        formula = (
            f"match = industry×30% + capability×25% + location×15% + "
            f"compliance×20% + registration×10% "
            f"= {f_industry.score}×30% + {f_capability.score}×25% + "
            f"{f_location.score}×15% + {f_compliance.score}×20% + "
            f"{f_registration.score}×10% = {composite}%"
        )

        match = CompanyMatch(
            company_id=company.id,
            company_name=company.registered_name,
            match_percentage=composite,
            factors=factors,
            strengths=list(set(strengths))[:5],
            gaps=list(set(gaps))[:5],
            unknowns=unknowns,
            formula=formula,
        )
        result.companies.append(match)

    # Sort by match percentage descending
    result.companies.sort(key=lambda c: c.match_percentage, reverse=True)

    # Mark top match as recommended
    if result.companies:
        result.companies[0].is_recommended = True

    return result
