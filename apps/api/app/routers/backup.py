"""
Backup & Recovery Router (§46)

Endpoints:
  POST /api/v1/backups              — create a backup
  GET  /api/v1/backups              — list backups
  POST /api/v1/backups/verify       — verify a backup
  POST /api/v1/backups/cleanup      — remove old backups
  GET  /api/v1/backups/status       — backup system status
"""
from __future__ import annotations

import os
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..services.backup import backup_manager, BackupManager
from ..services.audit import log_audit

router = APIRouter(prefix="/api/v1", tags=["backups"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class BackupCreateRequest(BaseModel):
    backup_type: str = "full"  # full, db, storage


class BackupVerifyRequest(BaseModel):
    filename: str


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/backups")
def create_backup(
    payload: BackupCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Create a new backup."""
    result = backup_manager.create_backup(payload.backup_type)

    log_audit(
        db, user.id,
        "BACKUP_CREATED",
        "backups", result.backup.filename if result.backup else None,
        None, result.message,
        request_id=getattr(request.state, "request_id", None),
    )

    return result.to_dict()


@router.get("/backups")
def list_backups(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """List all available backups."""
    backups = backup_manager.list_backups()
    return {
        "backups": [b.to_dict() for b in backups],
        "count": len(backups),
        "backup_dir": str(backup_manager.backup_dir),
        "retention_days": backup_manager.retention_days,
        "db_type": backup_manager._db_type(),
    }


@router.post("/backups/verify")
def verify_backup(
    payload: BackupVerifyRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Verify a backup file's integrity."""
    result = backup_manager.verify_backup(payload.filename)

    log_audit(
        db, user.id,
        "BACKUP_VERIFIED",
        "backups", payload.filename,
        None, result.message,
        request_id=getattr(request.state, "request_id", None),
    )

    return result.to_dict()


@router.post("/backups/cleanup")
def cleanup_backups(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Remove backups older than retention period."""
    count = backup_manager.cleanup_old_backups()

    log_audit(
        db, user.id,
        "BACKUP_CLEANUP",
        "backups", None,
        None, f"{count} old backups removed",
        request_id=getattr(request.state, "request_id", None),
    )

    return {
        "removed": count,
        "message": f"{count} old backup(s) removed",
    }


@router.get("/backups/status")
def backup_status(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Get backup system status."""
    backups = backup_manager.list_backups()

    latest = backups[0].to_dict() if backups else None

    return {
        "status": "ok",
        "db_type": backup_manager._db_type(),
        "backup_dir": str(backup_manager.backup_dir),
        "backup_dir_exists": backup_manager.backup_dir.exists(),
        "total_backups": len(backups),
        "retention_days": backup_manager.retention_days,
        "encryption_enabled": bool(backup_manager.encryption_key),
        "latest_backup": latest,
        "rule": "Automated backups required for production. Verify regularly.",
    }
