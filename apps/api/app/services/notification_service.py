"""
Notification Service
Creates in-app notifications and manages notification preferences.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from ..models.notification import Notification, NotificationPreference

logger = logging.getLogger("notifications")


def get_or_create_preferences(db: Session, user_id: UUID) -> NotificationPreference:
    """Get or create notification preferences for a user."""
    pref = db.query(NotificationPreference).filter(
        NotificationPreference.user_id == user_id
    ).first()
    if pref is None:
        pref = NotificationPreference(user_id=user_id)
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


def create_notification(
    db: Session,
    user_id: UUID,
    kind: str,
    title: str,
    body: str | None = None,
    link: str | None = None,
    payload: dict[str, Any] | None = None,
    priority: str = "normal",
    source: str = "system",
    source_id: str | None = None,
) -> Notification:
    """Create an in-app notification."""
    notif = Notification(
        user_id=user_id,
        kind=kind,
        title=title,
        body=body,
        link=link,
        payload_json=json.dumps(payload) if payload else None,
        priority=priority,
        source=source,
        source_id=source_id,
    )
    db.add(notif)
    db.commit()
    db.refresh(notif)
    return notif


def create_discovery_notifications(
    db: Session,
    user_id: UUID,
    matches: list[dict[str, Any]],
) -> int:
    """
    Create notifications for high-match discovered tenders.
    Returns the number of notifications created.
    """
    pref = get_or_create_preferences(db, user_id)
    if not pref.discovery_enabled:
        return 0

    min_score = pref.discovery_min_score or 0.6
    created = 0

    for match in matches:
        score = match.get("score", 0)
        if score < min_score:
            continue

        title = match.get("title", "Unknown tender")
        reasons = match.get("reasons", [])
        reason_text = ", ".join(reasons[:3]) if reasons else "Profile match"

        if score >= 0.85:
            priority = "urgent"
            prefix = "🔥 HIGH MATCH"
        elif score >= 0.7:
            priority = "high"
            prefix = "⚡ Strong match"
        else:
            priority = "normal"
            prefix = "📋 Match"

        body = (
            f"{prefix} ({score:.0%}): {title}\n"
            f"Why: {reason_text}\n"
            f"Source: {match.get('source_name', 'Unknown')}"
        )

        notif = create_notification(
            db=db,
            user_id=user_id,
            kind="discovery_match",
            title=f"{prefix}: {title[:80]}",
            body=body,
            link=f"/discovery?highlight={match.get('tender_id', '')}",
            payload={
                "tender_id": match.get("tender_id"),
                "score": score,
                "source_name": match.get("source_name"),
                "reasons": reasons,
            },
            priority=priority,
            source="discovery",
            source_id=match.get("tender_id"),
        )
        created += 1

    db.commit()
    logger.info(f"Created {created} discovery notifications for user {user_id}")
    return created


def list_notifications(
    db: Session,
    user_id: UUID,
    unread_only: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Notification], int]:
    """List notifications for a user with pagination. Returns (items, total)."""
    query = db.query(Notification).filter(Notification.user_id == user_id)
    if unread_only:
        query = query.filter(Notification.is_read == False)  # noqa: E712
    total = query.count()
    items = (
        query.order_by(Notification.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return items, total


def mark_as_read(db: Session, notification_id: UUID, user_id: UUID) -> bool:
    """Mark a notification as read. Returns True if found and updated."""
    notif = (
        db.query(Notification)
        .filter(Notification.id == notification_id, Notification.user_id == user_id)
        .first()
    )
    if notif is None:
        return False
    notif.is_read = True
    notif.read_at = datetime.now(timezone.utc)
    db.commit()
    return True


def mark_all_as_read(db: Session, user_id: UUID) -> int:
    """Mark all notifications as read for a user. Returns count updated."""
    result = (
        db.query(Notification)
        .filter(Notification.user_id == user_id, Notification.is_read == False)  # noqa: E712
        .update({"is_read": True, "read_at": datetime.now(timezone.utc)})
    )
    db.commit()
    return result


def get_unread_count(db: Session, user_id: UUID) -> int:
    """Get the number of unread notifications for a user."""
    return (
        db.query(Notification)
        .filter(Notification.user_id == user_id, Notification.is_read == False)  # noqa: E712
        .count()
    )
