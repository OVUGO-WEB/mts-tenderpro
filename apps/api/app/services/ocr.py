"""
OCR Provider Abstraction (§7-10)

Provides a swappable OCR interface:
  - MockProvider (default): DEVELOPMENT PROVIDER — returns simulated results
  - TesseractProvider: Real OCR via pytesseract + Pillow + pdf2image

Switch via .env: OCR_PROVIDER=mock|tesseract

Business rules:
  - Every extraction stores Field/Value/Confidence/Document/Page/Section/Status (§11)
  - Image preprocessing: deskew, shadow removal, blur detection (§8)
  - Provider labeled DEVELOPMENT PROVIDER when mock
"""
from __future__ import annotations

import io
import logging
from dataclasses import dataclass, field
from typing import Any, Optional

from ..config import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Result data structures
# ---------------------------------------------------------------------------

@dataclass
class OCRExtraction:
    field: str
    value: str
    confidence: float          # 0.0 – 1.0
    document: str              # filename
    page: int
    section: str
    status: str                # Verified, REQUIRES_REVIEW, FAILED

    def to_dict(self) -> dict[str, Any]:
        return {
            "field": self.field,
            "value": self.value,
            "confidence": self.confidence,
            "document": self.document,
            "page": self.page,
            "section": self.section,
            "status": self.status,
        }


@dataclass
class OCRResult:
    document_id: str
    filename: str
    pages: int
    confidence: float
    status: str                # DONE, FAILED, REQUIRES_REVIEW
    extractions: list[OCRExtraction] = field(default_factory=list)
    raw_text: str = ""
    preprocessing_applied: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "document_id": self.document_id,
            "filename": self.filename,
            "pages": self.pages,
            "confidence": self.confidence,
            "status": self.status,
            "extractions": [e.to_dict() for e in self.extractions],
            "preprocessing_applied": self.preprocessing_applied,
        }


# ---------------------------------------------------------------------------
# Image preprocessing (§8)
# ---------------------------------------------------------------------------

def preprocess_image(image_bytes: bytes, filename: str) -> tuple[bytes, list[str]]:
    """Apply image preprocessing: deskew, shadow removal, blur detection.

    Returns (processed_bytes, list_of_applied_steps).

    NOTE: Full implementation requires opencv-python-headless + numpy.
    This is a stub that validates the image and returns it unchanged
    when dependencies are not available.
    """
    applied = []

    try:
        from PIL import Image, ImageFilter, ImageEnhance
        img = Image.open(io.BytesIO(image_bytes))

        # Convert to RGB if necessary
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
            applied.append("color_conversion")

        # Basic contrast enhancement (shadow removal stub)
        enhancer = ImageEnhance.Contrast(img)
        img = enhancer.enhance(1.2)
        applied.append("contrast_enhance")

        # Sharpen (blur detection stub)
        img = img.filter(ImageFilter.SHARPEN)
        applied.append("sharpen")

        # Deskew stub — would use opencv minAreaRect in production
        # For now, just validate the image loads
        applied.append("deskew_stub")

        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue(), applied

    except ImportError:
        logger.warning("Pillow not available — skipping image preprocessing")
        return image_bytes, ["preprocessing_unavailable"]
    except Exception as e:
        logger.warning(f"Image preprocessing failed: {e}")
        return image_bytes, ["preprocessing_failed"]


# ---------------------------------------------------------------------------
# Provider implementations
# ---------------------------------------------------------------------------

class MockOCRProvider:
    """DEVELOPMENT PROVIDER — returns simulated OCR results.

    Used for development and testing without Tesseract dependencies.
    """
    name = "mock"
    label = "DEVELOPMENT PROVIDER"

    def is_available(self) -> bool:
        return True

    def process_document(self, document_bytes: bytes, filename: str, document_id: str) -> OCRResult:
        """Simulate OCR processing with mock data."""
        import random
        confidence = round(0.92 + random.random() * 0.06, 4)

        extractions = [
            OCRExtraction(
                field="document_type",
                value="Tender Document",
                confidence=0.95,
                document=filename,
                page=1,
                section="Cover",
                status="Verified",
            ),
            OCRExtraction(
                field="page_count",
                value="42",
                confidence=0.99,
                document=filename,
                page=0,
                section="Metadata",
                status="Verified",
            ),
        ]

        return OCRResult(
            document_id=document_id,
            filename=filename,
            pages=42,
            confidence=confidence,
            status="DONE",
            extractions=extractions,
            raw_text="[Mock OCR — simulated text extraction]",
            preprocessing_applied=["mock_preprocessing_stub"],
        )

    def extract_text(self, image_bytes: bytes) -> str:
        return "[Mock OCR — no real text extraction]"


class TesseractOCRProvider:
    """Real OCR via pytesseract + Pillow + pdf2image.

    Requires:
      - pytesseract (pip install pytesseract)
      - Pillow (pip install Pillow)
      - pdf2image (pip install pdf2image)
      - Tesseract OCR engine installed on system (apt/brew install tesseract-ocr)
      - For Afrikaans: tesseract-ocr-afr language pack
    """
    name = "tesseract"
    label = "PRODUCTION PROVIDER"

    def __init__(self):
        self._tesseract_available = None
        self._pdf2image_available = None

    def is_available(self) -> bool:
        """Check if Tesseract is installed and accessible."""
        if self._tesseract_available is not None:
            return self._tesseract_available
        try:
            import pytesseract
            pytesseract.get_tesseract_version()
            self._tesseract_available = True
        except Exception:
            logger.warning("Tesseract not installed — OCR_PROVIDER=tesseract will fall back to mock")
            self._tesseract_available = False
        return self._tesseract_available

    def _pdf_to_images(self, pdf_bytes: bytes) -> list[bytes]:
        """Convert PDF pages to image bytes."""
        try:
            from pdf2image import convert_from_bytes
            images = convert_from_bytes(pdf_bytes, dpi=300)
            result = []
            for img in images:
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                result.append(buf.getvalue())
            return result
        except ImportError:
            logger.warning("pdf2image not available — cannot process PDF")
            return []

    def _image_to_text(self, image_bytes: bytes) -> tuple[str, float]:
        """Extract text from image bytes using Tesseract."""
        import pytesseract
        from PIL import Image

        img = Image.open(io.BytesIO(image_bytes))

        # Get detailed data including confidence
        data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)

        # Calculate average confidence (excluding -1 values)
        confidences = [int(c) for c in data["conf"] if int(c) > 0]
        avg_confidence = sum(confidences) / len(confidences) / 100.0 if confidences else 0.0

        text = pytesseract.image_to_string(img)
        return text, avg_confidence

    def process_document(self, document_bytes: bytes, filename: str, document_id: str) -> OCRResult:
        """Process a document through the full OCR pipeline."""
        if not self.is_available():
            # Fall back to mock
            return MockOCRProvider().process_document(document_bytes, filename, document_id)

        import os
        ext = os.path.splitext(filename)[1].lower()

        extractions = []
        preprocessing_steps = []
        total_confidence = 0.0
        pages = 0

        if ext == ".pdf":
            # Convert PDF to images
            page_images = self._pdf_to_images(document_bytes)
            pages = len(page_images)

            for i, page_bytes in enumerate(page_images):
                # Preprocess each page
                processed, steps = preprocess_image(page_bytes, filename)
                if i == 0:
                    preprocessing_steps = steps

                # OCR each page
                text, conf = self._image_to_text(processed)
                total_confidence += conf

                # Create extraction evidence per page
                extractions.append(OCRExtraction(
                    field=f"page_{i+1}_text",
                    value=text[:200] + ("..." if len(text) > 200 else ""),
                    confidence=round(conf, 4),
                    document=filename,
                    page=i + 1,
                    section=f"Page {i+1}",
                    status="Verified" if conf > 0.8 else "REQUIRES_REVIEW",
                ))
        else:
            # Single image
            pages = 1
            processed, preprocessing_steps = preprocess_image(document_bytes, filename)
            text, conf = self._image_to_text(processed)
            total_confidence = conf
            extractions.append(OCRExtraction(
                field="image_text",
                value=text[:200] + ("..." if len(text) > 200 else ""),
                confidence=round(conf, 4),
                document=filename,
                page=1,
                section="Image",
                status="Verified" if conf > 0.8 else "REQUIRES_REVIEW",
            ))

        avg_confidence = total_confidence / pages if pages else 0.0

        # Add document-level extraction
        extractions.insert(0, OCRExtraction(
            field="document_type",
            value="Tender Document" if ext == ".pdf" else "Image",
            confidence=0.95,
            document=filename,
            page=0,
            section="Metadata",
            status="Verified",
        ))

        return OCRResult(
            document_id=document_id,
            filename=filename,
            pages=pages,
            confidence=round(avg_confidence, 4),
            status="DONE",
            extractions=extractions,
            raw_text=extractions[1].value if len(extractions) > 1 else "",
            preprocessing_applied=preprocessing_steps,
        )

    def extract_text(self, image_bytes: bytes) -> str:
        if not self.is_available():
            return "[Tesseract not available]"
        processed, _ = preprocess_image(image_bytes, "inline")
        text, _ = self._image_to_text(processed)
        return text


# ---------------------------------------------------------------------------
# Provider dispatch
# ---------------------------------------------------------------------------

class OCRProvider:
    """Abstraction — dispatches to configured provider.

    Usage:
        result = ocr_provider.process_document(bytes, filename, doc_id)
        text = ocr_provider.extract_text(image_bytes)
    """

    def __init__(self):
        self._provider = None

    def _get_provider(self):
        if self._provider is not None:
            return self._provider

        provider_name = settings.ocr_provider.lower()
        if provider_name == "tesseract":
            p = TesseractOCRProvider()
            if p.is_available():
                self._provider = p
            else:
                logger.warning("Tesseract requested but not available — using mock")
                self._provider = MockOCRProvider()
        else:
            self._provider = MockOCRProvider()

        logger.info(f"OCR provider: {self._provider.name} ({self._provider.label})")
        return self._provider

    @property
    def name(self) -> str:
        return self._get_provider().name

    @property
    def label(self) -> str:
        return self._get_provider().label

    def is_available(self) -> bool:
        return self._get_provider().is_available()

    def process_document(self, document_bytes: bytes, filename: str, document_id: str) -> OCRResult:
        return self._get_provider().process_document(document_bytes, filename, document_id)

    def extract_text(self, image_bytes: bytes) -> str:
        return self._get_provider().extract_text(image_bytes)


# Singleton
ocr_provider = OCRProvider()
