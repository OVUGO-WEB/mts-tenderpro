from sqlalchemy.orm import Session
from ..models.audit import AuditLog
import uuid
import json

def log_audit(db: Session, user_id: uuid.UUID | None, action: str, entity_type: str | None = None, entity_id: str | None = None, previous_value: str | None = None, new_value: str | None = None, source: str | None = None, ai_origin: str = "HUMAN", request_id: str | None = None):
    entry = AuditLog(
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        previous_value=previous_value,
        new_value=new_value,
        source=source,
        ai_origin=ai_origin,
        request_id=request_id,
    )
    db.add(entry)
    db.commit()
    return entry
