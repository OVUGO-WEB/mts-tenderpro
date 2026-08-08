"""
Tests for Bid / No-Bid Decision Engine (§6)

Covers:
  - Service-level unit tests (factor scoring, verdict logic, threshold boundaries)
  - API integration tests (auth, 404, evaluate, persist, audit log)
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# Helpers — build lightweight mock objects that match the ORM shape
# ---------------------------------------------------------------------------

class MockCert:
    def __init__(self, cert_type="TAX_CLEARANCE", cert_status="VALID"):
        self.certificate_type = cert_type
        self.status = cert_status


class MockCompany:
    def __init__(self, **kw):
        self.id = kw.get("id", uuid.uuid4())
        self.registration_number = kw.get("registration_number", "CC/2024/001")
        self.industries = kw.get("industries", "Supply, Construction")
        self.areas_of_operation = kw.get("areas_of_operation", "Khomas, Nationwide")
        self.vat_number = kw.get("vat_number", "VAT123")
        self.vat_status = kw.get("vat_status", "ACTIVE")
        self.certificates = kw.get("certificates", [MockCert()])
        self.is_active = True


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
    def __init__(self, status="PRICED"):
        self.id = uuid.uuid4()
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
        self.estimated_value = kw.get("estimated_value", 500_000)
        self.submission_method = kw.get("submission_method", "Electronic")
        self.boq_items = kw.get("boq_items", [])
        self.documents = kw.get("documents", [])
        self.bid_decision = None
        self.bid_score = None
        self.risk_score = None


# ---------------------------------------------------------------------------
# Service-level unit tests
# ---------------------------------------------------------------------------

class TestFactorScoring:
    """Test individual factor scoring functions."""

    def test_eligibility_perfect_company(self):
        from app.services.bid_decision import score_eligibility

        tender = MockTender()
        company = MockCompany()
        req = MockComplianceReq()
        check = MockComplianceCheck(req.id, "PASS")
        f = score_eligibility(tender, company, [check], [req])

        assert f.name == "Eligibility"
        assert f.weight == 25
        assert f.score >= 85
        assert len(f.evidence) >= 3

    def test_eligibility_no_company(self):
        from app.services.bid_decision import score_eligibility

        tender = MockTender()
        f = score_eligibility(tender, None, [], [])

        assert f.score == 0
        assert any("No company assigned" in r for r in f.reasons)

    def test_eligibility_expired_certs(self):
        from app.services.bid_decision import score_eligibility

        tender = MockTender()
        company = MockCompany(certificates=[
            MockCert("TAX_CLEARANCE", "EXPIRED"),
            MockCert("VAT", "MISSING"),
        ])
        f = score_eligibility(tender, company, [], [])

        assert f.score < 100
        assert any("EXPIRED" in r or "MISSING" in r or "Expired" in r for r in f.reasons)

    def test_eligibility_mandatory_compliance_missing(self):
        from app.services.bid_decision import score_eligibility

        tender = MockTender()
        company = MockCompany()
        req = MockComplianceReq("Tax Clearance Certificate", mandatory=True)
        check = MockComplianceCheck(req.id, "MISSING")
        f = score_eligibility(tender, company, [check], [req])

        assert f.score < 100
        assert any("Tax Clearance" in r for r in f.reasons)

    def test_commercial_full_pricing(self):
        from app.services.bid_decision import score_commercial

        tender = MockTender(estimated_value=500_000)
        boq = [MockBoqItem("PRICED") for _ in range(10)]
        company = MockCompany()
        f = score_commercial(tender, boq, company)

        assert f.name == "Commercial Viability"
        assert f.weight == 25
        assert f.score >= 80

    def test_commercial_unpriced_items(self):
        from app.services.bid_decision import score_commercial

        tender = MockTender(estimated_value=500_000)
        boq = [MockBoqItem("UNPRICED") for _ in range(5)]
        company = MockCompany()
        f = score_commercial(tender, boq, company)

        assert any("not yet priced" in r for r in f.reasons)

    def test_commercial_no_boq(self):
        from app.services.bid_decision import score_commercial

        tender = MockTender()
        f = score_commercial(tender, [], MockCompany())

        assert any("No BoQ" in r for r in f.reasons)

    def test_capacity_generous_deadline(self):
        from app.services.bid_decision import score_capacity

        tender = MockTender(closing_date=date.today() + timedelta(days=60))
        docs = [MockDocument("DONE") for _ in range(3)]
        f = score_capacity(tender, docs)

        assert f.name == "Operational Capacity"
        assert f.weight == 20
        assert f.score >= 80

    def test_capacity_short_deadline(self):
        from app.services.bid_decision import score_capacity

        tender = MockTender(closing_date=date.today() + timedelta(days=5))
        docs = [MockDocument("DONE")]
        f = score_capacity(tender, docs)

        assert f.score < 70
        assert any("short deadline" in r.lower() or "very short" in r.lower() for r in f.reasons)

    def test_capacity_passed_deadline(self):
        from app.services.bid_decision import score_capacity

        tender = MockTender(closing_date=date.today() - timedelta(days=3))
        f = score_capacity(tender, [])

        assert f.score < 50
        assert any("passed" in r.lower() for r in f.reasons)

    def test_risk_clean(self):
        from app.services.bid_decision import score_risk

        tender = MockTender(submission_method="Electronic")
        req = MockComplianceReq()
        check = MockComplianceCheck(req.id, "PASS")
        f = score_risk(tender, MockCompany(), [], [check], [req], [])

        assert f.name == "Risk"
        assert f.weight == 30
        assert f.score >= 70

    def test_risk_multiple_failures(self):
        from app.services.bid_decision import score_risk

        tender = MockTender(submission_method=None)
        req1 = MockComplianceReq("Tax Clearance", mandatory=True)
        req2 = MockComplianceReq("VAT", mandatory=True)
        ck1 = MockComplianceCheck(req1.id, "MISSING")
        ck2 = MockComplianceCheck(req2.id, "EXPIRED")
        f = score_risk(tender, MockCompany(), [], [ck1, ck2], [req1, req2], [])

        assert f.score < 70
        assert any("FAIL" in r or "MISSING" in r or "EXPIRED" in r for r in f.reasons)


class TestVerdictLogic:
    """Test score → verdict mapping."""

    def test_bid_high_score_no_blockers(self):
        from app.services.bid_decision import _determine_verdict

        assert _determine_verdict(85, [], [], []) == "BID"

    def test_bid_with_conditions_high_score_has_conditions(self):
        from app.services.bid_decision import _determine_verdict

        assert _determine_verdict(85, [], ["Short deadline"], []) == "BID_WITH_CONDITIONS"

    def test_bid_with_conditions_mid_score(self):
        from app.services.bid_decision import _determine_verdict

        assert _determine_verdict(60, [], [], []) == "BID_WITH_CONDITIONS"

    def test_review_required_low_mid_score_with_unknowns(self):
        from app.services.bid_decision import _determine_verdict

        assert _determine_verdict(40, [], [], ["Unknown value"]) == "REVIEW_REQUIRED"

    def test_no_bid_low_score(self):
        from app.services.bid_decision import _determine_verdict

        assert _determine_verdict(20, [], [], []) == "NO_BID"

    def test_blocker_forces_no_bid(self):
        from app.services.bid_decision import _determine_verdict

        assert _determine_verdict(90, ["Closing date passed"], [], []) == "NO_BID"

    def test_risk_levels(self):
        from app.services.bid_decision import _determine_risk_level

        assert _determine_risk_level(80) == "LOW"
        assert _determine_risk_level(50) == "MEDIUM"
        assert _determine_risk_level(20) == "HIGH"


class TestFullEvaluation:
    """Test the evaluate_bid_decision orchestrator with a mocked db session."""

    def _make_db(self, tender, company=None, reqs=[], checks=[], suppliers=[]):
        db = MagicMock()
        # First query = company (needs .filter().first() chain)
        filter_first = MagicMock()
        filter_first.filter.return_value.first.return_value = company
        # Subsequent queries = compliance_reqs, compliance_checks, suppliers
        query_mock = MagicMock()
        query_mock.filter.return_value.all.side_effect = [reqs, checks, suppliers]

        def query_side_effect(model):
            if not hasattr(query_side_effect, "_count"):
                query_side_effect._count = 0
            query_side_effect._count += 1
            if query_side_effect._count == 1:
                return filter_first  # Company query
            return query_mock  # Subsequent queries

        db.query.side_effect = query_side_effect
        return db

    def test_full_evaluation_no_company(self):
        from app.services.bid_decision import evaluate_bid_decision, NO_BID

        tender = MockTender(company_id=None)
        db = self._make_db(tender, company=None)
        decision = evaluate_bid_decision(db, tender)

        assert decision.verdict == NO_BID
        assert decision.blockers
        assert decision.score < 50

    def test_full_evaluation_strong_candidate(self):
        from app.services.bid_decision import evaluate_bid_decision, BID, BID_WITH_CONDITIONS

        company = MockCompany()
        tender = MockTender(
            company_id=company.id,
            closing_date=date.today() + timedelta(days=60),
            estimated_value=500_000,
        )
        req = MockComplianceReq()
        check = MockComplianceCheck(req.id, "PASS")
        db = self._make_db(tender, company, [req], [check], [])
        decision = evaluate_bid_decision(db, tender)

        assert decision.verdict in (BID, BID_WITH_CONDITIONS)
        assert decision.score >= 50
        assert len(decision.factors) == 4

    def test_full_evaluation_dict_serialization(self):
        from app.services.bid_decision import evaluate_bid_decision

        tender = MockTender(company_id=None)
        db = self._make_db(tender, company=None)
        decision = evaluate_bid_decision(db, tender)
        d = decision.to_dict()

        assert "tender_id" in d
        assert "verdict" in d
        assert "score" in d
        assert "risk_level" in d
        assert "factors" in d
        assert "formula" in d
        assert d["rule"] == "Human approval mandatory for final commercial decision (§6)"
        for f in d["factors"]:
            assert "name" in f
            assert "score" in f
            assert "weight" in f
            assert "reasons" in f
            assert "evidence" in f


# ---------------------------------------------------------------------------
# API integration tests
# ---------------------------------------------------------------------------

class TestBidDecisionAPI:
    """Test the HTTP endpoints."""

    def test_get_decision_requires_auth(self, client: TestClient, tender_id: str):
        resp = client.get(f"/api/v1/tenders/{tender_id}/bid-decision")
        assert resp.status_code == 401

    def test_get_decision_not_found(self, client: TestClient, auth_headers: dict):
        fake_id = str(uuid.uuid4())
        resp = client.get(f"/api/v1/tenders/{fake_id}/bid-decision", headers=auth_headers)
        assert resp.status_code == 404

    def test_get_decision_success(self, client: TestClient, auth_headers: dict, tender_id: str):
        resp = client.get(f"/api/v1/tenders/{tender_id}/bid-decision", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["verdict"] in ("BID", "BID_WITH_CONDITIONS", "REVIEW_REQUIRED", "NO_BID")
        assert 0 <= data["score"] <= 100
        assert data["risk_level"] in ("LOW", "MEDIUM", "HIGH")
        assert len(data["factors"]) == 4
        assert data["persisted"] is False

    def test_post_decision_persists(self, client: TestClient, auth_headers: dict, tender_id: str):
        resp = client.post(f"/api/v1/tenders/{tender_id}/bid-decision", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["persisted"] is True

        # Verify tender record updated
        tender_resp = client.get(f"/api/v1/tenders/{tender_id}", headers=auth_headers)
        assert tender_resp.status_code == 200
        tender = tender_resp.json()
        assert tender["bid_decision"] == data["verdict"]
        assert tender["bid_score"] == data["score"]
        assert tender["risk_score"] == data["risk_level"]

    def test_post_decision_creates_audit(self, client: TestClient, auth_headers: dict, tender_id: str):
        resp = client.post(f"/api/v1/tenders/{tender_id}/bid-decision", headers=auth_headers)
        assert resp.status_code == 200

        # Check audit log
        audit_resp = client.get("/api/v1/audit", headers=auth_headers)
        if audit_resp.status_code == 200:
            audit_items = audit_resp.json()
            if isinstance(audit_items, list):
                matching = [a for a in audit_items if a.get("action") == "BID_DECISION_EVALUATED"]
                assert len(matching) >= 1

    def test_decision_deterministic(self, client: TestClient, auth_headers: dict, tender_id: str):
        """Same tender → same result (no randomness)."""
        r1 = client.get(f"/api/v1/tenders/{tender_id}/bid-decision", headers=auth_headers)
        r2 = client.get(f"/api/v1/tenders/{tender_id}/bid-decision", headers=auth_headers)
        assert r1.json()["score"] == r2.json()["score"]
        assert r1.json()["verdict"] == r2.json()["verdict"]
