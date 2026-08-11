"""
Tender Discovery Router (DISCOVER stage)

Endpoints:
  GET  /api/v1/discovery/sources              - list configured sources
  POST /api/v1/discovery/sources/seed         - (re)load the YAML source catalogue
  PATCH/api/v1/discovery/sources/{id}         - toggle active / edit config
  POST /api/v1/discovery/sources/{id}/fetch   - trigger fetch for one source
  POST /api/v1/discovery/run-all              - fetch from all active sources
  GET  /api/v1/discovery/tenders              - list discovered tenders (paginated)
  POST /api/v1/discovery/tenders/{id}/import  - import into the user's tenders
  POST /api/v1/discovery/tenders/{id}/dismiss - dismiss a discovered tender
  GET  /api/v1/discovery/watchlists           - list watchlists
  POST /api/v1/discovery/watchlists           - create watchlist
  PUT  /api/v1/discovery/watchlists/{id}      - update watchlist
  DELETE /api/v1/discovery/watchlists/{id}    - delete watchlist
  GET  /api/v1/discovery/logs                 - fetch logs
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import get_current_user
from ..models.company import Company
from ..models.discovery import (
    DiscoveredTender,
    DiscoveryLog,
    DiscoverySource,
    Watchlist,
)
from ..models.tender import Tender
from ..models.user import User
from ..services import discovery_provider as dp
from ..core.enterprise_security import escape_like
from ..services.audit import log_audit
from ..services.tender_matching import run_matching
from ..services.notification_service import create_discovery_notifications

router = APIRouter(prefix="/api/v1/discovery", tags=["discovery"])

VALID_ITEM_STATUS = {"new", "imported", "dismissed"}


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class SourceUpdate(BaseModel):
    is_active: bool | None = None
    base_url: str | None = None
    kind: str | None = None
    notes: str | None = None
    config: dict[str, Any] | None = None


class WatchlistCreate(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    keywords: list[str] = Field(default_factory=list)
    exclude_keywords: list[str] = Field(default_factory=list)
    company_id: uuid.UUID | None = None
    notify_instant: bool = True
    notify_digest: bool = False
    is_active: bool = True


class WatchlistUpdate(BaseModel):
    name: str | None = None
    keywords: list[str] | None = None
    exclude_keywords: list[str] | None = None
    company_id: uuid.UUID | None = None
    notify_instant: bool | None = None
    notify_digest: bool | None = None
    is_active: bool | None = None


class ImportRequest(BaseModel):
    company_id: uuid.UUID | None = None
    tender_number: str | None = None
    closing_date: str | None = None


class FetchRequest(BaseModel):
    timeout: float = Field(default=dp.DEFAULT_TIMEOUT, ge=1, le=120)


# ---------------------------------------------------------------------------
# Serialisers
# ---------------------------------------------------------------------------

def _source_out(s: DiscoverySource) -> dict[str, Any]:
    return {
        "id": str(s.id),
        "name": s.name,
        "entity": s.entity,
        "kind": s.kind,
        "base_url": s.base_url,
        "config": dp.source_config(s),
        "notes": s.notes,
        "last_fetch_at": s.last_fetch_at.isoformat() if s.last_fetch_at else None,
        "last_status": s.last_status,
        "last_error": s.last_error,
        "last_items_found": s.last_items_found,
        "is_active": s.is_active,
    }


def _item_out(d: DiscoveredTender) -> dict[str, Any]:
    matched: list[str] = []
    if d.matched_watchlist_ids:
        try:
            matched = json.loads(d.matched_watchlist_ids)
        except (ValueError, TypeError):
            matched = []
    return {
        "id": str(d.id),
        "source_id": str(d.source_id),
        "source_name": d.source.name if d.source else None,
        "title": d.title,
        "url": d.url,
        "published_at": d.published_at.isoformat() if d.published_at else None,
        "closing_at": d.closing_at.isoformat() if d.closing_at else None,
        "reference": d.reference,
        "file_ext": d.file_ext,
        "status": d.status,
        "matched_watchlist_ids": matched,
        "match_score": float(d.match_score) if d.match_score is not None else None,
        "imported_tender_id": str(d.imported_tender_id) if d.imported_tender_id else None,
        "created_at": d.created_at.isoformat() if d.created_at else None,
    }


def _watchlist_out(w: Watchlist) -> dict[str, Any]:
    return {
        "id": str(w.id),
        "company_id": str(w.company_id) if w.company_id else None,
        "owner_id": str(w.owner_id) if w.owner_id else None,
        "name": w.name,
        "keywords": dp._json_list(w.keywords_json),
        "exclude_keywords": dp._json_list(w.exclude_keywords_json),
        "notify_instant": w.notify_instant,
        "notify_digest": w.notify_digest,
        "is_active": w.is_active,
        "created_at": w.created_at.isoformat() if w.created_at else None,
    }


def _log_out(log: DiscoveryLog) -> dict[str, Any]:
    errors: list[str] = []
    if log.errors_json:
        try:
            errors = json.loads(log.errors_json)
        except (ValueError, TypeError):
            errors = [str(log.errors_json)]
    return {
        "id": str(log.id),
        "source_id": str(log.source_id) if log.source_id else None,
        "source_name": log.source.name if log.source else None,
        "items_found": log.items_found,
        "items_new": log.items_new,
        "items_matched": log.items_matched,
        "notifications_sent": log.notifications_sent,
        "status": log.status,
        "errors": errors,
        "duration_seconds": float(log.duration_seconds or 0),
        "created_at": log.created_at.isoformat() if log.created_at else None,
    }


def _ensure_seeded(db: Session) -> None:
    """Lazily populate the source catalogue on first access."""
    if db.query(DiscoverySource).first() is None:
        try:
            dp.seed_sources(db)
        except Exception:
            db.rollback()


# ---------------------------------------------------------------------------
# Sources
# ---------------------------------------------------------------------------

@router.get("/sources")
def list_sources(
    active_only: bool = Query(False),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _ensure_seeded(db)
    q = db.query(DiscoverySource)
    if active_only:
        q = q.filter(DiscoverySource.is_active == True)  # noqa: E712
    sources = q.order_by(DiscoverySource.name.asc()).all()
    return {"total": len(sources), "items": [_source_out(s) for s in sources]}


@router.post("/sources/seed")
def seed_catalogue(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    result = dp.seed_sources(db)
    log_audit(
        db, user.id, "DISCOVERY_SOURCES_SEEDED", "discovery_sources", None,
        None, json.dumps(result), request_id=getattr(request.state, "request_id", None),
    )
    return result


@router.patch("/sources/{source_id}")
def update_source(
    source_id: uuid.UUID,
    payload: SourceUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    source = db.query(DiscoverySource).filter(DiscoverySource.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    if payload.is_active is not None:
        source.is_active = payload.is_active
    if payload.base_url:
        source.base_url = payload.base_url
    if payload.kind:
        if payload.kind not in {"html", "api"}:
            raise HTTPException(status_code=400, detail="kind must be 'html' or 'api'")
        source.kind = payload.kind
    if payload.notes is not None:
        source.notes = payload.notes
    if payload.config is not None:
        source.config_json = json.dumps(payload.config)
    db.commit()
    db.refresh(source)
    log_audit(
        db, user.id, "DISCOVERY_SOURCE_UPDATED", "discovery_sources", str(source.id),
        None, source.name, request_id=getattr(request.state, "request_id", None),
    )
    return _source_out(source)


@router.post("/sources/{source_id}/fetch")
def fetch_source_endpoint(
    source_id: uuid.UUID,
    request: Request,
    payload: FetchRequest | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    source = db.query(DiscoverySource).filter(DiscoverySource.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    timeout = payload.timeout if payload else dp.DEFAULT_TIMEOUT
    result = dp.run_source(db, source, timeout=timeout)

    # Run AI matching + notifications
    matches = run_matching(db, user)
    notif_count = create_discovery_notifications(db, user.id, matches)
    result["matches"] = len(matches)
    result["notifications_sent"] = notif_count

    log_audit(
        db, user.id, "DISCOVERY_FETCH", "discovery_sources", str(source.id),
        None, json.dumps({k: v for k, v in result.items() if k != "results"}),
        ai_origin="SYSTEM", request_id=getattr(request.state, "request_id", None),
    )
    return result


@router.post("/run-all")
def run_all_endpoint(
    request: Request,
    payload: FetchRequest | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    _ensure_seeded(db)
    timeout = payload.timeout if payload else dp.DEFAULT_TIMEOUT
    result = dp.run_all(db, timeout=timeout)

    # Run AI matching + notifications
    matches = run_matching(db, user)
    notif_count = create_discovery_notifications(db, user.id, matches)
    result["matches"] = len(matches)
    result["notifications_sent"] = notif_count

    log_audit(
        db, user.id, "DISCOVERY_RUN_ALL", "discovery_sources", None, None,
        json.dumps({k: v for k, v in result.items() if k != "results"}),
        ai_origin="SYSTEM", request_id=getattr(request.state, "request_id", None),
    )
    return result


# ---------------------------------------------------------------------------
# Discovered tenders
# ---------------------------------------------------------------------------

@router.get("/tenders")
def list_discovered(
    status: str | None = Query(None),
    source_id: uuid.UUID | None = Query(None),
    q: str | None = Query(None),
    matched_only: bool = Query(False),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    query = db.query(DiscoveredTender)
    if status:
        if status not in VALID_ITEM_STATUS:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid status. Valid: {', '.join(sorted(VALID_ITEM_STATUS))}",
            )
        query = query.filter(DiscoveredTender.status == status)
    if source_id:
        query = query.filter(DiscoveredTender.source_id == source_id)
    if q:
        query = query.filter(DiscoveredTender.title.ilike(f"%{escape_like(q)}%"))
    if matched_only:
        query = query.filter(DiscoveredTender.matched_watchlist_ids.isnot(None))

    total = query.count()
    items = (
        query.order_by(DiscoveredTender.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [_item_out(i) for i in items],
    }


@router.get("/tenders/{item_id}")
def get_discovered(
    item_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    item = db.query(DiscoveredTender).filter(DiscoveredTender.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Discovered tender not found")
    out = _item_out(item)
    try:
        out["raw_data"] = json.loads(item.raw_data_json) if item.raw_data_json else None
    except (ValueError, TypeError):
        out["raw_data"] = None
    return out


@router.post("/tenders/{item_id}/import", status_code=201)
def import_discovered(
    item_id: uuid.UUID,
    request: Request,
    payload: ImportRequest | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    item = db.query(DiscoveredTender).filter(DiscoveredTender.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Discovered tender not found")
    if item.status == "imported" and item.imported_tender_id:
        raise HTTPException(status_code=409, detail="Already imported")

    payload = payload or ImportRequest()
    if payload.company_id:
        company = (
            db.query(Company)
            .filter(Company.id == payload.company_id, Company.owner_id == user.id)
            .first()
        )
        if not company:
            raise HTTPException(status_code=400, detail="Company not found or not owned")

    closing_date = None
    if payload.closing_date:
        try:
            closing_date = datetime.strptime(payload.closing_date, "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(status_code=400, detail="closing_date must be YYYY-MM-DD")

    source = item.source or db.query(DiscoverySource).filter(
        DiscoverySource.id == item.source_id
    ).first()

    tender_number = payload.tender_number or item.reference or f"DISC-{str(item.id)[:8].upper()}"

    tender = Tender(
        owner_id=user.id,
        company_id=payload.company_id,
        tender_number=tender_number,
        title=item.title[:1000],
        procuring_entity=getattr(source, "entity", None),
        source=getattr(source, "name", None),
        source_url=item.url,
        publication_date=item.published_at.date() if item.published_at else None,
        closing_date=closing_date,
        currency="NAD",
        status="DISCOVERED",
        notes=f"Auto-discovered from {getattr(source, 'name', 'portal')} - verify all fields against the source document.",
    )
    db.add(tender)
    db.flush()

    item.status = "imported"
    item.imported_tender_id = tender.id
    item.imported_at = datetime.utcnow()
    db.commit()
    db.refresh(tender)

    log_audit(
        db, user.id, "DISCOVERY_IMPORTED", "tenders", str(tender.id),
        None, item.url, source=getattr(source, "name", None),
        request_id=getattr(request.state, "request_id", None),
    )
    return {
        "discovered_tender_id": str(item.id),
        "tender_id": str(tender.id),
        "tender_number": tender.tender_number,
        "title": tender.title,
        "status": tender.status,
    }


@router.post("/tenders/{item_id}/dismiss")
def dismiss_discovered(
    item_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    item = db.query(DiscoveredTender).filter(DiscoveredTender.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Discovered tender not found")
    item.status = "dismissed"
    db.commit()
    log_audit(
        db, user.id, "DISCOVERY_DISMISSED", "discovered_tenders", str(item.id),
        None, item.url, request_id=getattr(request.state, "request_id", None),
    )
    return {"id": str(item.id), "status": item.status}


# ---------------------------------------------------------------------------
# Watchlists
# ---------------------------------------------------------------------------

@router.get("/watchlists")
def list_watchlists(
    company_id: uuid.UUID | None = Query(None),
    active_only: bool = Query(False),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    q = db.query(Watchlist).filter(Watchlist.owner_id == user.id)
    if company_id:
        q = q.filter(Watchlist.company_id == company_id)
    if active_only:
        q = q.filter(Watchlist.is_active == True)  # noqa: E712
    items = q.order_by(Watchlist.created_at.desc()).all()
    return {"total": len(items), "items": [_watchlist_out(w) for w in items]}


@router.post("/watchlists", status_code=201)
def create_watchlist(
    payload: WatchlistCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    keywords = [k.strip() for k in payload.keywords if k and k.strip()]
    if not keywords:
        raise HTTPException(status_code=400, detail="At least one keyword is required")
    if payload.company_id:
        company = (
            db.query(Company)
            .filter(Company.id == payload.company_id, Company.owner_id == user.id)
            .first()
        )
        if not company:
            raise HTTPException(status_code=400, detail="Company not found or not owned")

    wl = Watchlist(
        company_id=payload.company_id,
        owner_id=user.id,
        name=payload.name,
        keywords_json=json.dumps(keywords),
        exclude_keywords_json=json.dumps(
            [k.strip() for k in payload.exclude_keywords if k and k.strip()]
        ),
        notify_instant=payload.notify_instant,
        notify_digest=payload.notify_digest,
        is_active=payload.is_active,
    )
    db.add(wl)
    db.commit()
    db.refresh(wl)
    log_audit(
        db, user.id, "WATCHLIST_CREATED", "watchlists", str(wl.id), None, wl.name,
        request_id=getattr(request.state, "request_id", None),
    )
    return _watchlist_out(wl)


@router.put("/watchlists/{watchlist_id}")
def update_watchlist(
    watchlist_id: uuid.UUID,
    payload: WatchlistUpdate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    wl = (
        db.query(Watchlist)
        .filter(Watchlist.id == watchlist_id, Watchlist.owner_id == user.id)
        .first()
    )
    if not wl:
        raise HTTPException(status_code=404, detail="Watchlist not found")

    if payload.name is not None:
        wl.name = payload.name
    if payload.keywords is not None:
        keywords = [k.strip() for k in payload.keywords if k and k.strip()]
        if not keywords:
            raise HTTPException(status_code=400, detail="At least one keyword is required")
        wl.keywords_json = json.dumps(keywords)
    if payload.exclude_keywords is not None:
        wl.exclude_keywords_json = json.dumps(
            [k.strip() for k in payload.exclude_keywords if k and k.strip()]
        )
    if payload.company_id is not None:
        wl.company_id = payload.company_id
    if payload.notify_instant is not None:
        wl.notify_instant = payload.notify_instant
    if payload.notify_digest is not None:
        wl.notify_digest = payload.notify_digest
    if payload.is_active is not None:
        wl.is_active = payload.is_active

    db.commit()
    db.refresh(wl)
    log_audit(
        db, user.id, "WATCHLIST_UPDATED", "watchlists", str(wl.id), None, wl.name,
        request_id=getattr(request.state, "request_id", None),
    )
    return _watchlist_out(wl)


@router.delete("/watchlists/{watchlist_id}")
def delete_watchlist(
    watchlist_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    wl = (
        db.query(Watchlist)
        .filter(Watchlist.id == watchlist_id, Watchlist.owner_id == user.id)
        .first()
    )
    if not wl:
        raise HTTPException(status_code=404, detail="Watchlist not found")
    db.delete(wl)
    db.commit()
    log_audit(
        db, user.id, "WATCHLIST_DELETED", "watchlists", str(watchlist_id), None, None,
        request_id=getattr(request.state, "request_id", None),
    )
    return {"deleted": True, "id": str(watchlist_id)}


@router.post("/watchlists/{watchlist_id}/rematch")
def rematch_watchlists(
    watchlist_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Re-run matching for all 'new' discovered tenders (e.g. after editing keywords)."""
    wl = (
        db.query(Watchlist)
        .filter(Watchlist.id == watchlist_id, Watchlist.owner_id == user.id)
        .first()
    )
    if not wl:
        raise HTTPException(status_code=404, detail="Watchlist not found")
    items = db.query(DiscoveredTender).filter(DiscoveredTender.status == "new").all()
    matches = dp.match_watchlists(db, items)
    mine = [m for m in matches if str(m.watchlist.id) == str(watchlist_id)]
    return {
        "watchlist_id": str(watchlist_id),
        "scanned": len(items),
        "matched": len(mine),
        "matches": [m.to_dict() for m in mine],
    }


# ---------------------------------------------------------------------------
# Logs
# ---------------------------------------------------------------------------

@router.get("/logs")
def list_logs(
    source_id: uuid.UUID | None = Query(None),
    status: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    q = db.query(DiscoveryLog)
    if source_id:
        q = q.filter(DiscoveryLog.source_id == source_id)
    if status:
        q = q.filter(DiscoveryLog.status == status.upper())
    total = q.count()
    logs = q.order_by(DiscoveryLog.created_at.desc()).offset(offset).limit(limit).all()
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [_log_out(log) for log in logs],
    }


@router.get("/stats")
def discovery_stats(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Summary for the Discovery dashboard card."""
    total_sources = db.query(DiscoverySource).count()
    active_sources = db.query(DiscoverySource).filter(DiscoverySource.is_active == True).count()  # noqa: E712
    error_sources = db.query(DiscoverySource).filter(DiscoverySource.last_status == "ERROR").count()
    by_status = {
        s: db.query(DiscoveredTender).filter(DiscoveredTender.status == s).count()
        for s in sorted(VALID_ITEM_STATUS)
    }
    matched = (
        db.query(DiscoveredTender)
        .filter(DiscoveredTender.matched_watchlist_ids.isnot(None))
        .count()
    )
    return {
        "sources_total": total_sources,
        "sources_active": active_sources,
        "sources_error": error_sources,
        "discovered_by_status": by_status,
        "discovered_matched": matched,
        "watchlists_active": db.query(Watchlist)
        .filter(Watchlist.owner_id == user.id, Watchlist.is_active == True)  # noqa: E712
        .count(),
    }
