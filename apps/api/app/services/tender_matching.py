"""
AI Tender Matching Engine
Scores discovered tenders against user company profiles.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from sqlalchemy.orm import Session

from ..models.company import Company
from ..models.discovery import DiscoveredTender, DiscoverySource, Watchlist
from ..models.user import User

logger = logging.getLogger("matching")

# Industry keyword mappings
INDUSTRY_TAXONOMY = {
    "construction": ["construction", "building", "civil", "infrastructure", "road", "bridge", "electrical", "plumbing", "renovation", "contractor"],
    "supply": ["supply", "provision", "delivery", "goods", "equipment", "materials", "stationery", "furniture", "consumables"],
    "services": ["service", "maintenance", "cleaning", "security", "catering", "consulting", "training", "support"],
    "it": ["it", "software", "hardware", "computer", "network", "system", "digital", "technology", "cyber", "data"],
    "health": ["health", "medical", "pharmaceutical", "hospital", "clinic", "healthcare", "laboratory"],
    "education": ["education", "school", "training", "university", "teaching", "learning", "academic"],
    "transport": ["transport", "vehicle", "fleet", "logistics", "shipping", "freight", "aviation"],
    "energy": ["energy", "power", "electricity", "solar", "renewable", "fuel", "petroleum", "mining"],
    "agriculture": ["agriculture", "farm", "livestock", "crop", "fisheries", "forestry", "irrigation"],
    "finance": ["finance", "banking", "insurance", "audit", "accounting", "financial", "tax"],
}


def _normalize(text: str) -> str:
    return re.sub(r"[^\w\s]", " ", (text or "").lower())


def _extract_industries(company: Company) -> list[str]:
    """Extract industry tags from a company profile."""
    raw = f"{company.industries or ''} {company.company_type or ''}"
    normalized = _normalize(raw)
    found = set()
    for industry, keywords in INDUSTRY_TAXONOMY.items():
        for kw in keywords:
            if kw in normalized:
                found.add(industry)
                break
    return list(found)


def _keyword_match_score(text: str, keywords: list[str]) -> float:
    """Return 0-1 match score for a set of keywords against text."""
    if not keywords:
        return 0.0
    normalized = _normalize(text)
    matches = sum(1 for kw in keywords if kw.lower() in normalized)
    return min(matches / max(len(keywords), 1), 1.0)


def score_tender_against_company(
    tender: DiscoveredTender,
    company: Company,
) -> tuple[float, list[str]]:
    """
    Score how well a discovered tender matches a company profile.

    Returns (score, reasons). Score 0-1.
    """
    title = tender.title or ""
    reasons: list[str] = []
    scores: list[float] = []

    # Industry match
    company_industries = _extract_industries(company)
    if company_industries:
        industry_keywords = []
        for ind in company_industries:
            industry_keywords.extend(INDUSTRY_TAXONOMY.get(ind, []))
        ind_score = _keyword_match_score(title, industry_keywords)
        if ind_score > 0:
            scores.append(ind_score)
            reasons.append(f"Industry match: {', '.join(company_industries)}")

    # Keyword match from company trading name
    trading = _normalize(company.trading_name or company.registered_name or "")
    if trading:
        trading_words = [w for w in trading.split() if len(w) > 3]
        if trading_words:
            t_score = _keyword_match_score(title, trading_words)
            if t_score > 0:
                scores.append(t_score)
                reasons.append(f"Company name relevance")

    # Geographic match (Namibia tenders for Namibian companies - always match)
    if "namibia" in title.lower() or "namibian" in title.lower():
        scores.append(0.3)
        reasons.append("Namibia-based opportunity")

    # Recency bonus (prefer recent tenders)
    if tender.published_at:
        from datetime import datetime, timezone
        days_old = (datetime.now(timezone.utc) - tender.published_at).days
        if days_old <= 7:
            scores.append(0.2)
            reasons.append("Published this week")
        elif days_old <= 30:
            scores.append(0.1)

    if not scores:
        return 0.0, []

    # Weighted average with boost for multiple signals
    base_score = sum(scores) / len(scores)
    boost = min(len(scores) * 0.05, 0.15)
    final_score = min(base_score + boost, 1.0)

    return round(final_score, 3), reasons


def run_matching(
    db: Session,
    user: User,
    tenders: list[DiscoveredTender] | None = None,
) -> list[dict[str, Any]]:
    """
    Run matching for all active companies belonging to a user against
    discovered tenders. Updates match_score on each tender.
    Returns list of high-match results.
    """
    companies = [c for c in user.companies if c.is_active] if hasattr(user, "companies") else []
    if not companies:
        companies = db.query(Company).filter(Company.owner_id == user.id).all()

    if tenders is None:
        tenders = (
            db.query(DiscoveredTender)
            .filter(DiscoveredTender.status == "new")
            .all()
        )

    results = []
    for tender in tenders:
        best_score = tender.match_score or 0.0
        best_reasons: list[str] = []

        for company in companies:
            score, reasons = score_tender_against_company(tender, company)
            if score > best_score:
                best_score = score
                best_reasons = reasons

        tender.match_score = best_score
        if best_reasons:
            tender.matched_watchlist_ids = json.dumps(best_reasons)

        if best_score >= 0.4:
            results.append({
                "tender_id": str(tender.id),
                "title": tender.title,
                "score": best_score,
                "reasons": best_reasons,
                "url": tender.url,
                "source_name": tender.source.name if tender.source else None,
            })

    db.commit()
    results.sort(key=lambda x: x["score"], reverse=True)
    return results
