"""
Observability Router (§55)

Endpoints:
  GET /metrics            — Prometheus-compatible metrics
  GET /metrics/json       — JSON-formatted metrics
  GET /health/detailed    — Extended health check with metrics summary
"""
from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.tender import Tender
from ..services.metrics import metrics
from ..config import settings

router = APIRouter(prefix="/api/v1", tags=["metrics"])


@router.get("/metrics")
def prometheus_metrics() -> Response:
    """Prometheus-compatible metrics endpoint."""
    output = metrics.get_prometheus_metrics()
    return Response(content=output, media_type="text/plain; version=0.0.4; charset=utf-8")


@router.get("/metrics/json")
def json_metrics(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """JSON-formatted metrics for dashboards."""
    # Update business metrics from DB
    tender_count = db.query(Tender).filter(
        Tender.owner_id == user.id, Tender.is_archived == False
    ).count()
    metrics.tenders_total.set(tender_count)

    return {
        "metrics": metrics.get_json_metrics(),
        "system": {
            "app": settings.app_name,
            "env": settings.app_env,
            "currency": settings.currency,
            "timezone": settings.timezone,
        },
    }


@router.get("/health/detailed")
def detailed_health(
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Extended health check with metrics summary."""
    db_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"

    return {
        "status": "ok" if db_status == "ok" else "degraded",
        "database": db_status,
        "metrics": {
            "ocr_success_rate": metrics.ocr_success_rate.get(),
            "ocr_avg_confidence": metrics.ocr_confidence_avg.get(),
            "queue_ocr_pending": metrics.queue_length.get({"queue_type": "ocr"}),
            "ai_evaluations": {
                "bid_decision": metrics.ai_evaluations_total.get({"type": "bid_decision"}),
                "company_match": metrics.ai_evaluations_total.get({"type": "company_match"}),
                "risk": metrics.ai_evaluations_total.get({"type": "risk"}),
            },
        },
        "timestamp": time.time(),
    }
