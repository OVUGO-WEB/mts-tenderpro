"""
AI Support Concierge Router

Endpoints:
  POST /api/v1/support/messages                      — send message, stream NDJSON response
  GET  /api/v1/support/threads/{thread_id}/messages  — thread history
  POST /api/v1/support/feedback                      — thumbs up/down
  GET  /api/v1/support/health                        — support availability

Streaming contract (NDJSON, one JSON object per line):
  {"type":"delta","text":"..."}
  {"type":"meta","meta":{"confidence":0.85}}
  {"type":"final","sources":[{"title":"...","href":"..."}],"fallback":false}

Auth is optional — anonymous visitors get global-scope articles only (RBAC §57).
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any, Iterator

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..core.security import decode_token
from ..core.support_prompt import SUPPORT_CONFIDENCE_THRESHOLD, SUPPORT_PHONE
from ..database import get_db
from ..models.support import SupportFeedback, SupportMessage, SupportThread
from ..models.user import User
from ..services.support_rag import answer_question, support_health

router = APIRouter(prefix="/api/v1/support", tags=["support"])

_bearer = HTTPBearer(auto_error=False)

_DELTA_CHUNK_WORDS = 8


# ---------------------------------------------------------------------------
# Auth (optional)
# ---------------------------------------------------------------------------

def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User | None:
    """Resolve the caller if a valid token is present; otherwise anonymous."""
    if not credentials:
        return None
    payload = decode_token(credentials.credentials)
    if not payload or "sub" not in payload:
        return None
    try:
        uid = uuid.UUID(payload["sub"])
    except (ValueError, TypeError):
        return None
    user = db.query(User).filter(User.id == uid).first()
    if not user or not user.is_active:
        return None
    return user


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class MessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    thread_id: str | None = None
    company_id: str | None = None


class FeedbackRequest(BaseModel):
    thread_id: str
    message_id: str
    vote: str = Field(pattern="^(up|down)$")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_uuid(value: str | None, field: str) -> uuid.UUID | None:
    if not value:
        return None
    try:
        return uuid.UUID(value)
    except (ValueError, TypeError):
        raise HTTPException(status_code=422, detail=f"Invalid {field}")


def _resolve_company(
    db: Session, user: User | None, requested: uuid.UUID | None
) -> uuid.UUID | None:
    """RBAC: a user may only scope retrieval to a company they own (§57)."""
    if requested is None or user is None:
        return None
    from ..models.company import Company

    owned = (
        db.query(Company)
        .filter(Company.id == requested, Company.owner_id == user.id)
        .first()
    )
    if not owned:
        raise HTTPException(status_code=403, detail="Company not accessible")
    return requested


def _title_from(message: str) -> str:
    clean = " ".join(message.split())
    return clean[:120] if clean else "New conversation"


def _chunk_text(text: str) -> Iterator[str]:
    """Split an answer into delta-sized chunks, preserving whitespace."""
    words = text.split(" ")
    for i in range(0, len(words), _DELTA_CHUNK_WORDS):
        chunk = " ".join(words[i : i + _DELTA_CHUNK_WORDS])
        if i + _DELTA_CHUNK_WORDS < len(words):
            chunk += " "
        if chunk:
            yield chunk


def _serialize_message(m: SupportMessage) -> dict[str, Any]:
    try:
        sources = json.loads(m.sources) if m.sources else []
    except (ValueError, TypeError):
        sources = []
    return {
        "id": str(m.id),
        "thread_id": str(m.thread_id),
        "role": m.role,
        "content": m.content,
        "sources": sources,
        "confidence": m.confidence,
        "fallback": m.fallback,
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/messages")
def send_message(
    payload: MessageRequest,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    """Send a support message and stream the answer as NDJSON."""
    thread_id = _parse_uuid(payload.thread_id, "thread_id")
    company_id = _resolve_company(db, user, _parse_uuid(payload.company_id, "company_id"))

    # Resolve or create thread
    thread: SupportThread | None = None
    if thread_id:
        thread = db.query(SupportThread).filter(SupportThread.id == thread_id).first()
        if not thread:
            raise HTTPException(status_code=404, detail="Thread not found")
        # RBAC: an owned thread may only be continued by its owner
        if thread.user_id and (user is None or thread.user_id != user.id):
            raise HTTPException(status_code=403, detail="Not your thread")

    if thread is None:
        thread = SupportThread(
            user_id=user.id if user else None,
            company_id=company_id,
            title=_title_from(payload.message),
        )
        db.add(thread)
        db.flush()

    if thread.company_id and company_id is None:
        company_id = thread.company_id

    db.add(
        SupportMessage(thread_id=thread.id, role="user", content=payload.message)
    )

    answer, confidence, sources, fallback = answer_question(
        db, payload.message, company_id=company_id
    )

    assistant_msg = SupportMessage(
        thread_id=thread.id,
        role="assistant",
        content=answer,
        sources=json.dumps(sources),
        confidence=confidence,
        fallback=fallback,
    )
    db.add(assistant_msg)
    thread.last_activity_at = datetime.utcnow()
    db.commit()
    db.refresh(assistant_msg)

    thread_id_str = str(thread.id)
    message_id_str = str(assistant_msg.id)

    def stream() -> Iterator[str]:
        for chunk in _chunk_text(answer):
            yield json.dumps({"type": "delta", "text": chunk}) + "\n"
        yield json.dumps(
            {
                "type": "meta",
                "meta": {
                    "confidence": confidence,
                    "thread_id": thread_id_str,
                    "message_id": message_id_str,
                },
            }
        ) + "\n"
        yield json.dumps(
            {
                "type": "final",
                "sources": sources,
                "fallback": fallback,
                "thread_id": thread_id_str,
                "message_id": message_id_str,
                "support_phone": SUPPORT_PHONE if fallback else None,
            }
        ) + "\n"

    return StreamingResponse(
        stream(),
        media_type="application/x-ndjson",
        headers={
            "Cache-Control": "no-cache",
            "X-Thread-Id": thread_id_str,
            "X-Message-Id": message_id_str,
        },
    )


@router.get("/threads/{thread_id}/messages")
def get_thread_messages(
    thread_id: str,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    """Return the full history of a thread."""
    tid = _parse_uuid(thread_id, "thread_id")
    thread = db.query(SupportThread).filter(SupportThread.id == tid).first()
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found")
    if thread.user_id and (user is None or thread.user_id != user.id):
        raise HTTPException(status_code=403, detail="Not your thread")

    messages = (
        db.query(SupportMessage)
        .filter(SupportMessage.thread_id == tid)
        .order_by(SupportMessage.created_at.asc())
        .all()
    )
    return {
        "thread_id": str(thread.id),
        "title": thread.title,
        "created_at": thread.created_at.isoformat() if thread.created_at else None,
        "last_activity_at": thread.last_activity_at.isoformat()
        if thread.last_activity_at
        else None,
        "total": len(messages),
        "messages": [_serialize_message(m) for m in messages],
    }


@router.post("/feedback", status_code=201)
def submit_feedback(
    payload: FeedbackRequest,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
):
    """Record a thumbs up/down on an assistant message."""
    tid = _parse_uuid(payload.thread_id, "thread_id")
    mid = _parse_uuid(payload.message_id, "message_id")

    thread = db.query(SupportThread).filter(SupportThread.id == tid).first()
    if not thread:
        raise HTTPException(status_code=404, detail="Thread not found")
    if thread.user_id and (user is None or thread.user_id != user.id):
        raise HTTPException(status_code=403, detail="Not your thread")

    message = (
        db.query(SupportMessage)
        .filter(SupportMessage.id == mid, SupportMessage.thread_id == tid)
        .first()
    )
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")

    existing = (
        db.query(SupportFeedback)
        .filter(SupportFeedback.message_id == mid)
        .first()
    )
    if existing:
        existing.vote = payload.vote
        db.commit()
        db.refresh(existing)
        return {"id": str(existing.id), "vote": existing.vote, "updated": True}

    fb = SupportFeedback(thread_id=tid, message_id=mid, vote=payload.vote)
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return {"id": str(fb.id), "vote": fb.vote, "updated": False}


@router.get("/health")
def health(db: Session = Depends(get_db)):
    """Support availability — used by the widget to decide whether to render."""
    info = support_health(db)
    info["support_phone"] = SUPPORT_PHONE
    info["confidence_threshold"] = SUPPORT_CONFIDENCE_THRESHOLD
    return info
