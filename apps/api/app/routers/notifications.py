"""
Notification Router
Endpoints for fetching and managing in-app notifications.
"""
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from ..dependencies import get_current_user
from ..models.notification import NotificationPreference
from ..models.user import User
from ..services import notification_service as ns
from ..database import get_db
from sqlalchemy.orm import Session

router = APIRouter(prefix="/api/v1/notifications", tags=["notifications"])


@router.get("")
def list_notifications(
    unread_only: bool = Query(False),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    items, total = ns.list_notifications(db, user.id, unread_only, limit, offset)
    return {
        "items": [
            {
                "id": str(n.id),
                "kind": n.kind,
                "title": n.title,
                "body": n.body,
                "link": n.link,
                "priority": n.priority,
                "is_read": n.is_read,
                "source": n.source,
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in items
        ],
        "total": total,
        "unread_count": ns.get_unread_count(db, user.id),
    }


@router.get("/unread-count")
def unread_count(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return {"unread_count": ns.get_unread_count(db, user.id)}


@router.post("/{notification_id}/read")
def mark_read(
    notification_id: UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ok = ns.mark_as_read(db, notification_id, user.id)
    if not ok:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Notification not found")
    return {"status": "ok"}


@router.post("/read-all")
def mark_all_read(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    count = ns.mark_all_as_read(db, user.id)
    return {"status": "ok", "updated": count}


@router.get("/preferences")
def get_preferences(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    pref = ns.get_or_create_preferences(db, user.id)
    return {
        "discovery_enabled": pref.discovery_enabled,
        "discovery_min_score": float(pref.discovery_min_score or 0.6),
        "discovery_instant": pref.discovery_instant,
        "compliance_enabled": pref.compliance_enabled,
        "deadline_enabled": pref.deadline_enabled,
        "digest_enabled": pref.digest_enabled,
        "digest_frequency": pref.digest_frequency,
    }


@router.put("/preferences")
def update_preferences(
    payload: dict,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    pref = ns.get_or_create_preferences(db, user.id)
    for field in [
        "discovery_enabled", "discovery_min_score", "discovery_instant",
        "compliance_enabled", "deadline_enabled", "digest_enabled", "digest_frequency",
    ]:
        if field in payload:
            setattr(pref, field, payload[field])
    db.commit()
    db.refresh(pref)
    return {"status": "ok"}
