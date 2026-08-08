"""
BYOK — Provider Management Router

Endpoints:
  POST /api/v1/providers/inspect-key  — detect provider from key
  GET  /api/v1/providers              — list providers
  POST /api/v1/providers              — create provider
  PUT  /api/v1/providers/{id}         — update provider
  DELETE /api/v1/providers/{id}       — delete provider
  POST /api/v1/providers/{id}/test    — test connectivity
  GET  /api/v1/providers/prompts      — list system prompts
"""
from __future__ import annotations

import base64
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.providers import Secret, AIProvider, AIPrompt
from ..core.providers.detect import inspect_key, mask_key, get_provider_info
from ..core.secrets import seal_secret, unseal_secret
from ..services.audit import log_audit

router = APIRouter(prefix="/api/v1/providers", tags=["providers"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class InspectKeyRequest(BaseModel):
    key: str


class CreateProviderRequest(BaseModel):
    name: str
    kind: str
    key: str | None = None
    base_url: str | None = None
    model: str | None = None
    scope: str = "system"


class UpdateProviderRequest(BaseModel):
    name: str | None = None
    base_url: str | None = None
    model: str | None = None
    is_default: bool | None = None
    is_active: bool | None = None


class CreatePromptRequest(BaseModel):
    name: str
    content: str
    scope: str = "system"
    is_default: bool = False


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.post("/inspect-key")
def inspect_key_route(
    body: InspectKeyRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Detect provider from API key (does NOT store the key)."""
    result = inspect_key(body.key)
    return result


@router.get("")
def list_providers(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """List all configured AI providers (keys are masked)."""
    providers = db.query(AIProvider).order_by(AIProvider.is_default.desc(), AIProvider.created_at.desc()).all()

    return {
        "providers": [
            {
                "id": str(p.id),
                "name": p.name,
                "kind": p.kind,
                "label": get_provider_info(p.kind).get("label", p.kind),
                "base_url": p.base_url,
                "model": p.model,
                "is_default": p.is_default,
                "is_active": p.is_active,
                "has_key": p.secret_id is not None,
                "last_test_result": p.last_test_result,
                "last_test_at": str(p.last_test_at) if p.last_test_at else None,
                "created_at": str(p.created_at),
            }
            for p in providers
        ],
        "count": len(providers),
    }


@router.post("", status_code=201)
def create_provider(
    body: CreateProviderRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Create a new AI provider with encrypted key storage."""
    # Encrypt key if provided
    secret_id = None
    if body.key:
        ct, iv, ver = seal_secret(body.key)
        secret = Secret(
            name=f"{body.kind}:{body.name}",
            scope=body.scope,
            enc_payload=base64.b64encode(ct).decode(),
            iv=base64.b64encode(iv).decode(),
            version=ver,
        )
        db.add(secret)
        db.flush()
        secret_id = secret.id

    # If setting as default, unset other defaults
    if body.kind:
        existing_default = db.query(AIProvider).filter(AIProvider.is_default == True).first()
        is_default = body.key is not None and existing_default is None
    else:
        is_default = False

    provider = AIProvider(
        name=body.name,
        kind=body.kind,
        base_url=body.base_url,
        model=body.model,
        secret_id=secret_id,
        is_default=is_default,
        is_active=True,
    )
    db.add(provider)
    db.commit()
    db.refresh(provider)

    log_audit(
        db, user.id,
        "PROVIDER_CREATED",
        "ai_providers", str(provider.id),
        None, f"{body.kind}:{body.name}",
        request_id=getattr(request.state, "request_id", None),
    )

    return {
        "id": str(provider.id),
        "name": provider.name,
        "kind": provider.kind,
        "is_default": provider.is_default,
        "message": "Provider created successfully",
    }


@router.put("/{provider_id}")
def update_provider(
    provider_id: uuid.UUID,
    body: UpdateProviderRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Update provider configuration."""
    provider = db.query(AIProvider).filter(AIProvider.id == provider_id).first()
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found")

    if body.name is not None:
        provider.name = body.name
    if body.base_url is not None:
        provider.base_url = body.base_url
    if body.model is not None:
        provider.model = body.model
    if body.is_active is not None:
        provider.is_active = body.is_active
    if body.is_default is not None and body.is_default:
        # Unset other defaults
        db.query(AIProvider).filter(AIProvider.is_default == True).update({"is_default": False})
        provider.is_default = True

    db.commit()
    db.refresh(provider)

    log_audit(
        db, user.id,
        "PROVIDER_UPDATED",
        "ai_providers", str(provider.id),
        None, provider.name,
        request_id=getattr(request.state, "request_id", None),
    )

    return {
        "id": str(provider.id),
        "name": provider.name,
        "is_default": provider.is_default,
        "message": "Provider updated",
    }


@router.delete("/{provider_id}")
def delete_provider(
    provider_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Delete provider and its associated secret."""
    provider = db.query(AIProvider).filter(AIProvider.id == provider_id).first()
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found")

    # Delete associated secret
    if provider.secret_id:
        db.query(Secret).filter(Secret.id == provider.secret_id).delete()

    name = provider.name
    db.delete(provider)
    db.commit()

    log_audit(
        db, user.id,
        "PROVIDER_DELETED",
        "ai_providers", str(provider_id),
        name, None,
        request_id=getattr(request.state, "request_id", None),
    )

    return {"message": f"Provider '{name}' deleted"}


@router.post("/{provider_id}/test")
def test_provider(
    provider_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Test provider connectivity (if ALLOW_OUTBOUND_PROVIDER_TESTS=true)."""
    provider = db.query(AIProvider).filter(AIProvider.id == provider_id).first()
    if not provider:
        raise HTTPException(status_code=404, detail="Provider not found")

    allow_tests = os.environ.get("ALLOW_OUTBOUND_PROVIDER_TESTS", "false").lower() == "true"
    if not allow_tests:
        return {
            "status": "skipped",
            "message": "Outbound tests disabled. Set ALLOW_OUTBOUND_PROVIDER_TESTS=true to enable.",
        }

    # Decrypt key
    if not provider.secret_id:
        return {"status": "error", "message": "No API key configured"}

    secret = db.query(Secret).filter(Secret.id == provider.secret_id).first()
    if not secret:
        return {"status": "error", "message": "Secret not found"}

    try:
        ct = base64.b64decode(secret.enc_payload)
        iv = base64.b64decode(secret.iv)
        api_key = unseal_secret(ct, iv, secret.version)
    except Exception as e:
        return {"status": "error", "message": f"Failed to decrypt key: {e}"}

    # Test connectivity based on provider kind
    try:
        if provider.kind == "openai":
            result = _test_openai(api_key, provider.base_url, provider.model)
        elif provider.kind == "anthropic":
            result = _test_anthropic(api_key, provider.base_url)
        elif provider.kind == "groq":
            result = _test_groq(api_key, provider.base_url)
        else:
            result = {"status": "skipped", "message": f"No test available for {provider.kind}"}

        # Update provider test result
        provider.last_test_at = datetime.utcnow()
        provider.last_test_result = result.get("status", "unknown")
        provider.last_test_detail = result.get("message", "")
        db.commit()

        return result

    except Exception as e:
        provider.last_test_result = "error"
        provider.last_test_detail = str(e)
        db.commit()
        return {"status": "error", "message": str(e)}


@router.get("/prompts")
def list_prompts(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """List system prompts."""
    prompts = db.query(AIPrompt).order_by(AIPrompt.is_default.desc()).all()
    return {
        "prompts": [
            {
                "id": str(p.id),
                "name": p.name,
                "scope": p.scope,
                "content": p.content,
                "is_default": p.is_default,
                "created_at": str(p.created_at),
            }
            for p in prompts
        ],
    }


@router.post("/prompts", status_code=201)
def create_prompt(
    body: CreatePromptRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Create a system prompt."""
    if body.is_default:
        db.query(AIPrompt).filter(AIPrompt.is_default == True).update({"is_default": False})

    prompt = AIPrompt(
        name=body.name,
        content=body.content,
        scope=body.scope,
        is_default=body.is_default,
        created_by=user.email,
    )
    db.add(prompt)
    db.commit()
    db.refresh(prompt)

    log_audit(
        db, user.id,
        "PROMPT_CREATED",
        "ai_prompts", str(prompt.id),
        None, body.name,
        request_id=getattr(request.state, "request_id", None),
    )

    return {
        "id": str(prompt.id),
        "name": prompt.name,
        "message": "Prompt created",
    }


# ---------------------------------------------------------------------------
# Provider test helpers
# ---------------------------------------------------------------------------

def _test_openai(api_key: str, base_url: str | None, model: str | None) -> dict[str, Any]:
    """Test OpenAI connectivity."""
    import httpx
    url = (base_url or "https://api.openai.com/v1") + "/models"
    resp = httpx.get(url, headers={"Authorization": f"Bearer {api_key}"}, timeout=10)
    if resp.status_code == 200:
        return {"status": "pass", "message": "Connected to OpenAI successfully"}
    return {"status": "fail", "message": f"HTTP {resp.status_code}: {resp.text[:200]}"}


def _test_anthropic(api_key: str, base_url: str | None) -> dict[str, Any]:
    """Test Anthropic connectivity."""
    import httpx
    url = (base_url or "https://api.anthropic.com") + "/v1/messages"
    resp = httpx.post(
        url,
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={"model": "claude-3-haiku-20240307", "max_tokens": 1, "messages": [{"role": "user", "content": "hi"}]},
        timeout=10,
    )
    if resp.status_code in (200, 400):  # 400 means auth worked but request was bad
        return {"status": "pass", "message": "Connected to Anthropic successfully"}
    return {"status": "fail", "message": f"HTTP {resp.status_code}: {resp.text[:200]}"}


def _test_groq(api_key: str, base_url: str | None) -> dict[str, Any]:
    """Test Groq connectivity."""
    import httpx
    url = (base_url or "https://api.groq.com/openai/v1") + "/models"
    resp = httpx.get(url, headers={"Authorization": f"Bearer {api_key}"}, timeout=10)
    if resp.status_code == 200:
        return {"status": "pass", "message": "Connected to Groq successfully"}
    return {"status": "fail", "message": f"HTTP {resp.status_code}: {resp.text[:200]}"}


import os
from datetime import datetime
