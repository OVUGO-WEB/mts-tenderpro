from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import text
from ..database import get_db
from ..config import settings
import redis

router = APIRouter()

@router.get("/health")
def health():
    return {"status": "ok", "app": settings.app_name, "env": settings.app_env, "currency": settings.currency, "timezone": settings.timezone, "ai_provider": f"{settings.ai_provider} ({'DEVELOPMENT PROVIDER' if settings.ai_provider=='mock' else 'configured'})"}

@router.get("/ready")
def ready(db: Session = Depends(get_db)):
    checks = {}
    # DB
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as e:
        checks["database"] = f"error: {str(e)[:200]}"
    # Redis
    try:
        r = redis.from_url(settings.redis_url, socket_connect_timeout=2)
        r.ping()
        checks["redis"] = "ok"
    except Exception as e:
        checks["redis"] = f"error: {str(e)[:200]}"
    # Storage
    try:
        from pathlib import Path
        p = Path(settings.storage_local_path)
        p.mkdir(parents=True, exist_ok=True)
        checks["storage"] = "ok"
    except Exception as e:
        checks["storage"] = f"error: {str(e)[:200]}"
    all_ok = all(v=="ok" for v in checks.values())
    return {"ready": all_ok, "checks": checks}
