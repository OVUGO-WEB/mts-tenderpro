"""
Tests for Enhanced OCR Preprocessing + Scanner API (§8, §35)

Covers:
  - Image preprocessing (deskew, denoise, contrast, binarize)
  - Blur detection (Laplacian variance)
  - Skew estimation
  - Document edge detection
  - Perspective correction
  - Quality assessment + recommendations
  - Supported formats capability report
  - Scanner API endpoints (auth, validation, upload, preprocess)
"""
from __future__ import annotations

import base64
import io
import uuid

import pytest

pytest.importorskip("PIL", reason="Pillow required for scanner preprocessing tests")

from PIL import Image, ImageDraw, ImageFilter  # noqa: E402


# ---------------------------------------------------------------------------
# Image fixtures / builders
# ---------------------------------------------------------------------------

def _encode(img: Image.Image, fmt: str = "PNG") -> bytes:
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def make_page(width: int = 900, height: int = 1200, lines: int = 24,
              skew: float = 0.0, blur: float = 0.0,
              margin: int = 0, bg: str = "white") -> bytes:
    """Synthetic tender page: white sheet with dark horizontal text lines."""
    canvas = Image.new("RGB", (width, height), bg)
    page_w = width - 2 * margin
    page_h = height - 2 * margin
    page = Image.new("RGB", (page_w, page_h), "white")
    draw = ImageDraw.Draw(page)
    step = max(6, page_h // (lines + 2))
    for i in range(1, lines + 1):
        y = i * step
        if y > page_h - 10:
            break
        draw.rectangle([int(page_w * 0.08), y, int(page_w * 0.92), y + max(3, step // 4)], fill="black")
    if skew:
        page = page.rotate(skew, resample=Image.BICUBIC, expand=False, fillcolor=(255, 255, 255))
    canvas.paste(page, (margin, margin))
    if blur:
        canvas = canvas.filter(ImageFilter.GaussianBlur(radius=blur))
    return _encode(canvas)


def make_solid(color: str = "white", size: tuple[int, int] = (400, 500)) -> bytes:
    return _encode(Image.new("RGB", size, color))


@pytest.fixture
def sharp_page() -> bytes:
    return make_page()


@pytest.fixture
def blurry_page() -> bytes:
    return make_page(blur=6.0)


@pytest.fixture
def skewed_page() -> bytes:
    return make_page(skew=4.0)


@pytest.fixture
def framed_page() -> bytes:
    """A document sitting on a dark background with visible margins."""
    return make_page(width=800, height=800, lines=14, margin=120, bg="black")


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


# ---------------------------------------------------------------------------
# Blur detection
# ---------------------------------------------------------------------------

class TestBlurDetection:
    def test_returns_float(self, sharp_page):
        from app.services.ocr_enhanced import detect_blur
        assert isinstance(detect_blur(sharp_page), float)

    def test_sharp_scores_higher_than_blurry(self, sharp_page, blurry_page):
        from app.services.ocr_enhanced import detect_blur
        assert detect_blur(sharp_page) > detect_blur(blurry_page)

    def test_sharp_page_above_default_threshold(self, sharp_page):
        from app.config import settings
        from app.services.ocr_enhanced import detect_blur
        assert detect_blur(sharp_page) > settings.ocr_blur_threshold

    def test_blurry_page_flagged(self, blurry_page):
        from app.services.ocr_enhanced import is_blurry
        assert is_blurry(blurry_page) is True

    def test_sharp_page_not_flagged(self, sharp_page):
        from app.services.ocr_enhanced import is_blurry
        assert is_blurry(sharp_page) is False

    def test_invalid_bytes_return_zero(self):
        from app.services.ocr_enhanced import detect_blur
        assert detect_blur(b"not an image") == 0.0

    def test_empty_bytes_return_zero(self):
        from app.services.ocr_enhanced import detect_blur
        assert detect_blur(b"") == 0.0

    def test_custom_threshold_respected(self, sharp_page):
        from app.services.ocr_enhanced import is_blurry
        assert is_blurry(sharp_page, threshold=10_000_000) is True


# ---------------------------------------------------------------------------
# Skew estimation & deskew
# ---------------------------------------------------------------------------

class TestSkew:
    def test_straight_page_near_zero(self, sharp_page):
        from app.services.ocr_enhanced import estimate_skew
        assert abs(estimate_skew(sharp_page)) <= 1.0

    def test_skewed_page_detected(self, skewed_page):
        from app.services.ocr_enhanced import estimate_skew
        assert abs(estimate_skew(skewed_page)) >= 1.5

    def test_skew_sign_opposes_rotation(self, skewed_page):
        from app.services.ocr_enhanced import estimate_skew
        # page rotated +4deg → correction angle should be negative
        assert estimate_skew(skewed_page) < 0

    def test_invalid_image_returns_zero(self):
        from app.services.ocr_enhanced import estimate_skew
        assert estimate_skew(b"garbage") == 0.0

    def test_deskew_reduces_skew(self, skewed_page):
        from app.services.ocr_enhanced import deskew, estimate_skew
        before = abs(estimate_skew(skewed_page))
        after = abs(estimate_skew(deskew(skewed_page)))
        assert after <= before

    def test_deskew_invalid_returns_original(self):
        from app.services.ocr_enhanced import deskew
        assert deskew(b"garbage") == b"garbage"


# ---------------------------------------------------------------------------
# Edge detection
# ---------------------------------------------------------------------------

class TestEdgeDetection:
    def test_detects_bounded_document(self, framed_page):
        from app.services.ocr_enhanced import detect_document_edges
        corners = detect_document_edges(framed_page)
        assert corners is not None
        assert len(corners) == 4

    def test_corners_are_int_pairs(self, framed_page):
        from app.services.ocr_enhanced import detect_document_edges
        corners = detect_document_edges(framed_page)
        for x, y in corners:
            assert isinstance(x, int) and isinstance(y, int)
            assert x >= 0 and y >= 0

    def test_corners_within_frame(self, framed_page):
        from app.services.ocr_enhanced import detect_document_edges_full
        det = detect_document_edges_full(framed_page)
        for x, y in det.corners:
            assert 0 <= x <= det.width
            assert 0 <= y <= det.height

    def test_coverage_is_fraction(self, framed_page):
        from app.services.ocr_enhanced import detect_document_edges_full
        det = detect_document_edges_full(framed_page)
        assert 0.0 <= det.coverage <= 1.0
        assert 0.0 <= det.confidence <= 1.0

    def test_blank_frame_not_detected(self):
        from app.services.ocr_enhanced import detect_document_edges_full
        det = detect_document_edges_full(make_solid("white"))
        assert det.detected is False
        assert det.reason

    def test_invalid_bytes_not_detected(self):
        from app.services.ocr_enhanced import detect_document_edges_full
        det = detect_document_edges_full(b"nope")
        assert det.detected is False
        assert det.corners is None

    def test_to_dict_shape(self, framed_page):
        from app.services.ocr_enhanced import detect_document_edges_full
        d = detect_document_edges_full(framed_page).to_dict()
        for key in ("corners", "detected", "confidence", "coverage", "frame_width", "frame_height"):
            assert key in d


class TestCornerOrdering:
    def test_orders_clockwise_from_top_left(self):
        from app.services.ocr_enhanced import order_corners
        scrambled = [(100, 100), (0, 100), (100, 0), (0, 0)]
        assert order_corners(scrambled) == [(0, 0), (100, 0), (100, 100), (0, 100)]

    def test_rejects_wrong_count(self):
        from app.services.ocr_enhanced import order_corners
        with pytest.raises(ValueError):
            order_corners([(0, 0), (1, 1)])


# ---------------------------------------------------------------------------
# Perspective correction
# ---------------------------------------------------------------------------

class TestPerspectiveCorrect:
    def test_returns_bytes(self, framed_page):
        from app.services.ocr_enhanced import perspective_correct
        out = perspective_correct(framed_page, [(120, 120), (680, 120), (680, 680), (120, 680)])
        assert isinstance(out, bytes) and len(out) > 0

    def test_output_matches_requested_size(self, framed_page):
        from app.services.ocr_enhanced import perspective_correct
        out = perspective_correct(framed_page, [(100, 100), (500, 100), (500, 700), (100, 700)])
        img = Image.open(io.BytesIO(out))
        assert img.width == 400
        assert img.height == 600

    def test_corrects_a_trapezoid(self, framed_page):
        from app.services.ocr_enhanced import perspective_correct
        out = perspective_correct(framed_page, [(150, 100), (650, 140), (700, 690), (110, 660)])
        img = Image.open(io.BytesIO(out))
        assert img.width > 100 and img.height > 100

    def test_invalid_image_returns_original(self):
        from app.services.ocr_enhanced import perspective_correct
        assert perspective_correct(b"junk", [(0, 0), (1, 0), (1, 1), (0, 1)]) == b"junk"

    def test_degenerate_corners_return_original(self, framed_page):
        from app.services.ocr_enhanced import perspective_correct
        assert perspective_correct(framed_page, [(0, 0), (2, 0), (2, 2), (0, 2)]) == framed_page

    def test_auto_crop_returns_corners_used(self, framed_page):
        from app.services.ocr_enhanced import auto_crop
        data, corners = auto_crop(framed_page)
        assert isinstance(data, bytes)
        assert corners is None or len(corners) == 4


# ---------------------------------------------------------------------------
# Preprocessing
# ---------------------------------------------------------------------------

class TestPreprocessing:
    def test_preprocess_image_returns_bytes(self, sharp_page):
        from app.services.ocr_enhanced import preprocess_image
        out = preprocess_image(sharp_page)
        assert isinstance(out, bytes) and len(out) > 0

    def test_preprocess_output_is_decodable(self, sharp_page):
        from app.services.ocr_enhanced import preprocess_image
        img = Image.open(io.BytesIO(preprocess_image(sharp_page)))
        assert img.width > 0 and img.height > 0

    def test_records_applied_steps(self, sharp_page):
        from app.services.ocr_enhanced import preprocess_document
        result = preprocess_document(sharp_page)
        assert result.ok is True
        assert "denoise_median3" in result.applied
        assert "autocontrast" in result.applied

    def test_deskew_disabled_is_recorded(self, sharp_page):
        from app.services.ocr_enhanced import preprocess_document
        result = preprocess_document(sharp_page, deskew_enabled=False)
        assert "deskew(disabled)" in result.skipped

    def test_deskew_applied_on_skewed_page(self, skewed_page):
        from app.services.ocr_enhanced import preprocess_document
        result = preprocess_document(skewed_page, deskew_enabled=True)
        assert any(s.startswith("deskew(") for s in result.applied)
        assert abs(result.skew_angle) >= 1.0

    def test_binarize_produces_two_tone_image(self, sharp_page):
        from app.services.ocr_enhanced import preprocess_document
        result = preprocess_document(sharp_page, binarize=True, denoise=False)
        assert any(s.startswith("binarize_otsu") for s in result.applied)
        img = Image.open(io.BytesIO(result.data))
        assert img.mode == "L"
        assert set(img.getdata()) <= {0, 255}

    def test_dimensions_recorded(self, sharp_page):
        from app.services.ocr_enhanced import preprocess_document
        result = preprocess_document(sharp_page)
        assert result.width > 0 and result.height > 0

    def test_blur_before_and_after_recorded(self, sharp_page):
        from app.services.ocr_enhanced import preprocess_document
        result = preprocess_document(sharp_page)
        assert result.blur_before > 0
        assert result.blur_after > 0

    def test_invalid_image_marked_not_ok(self):
        from app.services.ocr_enhanced import preprocess_document
        result = preprocess_document(b"not an image")
        assert result.ok is False
        assert result.error
        assert result.data == b"not an image"

    def test_to_dict_shape(self, sharp_page):
        from app.services.ocr_enhanced import preprocess_document
        d = preprocess_document(sharp_page).to_dict()
        for key in ("applied", "skipped", "width", "height", "skew_angle", "blur_before", "blur_after", "ok"):
            assert key in d

    def test_crop_option_runs_without_error(self, framed_page):
        from app.services.ocr_enhanced import preprocess_document
        result = preprocess_document(framed_page, crop=True)
        assert result.ok is True
        assert "perspective_crop" in result.applied or "perspective_crop" in result.skipped

    def test_legacy_ocr_preprocess_delegates(self, sharp_page):
        from app.services.ocr import preprocess_image as legacy
        data, steps = legacy(sharp_page, "page.png")
        assert isinstance(data, bytes) and len(data) > 0
        assert isinstance(steps, list) and steps

    def test_legacy_ocr_preprocess_handles_garbage(self):
        from app.services.ocr import preprocess_image as legacy
        data, steps = legacy(b"garbage", "page.png")
        assert data == b"garbage"
        assert "preprocessing_unavailable" in steps or "preprocessing_failed" in steps


# ---------------------------------------------------------------------------
# Quality assessment
# ---------------------------------------------------------------------------

class TestQualityAssessment:
    def test_returns_expected_keys(self, sharp_page):
        from app.services.ocr_enhanced import assess_quality
        q = assess_quality(sharp_page)
        for key in ("score", "grade", "ocr_ready", "blur_score", "brightness",
                    "contrast", "skew_angle", "estimated_dpi", "components", "recommendations"):
            assert key in q

    def test_score_bounds(self, sharp_page):
        from app.services.ocr_enhanced import assess_quality
        assert 0 <= assess_quality(sharp_page)["score"] <= 100

    def test_grade_is_valid(self, sharp_page):
        from app.services.ocr_enhanced import assess_quality
        assert assess_quality(sharp_page)["grade"] in ("EXCELLENT", "GOOD", "FAIR", "POOR")

    def test_sharp_page_ocr_ready(self, sharp_page):
        from app.services.ocr_enhanced import assess_quality
        assert assess_quality(sharp_page)["ocr_ready"] is True

    def test_blurry_page_scores_lower(self, sharp_page, blurry_page):
        from app.services.ocr_enhanced import assess_quality
        assert assess_quality(blurry_page)["score"] < assess_quality(sharp_page)["score"]

    def test_blurry_page_recommends_recapture(self, blurry_page):
        from app.services.ocr_enhanced import assess_quality
        recs = " ".join(assess_quality(blurry_page)["recommendations"]).lower()
        assert "blur" in recs

    def test_dark_page_flagged(self):
        from app.services.ocr_enhanced import assess_quality
        recs = " ".join(assess_quality(make_solid("#101010"))["recommendations"]).lower()
        assert "dark" in recs

    def test_low_resolution_flagged(self):
        from app.services.ocr_enhanced import assess_quality
        q = assess_quality(make_page(width=200, height=260, lines=6))
        recs = " ".join(q["recommendations"]).lower()
        assert "resolution" in recs

    def test_skewed_page_reports_angle(self, skewed_page):
        from app.services.ocr_enhanced import assess_quality
        assert abs(assess_quality(skewed_page)["skew_angle"]) >= 1.0

    def test_invalid_image_unreadable(self):
        from app.services.ocr_enhanced import assess_quality
        q = assess_quality(b"nope")
        assert q["ok"] is False
        assert q["grade"] == "UNREADABLE"
        assert q["ocr_ready"] is False

    def test_components_are_bounded(self, sharp_page):
        from app.services.ocr_enhanced import assess_quality
        for name, value in assess_quality(sharp_page)["components"].items():
            assert 0 <= value <= 100, name

    def test_recommendations_never_empty(self, sharp_page):
        from app.services.ocr_enhanced import assess_quality
        assert len(assess_quality(sharp_page)["recommendations"]) >= 1


# ---------------------------------------------------------------------------
# Capability report
# ---------------------------------------------------------------------------

class TestSupportedFormats:
    def test_lists_image_formats(self):
        from app.services.ocr_enhanced import supported_formats
        fmts = supported_formats()
        assert "png" in fmts["images"]
        assert "jpg" in fmts["images"]
        assert "pdf" in fmts["documents"]

    def test_exposes_capabilities(self):
        from app.services.ocr_enhanced import supported_formats
        caps = supported_formats()["capabilities"]
        for key in ("deskew", "denoise", "edge_detection", "perspective_correct",
                    "blur_detection", "quality_assessment"):
            assert key in caps

    def test_exposes_ocr_settings(self):
        from app.services.ocr_enhanced import supported_formats
        s = supported_formats()["settings"]
        assert s["ocr_dpi"] == 300
        assert s["ocr_lang"]
        assert isinstance(s["ocr_preprocess"], bool)
        assert isinstance(s["ocr_auto_deskew"], bool)


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

class TestScannerConfig:
    def test_defaults(self):
        from app.config import settings
        assert settings.ocr_dpi == 300
        assert settings.ocr_lang == "eng"
        assert settings.ocr_preprocess is True
        assert settings.ocr_auto_deskew is True
        assert settings.ocr_blur_threshold == 100.0


# ---------------------------------------------------------------------------
# API — auth
# ---------------------------------------------------------------------------

class TestScannerAPIAuth:
    def test_supported_formats_requires_auth(self, client):
        assert client.get("/api/v1/scanner/supported-formats").status_code == 401

    def test_preprocess_requires_auth(self, client):
        assert client.post("/api/v1/scanner/preprocess", json={"image_base64": "x"}).status_code == 401

    def test_assess_requires_auth(self, client):
        assert client.post("/api/v1/scanner/assess", json={"image_base64": "x"}).status_code == 401

    def test_upload_requires_auth(self, client):
        resp = client.post("/api/v1/scanner/upload", data={"tender_id": str(uuid.uuid4())},
                           files={"file": ("p.png", make_solid(), "image/png")})
        assert resp.status_code == 401


# ---------------------------------------------------------------------------
# API — supported formats
# ---------------------------------------------------------------------------

class TestScannerFormatsAPI:
    def test_returns_formats(self, client, auth_headers):
        resp = client.get("/api/v1/scanner/supported-formats", headers=auth_headers)
        assert resp.status_code == 200
        data = resp.json()
        assert "png" in data["images"]
        assert "capabilities" in data
        assert data["settings"]["ocr_dpi"] == 300


# ---------------------------------------------------------------------------
# API — assess
# ---------------------------------------------------------------------------

class TestScannerAssessAPI:
    def test_assess_sharp_page(self, client, auth_headers, sharp_page):
        resp = client.post("/api/v1/scanner/assess", headers=auth_headers,
                           json={"image_base64": b64(sharp_page), "filename": "page.png"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["quality"]["ocr_ready"] is True
        assert "edges" in data
        assert data["blur_score"] > 0

    def test_accepts_data_url(self, client, auth_headers, sharp_page):
        resp = client.post("/api/v1/scanner/assess", headers=auth_headers,
                           json={"image_base64": f"data:image/png;base64,{b64(sharp_page)}"})
        assert resp.status_code == 200

    def test_rejects_empty_payload(self, client, auth_headers):
        resp = client.post("/api/v1/scanner/assess", headers=auth_headers, json={"image_base64": ""})
        assert resp.status_code == 400

    def test_rejects_non_image(self, client, auth_headers):
        resp = client.post("/api/v1/scanner/assess", headers=auth_headers,
                           json={"image_base64": b64(b"definitely not an image")})
        assert resp.status_code == 400


# ---------------------------------------------------------------------------
# API — preprocess
# ---------------------------------------------------------------------------

class TestScannerPreprocessAPI:
    def test_preprocess_returns_report(self, client, auth_headers, sharp_page):
        resp = client.post("/api/v1/scanner/preprocess", headers=auth_headers,
                           json={"image_base64": b64(sharp_page), "filename": "page.png"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["preprocessing"]["ok"] is True
        assert data["quality_before"]["score"] >= 0
        assert data["quality_after"]["score"] >= 0
        assert data["image_base64"]

    def test_can_suppress_image_payload(self, client, auth_headers, sharp_page):
        resp = client.post("/api/v1/scanner/preprocess", headers=auth_headers,
                           json={"image_base64": b64(sharp_page), "return_image": False})
        assert resp.status_code == 200
        assert resp.json()["image_base64"] is None

    def test_returned_image_is_decodable(self, client, auth_headers, sharp_page):
        resp = client.post("/api/v1/scanner/preprocess", headers=auth_headers,
                           json={"image_base64": b64(sharp_page)})
        out = base64.b64decode(resp.json()["image_base64"])
        assert Image.open(io.BytesIO(out)).width > 0

    def test_binarize_option(self, client, auth_headers, sharp_page):
        resp = client.post("/api/v1/scanner/preprocess", headers=auth_headers,
                           json={"image_base64": b64(sharp_page), "binarize": True, "denoise": False})
        assert resp.status_code == 200
        assert any(s.startswith("binarize_otsu") for s in resp.json()["preprocessing"]["applied"])

    def test_manual_corners_applied(self, client, auth_headers, framed_page):
        resp = client.post("/api/v1/scanner/preprocess", headers=auth_headers,
                           json={"image_base64": b64(framed_page),
                                 "corners": [[120, 120], [680, 120], [680, 680], [120, 680]]})
        assert resp.status_code == 200
        assert "manual_perspective_correct" in resp.json()["preprocessing"]["applied"]

    def test_rejects_wrong_corner_count(self, client, auth_headers, framed_page):
        resp = client.post("/api/v1/scanner/preprocess", headers=auth_headers,
                           json={"image_base64": b64(framed_page), "corners": [[0, 0], [1, 1]]})
        assert resp.status_code == 400

    def test_rejects_invalid_base64(self, client, auth_headers):
        resp = client.post("/api/v1/scanner/preprocess", headers=auth_headers,
                           json={"image_base64": b64(b"nonsense bytes here")})
        assert resp.status_code == 400


# ---------------------------------------------------------------------------
# API — upload
# ---------------------------------------------------------------------------

class TestScannerUploadAPI:
    def test_uploads_capture(self, client, auth_headers, tender_id, sharp_page):
        resp = client.post("/api/v1/scanner/upload", headers=auth_headers,
                           data={"tender_id": tender_id, "page_number": "1", "source": "camera"},
                           files={"file": ("scan.png", sharp_page, "image/png")})
        assert resp.status_code == 201
        data = resp.json()
        assert data["ocr_status"] == "PENDING"
        assert data["hash"]
        assert data["quality_before"]["score"] >= 0
        assert data["quality_after"]["score"] >= 0
        assert data["preprocessing"]["applied"]

    def test_upload_appears_in_documents(self, client, auth_headers, tender_id, sharp_page):
        client.post("/api/v1/scanner/upload", headers=auth_headers,
                    data={"tender_id": tender_id},
                    files={"file": ("scan.png", sharp_page, "image/png")})
        resp = client.get(f"/api/v1/tenders/{tender_id}/documents", headers=auth_headers)
        assert resp.status_code == 200
        assert resp.json()["total"] >= 1

    def test_duplicate_capture_rejected(self, client, auth_headers, tender_id, sharp_page):
        first = client.post("/api/v1/scanner/upload", headers=auth_headers,
                            data={"tender_id": tender_id},
                            files={"file": ("scan.png", sharp_page, "image/png")})
        assert first.status_code == 201
        second = client.post("/api/v1/scanner/upload", headers=auth_headers,
                             data={"tender_id": tender_id},
                             files={"file": ("scan.png", sharp_page, "image/png")})
        assert second.status_code == 409

    def test_unknown_tender_404(self, client, auth_headers, sharp_page):
        resp = client.post("/api/v1/scanner/upload", headers=auth_headers,
                           data={"tender_id": str(uuid.uuid4())},
                           files={"file": ("scan.png", sharp_page, "image/png")})
        assert resp.status_code == 404

    def test_rejects_unsupported_extension(self, client, auth_headers, tender_id, sharp_page):
        resp = client.post("/api/v1/scanner/upload", headers=auth_headers,
                           data={"tender_id": tender_id},
                           files={"file": ("scan.pdf", sharp_page, "application/pdf")})
        assert resp.status_code == 400

    def test_rejects_non_image_payload(self, client, auth_headers, tender_id):
        resp = client.post("/api/v1/scanner/upload", headers=auth_headers,
                           data={"tender_id": tender_id},
                           files={"file": ("scan.png", b"not an image", "image/png")})
        assert resp.status_code == 400

    def test_preprocessing_can_be_disabled(self, client, auth_headers, tender_id, sharp_page):
        resp = client.post("/api/v1/scanner/upload", headers=auth_headers,
                           data={"tender_id": tender_id, "preprocess": "false"},
                           files={"file": ("scan.png", sharp_page, "image/png")})
        assert resp.status_code == 201
        assert "preprocessing_disabled" in resp.json()["preprocessing"]["skipped"]

    def test_audit_logged(self, client, auth_headers, tender_id, sharp_page):
        client.post("/api/v1/scanner/upload", headers=auth_headers,
                    data={"tender_id": tender_id},
                    files={"file": ("scan.png", sharp_page, "image/png")})
        resp = client.get("/api/v1/audit", headers=auth_headers)
        assert resp.status_code == 200
        actions = [a.get("action") for a in resp.json().get("items", [])]
        assert "SCANNER_CAPTURE_UPLOADED" in actions


# ---------------------------------------------------------------------------
# API — reprocess stored document
# ---------------------------------------------------------------------------

class TestScannerReprocessAPI:
    def test_reprocess_existing_document(self, client, auth_headers, tender_id, skewed_page):
        upload = client.post("/api/v1/scanner/upload", headers=auth_headers,
                             data={"tender_id": tender_id, "preprocess": "false"},
                             files={"file": ("scan.png", skewed_page, "image/png")})
        assert upload.status_code == 201
        doc_id = upload.json()["id"]

        resp = client.post(f"/api/v1/scanner/documents/{doc_id}/preprocess",
                           headers=auth_headers, json={"denoise": True, "contrast": True})
        assert resp.status_code == 200
        data = resp.json()
        assert data["preprocessing"]["ok"] is True
        assert data["ocr_status"] == "PENDING"
        assert data["storage_path"].endswith("_enhanced.png")

    def test_reprocess_unknown_document_404(self, client, auth_headers):
        resp = client.post(f"/api/v1/scanner/documents/{uuid.uuid4()}/preprocess",
                           headers=auth_headers, json={})
        assert resp.status_code == 404

    def test_reprocess_requires_auth(self, client):
        resp = client.post(f"/api/v1/scanner/documents/{uuid.uuid4()}/preprocess", json={})
        assert resp.status_code == 401
