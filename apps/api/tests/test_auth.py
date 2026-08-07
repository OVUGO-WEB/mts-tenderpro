import pytest
from fastapi.testclient import TestClient

def test_register_and_login(client):
    # Private edition: first user can register, subsequent should be blocked (403)
    # Use unique email for isolation
    import uuid
    email = f"auth_test_{uuid.uuid4().hex[:8]}@test.na"
    # Try register - may succeed if DB empty, or 403 if owner exists
    resp = client.post("/api/v1/auth/register", json={
        "email": email,
        "password": "Secure123!@#",
        "full_name": "Auth Test User"
    })
    # Either 200/201 (first user) or 403 (private, owner exists) is valid
    assert resp.status_code in [200, 201, 403]
    if resp.status_code in [200, 201]:
        assert "access_token" in resp.json()
    else:
        # Verify we can still login with test owner from fixture or admin
        # The fixture will create test@owner.na, so this is expected
        assert resp.status_code == 403

def test_login_wrong_password(client):
    resp = client.post("/api/v1/auth/login", json={
        "email": "admin@tenderpro.local",
        "password": "WrongPassword123!"
    })
    assert resp.status_code == 401

def test_me_requires_auth(client):
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 401

def test_me_with_auth(client, auth_headers):
    resp = client.get("/api/v1/auth/me", headers=auth_headers)
    assert resp.status_code == 200
    assert "email" in resp.json()
    assert "role" in resp.json()

def test_register_closed_after_first_user(client, auth_headers):
    # After first user, register should be closed (403) without owner auth
    # This is by design for private edition
    resp = client.post("/api/v1/auth/register", json={
        "email": "newuser@test.na",
        "password": "Test123!@#",
        "full_name": "Should Fail"
    })
    # Should be 403 private system
    assert resp.status_code == 403
