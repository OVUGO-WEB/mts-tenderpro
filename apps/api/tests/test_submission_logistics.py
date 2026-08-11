"""
Tests for submission builder, logistics, and versions routers.
"""
import pytest


class TestSubmissionRouter:
    def test_submission_status_requires_auth(self, client):
        resp = client.get("/api/v1/submission/123/status")
        assert resp.status_code == 401

    def test_submission_sections(self, client, auth_headers, tender_id):
        resp = client.get(f"/api/v1/submission/{tender_id}/status", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "sections" in data or "status" in data


class TestLogisticsRouter:
    def test_logistics_routes_requires_auth(self, client):
        resp = client.get("/api/v1/logistics/routes")
        assert resp.status_code == 401

    def test_list_routes(self, client, auth_headers):
        resp = client.get("/api/v1/logistics/routes", headers=auth_headers)
        assert resp.status_code == 200
        assert "items" in resp.json()

    def test_create_route(self, client, auth_headers):
        resp = client.post("/api/v1/logistics/routes", json={
            "name": "Windhoek to Swakopmund",
            "origin": "Windhoek",
            "destination": "Swakopmund",
            "distance_km": 350,
            "transport_mode": "road",
        }, headers=auth_headers)
        assert resp.status_code in (201, 400)

    def test_fuel_calculate(self, client, auth_headers):
        resp = client.post("/api/v1/logistics/fuel/calculate", json={
            "distance_one_way_km": 750,
            "consumption_l_per_100km": 12,
            "fuel_price_per_litre": 22.50,
        }, headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "total_fuel_cost" in data or "cost" in data

    def test_currency_rates(self, client, auth_headers):
        resp = client.get("/api/v1/logistics/currency/rates", headers=auth_headers)
        assert resp.status_code == 200

    def test_seed_currency_rates(self, client, auth_headers):
        resp = client.post("/api/v1/logistics/currency/seed", headers=auth_headers)
        assert resp.status_code == 200
        assert "seeded" in resp.json()


class TestVersionsRouter:
    def test_versions_requires_auth(self, client):
        resp = client.get("/api/v1/tenders/123/versions")
        assert resp.status_code == 401

    def test_list_versions(self, client, auth_headers, tender_id):
        resp = client.get(f"/api/v1/tenders/{tender_id}/versions", headers=auth_headers)
        assert resp.status_code == 200
        assert "versions" in resp.json()

    def test_addenda_list(self, client, auth_headers, tender_id):
        resp = client.get(f"/api/v1/tenders/{tender_id}/addenda", headers=auth_headers)
        assert resp.status_code == 200
        assert "addenda" in resp.json()


class TestScannerRouter:
    def test_supported_formats(self, client):
        resp = client.get("/api/v1/scanner/supported-formats")
        assert resp.status_code == 200
        data = resp.json()
        assert "formats" in data


class TestOCRRouter:
    def test_ocr_requires_auth(self, client):
        resp = client.post("/api/v1/tenders/123/ocr")
        assert resp.status_code == 401
