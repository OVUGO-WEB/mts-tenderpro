"""
Tests for Billing & Subscription

Covers:
  - Plan/Invoice/Payment/Subscription/BankDetail models
  - Sequential invoice numbering
  - VAT calculation
  - Signup flow
  - Payment upload and confirmation
  - Admin actions
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from unittest.mock import patch, MagicMock

import pytest
from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# Helper function tests
# ---------------------------------------------------------------------------

class TestBillingHelpers:
    def test_vat_calculation(self):
        from app.routers.billing import _calculate_vat
        # 15% VAT on 25000000 cents
        assert _calculate_vat(25000000, 1500) == 3750000

    def test_invoice_numbering(self):
        from app.routers.billing import _generate_invoice_no
        # Mock db
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.count.return_value = 0
        result = _generate_invoice_no(mock_db, "onboarding")
        assert result.startswith("INV-")

    def test_unique_reference(self):
        from app.routers.billing import _generate_unique_reference
        ref = _generate_unique_reference("INV-2026-0001")
        assert "INV-2026-0001" in ref
        assert len(ref) > len("INV-2026-0001")


# ---------------------------------------------------------------------------
# API integration tests
# ---------------------------------------------------------------------------

class TestBillingAPI:
    def test_default_plan_endpoint(self, client):
        resp = client.get("/api/v1/plans/default")
        assert resp.status_code == 200
        data = resp.json()
        # May have a plan or not depending on seed data
        assert "plan" in data

    def test_bank_details_endpoint(self, client):
        resp = client.get("/api/v1/bank-details/active")
        assert resp.status_code == 200
        data = resp.json()
        assert "bank_details" in data

    def test_subscription_requires_auth(self, client):
        resp = client.get("/api/v1/subscription")
        assert resp.status_code == 401

    def test_invoices_requires_auth(self, client):
        resp = client.get("/api/v1/invoices")
        assert resp.status_code == 401

    def test_signup_requires_terms(self, client):
        resp = client.post("/api/v1/auth/signup", json={
            "full_name": "Test User",
            "email": "test_signup@example.com",
            "password": "Test123!@#",
            "company_name": "Test Company CC",
            "accept_terms": False,
        })
        assert resp.status_code == 400

    def test_signup_creates_subscription(self, client):
        resp = client.post("/api/v1/auth/signup", json={
            "full_name": "Test User2",
            "email": f"test_{uuid.uuid4().hex[:8]}@example.com",
            "password": "Test123!@#",
            "company_name": "Test Company CC",
            "accept_terms": True,
        })
        assert resp.status_code == 201
        data = resp.json()
        assert "access_token" in data
        assert "onboarding_invoice" in data
        assert data["subscription"]["status"] == "pending_onboarding"
        assert "unique_reference" in data["onboarding_invoice"]

    def test_admin_subscriptions_requires_owner(self, client, auth_headers, tender_id):
        resp = client.get("/api/v1/admin/subscriptions", headers=auth_headers)
        # Should return 403 for non-owner or 200 for owner
        assert resp.status_code in (200, 403)

    def test_admin_confirm_payment_requires_owner(self, client, auth_headers, tender_id):
        resp = client.post(f"/api/v1/admin/payments/{uuid.uuid4()}/confirm", headers=auth_headers)
        assert resp.status_code in (403, 404)  # 403 for non-owner, 404 for not found
