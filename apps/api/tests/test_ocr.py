"""
Tests for OCR Provider Abstraction (§7-10)

Covers:
  - Mock provider returns valid results
  - Provider dispatch via config
  - Image preprocessing stub
  - OCRResult/OCRExtraction serialization
  - API endpoint uses provider
"""
from __future__ import annotations

import uuid
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient


# ---------------------------------------------------------------------------
# MockOCRProvider tests
# ---------------------------------------------------------------------------

class TestMockOCRProvider:
    def test_returns_valid_result(self):
        from app.services.ocr import MockOCRProvider
        p = MockOCRProvider()
        result = p.process_document(b"fake", "test.pdf", "doc-123")
        assert result.status == "DONE"
        assert result.pages > 0
        assert 0 <= result.confidence <= 1
        assert result.document_id == "doc-123"
        assert result.filename == "test.pdf"

    def test_has_extractions(self):
        from app.services.ocr import MockOCRProvider
        p = MockOCRProvider()
        result = p.process_document(b"fake", "test.pdf", "doc-123")
        assert len(result.extractions) > 0
        for ext in result.extractions:
            assert ext.field
            assert ext.value is not None
            assert 0 <= ext.confidence <= 1

    def test_extraction_has_evidence_fields(self):
        from app.services.ocr import MockOCRProvider
        p = MockOCRProvider()
        result = p.process_document(b"fake", "test.pdf", "doc-123")
        ext = result.extractions[0]
        assert ext.document == "test.pdf"
        assert ext.page >= 0
        assert ext.section
        assert ext.status in ("Verified", "REQUIRES_REVIEW", "FAILED")

    def test_is_available_always_true(self):
        from app.services.ocr import MockOCRProvider
        p = MockOCRProvider()
        assert p.is_available() is True

    def test_to_dict_structure(self):
        from app.services.ocr import MockOCRProvider
        p = MockOCRProvider()
        result = p.process_document(b"fake", "test.pdf", "doc-123")
        d = result.to_dict()
        assert d["document_id"] == "doc-123"
        assert d["status"] == "DONE"
        assert "extractions" in d
        assert "preprocessing_applied" in d

    def test_extract_text(self):
        from app.services.ocr import MockOCRProvider
        p = MockOCRProvider()
        text = p.extract_text(b"fake")
        assert isinstance(text, str)
        assert len(text) > 0


# ---------------------------------------------------------------------------
# TesseractOCRProvider tests
# ---------------------------------------------------------------------------

class TestTesseractOCRProvider:
    def test_is_available_checks_tesseract(self):
        from app.services.ocr import TesseractOCRProvider
        p = TesseractOCRProvider()
        # On CI/dev without tesseract, should return False
        # On production with tesseract, should return True
        available = p.is_available()
        assert isinstance(available, bool)

    def test_falls_back_to_mock_when_unavailable(self):
        from app.services.ocr import TesseractOCRProvider
        p = TesseractOCRProvider()
        if not p.is_available():
            result = p.process_document(b"fake", "test.pdf", "doc-123")
            # Should fall back to mock
            assert result.status == "DONE"
            assert result.pages > 0


# ---------------------------------------------------------------------------
# OCRProvider dispatch tests
# ---------------------------------------------------------------------------

class TestOCRProviderDispatch:
    def test_mock_provider_selected_by_default(self):
        from app.services.ocr import OCRProvider, MockOCRProvider
        with patch("app.services.ocr.settings") as mock_settings:
            mock_settings.ocr_provider = "mock"
            p = OCRProvider()
            provider = p._get_provider()
            assert isinstance(provider, MockOCRProvider)
            assert provider.name == "mock"

    def test_tesseract_provider_selected_via_config(self):
        from app.services.ocr import OCRProvider
        with patch("app.services.ocr.settings") as mock_settings:
            mock_settings.ocr_provider = "tesseract"
            p = OCRProvider()
            provider = p._get_provider()
            # If tesseract is available, uses it; otherwise falls back to mock
            assert provider.name in ("tesseract", "mock")

    def test_process_document_delegates(self):
        from app.services.ocr import OCRProvider
        with patch("app.services.ocr.settings") as mock_settings:
            mock_settings.ocr_provider = "mock"
            p = OCRProvider()
            result = p.process_document(b"fake", "test.pdf", "doc-123")
            assert result.status == "DONE"

    def test_name_and_label_properties(self):
        from app.services.ocr import OCRProvider
        with patch("app.services.ocr.settings") as mock_settings:
            mock_settings.ocr_provider = "mock"
            p = OCRProvider()
            assert p.name == "mock"
            assert "DEVELOPMENT" in p.label


# ---------------------------------------------------------------------------
# Image preprocessing tests
# ---------------------------------------------------------------------------

class TestImagePreprocessing:
    def test_preprocess_returns_bytes_and_steps(self):
        from app.services.ocr import preprocess_image
        # Test with invalid image bytes (should handle gracefully)
        result_bytes, steps = preprocess_image(b"not an image", "test.png")
        assert isinstance(result_bytes, bytes)
        assert isinstance(steps, list)

    def test_preprocess_handles_invalid_image(self):
        from app.services.ocr import preprocess_image
        result_bytes, steps = preprocess_image(b"invalid", "test.png")
        # Should return original bytes on failure
        assert result_bytes == b"invalid"
        assert "preprocessing_failed" in steps or "preprocessing_unavailable" in steps


# ---------------------------------------------------------------------------
# Serialization tests
# ---------------------------------------------------------------------------

class TestSerialization:
    def test_ocr_extraction_to_dict(self):
        from app.services.ocr import OCRExtraction
        ext = OCRExtraction(
            field="closing_date",
            value="2026-08-28",
            confidence=0.98,
            document="tender.pdf",
            page=4,
            section="Invitation",
            status="Verified",
        )
        d = ext.to_dict()
        assert d["field"] == "closing_date"
        assert d["confidence"] == 0.98
        assert d["document"] == "tender.pdf"

    def test_ocr_result_to_dict(self):
        from app.services.ocr import OCRResult, OCRExtraction
        result = OCRResult(
            document_id="doc-1",
            filename="test.pdf",
            pages=10,
            confidence=0.95,
            status="DONE",
            extractions=[OCRExtraction("field", "value", 0.9, "test.pdf", 1, "Section", "Verified")],
            preprocessing_applied=["deskew_stub"],
        )
        d = result.to_dict()
        assert d["document_id"] == "doc-1"
        assert d["pages"] == 10
        assert len(d["extractions"]) == 1
        assert "preprocessing_applied" in d


# ---------------------------------------------------------------------------
# Singleton export tests
# ---------------------------------------------------------------------------

class TestSingleton:
    def test_ocr_provider_exported(self):
        from app.services.ocr import ocr_provider
        assert ocr_provider is not None
        assert hasattr(ocr_provider, "process_document")
        assert hasattr(ocr_provider, "extract_text")
        assert hasattr(ocr_provider, "name")
        assert hasattr(ocr_provider, "label")


# ---------------------------------------------------------------------------
# API integration tests
# ---------------------------------------------------------------------------

class TestOCRAPI:
    def test_ocr_requires_auth(self, client):
        resp = client.post(f"/api/v1/tenders/{uuid.uuid4()}/ocr")
        assert resp.status_code == 401

    def test_ocr_404_for_unknown_tender(self, client, auth_headers):
        resp = client.post(f"/api/v1/tenders/{uuid.uuid4()}/ocr", headers=auth_headers)
        assert resp.status_code == 404

    def test_ocr_returns_provider_info(self, client, auth_headers, tender_id, company_id):
        # Upload a document first so OCR has something to process
        # (we can't easily upload binary, so test the endpoint structure)
        resp = client.post(f"/api/v1/tenders/{tender_id}/ocr", headers=auth_headers)
        # May return 400 if no documents, but should not 500
        assert resp.status_code in (200, 400)

    def test_extractions_requires_auth(self, client):
        resp = client.get(f"/api/v1/tenders/{uuid.uuid4()}/extractions")
        assert resp.status_code == 401

    def test_extractions_404(self, client, auth_headers):
        resp = client.get(f"/api/v1/tenders/{uuid.uuid4()}/extractions", headers=auth_headers)
        assert resp.status_code == 404

    def test_extractions_returns_provider(self, client, auth_headers, tender_id, company_id):
        resp = client.get(f"/api/v1/tenders/{tender_id}/extractions", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "ocr_provider" in data
        assert "extractions" in data
