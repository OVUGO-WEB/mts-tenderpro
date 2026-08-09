"""
Notification Service
Creates in-app notifications using the existing Notification model.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from ..models.award import Notification
from ..models.user import User

logger = logging.getLogger("notifications")


def create_notification(
    db: Session,
    user_id: UUID,
    kind: str,
    title: str,
    body: str | None = None,
    link: str | None = None,
    priority: str = "normal",
    source: str = "system",
    source_id: str | None = None,
) -> Notification:
    """Create an in-app notification."""
    notif = Notification(
        owner_id=user_id,
        type=kind,
        title=title,
        message=body,
        is_read=False,
        channel="in_app",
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
    created = 0

    for match in matches:
        score = match.get("score", 0)
        if score < 0.5:
            continue

        title = match.get("title", "Unknown tender")
        reasons = match.get("reasons", [])
        reason_text = ", ".join(reasons[:3]) if reasons else "Profile match"

        if score >= 0.85:
            prefix = "HIGH MATCH"
        elif score >= 0.7:
            prefix = "Strong match"
        else:
            prefix = "Match"

        notif = Notification(
            owner_id=user_id,
            type="discovery_match",
            title=f"{prefix}: {title[:80]}",
            message=f"{prefix} ({score:.0%}): {title}\nWhy: {reason_text}\nSource: {match.get('source_name', 'Unknown')}",
            is_read=False,
            channel="in_app",
        )
        db.add(notif)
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
    """List notifications for a user with pagination."""
    query = db.query(Notification).filter(Notification.owner_id == user_id)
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
    """Mark a notification as read."""
    notif = (
        db.query(Notification)
        .filter(Notification.id == notification_id, Notification.owner_id == user_id)
        .first()
    )
    if notif is None:
        return False
    notif.is_read = True
    db.commit()
    return True


def mark_all_as_read(db: Session, user_id: UUID) -> int:
    """Mark all notifications as read for a user."""
    result = (
        db.query(Notification)
        .filter(Notification.owner_id == user_id, Notification.is_read == False)  # noqa: E712
        .update({"is_read": True})
    )
    db.commit()
    return result


def get_unread_count(db: Session, user_id: UUID) -> int:
    """Get the number of unread notifications for a user."""
    return (
        db.query(Notification)
        .filter(Notification.owner_id == user_id, Notification.is_read == False)  # noqa: E712
        .count()
    )
