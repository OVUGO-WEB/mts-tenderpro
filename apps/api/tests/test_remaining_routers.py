"""
Tests for all remaining untested routers: calendar, dashboard, submission,
versions, notifications, search, OCR, awards, assistant.
"""
import pytest


class TestCalendarRouter:
    def test_list_events_requires_auth(self, client):
        resp = client.get("/api/v1/calendar")
        assert resp.status_code == 401

    def test_list_events(self, client, auth_headers):
        resp = client.get("/api/v1/calendar", headers=auth_headers)
        assert resp.status_code == 200

    def test_create_event(self, client, auth_headers):
        resp = client.post("/api/v1/calendar", json={
            "title": "Test Deadline",
            "event_type": "deadline",
            "start_time": "2026-12-01T10:00:00",
            "end_time": "2026-12-01T11:00:00",
        }, headers=auth_headers)
        assert resp.status_code in (201, 400, 422)

    def test_create_event_with_tender(self, client, auth_headers, tender_id):
        resp = client.post("/api/v1/calendar", json={
            "title": "Tender Deadline",
            "event_type": "deadline",
            "start_time": "2026-12-01T10:00:00",
            "end_time": "2026-12-01T11:00:00",
            "tender_id": tender_id,
        }, headers=auth_headers)
        assert resp.status_code in (201, 400, 422)


class TestDashboardRouter:
    def test_stats_requires_auth(self, client):
        resp = client.get("/api/v1/dashboard/stats")
        assert resp.status_code == 401

    def test_stats_returns_data(self, client, auth_headers):
        resp = client.get("/api/v1/dashboard/stats", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, dict)


class TestSubmissionRouter:
    def test_submission_status_requires_auth(self, client):
        resp = client.get("/api/v1/submission/123/status")
        assert resp.status_code == 401

    def test_submission_status(self, client, auth_headers, tender_id):
        resp = client.get(f"/api/v1/submission/{tender_id}/status", headers=auth_headers)
        assert resp.status_code == 200

    def test_submission_sections(self, client, auth_headers, tender_id):
        resp = client.get(f"/api/v1/submission/{tender_id}/sections", headers=auth_headers)
        assert resp.status_code == 200


class TestVersionsRouter:
    def test_versions_requires_auth(self, client):
        resp = client.get("/api/v1/tenders/123/versions")
        assert resp.status_code == 401

    def test_list_versions(self, client, auth_headers, tender_id):
        resp = client.get(f"/api/v1/tenders/{tender_id}/versions", headers=auth_headers)
        assert resp.status_code == 200
        assert "versions" in resp.json()

    def test_compare_versions_not_found(self, client, auth_headers, tender_id):
        resp = client.post(f"/api/v1/tenders/{tender_id}/versions/compare", json={
            "from_version": 1,
            "to_version": 2,
        }, headers=auth_headers)
        # Should return 404 if versions don't exist
        assert resp.status_code in (404, 200)


class TestNotificationsRouter:
    def test_list_requires_auth(self, client):
        resp = client.get("/api/v1/notifications")
        assert resp.status_code == 401

    def test_list_notifications(self, client, auth_headers):
        resp = client.get("/api/v1/notifications", headers=auth_headers)
        assert resp.status_code == 200
        assert "items" in resp.json()

    def test_mark_read(self, client, auth_headers):
        resp = client.post("/api/v1/notifications/123/read", headers=auth_headers)
        assert resp.status_code in (200, 404)


class TestSearchRouter:
    def test_search_requires_auth(self, client):
        resp = client.get("/api/v1/search", params={"q": "test"})
        assert resp.status_code == 401

    def test_search_min_length(self, client, auth_headers):
        resp = client.get("/api/v1/search", params={"q": "a"}, headers=auth_headers)
        assert resp.status_code == 422

    def test_search_returns_groups(self, client, auth_headers, tender_id):
        resp = client.get("/api/v1/search", params={"q": "test"}, headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "tenders" in data
        assert "boq" in data
        assert "suppliers" in data
        assert "quotes" in data


class TestOCRRouter:
    def test_ocr_requires_auth(self, client):
        resp = client.post("/api/v1/tenders/123/ocr")
        assert resp.status_code == 401

    def test_ocr_triggers(self, client, auth_headers, tender_id):
        resp = client.post(f"/api/v1/tenders/{tender_id}/ocr", headers=auth_headers)
        assert resp.status_code in (200, 201, 400)


class TestAwardsRouter:
    def test_list_requires_auth(self, client):
        resp = client.get("/api/v1/awards")
        assert resp.status_code == 401

    def test_list_awards(self, client, auth_headers):
        resp = client.get("/api/v1/awards", headers=auth_headers)
        assert resp.status_code == 200

    def test_award_tender(self, client, auth_headers, tender_id):
        resp = client.post(f"/api/v1/tenders/{tender_id}/award", json={
            "outcome": "AWARDED",
            "awarded_value": 100000,
            "actual_cost": 85000,
        }, headers=auth_headers)
        assert resp.status_code in (201, 400, 422)


class TestAssistantRouter:
    def test_chat_requires_auth(self, client):
        resp = client.post("/api/v1/assistant/chat", json={"message": "hello"})
        assert resp.status_code == 401

    def test_chat_endpoint(self, client, auth_headers):
        resp = client.post("/api/v1/assistant/chat", json={"message": "What tenders do I have?"}, headers=auth_headers)
        assert resp.status_code in (200, 400)

    def test_intents_endpoint(self, client, auth_headers):
        resp = client.get("/api/v1/assistant/intents", headers=auth_headers)
        assert resp.status_code == 200


class TestDirectoryRouter:
    def test_directory_requires_auth(self, client):
        resp = client.get("/api/v1/directory")
        assert resp.status_code == 401

    def test_directory_list(self, client, auth_headers):
        resp = client.get("/api/v1/directory", headers=auth_headers)
        assert resp.status_code == 200

    def test_directory_categories(self, client, auth_headers):
        resp = client.get("/api/v1/directory/categories", headers=auth_headers)
        assert resp.status_code == 200


class TestProvidersRouter:
    def test_providers_requires_auth(self, client):
        resp = client.get("/api/v1/providers")
        assert resp.status_code == 401

    def test_list_providers(self, client, auth_headers):
        resp = client.get("/api/v1/providers", headers=auth_headers)
        assert resp.status_code == 200


class TestSupportRouter:
    def test_support_requires_auth(self, client):
        resp = client.get("/api/v1/support/articles")
        assert resp.status_code == 401

    def test_list_articles(self, client, auth_headers):
        resp = client.get("/api/v1/support/articles", headers=auth_headers)
        assert resp.status_code == 200


class TestBillingRouter:
    def test_billing_requires_auth(self, client):
        resp = client.get("/api/v1/billing/subscription")
        assert resp.status_code == 401

    def test_subscription_status(self, client, auth_headers):
        resp = client.get("/api/v1/billing/subscription", headers=auth_headers)
        assert resp.status_code == 200

    def test_invoices(self, client, auth_headers):
        resp = client.get("/api/v1/billing/invoices", headers=auth_headers)
        assert resp.status_code == 200


class TestAuditRouter:
    def test_audit_requires_auth(self, client):
        resp = client.get("/api/v1/audit")
        assert resp.status_code == 401

    def test_list_audit(self, client, auth_headers):
        resp = client.get("/api/v1/audit", headers=auth_headers)
        assert resp.status_code == 200
        assert "items" in resp.json()
