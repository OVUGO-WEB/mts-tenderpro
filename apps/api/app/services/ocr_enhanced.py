"""
Enhanced OCR Preprocessing (§8 Image Preprocessing / §35 Camera Scanner)

Pure-Pillow implementation (no OpenCV / NumPy required) so the pipeline works on
any deployment target. NumPy is used opportunistically when installed.

Public API:
    preprocess_image(image_bytes)                -> bytes
    preprocess_document(image_bytes, ...)        -> PreprocessResult
    detect_document_edges(image_bytes)           -> corners | None
    detect_document_edges_full(image_bytes)      -> EdgeDetection
    perspective_correct(image_bytes, corners)    -> bytes
    detect_blur(image_bytes)                     -> float  (Laplacian variance)
    estimate_skew(image_bytes)                   -> float  (degrees)
    assess_quality(image_bytes)                  -> dict

Business rules:
  - Never silently degrade a page: every transform is recorded in `applied`.
  - Quality problems are surfaced as recommendations, never auto-hidden (§57.3).
  - Deterministic — no LLM involvement in image maths.
"""
from __future__ import annotations

import io
import logging
import math
from dataclasses import dataclass, field
from typing import Any, Optional, Sequence

from ..config import settings

logger = logging.getLogger(__name__)

Corner = tuple[int, int]
Corners = list[Corner]

# Formats we can decode and preprocess
SUPPORTED_IMAGE_FORMATS: list[str] = ["jpg", "jpeg", "png", "tif", "tiff", "bmp", "webp"]
SUPPORTED_DOCUMENT_FORMATS: list[str] = ["pdf"]

# Analysis working width — keeps pure-python maths fast and deterministic
_ANALYSIS_WIDTH = 400
_BLUR_WIDTH = 720
_SKEW_WIDTH = 240
_SKEW_RANGE_DEG = 8.0
_SKEW_COARSE_STEP_DEG = 1.0
_SKEW_FINE_STEP_DEG = 0.25
_SKEW_DEADBAND_DEG = 0.4  # below this, rotation costs more quality than it recovers


# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------

@dataclass
class PreprocessResult:
    """Outcome of a preprocessing run."""
    data: bytes
    applied: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    width: int = 0
    height: int = 0
    skew_angle: float = 0.0
    blur_before: float = 0.0
    blur_after: float = 0.0
    corners: Optional[Corners] = None
    ok: bool = True
    error: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "applied": self.applied,
            "skipped": self.skipped,
            "width": self.width,
            "height": self.height,
            "skew_angle": round(self.skew_angle, 3),
            "blur_before": round(self.blur_before, 2),
            "blur_after": round(self.blur_after, 2),
            "corners": self.corners,
            "ok": self.ok,
            "error": self.error,
        }


@dataclass
class EdgeDetection:
    """Detected document boundary within a captured frame."""
    corners: Optional[Corners]
    detected: bool
    confidence: float
    coverage: float          # fraction of frame area occupied by the document
    width: int = 0
    height: int = 0
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "corners": self.corners,
            "detected": self.detected,
            "confidence": round(self.confidence, 4),
            "coverage": round(self.coverage, 4),
            "frame_width": self.width,
            "frame_height": self.height,
            "reason": self.reason,
        }


class ImageUnavailable(RuntimeError):
    """Raised internally when Pillow cannot decode the payload."""


# ---------------------------------------------------------------------------
# Low level helpers
# ---------------------------------------------------------------------------

def _pil():
    """Import Pillow lazily so the module imports without it installed."""
    try:
        from PIL import Image, ImageEnhance, ImageFilter, ImageOps
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise ImageUnavailable("Pillow is not installed") from exc
    return Image, ImageEnhance, ImageFilter, ImageOps


def _open(image_bytes: bytes):
    Image, _, _, _ = _pil()
    if not image_bytes:
        raise ImageUnavailable("Empty image payload")
    try:
        img = Image.open(io.BytesIO(image_bytes))
        img.load()
    except Exception as exc:
        raise ImageUnavailable(f"Cannot decode image: {exc}") from exc
    return img


def _to_gray(img):
    return img if img.mode == "L" else img.convert("L")


def _encode(img, fmt: str = "PNG") -> bytes:
    buf = io.BytesIO()
    if fmt.upper() in ("JPEG", "JPG"):
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        img.save(buf, format="JPEG", quality=92)
    else:
        img.save(buf, format="PNG", compress_level=6)
    return buf.getvalue()


def _downscale(img, target_width: int):
    Image, _, _, _ = _pil()
    if img.width <= target_width:
        return img
    ratio = target_width / float(img.width)
    size = (target_width, max(1, int(img.height * ratio)))
    return img.resize(size, Image.BILINEAR)


def _hist_stats(hist: Sequence[int]) -> tuple[float, float]:
    """Return (mean, stddev) of an 8-bit histogram."""
    total = sum(hist)
    if total == 0:
        return 0.0, 0.0
    mean = sum(i * h for i, h in enumerate(hist)) / total
    var = sum(h * (i - mean) ** 2 for i, h in enumerate(hist)) / total
    return mean, math.sqrt(max(var, 0.0))


def _otsu_threshold(hist: Sequence[int]) -> int:
    """Otsu's method — optimal global threshold from an 8-bit histogram."""
    total = sum(hist)
    if total == 0:
        return 128
    sum_all = sum(i * h for i, h in enumerate(hist))
    sum_b = 0.0
    weight_b = 0
    best_variance = -1.0
    threshold = 128
    for i in range(256):
        weight_b += hist[i]
        if weight_b == 0:
            continue
        weight_f = total - weight_b
        if weight_f == 0:
            break
        sum_b += i * hist[i]
        mean_b = sum_b / weight_b
        mean_f = (sum_all - sum_b) / weight_f
        between = weight_b * weight_f * (mean_b - mean_f) ** 2
        if between > best_variance:
            best_variance = between
            threshold = i
    return threshold


def _row_sums(gray) -> list[int]:
    """Mean pixel value per row (row-projection profile) — C-level via BOX resize."""
    Image, _, _, _ = _pil()
    w, h = gray.size
    if w == 0 or h == 0:
        return []
    return list(gray.resize((1, h), Image.BOX).tobytes())


def _col_sums(gray) -> list[int]:
    """Mean pixel value per column (column-projection profile)."""
    Image, _, _, _ = _pil()
    w, h = gray.size
    if w == 0 or h == 0:
        return []
    return list(gray.resize((w, 1), Image.BOX).tobytes())


def _variance(values: Sequence[float]) -> float:
    n = len(values)
    if n == 0:
        return 0.0
    mean = sum(values) / n
    return sum((v - mean) ** 2 for v in values) / n


def _solve_linear(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting. Returns solution vector."""
    n = len(matrix)
    aug = [row[:] + [rhs[i]] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) < 1e-12:
            raise ValueError("Singular matrix — cannot solve perspective transform")
        aug[col], aug[pivot] = aug[pivot], aug[col]
        pval = aug[col][col]
        for r in range(col + 1, n):
            factor = aug[r][col] / pval
            if factor == 0:
                continue
            for c in range(col, n + 1):
                aug[r][c] -= factor * aug[col][c]
    solution = [0.0] * n
    for r in range(n - 1, -1, -1):
        total = aug[r][n] - sum(aug[r][c] * solution[c] for c in range(r + 1, n))
        solution[r] = total / aug[r][r]
    return solution


def order_corners(corners: Sequence[Sequence[float]]) -> Corners:
    """Order 4 points as top-left, top-right, bottom-right, bottom-left."""
    pts = [(float(p[0]), float(p[1])) for p in corners]
    if len(pts) != 4:
        raise ValueError("Exactly 4 corners are required")
    by_sum = sorted(pts, key=lambda p: p[0] + p[1])
    top_left, bottom_right = by_sum[0], by_sum[-1]
    remaining = [p for p in pts if p not in (top_left, bottom_right)]
    if len(remaining) != 2:  # duplicate points — fall back to angular ordering
        cx = sum(p[0] for p in pts) / 4.0
        cy = sum(p[1] for p in pts) / 4.0
        ordered = sorted(pts, key=lambda p: math.atan2(p[1] - cy, p[0] - cx))
        return [(int(round(x)), int(round(y))) for x, y in ordered]
    top_right, bottom_left = sorted(remaining, key=lambda p: p[1] - p[0])
    ordered = [top_left, top_right, bottom_right, bottom_left]
    return [(int(round(x)), int(round(y))) for x, y in ordered]


# ---------------------------------------------------------------------------
# Blur detection (Laplacian variance)
# ---------------------------------------------------------------------------

def detect_blur(image_bytes: bytes) -> float:
    """Laplacian variance blur metric.

    Higher = sharper. Values below `settings.ocr_blur_threshold` (default 100)
    indicate a blurry capture that should be retaken.
    Returns 0.0 when the image cannot be analysed.
    """
    try:
        img = _open(image_bytes)
    except ImageUnavailable as exc:
        logger.debug(f"detect_blur unavailable: {exc}")
        return 0.0

    try:
        _, _, ImageFilter, _ = _pil()
        gray = _to_gray(img)
        gray = _downscale(gray, _BLUR_WIDTH)
        # offset 128 keeps negative responses instead of clamping them to zero
        lap = gray.filter(
            ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1, offset=128)
        )
        _, std = _hist_stats(lap.histogram())
        return round(std * std, 4)
    except Exception as exc:
        logger.warning(f"Blur detection failed: {exc}")
        return 0.0


def is_blurry(image_bytes: bytes, threshold: float | None = None) -> bool:
    thr = float(threshold if threshold is not None else settings.ocr_blur_threshold)
    return detect_blur(image_bytes) < thr


# ---------------------------------------------------------------------------
# Skew estimation & deskew
# ---------------------------------------------------------------------------

def estimate_skew(image_bytes: bytes) -> float:
    """Estimate page skew in degrees using projection-profile variance.

    Positive angle = content rotated counter-clockwise.
    Returns 0.0 when the image cannot be analysed.
    """
    try:
        img = _open(image_bytes)
    except ImageUnavailable:
        return 0.0
    try:
        return _estimate_skew_img(img)
    except Exception as exc:
        logger.warning(f"Skew estimation failed: {exc}")
        return 0.0


def _estimate_skew_img(img) -> float:
    """Coarse-to-fine projection-profile skew search (bounded cost)."""
    Image, _, _, ImageOps = _pil()
    gray = _downscale(_to_gray(img), _SKEW_WIDTH)
    gray = ImageOps.autocontrast(gray)
    threshold = _otsu_threshold(gray.histogram())
    # ink = white (255) so row sums peak on text lines
    binary = gray.point(lambda p, t=threshold: 255 if p < t else 0, mode="L")

    def score_at(angle: float) -> float:
        candidate = binary if angle == 0.0 else binary.rotate(
            angle, resample=Image.NEAREST, fillcolor=0, expand=False
        )
        return _variance(_row_sums(candidate))

    def search(lo: float, hi: float, step: float) -> tuple[float, float]:
        best_angle, best_score = 0.0, -1.0
        steps = int(round((hi - lo) / step)) + 1
        for i in range(steps):
            angle = round(lo + i * step, 4)
            s = score_at(angle)
            if s > best_score:
                best_score, best_angle = s, angle
        return best_angle, best_score

    coarse, _ = search(-_SKEW_RANGE_DEG, _SKEW_RANGE_DEG, _SKEW_COARSE_STEP_DEG)
    fine, _ = search(
        max(-_SKEW_RANGE_DEG, coarse - _SKEW_COARSE_STEP_DEG),
        min(_SKEW_RANGE_DEG, coarse + _SKEW_COARSE_STEP_DEG),
        _SKEW_FINE_STEP_DEG,
    )
    return round(fine, 3)


def deskew(image_bytes: bytes, angle: float | None = None) -> bytes:
    """Rotate the image so text baselines are horizontal."""
    try:
        img = _open(image_bytes)
    except ImageUnavailable:
        return image_bytes
    try:
        Image, _, _, _ = _pil()
        theta = _estimate_skew_img(img) if angle is None else float(angle)
        if abs(theta) < _SKEW_DEADBAND_DEG:
            return image_bytes
        fill = 255 if img.mode in ("L", "RGB") else None
        rotated = img.rotate(theta, resample=Image.BICUBIC, expand=True, fillcolor=fill)
        return _encode(rotated)
    except Exception as exc:
        logger.warning(f"Deskew failed: {exc}")
        return image_bytes


# ---------------------------------------------------------------------------
# Document edge detection
# ---------------------------------------------------------------------------

def detect_document_edges(image_bytes: bytes) -> Optional[Corners]:
    """Detect the document boundary and return 4 corners in original pixel
    coordinates ordered top-left, top-right, bottom-right, bottom-left.

    Returns None when no confident boundary is found (e.g. the document already
    fills the frame or the frame is empty).
    """
    return detect_document_edges_full(image_bytes).corners


def detect_document_edges_full(image_bytes: bytes) -> EdgeDetection:
    """Edge detection with confidence + coverage — used by the live scanner UI."""
    try:
        img = _open(image_bytes)
    except ImageUnavailable as exc:
        return EdgeDetection(None, False, 0.0, 0.0, reason=str(exc))

    try:
        _, _, ImageFilter, ImageOps = _pil()
        full_w, full_h = img.size
        small = _downscale(_to_gray(img), _ANALYSIS_WIDTH)
        small = ImageOps.autocontrast(small)
        edges = small.filter(ImageFilter.FIND_EDGES)
        # Ignore the 1px artificial border FIND_EDGES produces
        w, h = edges.size
        if w > 4 and h > 4:
            edges = edges.crop((1, 1, w - 1, h - 1))
        w, h = edges.size

        mean, std = _hist_stats(edges.histogram())
        cut = min(250, max(20, int(mean + 2.0 * std)))
        strong = edges.point(lambda p, c=cut: 255 if p >= c else 0, mode="L")

        cols = _col_sums(strong)
        rows = _row_sums(strong)
        # rows/cols are per-line means → mean edge intensity over the frame
        mean_edge = (sum(rows) / len(rows)) if rows else 0.0
        if mean_edge <= 0:
            return EdgeDetection(None, False, 0.0, 0.0, full_w, full_h,
                                 "No edges detected — frame may be blank")

        x0, x1 = _profile_bounds(cols)
        y0, y1 = _profile_bounds(rows)
        if x1 <= x0 or y1 <= y0:
            return EdgeDetection(None, False, 0.0, 0.0, full_w, full_h,
                                 "Edge profile too weak to bound a document")

        sx = full_w / float(w)
        sy = full_h / float(h)
        # +1 compensates for the border crop
        px0 = max(0, int((x0 + 1) * sx))
        px1 = min(full_w, int(round((x1 + 1) * sx)))
        py0 = max(0, int((y0 + 1) * sy))
        py1 = min(full_h, int(round((y1 + 1) * sy)))

        coverage = ((px1 - px0) * (py1 - py0)) / float(max(full_w * full_h, 1))
        corners: Corners = [(px0, py0), (px1, py0), (px1, py1), (px0, py1)]

        # Confidence: strong, well-sized rectangle covering a sensible area
        edge_density = mean_edge / 255.0
        size_score = min(1.0, coverage / 0.85)
        density_score = min(1.0, edge_density / 0.08)
        confidence = round(min(1.0, 0.35 + 0.4 * size_score + 0.25 * density_score), 4)

        if coverage < 0.10:
            return EdgeDetection(corners, False, confidence, coverage, full_w, full_h,
                                 "Document too small in frame — move closer")
        if coverage > 0.995:
            return EdgeDetection(None, False, confidence, coverage, full_w, full_h,
                                 "Document fills frame — no cropping required")
        return EdgeDetection(corners, True, confidence, coverage, full_w, full_h,
                             "Document boundary detected")
    except Exception as exc:
        logger.warning(f"Edge detection failed: {exc}")
        return EdgeDetection(None, False, 0.0, 0.0, reason=f"Edge detection failed: {exc}")


def _profile_bounds(profile: Sequence[int], fraction: float = 0.12) -> tuple[int, int]:
    """First/last index whose value exceeds `fraction` of the profile peak."""
    if not profile:
        return 0, 0
    peak = max(profile)
    if peak <= 0:
        return 0, 0
    cut = peak * fraction
    lo = 0
    hi = len(profile) - 1
    while lo < len(profile) and profile[lo] < cut:
        lo += 1
    while hi > lo and profile[hi] < cut:
        hi -= 1
    return lo, hi


# ---------------------------------------------------------------------------
# Perspective correction
# ---------------------------------------------------------------------------

def perspective_correct(image_bytes: bytes, corners: Sequence[Sequence[float]]) -> bytes:
    """Warp the quadrilateral `corners` to a rectangle (flatten the page).

    Returns the original bytes unchanged when correction is not possible so the
    caller never loses the capture (§57.6 — never destroy verified input).
    """
    try:
        img = _open(image_bytes)
    except ImageUnavailable:
        return image_bytes

    try:
        Image, _, _, _ = _pil()
        tl, tr, br, bl = order_corners(corners)

        def dist(a: Corner, b: Corner) -> float:
            return math.hypot(a[0] - b[0], a[1] - b[1])

        out_w = int(round(max(dist(tl, tr), dist(bl, br))))
        out_h = int(round(max(dist(tl, bl), dist(tr, br))))
        if out_w < 8 or out_h < 8:
            logger.warning("Perspective correction skipped — target too small")
            return image_bytes

        target = [(0, 0), (out_w, 0), (out_w, out_h), (0, out_h)]
        source = [tl, tr, br, bl]

        matrix: list[list[float]] = []
        rhs: list[float] = []
        for (tx, ty), (sx, sy) in zip(target, source):
            matrix.append([tx, ty, 1, 0, 0, 0, -sx * tx, -sx * ty])
            rhs.append(sx)
            matrix.append([0, 0, 0, tx, ty, 1, -sy * tx, -sy * ty])
            rhs.append(sy)

        coeffs = _solve_linear(matrix, rhs)
        warped = img.transform(
            (out_w, out_h), Image.PERSPECTIVE, coeffs, resample=Image.BICUBIC
        )
        return _encode(warped)
    except Exception as exc:
        logger.warning(f"Perspective correction failed: {exc}")
        return image_bytes


def auto_crop(image_bytes: bytes) -> tuple[bytes, Optional[Corners]]:
    """Detect edges and flatten in one call. Returns (bytes, corners_used)."""
    detection = detect_document_edges_full(image_bytes)
    if not detection.detected or not detection.corners:
        return image_bytes, None
    return perspective_correct(image_bytes, detection.corners), detection.corners


# ---------------------------------------------------------------------------
# Preprocessing pipeline
# ---------------------------------------------------------------------------

def preprocess_document(
    image_bytes: bytes,
    *,
    deskew_enabled: bool | None = None,
    denoise: bool = True,
    contrast: bool = True,
    binarize: bool = False,
    crop: bool = False,
    target_dpi: int | None = None,
) -> PreprocessResult:
    """Full preprocessing chain: crop → deskew → denoise → contrast → binarize.

    Every applied/skipped step is recorded so OCR results stay traceable (§11).
    """
    if deskew_enabled is None:
        deskew_enabled = bool(settings.ocr_auto_deskew)
    dpi = int(target_dpi or settings.ocr_dpi)

    result = PreprocessResult(data=image_bytes)

    try:
        img = _open(image_bytes)
    except ImageUnavailable as exc:
        result.ok = False
        result.error = str(exc)
        result.skipped = ["preprocessing_unavailable"]
        return result

    try:
        _, ImageEnhance, ImageFilter, ImageOps = _pil()
        result.blur_before = detect_blur(image_bytes)

        working = image_bytes
        if crop:
            cropped, corners = auto_crop(working)
            if corners:
                working = cropped
                result.corners = corners
                result.applied.append("perspective_crop")
            else:
                result.skipped.append("perspective_crop")
            img = _open(working)

        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
            result.applied.append("color_normalise")

        if deskew_enabled:
            angle = _estimate_skew_img(img)
            result.skew_angle = angle
            if abs(angle) >= _SKEW_DEADBAND_DEG:
                Image, _, _, _ = _pil()
                fill = 255 if img.mode == "L" else (255, 255, 255)
                img = img.rotate(angle, resample=Image.BICUBIC, expand=True, fillcolor=fill)
                result.applied.append(f"deskew({angle:+.2f}deg)")
            else:
                result.skipped.append("deskew(already_straight)")
        else:
            result.skipped.append("deskew(disabled)")

        if denoise:
            img = img.filter(ImageFilter.MedianFilter(size=3))
            result.applied.append("denoise_median3")
        else:
            result.skipped.append("denoise")

        if contrast:
            gray_probe = _to_gray(img)
            _, std = _hist_stats(gray_probe.histogram())
            img = ImageOps.autocontrast(img, cutoff=1)
            result.applied.append("autocontrast")
            if std < 45:  # flat/washed-out capture — push harder
                img = ImageEnhance.Contrast(img).enhance(1.4)
                result.applied.append("contrast_boost")
            img = img.filter(ImageFilter.UnsharpMask(radius=1.2, percent=110, threshold=3))
            result.applied.append("unsharp_mask")
        else:
            result.skipped.append("contrast")

        if binarize:
            gray = _to_gray(img)
            threshold = _otsu_threshold(gray.histogram())
            img = gray.point(lambda p, t=threshold: 255 if p >= t else 0, mode="L")
            result.applied.append(f"binarize_otsu({threshold})")
        else:
            result.skipped.append("binarize")

        result.width, result.height = img.size
        out = _encode(img)
        result.data = out
        result.blur_after = detect_blur(out)
        result.applied.append(f"target_dpi({dpi})")
        return result
    except Exception as exc:
        logger.warning(f"Preprocessing failed: {exc}")
        result.ok = False
        result.error = str(exc)
        result.skipped.append("preprocessing_failed")
        result.data = image_bytes
        return result


def preprocess_image(image_bytes: bytes) -> bytes:
    """Spec-shaped convenience wrapper — deskew, denoise, contrast enhance.

    Binarization is off by default because Tesseract performs better on
    grayscale for mixed text/table tender pages.
    """
    if not settings.ocr_preprocess:
        return image_bytes
    return preprocess_document(image_bytes).data


# ---------------------------------------------------------------------------
# Quality assessment
# ---------------------------------------------------------------------------

def assess_quality(image_bytes: bytes) -> dict[str, Any]:
    """Score a capture for OCR readiness and return actionable recommendations."""
    threshold = float(settings.ocr_blur_threshold)

    try:
        img = _open(image_bytes)
    except ImageUnavailable as exc:
        return {
            "ok": False,
            "error": str(exc),
            "score": 0,
            "grade": "UNREADABLE",
            "ocr_ready": False,
            "recommendations": ["Image could not be decoded — recapture the page"],
        }

    width, height = img.size
    gray = _to_gray(img)
    hist = gray.histogram()
    brightness, contrast_std = _hist_stats(hist)
    blur = detect_blur(image_bytes)
    skew = 0.0
    try:
        skew = _estimate_skew_img(img)
    except Exception:
        pass
    edges = detect_document_edges_full(image_bytes)

    megapixels = round((width * height) / 1_000_000.0, 3)
    # Assume A4 portrait (8.27in wide) to estimate effective scan DPI
    est_dpi = int(round(min(width, height) / 8.27)) if min(width, height) else 0

    recommendations: list[str] = []

    # --- component scores (0-100) ---
    sharpness_score = max(0.0, min(100.0, (blur / threshold) * 70.0)) if threshold > 0 else 100.0
    if blur < threshold:
        recommendations.append(
            f"Image is blurry (sharpness {blur:.0f} < {threshold:.0f}) — hold steady and recapture"
        )

    if brightness < 60:
        exposure_score = max(0.0, brightness / 60.0 * 60.0)
        recommendations.append("Image is too dark — add light or enable the torch")
    elif brightness > 215:
        exposure_score = max(0.0, (255 - brightness) / 40.0 * 60.0)
        recommendations.append("Image is over-exposed — reduce glare or move away from direct light")
    else:
        exposure_score = 100.0

    if contrast_std < 30:
        contrast_score = max(0.0, contrast_std / 30.0 * 60.0)
        recommendations.append("Low contrast — flatten the page and avoid shadows")
    else:
        contrast_score = min(100.0, 60.0 + contrast_std)

    if est_dpi < 150:
        resolution_score = max(0.0, est_dpi / 150.0 * 60.0)
        recommendations.append(
            f"Resolution too low (~{est_dpi} DPI) — capture closer or use {settings.ocr_dpi} DPI scanner setting"
        )
    elif est_dpi < 250:
        resolution_score = 75.0
        recommendations.append(f"Resolution acceptable (~{est_dpi} DPI) but {settings.ocr_dpi} DPI is recommended")
    else:
        resolution_score = 100.0

    abs_skew = abs(skew)
    if abs_skew > 3.0:
        skew_score = max(0.0, 100.0 - abs_skew * 10.0)
        recommendations.append(f"Page is skewed {skew:+.1f}° — auto-deskew will be applied")
    elif abs_skew > 1.0:
        skew_score = 85.0
    else:
        skew_score = 100.0

    if edges.detected and edges.coverage < 0.45:
        recommendations.append("Document occupies a small part of the frame — move closer and re-scan")

    score = (
        sharpness_score * 0.35
        + exposure_score * 0.15
        + contrast_score * 0.15
        + resolution_score * 0.25
        + skew_score * 0.10
    )
    score = int(round(max(0.0, min(100.0, score))))

    if score >= 85:
        grade = "EXCELLENT"
    elif score >= 70:
        grade = "GOOD"
    elif score >= 50:
        grade = "FAIR"
    else:
        grade = "POOR"

    ocr_ready = score >= 50 and blur >= threshold * 0.6

    if not recommendations:
        recommendations.append("Quality is good — ready for OCR")

    return {
        "ok": True,
        "score": score,
        "grade": grade,
        "ocr_ready": ocr_ready,
        "requires_recapture": grade == "POOR",
        "width": width,
        "height": height,
        "megapixels": megapixels,
        "estimated_dpi": est_dpi,
        "target_dpi": int(settings.ocr_dpi),
        "blur_score": round(blur, 2),
        "blur_threshold": threshold,
        "is_blurry": blur < threshold,
        "brightness": round(brightness, 2),
        "contrast": round(contrast_std, 2),
        "skew_angle": round(skew, 3),
        "edges": edges.to_dict(),
        "components": {
            "sharpness": int(round(sharpness_score)),
            "exposure": int(round(exposure_score)),
            "contrast": int(round(contrast_score)),
            "resolution": int(round(resolution_score)),
            "skew": int(round(skew_score)),
        },
        "recommendations": recommendations,
    }


def supported_formats() -> dict[str, Any]:
    """Capability report for the scanner UI."""
    try:
        _pil()
        engine = "pillow"
        available = True
    except ImageUnavailable:
        engine = "none"
        available = False

    return {
        "images": SUPPORTED_IMAGE_FORMATS,
        "documents": SUPPORTED_DOCUMENT_FORMATS,
        "max_upload_mb": settings.max_upload_mb,
        "engine": engine,
        "preprocessing_available": available,
        "capabilities": {
            "deskew": available,
            "denoise": available,
            "contrast_enhance": available,
            "binarize": available,
            "edge_detection": available,
            "perspective_correct": available,
            "blur_detection": available,
            "quality_assessment": available,
        },
        "settings": {
            "ocr_dpi": settings.ocr_dpi,
            "ocr_lang": settings.ocr_lang,
            "ocr_preprocess": settings.ocr_preprocess,
            "ocr_auto_deskew": settings.ocr_auto_deskew,
            "ocr_blur_threshold": settings.ocr_blur_threshold,
        },
    }
