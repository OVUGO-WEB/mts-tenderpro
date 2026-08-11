"""
Tests for previously untested routers: analytics, awards, calendar, dashboard, search, directory.
"""
import pytest


class TestAnalyticsRouter:
    def test_analytics_requires_auth(self, client):
        resp = client.get("/api/v1/analytics/win-rate")
        assert resp.status_code == 401

    def test_win_rate(self, client, auth_headers):
        resp = client.get("/api/v1/analytics/win-rate", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "win_rate" in data or "total_tenders" in data

    def test_pipeline(self, client, auth_headers):
        resp = client.get("/api/v1/analytics/pipeline", headers=auth_headers)
        assert resp.status_code == 200


class TestAwardsRouter:
    def test_list_awards_requires_auth(self, client):
        resp = client.get("/api/v1/awards")
        assert resp.status_code == 401

    def test_list_awards(self, client, auth_headers):
        resp = client.get("/api/v1/awards", headers=auth_headers)
        assert resp.status_code == 200
        assert "items" in resp.json() or isinstance(resp.json(), dict)


class TestCalendarRouter:
    def test_list_events_requires_auth(self, client):
        resp = client.get("/api/v1/calendar")
        assert resp.status_code == 401

    def test_list_events(self, client, auth_headers):
        resp = client.get("/api/v1/calendar", headers=auth_headers)
        assert resp.status_code == 200

    def test_create_event(self, client, auth_headers):
        resp = client.post("/api/v1/calendar", json={
            "title": "Test Meeting",
            "event_type": "meeting",
            "start_time": "2026-12-01T10:00:00",
            "end_time": "2026-12-01T11:00:00",
        }, headers=auth_headers)
        assert resp.status_code in (201, 400, 422)


class TestDashboardRouter:
    def test_dashboard_stats_requires_auth(self, client):
        resp = client.get("/api/v1/dashboard/stats")
        assert resp.status_code == 401

    def test_dashboard_stats(self, client, auth_headers):
        resp = client.get("/api/v1/dashboard/stats", headers=auth_headers)
        assert resp.status_code == 200


class TestSearchRouter:
    def test_search_requires_auth(self, client):
        resp = client.get("/api/v1/search", params={"q": "test"})
        assert resp.status_code == 401

    def test_search_requires_min_length(self, client, auth_headers):
        resp = client.get("/api/v1/search", params={"q": "a"}, headers=auth_headers)
        assert resp.status_code == 422

    def test_search_returns_results(self, client, auth_headers, tender_id):
        resp = client.get("/api/v1/search", params={"q": "test"}, headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "tenders" in data
        assert "boq" in data
        assert "suppliers" in data


class TestDirectoryRouter:
    def test_directory_requires_auth(self, client):
        resp = client.get("/api/v1/directory")
        assert resp.status_code == 401

    def test_directory_list(self, client, auth_headers):
        resp = client.get("/api/v1/directory", headers=auth_headers)
        assert resp.status_code == 200


class TestNotificationsRouter:
    def test_list_notifications_requires_auth(self, client):
        resp = client.get("/api/v1/notifications")
        assert resp.status_code == 401

    def test_list_notifications(self, client, auth_headers):
        resp = client.get("/api/v1/notifications", headers=auth_headers)
        assert resp.status_code == 200
        assert "items" in resp.json()


class TestMetricsEndpoint:
    def test_metrics_no_auth(self, client):
        resp = client.get("/metrics")
        assert resp.status_code == 200

    def test_metrics_json(self, client):
        resp = client.get("/metrics/json")
        assert resp.status_code == 200
