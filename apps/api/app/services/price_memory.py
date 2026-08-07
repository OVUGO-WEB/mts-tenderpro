"""
Price Search Provider + Price Memory Service (§P2)

Provides price lookup from historical data with verdict/ranking:
  - MockPriceSearchProvider: in-memory search over SupplierQuote
  - HistoricalPriceSearchProvider: queries SupplierPriceHistory with normalization

Verdict: RECOMMENDED, ACCEPTABLE, REVIEW_NEEDED, STALE
Based on: price age, source reliability, confidence, supplier track record
"""
from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Optional

from ..config import settings


# ---------------------------------------------------------------------------
# Result structures
# ---------------------------------------------------------------------------

@dataclass
class PriceRecord:
    """A single historical price record with verdict."""
    id: str
    supplier_id: str | None
    supplier_name: str | None
    product_original: str
    product_normalized: str
    price: float
    currency: str
    vat_status: str | None
    quantity: float | None
    unit: str | None
    source_type: str
    source_reference: str | None
    confidence: float
    verified_date: str | None
    age_days: int | None
    verdict: str              # RECOMMENDED, ACCEPTABLE, REVIEW_NEEDED, STALE
    verdict_reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "supplier_id": self.supplier_id,
            "supplier_name": self.supplier_name,
            "product_original": self.product_original,
            "product_normalized": self.product_normalized,
            "price": float(self.price),
            "currency": self.currency,
            "vat_status": self.vat_status,
            "quantity": float(self.quantity) if self.quantity else None,
            "unit": self.unit,
            "source_type": self.source_type,
            "source_reference": self.source_reference,
            "confidence": float(self.confidence) if self.confidence else None,
            "verified_date": self.verified_date,
            "age_days": self.age_days,
            "verdict": self.verdict,
            "verdict_reason": self.verdict_reason,
        }


@dataclass
class PriceSearchResult:
    """Result of a price search query."""
    query: str
    normalized_query: str
    records: list[PriceRecord] = field(default_factory=list)
    best_price: float | None = None
    worst_price: float | None = None
    average_price: float | None = None
    median_price: float | None = None
    source_count: int = 0
    provider: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "normalized_query": self.normalized_query,
            "records": [r.to_dict() for r in self.records],
            "best_price": float(self.best_price) if self.best_price else None,
            "worst_price": float(self.worst_price) if self.worst_price else None,
            "average_price": float(self.average_price) if self.average_price else None,
            "median_price": float(self.median_price) if self.median_price else None,
            "source_count": self.source_count,
            "provider": self.provider,
            "rule": "Price memory is advisory — verify with supplier before quoting.",
        }


# ---------------------------------------------------------------------------
# Normalization helpers
# ---------------------------------------------------------------------------

def normalize_product_name(name: str) -> str:
    """Normalize a product name for fuzzy matching.

    - Lowercase
    - Remove extra whitespace
    - Remove common punctuation
    - Remove common units (mm, kg, pcs, etc.)
    - Sort tokens for order-independent matching
    """
    if not name:
        return ""

    s = name.lower().strip()
    # Remove common units and dimensions
    s = re.sub(r'\b\d+(\.\d+)?\s*(mm|cm|m|kg|g|pcs|pc|bx|box|roll|set|pair|litre|l|ml)\b', '', s)
    # Remove punctuation except alphanumeric and spaces
    s = re.sub(r'[^\w\s]', ' ', s)
    # Collapse whitespace
    s = re.sub(r'\s+', ' ', s).strip()
    # Sort tokens for order-independent matching
    tokens = sorted(s.split())
    return " ".join(tokens)


def calculate_verdict(
    confidence: float | None,
    source_type: str,
    age_days: int | None,
    supplier_reliability: int | None = None,
) -> tuple[str, str]:
    """Calculate a price verdict based on freshness, source, and confidence.

    Returns (verdict, reason).
    """
    # Base score from confidence
    score = (confidence or 0.5) * 100

    # Source type bonus
    source_bonus = {
        "SUPPLIER_QUOTE": 15,
        "PHONE_CONFIRMED": 20,
        "HISTORICAL": 5,
        "ONLINE": 10,
        "MANUAL": 0,
    }
    score += source_bonus.get(source_type, 0)

    # Age penalty
    if age_days is not None:
        if age_days > 365:
            score -= 40
        elif age_days > 180:
            score -= 25
        elif age_days > 90:
            score -= 15
        elif age_days > 30:
            score -= 5

    # Supplier reliability bonus
    if supplier_reliability:
        score += (supplier_reliability - 3) * 5

    # Verdict thresholds
    if score >= 80:
        return "RECOMMENDED", f"High confidence ({confidence or 0:.0%}), recent, reliable source"
    if score >= 60:
        return "ACCEPTABLE", f"Moderate confidence, usable with verification"
    if score >= 40:
        return "REVIEW_NEEDED", f"Low confidence or stale — verify with supplier"
    return "STALE", f"Old or unreliable — do not use without re-quote"


# ---------------------------------------------------------------------------
# Provider implementations
# ---------------------------------------------------------------------------

class MockPriceSearchProvider:
    """DEVELOPMENT PROVIDER — searches SupplierQuote as proxy for price memory.

    Used when no dedicated price history is populated yet.
    Queries in-memory quote data with ILIKE matching.
    """
    name = "mock"
    label = "DEVELOPMENT PROVIDER"

    def search(self, query: str, limit: int = 20, db: Any = None) -> PriceSearchResult:
        """Search for historical prices matching the query."""
        result = PriceSearchResult(
            query=query,
            normalized_query=normalize_product_name(query),
            provider=f"{self.name} ({self.label})",
        )

        if db is None:
            return result

        from ..models.supplier import SupplierQuote, Supplier

        # Simple ILIKE search on product_name
        quotes = db.query(SupplierQuote).filter(
            SupplierQuote.product_name.ilike(f"%{query}%"),
        ).order_by(SupplierQuote.created_at.desc()).limit(limit).all()

        records = []
        for q in quotes:
            supplier = db.query(Supplier).filter(Supplier.id == q.supplier_id).first()
            supplier_name = supplier.company_name if supplier else None
            reliability = supplier.reliability_score if supplier else None

            age = None
            if q.created_at:
                if isinstance(q.created_at, datetime):
                    age = (datetime.utcnow() - q.created_at.replace(tzinfo=None)).days
                else:
                    age = (date.today() - q.created_at).days if hasattr(q.created_at, 'days') else None

            verdict, reason = calculate_verdict(
                confidence=float(q.confidence) if q.confidence else 0.5,
                source_type=q.source_type or "SUPPLIER_QUOTE",
                age_days=age,
                supplier_reliability=reliability,
            )

            records.append(PriceRecord(
                id=str(q.id),
                supplier_id=str(q.supplier_id),
                supplier_name=supplier_name,
                product_original=q.product_name,
                product_normalized=normalize_product_name(q.product_name),
                price=float(q.unit_price),
                currency=q.currency or "NAD",
                vat_status="Inclusive" if q.vat_inclusive else "Exclusive",
                quantity=float(q.quantity) if q.quantity else None,
                unit=q.unit,
                source_type=q.source_type or "SUPPLIER_QUOTE",
                source_reference=q.notes,
                confidence=float(q.confidence) if q.confidence else 0.5,
                verified_date=str(q.valid_until) if q.valid_until else None,
                age_days=age,
                verdict=verdict,
                verdict_reason=reason,
            ))

        result.records = records
        result.source_count = len(records)

        if records:
            prices = [r.price for r in records]
            result.best_price = min(prices)
            result.worst_price = max(prices)
            result.average_price = sum(prices) / len(prices)
            sorted_prices = sorted(prices)
            mid = len(sorted_prices) // 2
            result.median_price = sorted_prices[mid] if len(sorted_prices) % 2 else (
                (sorted_prices[mid - 1] + sorted_prices[mid]) / 2
            )

        return result


class HistoricalPriceSearchProvider:
    """PRODUCTION PROVIDER — queries SupplierPriceHistory with normalization.

    Requires price history to be populated (via quote import or manual entry).
    """
    name = "historical"
    label = "PRODUCTION PROVIDER"

    def search(self, query: str, limit: int = 20, db: Any = None) -> PriceSearchResult:
        """Search for historical prices using normalized product matching."""
        result = PriceSearchResult(
            query=query,
            normalized_query=normalize_product_name(query),
            provider=f"{self.name} ({self.label})",
        )

        if db is None:
            return result

        from ..models.supplier import SupplierPriceHistory, Supplier

        normalized = normalize_product_name(query)

        # Try exact normalized match first, then fall back to ILIKE
        history = db.query(SupplierPriceHistory).filter(
            SupplierPriceHistory.product_normalized == normalized,
        ).order_by(SupplierPriceHistory.verified_date.desc().nullslast()).limit(limit).all()

        if not history:
            # Fall back to ILIKE on original name
            history = db.query(SupplierPriceHistory).filter(
                SupplierPriceHistory.product_original.ilike(f"%{query}%"),
            ).order_by(SupplierPriceHistory.verified_date.desc().nullslast()).limit(limit).all()

        records = []
        for h in history:
            supplier = None
            if h.supplier_id:
                supplier = db.query(Supplier).filter(Supplier.id == h.supplier_id).first()
            supplier_name = supplier.company_name if supplier else None
            reliability = supplier.reliability_score if supplier else None

            age = None
            if h.verified_date:
                if isinstance(h.verified_date, date):
                    age = (date.today() - h.verified_date).days

            verdict, reason = calculate_verdict(
                confidence=float(h.confidence) if h.confidence else 0.5,
                source_type=h.source_type or "HISTORICAL",
                age_days=age,
                supplier_reliability=reliability,
            )

            records.append(PriceRecord(
                id=str(h.id),
                supplier_id=str(h.supplier_id) if h.supplier_id else None,
                supplier_name=supplier_name,
                product_original=h.product_original,
                product_normalized=h.product_normalized,
                price=float(h.price),
                currency=h.currency or "NAD",
                vat_status=h.vat_status,
                quantity=float(h.quantity) if h.quantity else None,
                unit=h.unit,
                source_type=h.source_type,
                source_reference=h.source_reference,
                confidence=float(h.confidence) if h.confidence else 0.5,
                verified_date=str(h.verified_date) if h.verified_date else None,
                age_days=age,
                verdict=verdict,
                verdict_reason=reason,
            ))

        result.records = records
        result.source_count = len(records)

        if records:
            prices = [r.price for r in records]
            result.best_price = min(prices)
            result.worst_price = max(prices)
            result.average_price = sum(prices) / len(prices)
            sorted_prices = sorted(prices)
            mid = len(sorted_prices) // 2
            result.median_price = sorted_prices[mid] if len(sorted_prices) % 2 else (
                (sorted_prices[mid - 1] + sorted_prices[mid]) / 2
            )

        return result


# ---------------------------------------------------------------------------
# Provider dispatch
# ---------------------------------------------------------------------------

class PriceSearchProvider:
    """Abstraction — dispatches to configured provider.

    Usage:
        result = price_search_provider.search("office chairs", db=db)
    """

    def __init__(self):
        self._provider = None

    def _get_provider(self):
        if self._provider is not None:
            return self._provider

        provider_name = getattr(settings, "price_search_provider", "mock").lower()
        if provider_name == "historical":
            self._provider = HistoricalPriceSearchProvider()
        else:
            self._provider = MockPriceSearchProvider()

        return self._provider

    @property
    def name(self) -> str:
        return self._get_provider().name

    @property
    def label(self) -> str:
        return self._get_provider().label

    def search(self, query: str, limit: int = 20, db: Any = None) -> PriceSearchResult:
        return self._get_provider().search(query, limit=limit, db=db)


# Singleton
price_search_provider = PriceSearchProvider()


# ---------------------------------------------------------------------------
# Price history population helpers
# ---------------------------------------------------------------------------

def import_quote_to_history(db: Any, quote: Any) -> Any:
    """Import a SupplierQuote into SupplierPriceHistory."""
    from ..models.supplier import SupplierPriceHistory

    record = SupplierPriceHistory(
        supplier_id=quote.supplier_id,
        product_normalized=normalize_product_name(quote.product_name),
        product_original=quote.product_name,
        price=quote.unit_price,
        currency=quote.currency or "NAD",
        vat_status="Inclusive" if quote.vat_inclusive else "Exclusive",
        quantity=quote.quantity,
        unit=quote.unit,
        source_type=quote.source_type or "SUPPLIER_QUOTE",
        source_reference=quote.notes,
        confidence=quote.confidence or 0.7,
        verified_date=date.today(),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def bulk_import_quotes_to_history(db: Any, quotes: list[Any]) -> int:
    """Import multiple quotes to price history. Returns count imported."""
    count = 0
    for quote in quotes:
        import_quote_to_history(db, quote)
        count += 1
    return count
