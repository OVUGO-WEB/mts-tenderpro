"""
AI Tender Assistant Router (§42, §43)

Endpoints:
  POST /api/v1/assistant/ask                    — ask a question (evidence-grounded)
  GET  /api/v1/assistant/suggestions/{tender_id} — context-aware suggested questions
  GET  /api/v1/assistant/context/{tender_id}     — current tender context summary
  GET  /api/v1/assistant/provider                — resolved provider (no keys exposed)
  GET  /api/v1/assistant/capabilities            — knowledge base + intents

Legacy aliases (kept for the existing web client):
  POST /api/v1/ai/ask
  GET  /api/v1/ai/capabilities
"""
from __future__ import annotations

import uuid
from typing import Any

import json
import asyncio
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..services.ai_assistant import (
    CONFIDENCE_THRESHOLD,
    INTENTS,
    NAMIBIA_REQUIREMENTS,
    SUPPORT_PHONE,
    TENDER_LIFECYCLE,
    ask_assistant,
    gather_portfolio_context,
    gather_tender_context,
    generate_suggestions,
    get_tender,
    provider_status,
)
from ..services.metrics import metrics, timed

router = APIRouter(prefix="/api/v1/assistant", tags=["ai-assistant"])
legacy_router = APIRouter(prefix="/api/v1/ai", tags=["ai-assistant"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class AskRequest(BaseModel):
    question: str = Field(default="", max_length=4000)
    tender_id: str | None = None
    use_llm: bool = True


# ---------------------------------------------------------------------------
# Core handlers
# ---------------------------------------------------------------------------

def _ask(body: AskRequest, db: Session, user: User) -> dict[str, Any]:
    with timed("assistant"):
        result = ask_assistant(
            db=db,
            user=user,
            tender_id=body.tender_id,
            question=body.question,
            use_llm=body.use_llm,
        )
    try:
        metrics.ai_evaluations_total.inc({"type": "assistant"})
    except Exception:
        pass
    return result


@router.post("/ask")
def ask(
    body: AskRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Answer a question from structured DB evidence. Never invents facts."""
    return _ask(body, db, user)


class ChatRequest(BaseModel):
    message: str = Field(default="", max_length=4000)
    tender_id: str | None = None


@router.post("/chat")
async def chat(
    body: ChatRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Streaming chat endpoint (SSE) for the ChatWidget."""
    question = body.message.strip()
    if not question:
        async def empty_stream():
            err = json.dumps({"error": "Empty message"}) + "\n"
            yield err.encode()
        return StreamingResponse(empty_stream(), media_type="application/x-ndjson")

    async def event_stream():
        try:
            yield json.dumps({"type": "start"}) + "\n"
            await asyncio.sleep(0.05)
            result = ask_assistant(
                db=db,
                user=user,
                tender_id=body.tender_id,
                question=question,
                use_llm=True,
            )
            answer_text = result.get("answer", "")
            if result.get("provider", "").endswith("rate_limited→deterministic"):
                yield json.dumps({"type": "warning", "message": "AI rate-limited — showing structured data. Add OpenAI billing."}) + "\n"
            words = answer_text.split()
            for i, word in enumerate(words):
                chunk = json.dumps({"type": "delta", "delta": word + " "}) + "\n"
                yield chunk.encode()
                await asyncio.sleep(0.01)
            yield json.dumps({
                "type": "done",
                "citations": result.get("citations", []),
                "confidence": result.get("confidence"),
                "classification": result.get("classification", "VERIFIED"),
                "provider": result.get("provider"),
                "intent": result.get("intent"),
            }) + "\n"
        except Exception as e:
            yield json.dumps({"type": "error", "message": str(e)}) + "\n"

    return StreamingResponse(event_stream(), media_type="application/x-ndjson")


@router.get("/suggestions/{tender_id}")
def suggestions(
    tender_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Context-aware suggested questions for a tender (or the portfolio)."""
    if tender_id in ("none", "all", "portfolio"):
        context = gather_portfolio_context(db, user.id)
        return {
            "tender_id": None,
            "scope": "portfolio",
            "suggestions": generate_suggestions(context),
        }

    tender = get_tender(db, tender_id, user.id)
    if tender is None:
        raise HTTPException(status_code=404, detail="Tender not found")
    context = gather_tender_context(db, tender)
    return {
        "tender_id": str(tender.id),
        "scope": "tender",
        "suggestions": generate_suggestions(context),
    }


@router.get("/context/{tender_id}")
def context(
    tender_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Full structured context summary used to ground every answer."""
    if tender_id in ("none", "all", "portfolio"):
        ctx = gather_portfolio_context(db, user.id)
        ctx["scope"] = "portfolio"
        return ctx

    tender = get_tender(db, tender_id, user.id)
    if tender is None:
        raise HTTPException(status_code=404, detail="Tender not found")
    ctx = gather_tender_context(db, tender)
    ctx["scope"] = "tender"
    return ctx


@router.get("/provider")
def provider(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Resolved AI provider — BYOK → OPENAI_API_KEY → free tier → none. Keys never returned."""
    return provider_status(db)


@router.get("/capabilities")
def capabilities(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    return {
        "intents": INTENTS,
        "classifications": ["VERIFIED", "INFERRED", "ESTIMATED", "UNKNOWN", "REQUIRES_REVIEW"],
        "lifecycle": TENDER_LIFECYCLE,
        "namibia_requirements": NAMIBIA_REQUIREMENTS,
        "confidence_threshold": CONFIDENCE_THRESHOLD,
        "support_phone": SUPPORT_PHONE,
        "evidence_model": "Field/Value/Confidence/Document/Page/Section per §11",
        "provider": provider_status(db),
        "rule": (
            "Never invent tender requirements, prices, supplier quotes, legal or company info (§43). "
            "If it cannot be verified → UNKNOWN — HUMAN VERIFICATION REQUIRED."
        ),
    }


# ---------------------------------------------------------------------------
# Legacy aliases (/api/v1/ai/*) — used by the existing web Assistant page
# ---------------------------------------------------------------------------

@legacy_router.post("/ask")
def legacy_ask(
    body: AskRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    result = _ask(body, db, user)
    # Legacy clients read `evidence`; keep it aliased to citations.
    result["evidence"] = result["citations"]
    return result


@legacy_router.get("/capabilities")
def legacy_capabilities(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    return capabilities(db=db, user=user)
