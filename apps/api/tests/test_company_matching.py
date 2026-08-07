"""
Tests for Company-to-Tender Matching Engine (§27)

Covers:
  - Service-level unit tests (factor scoring, composite logic, ranking)
  - API integration tests (auth, 404, evaluate, audit log)
  - Edge cases (no companies, missing data, perfect match, no overlap)
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# Helpers — build lightweight mock objects
# ---------------------------------------------------------------------------

class MockCert:
    def __init__(self, cert_type="TAX_CLEARANCE", cert_status="VALID"):
        self.certificate_type = cert_type
        self.status = cert_status


class MockCompany:
    def __init__(self, **kw):
        self.id = kw.get("id", uuid.uuid4())
        self.registered_name = kw.get("registered_name", "Test Company CC")
        self.registration_number = kw.get("registration_number", "CC/2024/001")
        self.industries = kw.get("industries", "Supply, Construction")
        self.product_categories = kw.get("product_categories", "Office Equipment, Stationery")
        self.services = kw.get("services", None)
        self.capabilities_notes = kw.get("capabilities_notes", None)
        self.areas_of_operation = kw.get("areas_of_operation", "Khomas, Nationwide")
        self.vat_number = kw.get("vat_number", "VAT123")
        self.vat_status = kw.get("vat_status", "ACTIVE")
        self.tin = kw.get("tin", "TIN456")
        self.bank_account_number_encrypted = kw.get("bank_account_number_encrypted", "encrypted_blob")
        self.certificates = kw.get("certificates", [MockCert()])
        self.is_active = True
        self.owner_id = kw.get("owner_id", uuid.uuid4())


class MockBoqItem:
    def __init__(self, description="Office chairs", specification="Ergonomic", status="UNPRICED"):
        self.id = uuid.uuid4()
        self.description = description
        self.specification = specification
        self.status = status


class MockTender:
    def __init__(self, **kw):
        self.id = kw.get("id", uuid.uuid4())
        self.company_id = kw.get("company_id", None)
        self.tender_number = kw.get("tender_number", "TEST-2026/001")
        self.title = kw.get("title", "Supply of Office Equipment")
        self.procuring_entity = kw.get("procuring_entity", "Ministry of Test")
        self.procurement_category = kw.get("procurement_category", "Supply")
        self.location = kw.get("location", "Khomas")
        self.closing_date = kw.get("closing_date", date.today() + timedelta(days=45))
        self.estimated_value = kw.get("estimated_value", 500_000)
        self.boq_items = kw.get("boq_items", [])
        self.owner_id = kw.get("owner_id", uuid.uuid4())


# ---------------------------------------------------------------------------
# Service-level unit tests — Industry Match
# ---------------------------------------------------------------------------

class TestIndustryMatch:
    def test_perfect_industry_match(self):
        from app.services.company_matching import score_industry_match
        company = MockCompany(industries="supply, construction")
        tender = MockTender(title="Supply of Office Equipment", procurement_category="Supply")
        f = score_industry_match(company, tender)
        assert f.name == "Industry Match"
        assert f.weight == 30
        assert f.score >= 80
        assert any("supply" in e.value.lower() for e in f.evidence)

    def test_no_industry_match(self):
        from app.services.company_matching import score_industry_match
        company = MockCompany(industries="agriculture, farming")
        tender = MockTender(title="Supply of Office Equipment", procurement_category="Supply")
        f = score_industry_match(company, tender)
        assert f.score < 70
        assert any("No industry" in r for r in f.reasons)

    def test_company_no_industries_defined(self):
        from app.services.company_matching import score_industry_match
        company = MockCompany(industries=None)
        tender = MockTender(title="Supply", procurement_category="Supply")
        f = score_industry_match(company, tender)
        assert f.score <= 50
        assert any("no industries" in r.lower() for r in f.reasons)

    def test_partial_token_overlap(self):
        from app.services.company_matching import score_industry_match
        company = MockCompany(industries="office solutions")
        tender = MockTender(title="Office furniture supply", procurement_category="furniture")
        f = score_industry_match(company, tender)
        assert f.score < 100
        assert f.score > 40


# ---------------------------------------------------------------------------
# Service-level unit tests — Capability Match
# ---------------------------------------------------------------------------

class TestCapabilityMatch:
    def test_perfect_capability_match(self):
        from app.services.company_matching import score_capability_match
        company = MockCompany(product_categories="office equipment, stationery")
        boq = [
            MockBoqItem(description="Office chairs"),
            MockBoqItem(description="Printer paper"),
        ]
        f = score_capability_match(company, boq)
        assert f.name == "Capability Match"
        assert f.weight == 25
        assert f.score >= 70

    def test_no_capability_overlap(self):
        from app.services.company_matching import score_capability_match
        company = MockCompany(product_categories="catering, cleaning")
        boq = [
            MockBoqItem(description="Office chairs"),
            MockBoqItem(description="Printer paper"),
        ]
        f = score_capability_match(company, boq)
        assert f.score < 60

    def test_no_boq_items(self):
        from app.services.company_matching import score_capability_match
        company = MockCompany(product_categories="office equipment")
        f = score_capability_match(company, [])
        assert f.score <= 70
        assert any("No BoQ" in r for r in f.reasons)

    def test_no_capabilities_defined(self):
        from app.services.company_matching import score_capability_match
        company = MockCompany(product_categories=None, services=None, capabilities_notes=None)
        boq = [MockBoqItem(description="Office chairs")]
        f = score_capability_match(company, boq)
        assert f.score <= 60


# ---------------------------------------------------------------------------
# Service-level unit tests — Location Match
# ---------------------------------------------------------------------------

class TestLocationMatch:
    def test_exact_location_match(self):
        from app.services.company_matching import score_location_match
        company = MockCompany(areas_of_operation="khomas, erongo")
        tender = MockTender(location="Khomas")
        f = score_location_match(company, tender)
        assert f.name == "Location Match"
        assert f.weight == 15
        assert f.score == 100

    def test_location_outside_areas(self):
        from app.services.company_matching import score_location_match
        company = MockCompany(areas_of_operation="khomas")
        tender = MockTender(location="Karas")
        f = score_location_match(company, tender)
        assert f.score < 70
        assert any("outside" in r.lower() for r in f.reasons)

    def test_no_areas_defined(self):
        from app.services.company_matching import score_location_match
        company = MockCompany(areas_of_operation=None)
        tender = MockTender(location="Khomas")
        f = score_location_match(company, tender)
        assert f.score <= 70

    def test_no_tender_location(self):
        from app.services.company_matching import score_location_match
        company = MockCompany(areas_of_operation="khomas")
        tender = MockTender(location=None)
        f = score_location_match(company, tender)
        assert f.score <= 80


# ---------------------------------------------------------------------------
# Service-level unit tests — Compliance Readiness
# ---------------------------------------------------------------------------

class TestComplianceReadiness:
    def test_all_valid_certs(self):
        from app.services.company_matching import score_compliance_readiness
        company = MockCompany(certificates=[
            MockCert("TAX_CLEARANCE", "VALID"),
            MockCert("GOOD_STANDING", "VALID"),
        ])
        f = score_compliance_readiness(company)
        assert f.name == "Compliance Readiness"
        assert f.weight == 20
        assert f.score == 100

    def test_expired_cert_penalty(self):
        from app.services.company_matching import score_compliance_readiness
        company = MockCompany(certificates=[
            MockCert("TAX_CLEARANCE", "EXPIRED"),
        ])
        f = score_compliance_readiness(company)
        assert f.score < 60
        assert any("Expired" in r or "EXPIRED" in r for r in f.reasons)

    def test_expiring_cert_penalty(self):
        from app.services.company_matching import score_compliance_readiness
        company = MockCompany(certificates=[
            MockCert("TAX_CLEARANCE", "EXPIRING"),
        ])
        f = score_compliance_readiness(company)
        assert f.score < 100
        assert f.score >= 70

    def test_no_certificates(self):
        from app.services.company_matching import score_compliance_readiness
        company = MockCompany(certificates=[])
        f = score_compliance_readiness(company)
        assert f.score <= 60


# ---------------------------------------------------------------------------
# Service-level unit tests — Registration Completeness
# ---------------------------------------------------------------------------

class TestRegistrationCompleteness:
    def test_complete_registration(self):
        from app.services.company_matching import score_registration
        company = MockCompany(
            registration_number="CC/2024/001",
            tin="TIN123",
            vat_number="VAT456",
            vat_status="ACTIVE",
            bank_account_number_encrypted="encrypted",
        )
        f = score_registration(company)
        assert f.name == "Registration Completeness"
        assert f.weight == 10
        assert f.score == 100

    def test_missing_registration_number(self):
        from app.services.company_matching import score_registration
        company = MockCompany(registration_number=None, tin="TIN", vat_number="VAT", vat_status="ACTIVE")
        f = score_registration(company)
        assert f.score < 100

    def test_inactive_vat(self):
        from app.services.company_matching import score_registration
        company = MockCompany(
            registration_number="CC",
            tin="TIN",
            vat_number="VAT",
            vat_status="INACTIVE",
        )
        f = score_registration(company)
        assert f.score < 100
        assert any("VAT" in r for r in f.reasons)


# ---------------------------------------------------------------------------
# Integration tests — evaluate_company_matches
# ---------------------------------------------------------------------------

class TestEvaluateCompanyMatches:
    def test_ranks_companies_correctly(self):
        from app.services.company_matching import evaluate_company_matches
        tender = MockTender(
            title="Supply of Office Equipment",
            procurement_category="Supply",
            location="Khomas",
        )
        good_company = MockCompany(
            id=uuid.uuid4(),
            registered_name="Office Supply Co",
            industries="supply, office equipment",
            product_categories="office furniture, stationery",
            areas_of_operation="khomas, nationwide",
            certificates=[MockCert("TAX_CLEARANCE", "VALID")],
            registration_number="CC/001",
            tin="TIN001",
            vat_number="VAT001",
            vat_status="ACTIVE",
            bank_account_number_encrypted="enc",
        )
        poor_company = MockCompany(
            id=uuid.uuid4(),
            registered_name="Farming Solutions",
            industries="agriculture",
            product_categories="fertilizer",
            areas_of_operation="karas",
            certificates=[MockCert("TAX_CLEARANCE", "EXPIRED")],
            registration_number=None,
            tin=None,
            vat_number=None,
            vat_status=None,
            bank_account_number_encrypted=None,
        )
        result = evaluate_company_matches(tender, [good_company, poor_company], [])
        assert len(result.companies) == 2
        assert result.companies[0].company_name == "Office Supply Co"
        assert result.companies[0].is_recommended is True
        assert result.companies[1].match_percentage < result.companies[0].match_percentage

    def test_empty_companies(self):
        from app.services.company_matching import evaluate_company_matches
        tender = MockTender()
        result = evaluate_company_matches(tender, [], [])
        assert result.companies == []
        assert result.to_dict()["count"] == 0

    def test_recommended_flag_only_on_top(self):
        from app.services.company_matching import evaluate_company_matches
        tender = MockTender(title="IT Services", procurement_category="IT", location="Windhoek")
        c1 = MockCompany(id=uuid.uuid4(), registered_name="A", industries="it", areas_of_operation="windhoek")
        c2 = MockCompany(id=uuid.uuid4(), registered_name="B", industries="it", areas_of_operation="windhoek")
        result = evaluate_company_matches(tender, [c1, c2], [])
        recommended_count = sum(1 for c in result.companies if c.is_recommended)
        assert recommended_count == 1

    def test_formula_present(self):
        from app.services.company_matching import evaluate_company_matches
        tender = MockTender(title="Supply", procurement_category="Supply")
        company = MockCompany(industries="supply")
        result = evaluate_company_matches(tender, [company], [])
        assert result.companies[0].formula != ""
        assert "match =" in result.companies[0].formula

    def test_to_dict_structure(self):
        from app.services.company_matching import evaluate_company_matches
        tender = MockTender()
        company = MockCompany()
        result = evaluate_company_matches(tender, [company], [])
        d = result.to_dict()
        assert "tender_id" in d
        assert "companies" in d
        assert "count" in d
        assert "rule" in d
        assert d["companies"][0]["company_name"] == company.registered_name


# ---------------------------------------------------------------------------
# API integration tests
# ---------------------------------------------------------------------------

class TestCompanyMatchAPI:
    def test_get_company_matches_requires_auth(self, client):
        resp = client.get(f"/api/v1/tenders/{uuid.uuid4()}/company-match")
        assert resp.status_code == 401

    def test_get_company_matches_404_for_unknown_tender(self, client, auth_headers):
        resp = client.get(f"/api/v1/tenders/{uuid.uuid4()}/company-match", headers=auth_headers)
        assert resp.status_code == 404

    def test_get_company_matches_returns_ranked_list(self, client, auth_headers, tender_id, company_id):
        resp = client.get(f"/api/v1/tenders/{tender_id}/company-match", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "companies" in data
        assert data["count"] >= 1
        assert data["tender_id"] == str(tender_id)
        # Check structure
        first = data["companies"][0]
        assert "company_id" in first
        assert "match_percentage" in first
        assert "factors" in first
        assert "strengths" in first
        assert "gaps" in first
        assert "is_recommended" in first
        assert first["is_recommended"] is True

    def test_get_company_matches_includes_assigned_id(self, client, auth_headers, tender_id, company_id):
        resp = client.get(f"/api/v1/tenders/{tender_id}/company-match", headers=auth_headers)
        data = resp.json()
        assert data["assigned_company_id"] == company_id

    def test_get_company_matches_factors_have_correct_weights(self, client, auth_headers, tender_id, company_id):
        resp = client.get(f"/api/v1/tenders/{tender_id}/company-match", headers=auth_headers)
        data = resp.json()
        first = data["companies"][0]
        weights = {f["name"]: f["weight"] for f in first["factors"]}
        assert weights["Industry Match"] == 30
        assert weights["Capability Match"] == 25
        assert weights["Location Match"] == 15
        assert weights["Compliance Readiness"] == 20
        assert weights["Registration Completeness"] == 10

    def test_get_company_matches_only_own_companies(self, client, auth_headers, tender_id):
        # Owner creates a second user (registration is closed — private system)
        import uuid as _uuid
        unique_email = f"other_{_uuid.uuid4().hex[:8]}@owner.na"
        resp = client.post("/api/v1/auth/users", json={
            "email": unique_email,
            "password": "Other123!@#",
            "full_name": "Other Owner"
        }, headers=auth_headers)
        assert resp.status_code == 201, f"Create user failed: {resp.json()}"

        # Login as the new user
        login = client.post("/api/v1/auth/login", json={
            "email": unique_email,
            "password": "Other123!@#"
        })
        assert login.status_code == 200, f"Login failed: {login.json()}"
        other_token = login.json()["access_token"]
        other_headers = {"Authorization": f"Bearer {other_token}"}

        # Other user creates their company
        client.post("/api/v1/companies", json={
            "registered_name": "Other Company CC",
            "registration_number": "CC/OTHER/001",
        }, headers=other_headers)

        # Original user's company-match should not include other user's company
        resp = client.get(f"/api/v1/tenders/{tender_id}/company-match", headers=auth_headers)
        data = resp.json()
        company_names = [c["company_name"] for c in data["companies"]]
        assert "Other Company CC" not in company_names
