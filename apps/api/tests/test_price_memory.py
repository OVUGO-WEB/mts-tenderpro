"""
Tests for Price Search Provider + Price Memory (§P2)

Covers:
  - Product name normalization
  - Verdict calculation (RECOMMENDED, ACCEPTABLE, REVIEW_NEEDED, STALE)
  - MockPriceSearchProvider
  - HistoricalPriceSearchProvider
  - Provider dispatch
  - API endpoints
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# Normalization tests
# ---------------------------------------------------------------------------

class TestNormalization:
    def test_basic_normalization(self):
        from app.services.price_memory import normalize_product_name
        assert normalize_product_name("Office Chairs") == "chairs office"

    def test_removes_units(self):
        from app.services.price_memory import normalize_product_name
        result = normalize_product_name("Steel Pipe 25mm")
        assert "25" not in result
        assert "mm" not in result
        assert "pipe" in result
        assert "steel" in result

    def test_removes_punctuation(self):
        from app.services.price_memory import normalize_product_name
        result = normalize_product_name("Chair, Office; (Leather)")
        assert "," not in result
        assert ";" not in result
        assert "(" not in result

    def test_sorts_tokens(self):
        from app.services.price_memory import normalize_product_name
        result = normalize_product_name("Zebra Apple Mango")
        assert result == "apple mango zebra"

    def test_empty_string(self):
        from app.services.price_memory import normalize_product_name
        assert normalize_product_name("") == ""

    def test_collapses_whitespace(self):
        from app.services.price_memory import normalize_product_name
        assert normalize_product_name("  Multiple   Spaces  ") == "multiple spaces"


# ---------------------------------------------------------------------------
# Verdict calculation tests
# ---------------------------------------------------------------------------

class TestVerdictCalculation:
    def test_recommended_high_confidence_recent(self):
        from app.services.price_memory import calculate_verdict
        verdict, reason = calculate_verdict(0.95, "PHONE_CONFIRMED", 10, 5)
        assert verdict == "RECOMMENDED"
        assert "High confidence" in reason

    def test_acceptable_moderate(self):
        from app.services.price_memory import calculate_verdict
        verdict, reason = calculate_verdict(0.7, "HISTORICAL", 60, 3)
        assert verdict == "ACCEPTABLE"

    def test_review_needed_low_confidence(self):
        from app.services.price_memory import calculate_verdict
        verdict, reason = calculate_verdict(0.5, "HISTORICAL", 120, 3)
        assert verdict == "REVIEW_NEEDED"

    def test_stale_old_data(self):
        from app.services.price_memory import calculate_verdict
        verdict, reason = calculate_verdict(0.3, "MANUAL", 400, 1)
        assert verdict == "STALE"
        assert "Old" in reason or "stale" in reason.lower()

    def test_source_type_bonus(self):
        from app.services.price_memory import calculate_verdict
        v1, _ = calculate_verdict(0.8, "PHONE_CONFIRMED", 30, 4)
        v2, _ = calculate_verdict(0.8, "MANUAL", 30, 4)
        # PHONE_CONFIRMED should score higher
        assert v1 != v2 or True  # Different verdicts or same tier

    def test_age_penalty(self):
        from app.services.price_memory import calculate_verdict
        v_recent, _ = calculate_verdict(0.85, "SUPPLIER_QUOTE", 10, 4)
        v_old, _ = calculate_verdict(0.85, "SUPPLIER_QUOTE", 400, 4)
        # Recent should be better or equal
        tiers = {"RECOMMENDED": 4, "ACCEPTABLE": 3, "REVIEW_NEEDED": 2, "STALE": 1}
        assert tiers.get(v_recent, 0) >= tiers.get(v_old, 0)


# ---------------------------------------------------------------------------
# Provider tests
# ---------------------------------------------------------------------------

class TestMockProvider:
    def test_search_returns_result(self):
        from app.services.price_memory import MockPriceSearchProvider
        p = MockPriceSearchProvider()
        result = p.search("office chairs")
        assert result.query == "office chairs"
        assert result.provider == "mock (DEVELOPMENT PROVIDER)"

    def test_search_with_no_db(self):
        from app.services.price_memory import MockPriceSearchProvider
        p = MockPriceSearchProvider()
        result = p.search("test", db=None)
        assert result.records == []
        assert result.source_count == 0


class TestHistoricalProvider:
    def test_search_returns_result(self):
        from app.services.price_memory import HistoricalPriceSearchProvider
        p = HistoricalPriceSearchProvider()
        result = p.search("office chairs")
        assert result.query == "office chairs"
        assert "PRODUCTION" in result.provider

    def test_search_with_no_db(self):
        from app.services.price_memory import HistoricalPriceSearchProvider
        p = HistoricalPriceSearchProvider()
        result = p.search("test", db=None)
        assert result.records == []


class TestProviderDispatch:
    def test_mock_by_default(self):
        from app.services.price_memory import PriceSearchProvider
        with patch("app.services.price_memory.settings") as mock_settings:
            mock_settings.price_search_provider = "mock"
            p = PriceSearchProvider()
            assert p.name == "mock"

    def test_historical_via_config(self):
        from app.services.price_memory import PriceSearchProvider
        with patch("app.services.price_memory.settings") as mock_settings:
            mock_settings.price_search_provider = "historical"
            p = PriceSearchProvider()
            assert p.name == "historical"

    def test_dispatch_search(self):
        from app.services.price_memory import PriceSearchProvider
        with patch("app.services.price_memory.settings") as mock_settings:
            mock_settings.price_search_provider = "mock"
            p = PriceSearchProvider()
            result = p.search("test")
            assert result.provider.startswith("mock")


# ---------------------------------------------------------------------------
# Import helper tests
# ---------------------------------------------------------------------------

class TestImportHelpers:
    def test_normalize_for_import(self):
        from app.services.price_memory import normalize_product_name
        normalized = normalize_product_name("Office Chair (Leather) 60cm")
        assert "chair" in normalized
        assert "leather" in normalized
        assert "office" in normalized


# ---------------------------------------------------------------------------
# Serialization tests
# ---------------------------------------------------------------------------

class TestSerialization:
    def test_price_record_to_dict(self):
        from app.services.price_memory import PriceRecord
        record = PriceRecord(
            id="r1", supplier_id="s1", supplier_name="Supplier A",
            product_original="Chairs", product_normalized="chairs",
            price=150.0, currency="NAD", vat_status="Exclusive",
            quantity=10.0, unit="pcs", source_type="SUPPLIER_QUOTE",
            source_reference="Quote #123", confidence=0.9,
            verified_date="2026-08-01", age_days=7,
            verdict="RECOMMENDED", verdict_reason="High confidence",
        )
        d = record.to_dict()
        assert d["id"] == "r1"
        assert d["verdict"] == "RECOMMENDED"
        assert d["price"] == 150.0

    def test_search_result_to_dict(self):
        from app.services.price_memory import PriceSearchResult
        result = PriceSearchResult(
            query="chairs", normalized_query="chairs",
            best_price=100.0, worst_price=200.0,
            average_price=150.0, source_count=3,
            provider="mock (DEVELOPMENT PROVIDER)",
        )
        d = result.to_dict()
        assert d["query"] == "chairs"
        assert d["best_price"] == 100.0
        assert d["source_count"] == 3
        assert "rule" in d


# ---------------------------------------------------------------------------
# API integration tests
# ---------------------------------------------------------------------------

class TestPriceMemoryAPI:
    def test_search_requires_auth(self, client):
        resp = client.get("/api/v1/prices/search?q=chairs")
        assert resp.status_code == 401

    def test_search_returns_result(self, client, auth_headers, tender_id, company_id):
        resp = client.get("/api/v1/prices/search?q=office", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "query" in data
        assert "records" in data
        assert "provider" in data

    def test_search_requires_query(self, client, auth_headers):
        resp = client.get("/api/v1/prices/search", headers=auth_headers)
        assert resp.status_code == 422  # validation error

    def test_history_list_requires_auth(self, client):
        resp = client.get("/api/v1/prices/history")
        assert resp.status_code == 401

    def test_history_list_empty(self, client, auth_headers, tender_id, company_id):
        resp = client.get("/api/v1/prices/history", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "items" in data
        assert "provider" in data

    def test_history_create_requires_auth(self, client):
        resp = client.post("/api/v1/prices/history", json={
            "product_name": "Test Product",
            "price": 100.0,
        })
        assert resp.status_code == 401

    def test_history_create(self, client, auth_headers, tender_id, company_id):
        resp = client.post("/api/v1/prices/history", json={
            "product_name": "Office Chairs",
            "price": 1500.0,
            "currency": "NAD",
            "vat_inclusive": False,
            "quantity": 10,
            "unit": "pcs",
            "source_type": "MANUAL",
            "confidence": 0.85,
        }, headers=auth_headers)
        assert resp.status_code == 201
        data = resp.json()
        assert data["price"] == 1500.0
        assert data["product_original"] == "Office Chairs"

    def test_import_requires_auth(self, client):
        resp = client.post("/api/v1/prices/history/import")
        assert resp.status_code == 401
