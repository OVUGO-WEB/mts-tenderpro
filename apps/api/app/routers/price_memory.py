"""
Price Memory Router (§P2)

Endpoints:
  GET  /api/v1/prices/search?q=...     — search price history
  POST /api/v1/prices/history/         — add price history record
  POST /api/v1/prices/history/import   — import quotes to history
  GET  /api/v1/prices/history/         — list price history
"""
from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.supplier import Supplier, SupplierQuote, SupplierPriceHistory
from ..services.price_memory import (
    price_search_provider,
    normalize_product_name,
    import_quote_to_history,
    bulk_import_quotes_to_history,
)
from ..core.enterprise_security import escape_like
from ..services.audit import log_audit

router = APIRouter(prefix="/api/v1", tags=["price-memory"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class PriceHistoryCreate(BaseModel):
    supplier_id: str | None = None
    product_name: str
    price: float
    currency: str = "NAD"
    vat_inclusive: bool = False
    quantity: float | None = None
    unit: str | None = None
    source_type: str = "MANUAL"
    source_reference: str | None = None
    confidence: float | None = None


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/prices/search")
def search_prices(
    q: str = Query(..., min_length=1, description="Product name to search"),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Search price history for a product with verdict/ranking."""
    result = price_search_provider.search(q, limit=limit, db=db)
    return result.to_dict()


@router.get("/prices/history")
def list_price_history(
    q: str | None = Query(None),
    supplier_id: uuid.UUID | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """List price history records with optional filtering."""
    query = db.query(SupplierPriceHistory)

    if q:
        normalized = normalize_product_name(q)
        query = query.filter(
            (SupplierPriceHistory.product_normalized == normalized) |
            (SupplierPriceHistory.product_original.ilike(f"%{escape_like(q)}%"))
        )

    if supplier_id:
        query = query.filter(SupplierPriceHistory.supplier_id == supplier_id)

    total = query.count()
    items = query.order_by(SupplierPriceHistory.created_at.desc()).offset(offset).limit(limit).all()

    return {
        "items": [
            {
                "id": str(h.id),
                "supplier_id": str(h.supplier_id) if h.supplier_id else None,
                "product_original": h.product_original,
                "product_normalized": h.product_normalized,
                "price": float(h.price),
                "currency": h.currency,
                "vat_status": h.vat_status,
                "quantity": float(h.quantity) if h.quantity else None,
                "unit": h.unit,
                "source_type": h.source_type,
                "source_reference": h.source_reference,
                "confidence": float(h.confidence) if h.confidence else None,
                "verified_date": str(h.verified_date) if h.verified_date else None,
                "created_at": str(h.created_at),
            }
            for h in items
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
        "provider": f"{price_search_provider.name} ({price_search_provider.label})",
    }


@router.post("/prices/history", status_code=201)
def create_price_history(
    payload: PriceHistoryCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Add a price history record."""
    from datetime import date

    # Validate supplier if provided
    if payload.supplier_id:
        supplier = db.query(Supplier).filter(
            Supplier.id == payload.supplier_id,
            Supplier.owner_id == user.id,
        ).first()
        if not supplier:
            raise HTTPException(status_code=400, detail="Supplier not found")

    record = SupplierPriceHistory(
        supplier_id=payload.supplier_id,
        product_normalized=normalize_product_name(payload.product_name),
        product_original=payload.product_name,
        price=payload.price,
        currency=payload.currency,
        vat_status="Inclusive" if payload.vat_inclusive else "Exclusive",
        quantity=payload.quantity,
        unit=payload.unit,
        source_type=payload.source_type,
        source_reference=payload.source_reference,
        confidence=payload.confidence or 0.7,
        verified_date=date.today(),
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    log_audit(
        db, user.id,
        "PRICE_HISTORY_CREATED",
        "supplier_price_history", str(record.id),
        None, f"{payload.product_name} @ {payload.price}",
        request_id=getattr(request.state, "request_id", None),
    )

    return {
        "id": str(record.id),
        "product_original": record.product_original,
        "product_normalized": record.product_normalized,
        "price": float(record.price),
        "source_type": record.source_type,
        "message": "Price history record created",
    }


@router.post("/prices/history/import")
def import_quotes(
    request: Request,
    supplier_id: uuid.UUID | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Import supplier quotes into price history."""
    # Filter quotes by user's suppliers
    supplier_query = db.query(Supplier).filter(Supplier.owner_id == user.id)
    user_supplier_ids = [s.id for s in supplier_query.all()]

    query = db.query(SupplierQuote).filter(SupplierQuote.supplier_id.in_(user_supplier_ids))

    if supplier_id:
        query = query.filter(SupplierQuote.supplier_id == supplier_id)

    quotes = query.all()
    count = bulk_import_quotes_to_history(db, quotes)

    log_audit(
        db, user.id,
        "PRICE_HISTORY_IMPORTED",
        "supplier_price_history", None,
        None, f"{count} quotes imported",
        request_id=getattr(request.state, "request_id", None),
    )

    return {
        "imported": count,
        "message": f"{count} quotes imported to price history",
    }
