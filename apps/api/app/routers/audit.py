from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.audit import AuditLog

router = APIRouter(prefix="/api/v1/audit", tags=["audit"])

@router.get("")
def list_audit(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    limit: int = Query(50, le=200),
    offset: int = 0,
    entity_type: str | None = Query(None),
    ai_origin: str | None = Query(None),
    q: str | None = Query(None),
):
    query = db.query(AuditLog)

    if entity_type:
        query = query.filter(AuditLog.entity_type == entity_type)
    if ai_origin:
        query = query.filter(AuditLog.ai_origin == ai_origin)
    if q:
        search = f"%{q}%"
        query = query.filter(
            (AuditLog.action.ilike(search)) |
            (AuditLog.entity_type.ilike(search)) |
            (AuditLog.new_value.ilike(search)) |
            (AuditLog.source.ilike(search))
        )

    total = query.count()
    items = query.order_by(AuditLog.created_at.desc()).offset(offset).limit(limit).all()

    return {
        "items": [
            {
                "id": str(a.id),
                "user_id": str(a.user_id) if a.user_id else None,
                "action": a.action,
                "entity_type": a.entity_type,
                "entity_id": a.entity_id,
                "previous_value": a.previous_value,
                "new_value": a.new_value,
                "source": a.source,
                "ai_origin": a.ai_origin,
                "request_id": a.request_id,
                "created_at": a.created_at,
            }
            for a in items
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }
