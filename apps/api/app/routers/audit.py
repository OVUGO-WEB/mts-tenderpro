from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.audit import AuditLog

router = APIRouter(prefix="/api/v1/audit", tags=["audit"])

@router.get("")
def list_audit(db: Session = Depends(get_db), user: User = Depends(get_current_user), limit: int = Query(50, le=200), offset: int = 0):
    q = db.query(AuditLog).order_by(AuditLog.created_at.desc()).offset(offset).limit(limit)
    items = q.all()
    total = db.query(AuditLog).count()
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
