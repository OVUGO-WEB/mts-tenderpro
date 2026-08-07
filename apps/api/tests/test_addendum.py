"""
Tests for Addendum Version Intelligence (§13)

Covers:
  - Change detection functions (closing date, BoQ qty, spec)
  - Version comparison
  - BoQ item comparison
  - Addendum type detection
  - Version snapshot creation
  - API endpoints (auth, 404, detect, compare, rerun)
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# Change detection tests
# ---------------------------------------------------------------------------

class TestChangeDetection:
    def test_detect_closing_date_change(self):
        from app.services.addendum import detect_closing_date_change
        change = detect_closing_date_change("2026-08-28", "2026-08-30", "addendum.pdf")
        assert change is not None
        assert change.change_type == "CLOSING_DATE"
        assert change.old_value == "2026-08-28"
        assert change.new_value == "2026-08-30"
        assert change.is_conflict is True
        assert change.action_required == "REVIEW"

    def test_no_closing_date_change_when_same(self):
        from app.services.addendum import detect_closing_date_change
        change = detect_closing_date_change("2026-08-28", "2026-08-28")
        assert change is None

    def test_detect_boq_quantity_change(self):
        from app.services.addendum import detect_boq_quantity_change
        change = detect_boq_quantity_change("1", "Office chairs", 50.0, 75.0, "boq-123", "addendum.pdf")
        assert change is not None
        assert change.change_type == "BOQ_QUANTITY"
        assert change.old_value == "50.0"
        assert change.new_value == "75.0"
        assert change.action_required == "REPRICE"
        assert change.boq_item_id == "boq-123"

    def test_no_boq_change_when_same(self):
        from app.services.addendum import detect_boq_quantity_change
        change = detect_boq_quantity_change("1", "Chairs", 50.0, 50.0)
        assert change is None

    def test_detect_spec_change(self):
        from app.services.addendum import detect_spec_change
        change = detect_spec_change("Material", "Steel grade A", "Steel grade B", "addendum.pdf")
        assert change is not None
        assert change.change_type == "SPECIFICATION"
        assert change.action_required == "RECOMPLY"

    def test_no_spec_change_when_same(self):
        from app.services.addendum import detect_spec_change
        change = detect_spec_change("Material", "Steel", "Steel")
        assert change is None

    def test_no_spec_change_when_both_empty(self):
        from app.services.addendum import detect_spec_change
        change = detect_spec_change("Material", None, None)
        assert change is None


# ---------------------------------------------------------------------------
# Version comparison tests
# ---------------------------------------------------------------------------

class TestVersionComparison:
    def test_compare_finds_closing_date_change(self):
        from app.services.addendum import compare_versions
        tender_id = uuid.uuid4()
        evidence_from = {
            "closing_date": {"value": "2026-08-28", "confidence": 0.98, "page": 4},
        }
        evidence_to = {
            "closing_date": {"value": "2026-08-30", "confidence": 0.97, "page": 1},
        }
        result = compare_versions(tender_id, evidence_from, evidence_to)
        assert len(result.changes) > 0
        assert result.changes[0].change_type == "CLOSING_DATE"
        assert result.requires_compliance_rerun is True
        assert result.requires_risk_rerun is True

    def test_compare_finds_spec_change(self):
        from app.services.addendum import compare_versions
        tender_id = uuid.uuid4()
        evidence_from = {
            "spec_material": {"value": "Steel A", "confidence": 0.85},
        }
        evidence_to = {
            "spec_material": {"value": "Steel B", "confidence": 0.85},
        }
        result = compare_versions(tender_id, evidence_from, evidence_to)
        assert any(c.change_type == "SPECIFICATION" for c in result.changes)
        assert result.requires_compliance_rerun is True

    def test_compare_no_changes(self):
        from app.services.addendum import compare_versions
        tender_id = uuid.uuid4()
        evidence = {"field1": {"value": "same", "confidence": 0.9}}
        result = compare_versions(tender_id, evidence, evidence)
        assert len(result.changes) == 0
        assert "No changes" in result.summary

    def test_compare_with_empty_from(self):
        from app.services.addendum import compare_versions
        tender_id = uuid.uuid4()
        evidence_to = {"new_field": {"value": "new_value", "confidence": 0.8}}
        result = compare_versions(tender_id, {}, evidence_to)
        assert len(result.changes) > 0

    def test_to_dict_structure(self):
        from app.services.addendum import compare_versions
        tender_id = uuid.uuid4()
        result = compare_versions(tender_id, {}, {"f": {"value": "v", "confidence": 0.9}})
        d = result.to_dict()
        assert "tender_id" in d
        assert "changes" in d
        assert "requires_compliance_rerun" in d
        assert "rule" in d


# ---------------------------------------------------------------------------
# BoQ comparison tests
# ---------------------------------------------------------------------------

class MockBoqItem:
    def __init__(self, item_number="1", description="Chairs", qty=50.0, spec="Steel"):
        self.id = uuid.uuid4()
        self.item_number = item_number
        self.description = description
        self.quantity = qty
        self.specification = spec


class TestBoqComparison:
    def test_quantity_change_detected(self):
        from app.services.addendum import compare_boq_items
        tender_id = uuid.uuid4()
        old = [MockBoqItem("1", "Chairs", 50.0)]
        new = [MockBoqItem("1", "Chairs", 75.0)]
        result = compare_boq_items(tender_id, old, new)
        assert len(result.changes) > 0
        assert result.changes[0].change_type == "BOQ_QUANTITY"
        assert result.requires_pricing_rerun is True

    def test_item_added(self):
        from app.services.addendum import compare_boq_items
        tender_id = uuid.uuid4()
        old = [MockBoqItem("1", "Chairs", 50.0)]
        new = [MockBoqItem("1", "Chairs", 50.0), MockBoqItem("2", "Tables", 10.0)]
        result = compare_boq_items(tender_id, old, new)
        assert any(c.change_type == "BOQ_ADDED" for c in result.changes)

    def test_item_removed(self):
        from app.services.addendum import compare_boq_items
        tender_id = uuid.uuid4()
        old = [MockBoqItem("1", "Chairs", 50.0), MockBoqItem("2", "Tables", 10.0)]
        new = [MockBoqItem("1", "Chairs", 50.0)]
        result = compare_boq_items(tender_id, old, new)
        assert any(c.change_type == "BOQ_REMOVED" for c in result.changes)

    def test_spec_change_detected(self):
        from app.services.addendum import compare_boq_items
        tender_id = uuid.uuid4()
        old = [MockBoqItem("1", "Chairs", 50.0, "Steel A")]
        new = [MockBoqItem("1", "Chairs", 50.0, "Steel B")]
        result = compare_boq_items(tender_id, old, new)
        assert any(c.change_type == "SPECIFICATION" for c in result.changes)

    def test_no_changes(self):
        from app.services.addendum import compare_boq_items
        tender_id = uuid.uuid4()
        old = [MockBoqItem("1", "Chairs", 50.0, "Steel")]
        new = [MockBoqItem("1", "Chairs", 50.0, "Steel")]
        result = compare_boq_items(tender_id, old, new)
        assert len(result.changes) == 0


# ---------------------------------------------------------------------------
# Addendum type detection tests
# ---------------------------------------------------------------------------

class MockDoc:
    def __init__(self, filename="doc.pdf", doc_type=None):
        self.filename = filename
        self.document_type = doc_type


class TestAddendumTypeDetection:
    def test_detect_addendum_in_filename(self):
        from app.services.addendum import determine_addendum_type
        assert determine_addendum_type(MockDoc("Addendum_1.pdf")) == "ADDENDUM"
        assert determine_addendum_type(MockDoc("addendum.pdf")) == "ADDENDUM"

    def test_detect_correction(self):
        from app.services.addendum import determine_addendum_type
        assert determine_addendum_type(MockDoc("Correction_Notice.pdf")) == "CORRECTION"

    def test_detect_clarification(self):
        from app.services.addendum import determine_addendum_type
        assert determine_addendum_type(MockDoc("Clarification.pdf")) == "CLARIFICATION"

    def test_detect_from_document_type(self):
        from app.services.addendum import determine_addendum_type
        assert determine_addendum_type(MockDoc("doc.pdf", "ADDENDUM")) == "ADDENDUM"

    def test_initial_document(self):
        from app.services.addendum import determine_addendum_type
        assert determine_addendum_type(MockDoc("Tender_Book.pdf")) == "INITIAL"


# ---------------------------------------------------------------------------
# Version snapshot tests
# ---------------------------------------------------------------------------

class TestVersionSnapshot:
    def test_create_snapshot(self):
        from app.services.addendum import create_version_snapshot
        tender_id = uuid.uuid4()
        doc = MockDoc("test.pdf")
        doc.id = uuid.uuid4()
        doc.hash_sha256 = "abc123"
        doc.document_type = "TENDER"
        doc.page_count = 42
        doc.ocr_confidence = 0.95
        doc.size_bytes = 1024

        evidence = {"closing_date": {"value": "2026-08-28", "confidence": 0.98}}
        snapshot = create_version_snapshot(tender_id, doc, 1, evidence)

        assert snapshot["tender_id"] == tender_id
        assert snapshot["version"] == 1
        assert snapshot["change_type"] == "INITIAL"
        assert "closing_date" in snapshot["evidence_json"]

    def test_snapshot_without_evidence(self):
        from app.services.addendum import create_version_snapshot
        tender_id = uuid.uuid4()
        doc = MockDoc()
        doc.id = uuid.uuid4()
        doc.hash_sha256 = "abc"
        doc.document_type = None
        doc.page_count = None
        doc.ocr_confidence = None
        doc.size_bytes = 0

        snapshot = create_version_snapshot(tender_id, doc, 2, change_type="ADDENDUM")
        assert snapshot["evidence_json"] is None
        assert snapshot["change_type"] == "ADDENDUM"


# ---------------------------------------------------------------------------
# API integration tests
# ---------------------------------------------------------------------------

class TestAddendumAPI:
    def test_versions_requires_auth(self, client):
        resp = client.get(f"/api/v1/tenders/{uuid.uuid4()}/versions")
        assert resp.status_code == 401

    def test_versions_404(self, client, auth_headers):
        resp = client.get(f"/api/v1/tenders/{uuid.uuid4()}/versions", headers=auth_headers)
        assert resp.status_code == 404

    def test_list_versions_empty(self, client, auth_headers, tender_id, company_id):
        resp = client.get(f"/api/v1/tenders/{tender_id}/versions", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "versions" in data
        assert data["count"] == 0

    def test_addenda_requires_auth(self, client):
        resp = client.get(f"/api/v1/tenders/{uuid.uuid4()}/addenda")
        assert resp.status_code == 401

    def test_addenda_404(self, client, auth_headers):
        resp = client.get(f"/api/v1/tenders/{uuid.uuid4()}/addenda", headers=auth_headers)
        assert resp.status_code == 404

    def test_detect_addenda_no_documents(self, client, auth_headers, tender_id, company_id):
        # Tender exists but has no uploaded documents in test DB
        resp = client.post(f"/api/v1/tenders/{tender_id}/addenda/detect", headers=auth_headers)
        # Should return 400 (no documents) or 200 (no addenda detected)
        assert resp.status_code in (200, 400)

    def test_compare_versions_not_found(self, client, auth_headers, tender_id, company_id):
        resp = client.post(
            f"/api/v1/tenders/{tender_id}/versions/compare",
            json={"from_version": 1, "to_version": 2},
            headers=auth_headers,
        )
        # Should return 404 (versions don't exist) or 200
        assert resp.status_code in (200, 404)

    def test_list_addenda_returns_rule(self, client, auth_headers, tender_id, company_id):
        resp = client.get(f"/api/v1/tenders/{tender_id}/addenda", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "rule" in data
        assert "Conflicts" in data["rule"]
