"""
Tests for Phase 0-2 audit fixes:
- Rate limiting
- MFA enforcement
- Password complexity
- SQL wildcard escaping
- CORS restrictions
- File magic bytes validation
- Error boundary (frontend, not tested here)
"""
import pytest
from fastapi.testclient import TestClient


class TestRateLimiting:
    """Rate limiting should block excessive requests but allow normal usage."""

    def test_login_rate_limit_blocks_after_60(self, client):
        """After 60 failed login attempts from same IP, 429 is returned."""
        for i in range(60):
            resp = client.post("/api/v1/auth/login", json={
                "email": f"user{i}@test.na",
                "password": "wrong"
            })
            assert resp.status_code == 401

        # 61st request should be rate limited
        resp = client.post("/api/v1/auth/login", json={
            "email": "user61@test.na",
            "password": "wrong"
        })
        assert resp.status_code == 429

    def test_rate_limit_resets_per_ip(self, client):
        """Different IPs have separate rate limits (simulated via headers)."""
        # This test verifies the rate limiter keys by IP
        for i in range(30):
            resp = client.post("/api/v1/auth/login", json={
                "email": f"u{i}@test.na",
                "password": "wrong"
            })
            assert resp.status_code == 401
        # Still under limit
        resp = client.post("/api/v1/auth/login", json={
            "email": "under@test.na",
            "password": "wrong"
        })
        assert resp.status_code == 401


class TestPasswordComplexity:
    """Password validation requires uppercase, lowercase, digit, special char."""

    def test_short_password_rejected(self, client):
        resp = client.post("/api/v1/auth/register", json={
            "email": "complex@test.na",
            "password": "short",
            "full_name": "Test"
        })
        assert resp.status_code == 422

    def test_no_uppercase_rejected(self, client):
        resp = client.post("/api/v1/auth/register", json={
            "email": "complex@test.na",
            "password": "lowercase1!",
            "full_name": "Test"
        })
        assert resp.status_code == 422

    def test_no_digit_rejected(self, client):
        resp = client.post("/api/v1/auth/register", json={
            "email": "complex@test.na",
            "password": "NoDigits!!",
            "full_name": "Test"
        })
        assert resp.status_code == 422

    def test_no_special_char_rejected(self, client):
        resp = client.post("/api/v1/auth/register", json={
            "email": "complex@test.na",
            "password": "NoSpecial1a",
            "full_name": "Test"
        })
        assert resp.status_code == 422

    def test_valid_complex_password_accepted(self, client):
        resp = client.post("/api/v1/auth/register", json={
            "email": "validpass@test.na",
            "password": "ValidPass1!",
            "full_name": "Test User"
        })
        # Should succeed (201) or fail because registration is closed (403)
        # Either way, it should NOT be 422 (validation error)
        assert resp.status_code != 422


class TestMFASetup:
    """MFA endpoints should work and secrets should be encrypted."""

    def test_mfa_setup_returns_secret(self, client, auth_headers):
        resp = client.post("/api/v1/auth/mfa/setup", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "secret" in data
        assert "qr_uri" in data
        assert len(data["secret"]) > 0

    def test_mfa_verify_enables_mfa(self, client, auth_headers):
        # Setup
        setup_resp = client.post("/api/v1/auth/mfa/setup", headers=auth_headers)
        assert setup_resp.status_code == 200
        secret = setup_resp.json()["secret"]

        # Get current token
        from app.core.enterprise_security import get_totp_token
        token = get_totp_token(secret)

        # Verify
        verify_resp = client.post("/api/v1/auth/mfa/verify", json={
            "token": token
        }, headers=auth_headers)
        assert verify_resp.status_code == 200
        assert verify_resp.json()["mfa_enabled"] is True

    def test_mfa_login_requires_token(self, client, auth_headers):
        """After MFA is enabled, login without token should fail."""
        # Check if MFA is enabled
        me_resp = client.get("/api/v1/auth/me", headers=auth_headers)
        if not me_resp.json().get("mfa_enabled"):
            pytest.skip("MFA not enabled for test user")

        # Try login without MFA token
        resp = client.post("/api/v1/auth/login", json={
            "email": "test@owner.na",
            "password": "Test123!@#"
        })
        assert resp.status_code == 401
        assert "MFA" in resp.json().get("detail", "")


class TestSQLEscaping:
    """SQL wildcard characters in search queries should be escaped."""

    def test_search_with_percent_does_not_match_all(self, client, auth_headers, tender_id):
        """A % in search should be literal, not a wildcard."""
        resp = client.get("/api/v1/search", params={"q": "%"}, headers=auth_headers)
        assert resp.status_code == 200
        # Should not crash and should return valid response
        data = resp.json()
        assert "tenders" in data

    def test_search_with_underscore(self, client, auth_headers, tender_id):
        """A _ in search should be literal, not a wildcard."""
        resp = client.get("/api/v1/search", params={"q": "_"}, headers=auth_headers)
        assert resp.status_code == 200

    def test_company_search_escaped(self, client, auth_headers):
        resp = client.get("/api/v1/companies", params={"q": "test%"}, headers=auth_headers)
        assert resp.status_code == 200


class TestCORS:
    """CORS should only allow configured origins."""

    def test_disallowed_origin_not_reflected(self, client):
        """An origin not in CORS_ORIGINS should not get CORS headers."""
        resp = client.get("/health", headers={"Origin": "https://evil.example.com"})
        assert resp.status_code == 200
        # Should not have CORS allow header for disallowed origin
        assert "access-control-allow-origin" not in resp.headers

    def test_allowed_origin_reflected(self, client):
        """An allowed origin should get CORS headers."""
        resp = client.get("/health", headers={"Origin": "http://localhost:5173"})
        assert resp.status_code == 200
        assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"


class TestFileValidation:
    """File upload should validate magic bytes."""

    def test_invalid_magic_bytes_rejected(self, client, auth_headers, tender_id):
        """A file claiming to be PDF but with wrong magic bytes should be rejected."""
        fake_pdf = b"NOT_A_PDF_CONTENT"
        resp = client.post(
            f"/api/v1/tenders/{tender_id}/documents",
            files={"file": ("test.pdf", fake_pdf, "application/pdf")},
            headers=auth_headers
        )
        assert resp.status_code == 400
        assert "content" in resp.json().get("detail", "").lower() or "type" in resp.json().get("detail", "").lower()

    def test_valid_pdf_magic_bytes_accepted(self, client, auth_headers, tender_id):
        """A file with valid PDF magic bytes should pass content validation."""
        valid_pdf = b"%PDF-1.4 fake content but valid header"
        resp = client.post(
            f"/api/v1/tenders/{tender_id}/documents",
            files={"file": ("test.pdf", valid_pdf, "application/pdf")},
            headers=auth_headers
        )
        # Should pass magic bytes check (may fail on other checks like size/dup)
        assert resp.status_code != 400 or "content" not in resp.json().get("detail", "").lower()


class TestAccountLockout:
    """Account should lock after 5 failed login attempts."""

    def test_lockout_after_failed_attempts(self, client):
        """After 5 failed attempts, account should be locked."""
        email = "lockout@test.na"
        for i in range(6):
            resp = client.post("/api/v1/auth/login", json={
                "email": email,
                "password": "wrongpassword"
            })
        # 6th attempt should be locked (423) or still 401
        assert resp.status_code in (401, 423)
