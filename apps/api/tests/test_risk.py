"""
Tests for Full Risk Engine (§33)

Covers:
  - Service-level unit tests (4 dimensions, overall scoring, thresholds)
  - API integration tests (auth, 404, GET evaluate, POST persist, audit)
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class MockCert:
    def __init__(self, cert_type="TAX_CLEARANCE", cert_status="VALID"):
        self.certificate_type = cert_type
        self.status = cert_status


class MockCompany:
    def __init__(self, **kw):
        self.id = kw.get("id", uuid.uuid4())
        self.registration_number = kw.get("registration_number", "CC/2024/001")
        self.industries = kw.get("industries", "Supply")
        self.areas_of_operation = kw.get("areas_of_operation", "Khomas")
        self.vat_number = kw.get("vat_number", "VAT123")
        self.vat_status = kw.get("vat_status", "ACTIVE")
        self.certificates = kw.get("certificates", [MockCert()])
        self.bank_account_number_encrypted = "enc"


class MockComplianceReq:
    def __init__(self, name="Tax Clearance Certificate", mandatory=True):
        self.id = uuid.uuid4()
        self.requirement = name
        self.mandatory = mandatory


class MockComplianceCheck:
    def __init__(self, req_id, status="PASS"):
        self.id = uuid.uuid4()
        self.requirement_id = req_id
        self.status = status


class MockBoqItem:
    def __init__(self, description="Office chairs", status="PRICED"):
        self.id = uuid.uuid4()
        self.description = description
        self.specification = "Standard"
        self.status = status


class MockDocument:
    def __init__(self, ocr_status="DONE"):
        self.id = uuid.uuid4()
        self.ocr_status = ocr_status


class MockQuote:
    def __init__(self, boq_item_id=None):
        self.boq_item_id = boq_item_id


class MockSupplier:
    def __init__(self, quotes=None):
        self.id = uuid.uuid4()
        self.quotes = quotes or []


class MockTender:
    def __init__(self, **kw):
        self.id = kw.get("id", uuid.uuid4())
        self.company_id = kw.get("company_id", None)
        self.owner_id = kw.get("owner_id", uuid.uuid4())
        self.tender_number = kw.get("tender_number", "TEST-2026/001")
        self.title = kw.get("title", "Supply of Office Equipment")
        self.procuring_entity = kw.get("procuring_entity", "Ministry of Test")
        self.procurement_category = kw.get("procurement_category", "Supply")
        self.location = kw.get("location", "Khomas")
        self.closing_date = kw.get("closing_date", date.today() + timedelta(days=45))
        self.closing_time = kw.get("closing_time", "12:00")
        self.estimated_value = kw.get("estimated_value", 500_000)
        self.submission_method = kw.get("submission_method", "Electronic")
        self.submission_address = kw.get("submission_address", "Online Portal")
        self.boq_items = kw.get("boq_items", [])
        self.documents = kw.get("documents", [])
        self.risk_score = None


# ---------------------------------------------------------------------------
# Compliance Risk dimension tests
# ---------------------------------------------------------------------------

class TestComplianceRisk:
    def test_no_company_high_risk(self):
        from app.services.risk import score_compliance_risk
        tender = MockTender()
        d = score_compliance_risk(None, None, [], [])
        assert d.score >= 50
        assert d.level in ("HIGH", "CRITICAL")

    def test_all_valid_low_risk(self):
        from app.services.risk import score_compliance_risk
        company = MockCompany(certificates=[MockCert("TAX_CLEARANCE", "VALID")])
        d = score_compliance_risk(company, [], [], [MockDocument("DONE")])
        assert d.score < 25
        assert d.level == "LOW"

    def test_expired_cert_increases_risk(self):
        from app.services.risk import score_compliance_risk
        company = MockCompany(certificates=[MockCert("TAX_CLEARANCE", "EXPIRED")])
        d = score_compliance_risk(company, [], [], [])
        assert d.score >= 20

    def test_no_documents_risk(self):
        from app.services.risk import score_compliance_risk
        company = MockCompany()
        d = score_compliance_risk(company, [], [], [])
        assert any("No tender documents" in r for r in d.reasons)

    def test_compliance_check_failure(self):
        from app.services.risk import score_compliance_risk
        req = MockComplianceReq("Tax Clearance")
        ck = MockComplianceCheck(req.id, "FAIL")
        company = MockCompany()
        d = score_compliance_risk(company, [ck], [req], [MockDocument()])
        assert any("FAIL" in r for r in d.reasons)


# ---------------------------------------------------------------------------
# Pricing Risk dimension tests
# ---------------------------------------------------------------------------

class TestPricingRisk:
    def test_no_boq_high_risk(self):
        from app.services.risk import score_pricing_risk
        tender = MockTender(estimated_value=500_000)
        d = score_pricing_risk(tender, [], [])
        assert d.score >= 50

    def test_all_priced_low_risk(self):
        from app.services.risk import score_pricing_risk
        tender = MockTender(estimated_value=500_000)
        boq = [MockBoqItem(status="PRICED") for _ in range(5)]
        d = score_pricing_risk(tender, boq, [])
        assert d.score < 25

    def test_unpriced_items_increase_risk(self):
        from app.services.risk import score_pricing_risk
        tender = MockTender(estimated_value=500_000)
        boq = [
            MockBoqItem(status="PRICED"),
            MockBoqItem(status="UNPRICED"),
            MockBoqItem(status="UNPRICED"),
        ]
        d = score_pricing_risk(tender, boq, [])
        assert d.score > 0

    def test_high_value_tender_risk(self):
        from app.services.risk import score_pricing_risk
        tender = MockTender(estimated_value=15_000_000)
        boq = [MockBoqItem(status="PRICED")]
        d = score_pricing_risk(tender, boq, [])
        assert any("high value" in r.lower() or "exposure" in r.lower() for r in d.reasons)

    def test_no_estimated_value_risk(self):
        from app.services.risk import score_pricing_risk
        tender = MockTender(estimated_value=None)
        boq = [MockBoqItem(status="PRICED")]
        d = score_pricing_risk(tender, boq, [])
        assert any("value" in r.lower() and "not" in r.lower() for r in d.reasons)


# ---------------------------------------------------------------------------
# Delivery Risk dimension tests
# ---------------------------------------------------------------------------

class TestDeliveryRisk:
    def test_deadline_passed_critical(self):
        from app.services.risk import score_delivery_risk
        tender = MockTender(closing_date=date.today() - timedelta(days=5))
        d = score_delivery_risk(tender, [])
        assert d.score >= 40

    def test_short_deadline_high_risk(self):
        from app.services.risk import score_delivery_risk
        tender = MockTender(closing_date=date.today() + timedelta(days=5))
        d = score_delivery_risk(tender, [])
        assert d.score >= 35

    def test_comfortable_deadline_low_risk(self):
        from app.services.risk import score_delivery_risk
        tender = MockTender(closing_date=date.today() + timedelta(days=60))
        d = score_delivery_risk(tender, [])
        assert d.score < 25

    def test_remote_location_risk(self):
        from app.services.risk import score_delivery_risk
        tender = MockTender(
            closing_date=date.today() + timedelta(days=60),
            location="Kunene",
        )
        d = score_delivery_risk(tender, [])
        assert any("remote" in r.lower() or "logistics" in r.lower() for r in d.reasons)

    def test_large_boq_delivery_risk(self):
        from app.services.risk import score_delivery_risk
        tender = MockTender(closing_date=date.today() + timedelta(days=60))
        boq = [MockBoqItem() for _ in range(55)]
        d = score_delivery_risk(tender, boq)
        assert any("Large" in r for r in d.reasons)


# ---------------------------------------------------------------------------
# Commercial Risk dimension tests
# ---------------------------------------------------------------------------

class TestCommercialRisk:
    def test_high_capital_exposure(self):
        from app.services.risk import score_commercial_risk
        tender = MockTender(estimated_value=25_000_000)
        company = MockCompany()
        d = score_commercial_risk(tender, company, [])
        assert d.score >= 20

    def test_inactive_vat_risk(self):
        from app.services.risk import score_commercial_risk
        tender = MockTender(estimated_value=600_000)
        company = MockCompany(vat_number=None, vat_status=None)
        d = score_commercial_risk(tender, company, [])
        assert any("VAT" in r for r in d.reasons)

    def test_unpriced_margin_risk(self):
        from app.services.risk import score_commercial_risk
        tender = MockTender(estimated_value=1_000_000)
        company = MockCompany()
        boq = [MockBoqItem(status="UNPRICED") for _ in range(10)]
        d = score_commercial_risk(tender, company, boq)
        assert any("unpriced" in r.lower() or "margin" in r.lower() for r in d.reasons)

    def test_low_value_commercial_low_risk(self):
        from app.services.risk import score_commercial_risk
        tender = MockTender(estimated_value=50_000)
        company = MockCompany()
        d = score_commercial_risk(tender, company, [MockBoqItem(status="PRICED")])
        assert d.score < 25


# ---------------------------------------------------------------------------
# Overall risk assessment
# ---------------------------------------------------------------------------

class TestRiskAssessment:
    def test_evaluate_returns_all_dimensions(self):
        from app.services.risk import evaluate_risk
        tender = MockTender()
        # Mock db
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.all.return_value = []
        mock_db.query.return_value.filter.return_value.first.return_value = MockCompany()
        result = evaluate_risk(mock_db, tender)
        assert len(result.dimensions) == 4
        dim_names = {d.name for d in result.dimensions}
        assert dim_names == {"Compliance", "Pricing", "Delivery", "Commercial"}

    def test_overall_level_thresholds(self):
        from app.services.risk import _risk_level
        assert _risk_level(0) == "LOW"
        assert _risk_level(24) == "LOW"
        assert _risk_level(25) == "MEDIUM"
        assert _risk_level(49) == "MEDIUM"
        assert _risk_level(50) == "HIGH"
        assert _risk_level(74) == "HIGH"
        assert _risk_level(75) == "CRITICAL"
        assert _risk_level(100) == "CRITICAL"

    def test_dimension_weights_sum_to_100(self):
        from app.services.risk import evaluate_risk
        tender = MockTender()
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.all.return_value = []
        mock_db.query.return_value.filter.return_value.first.return_value = MockCompany()
        result = evaluate_risk(mock_db, tender)
        total_weight = sum(d.weight for d in result.dimensions)
        assert total_weight == 100

    def test_formula_present(self):
        from app.services.risk import evaluate_risk
        tender = MockTender()
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.all.return_value = []
        mock_db.query.return_value.filter.return_value.first.return_value = MockCompany()
        result = evaluate_risk(mock_db, tender)
        assert "overall =" in result.formula

    def test_to_dict_structure(self):
        from app.services.risk import evaluate_risk
        tender = MockTender()
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.all.return_value = []
        mock_db.query.return_value.filter.return_value.first.return_value = MockCompany()
        result = evaluate_risk(mock_db, tender)
        d = result.to_dict()
        assert "overall_score" in d
        assert "overall_level" in d
        assert "dimensions" in d
        assert "top_risks" in d
        assert "rule" in d
        assert d["dimensions"][0]["name"] in ("Compliance", "Pricing", "Delivery", "Commercial")


# ---------------------------------------------------------------------------
# API integration tests
# ---------------------------------------------------------------------------

class TestRiskAPI:
    def test_get_risk_requires_auth(self, client):
        resp = client.get(f"/api/v1/tenders/{uuid.uuid4()}/risk")
        assert resp.status_code == 401

    def test_get_risk_404(self, client, auth_headers):
        resp = client.get(f"/api/v1/tenders/{uuid.uuid4()}/risk", headers=auth_headers)
        assert resp.status_code == 404

    def test_get_risk_returns_full_assessment(self, client, auth_headers, tender_id, company_id):
        resp = client.get(f"/api/v1/tenders/{tender_id}/risk", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "overall_score" in data
        assert "overall_level" in data
        assert "dimensions" in data
        assert data["persisted"] is False
        assert len(data["dimensions"]) == 4

    def test_post_risk_persists(self, client, auth_headers, tender_id, company_id):
        resp = client.post(f"/api/v1/tenders/{tender_id}/risk", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["persisted"] is True
        assert data["overall_level"] in ("LOW", "MEDIUM", "HIGH", "CRITICAL")

        # Verify persisted
        tender_resp = client.get(f"/api/v1/tenders/{tender_id}", headers=auth_headers)
        assert tender_resp.json()["risk_score"] == data["overall_level"]

    def test_risk_dimensions_have_correct_weights(self, client, auth_headers, tender_id, company_id):
        resp = client.get(f"/api/v1/tenders/{tender_id}/risk", headers=auth_headers)
        data = resp.json()
        weights = {d["name"]: d["weight"] for d in data["dimensions"]}
        assert weights["Compliance"] == 30
        assert weights["Pricing"] == 30
        assert weights["Delivery"] == 25
        assert weights["Commercial"] == 15

    def test_risk_scores_bounded_0_100(self, client, auth_headers, tender_id, company_id):
        resp = client.get(f"/api/v1/tenders/{tender_id}/risk", headers=auth_headers)
        data = resp.json()
        assert 0 <= data["overall_score"] <= 100
        for d in data["dimensions"]:
            assert 0 <= d["score"] <= 100
