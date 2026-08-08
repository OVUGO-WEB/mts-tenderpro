"""
Tests for BYOK — Provider Detection & Secrets Vault

Covers:
  - Key detection from patterns
  - Key masking
  - Secret encryption/decryption
  - API endpoints
"""
from __future__ import annotations

import base64
import os
import uuid
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# Key Detection tests
# ---------------------------------------------------------------------------

class TestKeyDetection:
    def test_detect_openai_key(self):
        from app.core.providers.detect import inspect_key
        # OpenAI keys: "sk-" + 20-39 chars (not 40+ which would be stability)
        result = inspect_key("sk-abcdefghijklmnopqrstuvwxyz1234")
        assert result["provider"] == "openai"
        assert result["confidence"] >= 0.9

    def test_detect_anthropic_key(self):
        from app.core.providers.detect import inspect_key
        result = inspect_key("sk-ant-abcdefghijklmnopqrstuvwxyz1234567890abcd")
        assert result["provider"] == "anthropic"

    def test_detect_groq_key(self):
        from app.core.providers.detect import inspect_key
        result = inspect_key("gsk_abcdefghijklmnopqrstuvwxyz1234567890abcd")
        assert result["provider"] == "groq"

    def test_detect_openrouter_key(self):
        from app.core.providers.detect import inspect_key
        result = inspect_key("sk-or-v1-abcdefghijklmnopqrstuvwxyz1234567890abcd")
        assert result["provider"] == "openrouter"

    def test_detect_google_key(self):
        from app.core.providers.detect import inspect_key
        # Google API keys are 39 chars: "AIza" + 35 alphanumeric
        result = inspect_key("AIzaSyAbcdefghijklmnopqrstuvwxyz1234567")
        assert result["provider"] == "google_ai_studio"

    def test_detect_opaque_key(self):
        from app.core.providers.detect import inspect_key
        # 32-char alphanumeric key that doesn't match any known prefix
        result = inspect_key("xYz1234567890abcdefghijklmnopqr")
        # No known pattern matches — should be unknown
        assert result["provider"] == "unknown"

    def test_unknown_key(self):
        from app.core.providers.detect import inspect_key
        result = inspect_key("not-a-real-key")
        assert result["provider"] == "unknown"
        assert result["confidence"] == 0.0

    def test_empty_key(self):
        from app.core.providers.detect import inspect_key
        result = inspect_key("")
        assert result["provider"] == "unknown"
        assert result["confidence"] == 0.0

    def test_key_is_masked(self):
        from app.core.providers.detect import inspect_key
        result = inspect_key("sk-abcdefghijklmnopqrstuvwxyz1234567890abcd")
        assert "…" in result["masked"] or "*" in result["masked"]
        assert "sk-ab" in result["masked"] or "sk-…" in result["masked"]

    def test_mask_short_key(self):
        from app.core.providers.detect import mask_key
        assert mask_key("short") == "****"

    def test_mask_long_key(self):
        from app.core.providers.detect import mask_key
        masked = mask_key("sk-abcdefghijklmnopqrstuvwxyz1234567890abcd")
        assert masked.startswith("sk-abc")
        assert masked.endswith("abcd")

    def test_provider_needs_base_url(self):
        from app.core.providers.detect import inspect_key
        result = inspect_key("sk-or-v1-abcdefghijklmnopqrstuvwxyz1234567890abcd")
        assert result["needs_base_url"] is False

    def test_unknown_needs_no_base_url(self):
        from app.core.providers.detect import inspect_key
        result = inspect_key("!" * 32)  # Non-alphanumeric, won't match any pattern
        assert result["needs_base_url"] is False  # Unknown provider

    def test_provider_info(self):
        from app.core.providers.detect import get_provider_info
        info = get_provider_info("openai")
        assert "models" in info
        assert info["label"] == "OpenAI"


# ---------------------------------------------------------------------------
# Secrets Vault tests
# ---------------------------------------------------------------------------

class TestSecretsVault:
    def test_seal_unseal_roundtrip(self):
        from app.core.secrets import seal_secret, unseal_secret
        with patch.dict(os.environ, {"MASTER_KEY": base64.b64encode(b"x" * 32).decode()}):
            plaintext = "sk-test-api-key-12345"
            ct, iv, ver = seal_secret(plaintext)
            decrypted = unseal_secret(ct, iv, ver)
            assert decrypted == plaintext

    def test_different_ivs(self):
        from app.core.secrets import seal_secret
        with patch.dict(os.environ, {"MASTER_KEY": base64.b64encode(b"x" * 32).decode()}):
            ct1, iv1, _ = seal_secret("test-key")
            ct2, iv2, _ = seal_secret("test-key")
            # Same plaintext should produce different ciphertext (random IV)
            assert iv1 != iv2
            assert ct1 != ct2

    def test_missing_master_key_raises(self):
        from app.core.secrets import seal_secret
        with patch.dict(os.environ, {"MASTER_KEY": ""}, clear=False):
            if not os.environ.get("MASTER_KEY"):
                with pytest.raises(RuntimeError, match="MASTER_KEY"):
                    seal_secret("test")

    def test_generate_master_key(self):
        from app.core.secrets import generate_master_key
        with patch.dict(os.environ, {"MASTER_KEY": ""}):
            key = generate_master_key()
            assert len(key) > 0
            # Should be base64 decodable
            decoded = base64.b64decode(key)
            assert len(decoded) == 32


# ---------------------------------------------------------------------------
# API integration tests
# ---------------------------------------------------------------------------

class TestProvidersAPI:
    def test_inspect_key_endpoint(self, client, auth_headers, tender_id):
        resp = client.post("/api/v1/providers/inspect-key", json={
            "key": "sk-abcdefghijklmnopqrstuvwxyz1234567890"
        }, headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["provider"] == "openai"

    def test_list_providers_requires_auth(self, client):
        resp = client.get("/api/v1/providers")
        assert resp.status_code == 401

    def test_list_providers(self, client, auth_headers, tender_id):
        resp = client.get("/api/v1/providers", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "providers" in data

    def test_create_provider_requires_auth(self, client):
        resp = client.post("/api/v1/providers", json={
            "name": "Test AI",
            "kind": "openai",
        })
        assert resp.status_code == 401

    def test_create_provider(self, client, auth_headers, tender_id):
        # Need MASTER_KEY for encryption
        with patch.dict(os.environ, {"MASTER_KEY": base64.b64encode(b"x" * 32).decode()}):
            resp = client.post("/api/v1/providers", json={
                "name": "Test OpenAI",
                "kind": "openai",
                "key": "sk-test1234567890abcdefghijklmnopqrstuv",
                "base_url": "https://api.openai.com/v1",
                "model": "gpt-4o",
            }, headers=auth_headers)
            assert resp.status_code == 201
            data = resp.json()
            assert data["name"] == "Test OpenAI"

    def test_prompts_requires_auth(self, client):
        resp = client.get("/api/v1/providers/prompts")
        assert resp.status_code == 401

    def test_list_prompts(self, client, auth_headers, tender_id):
        resp = client.get("/api/v1/providers/prompts", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "prompts" in data
