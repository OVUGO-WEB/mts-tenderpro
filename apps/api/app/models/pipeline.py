"""
Auto-Pilot Pipeline Models (§Auto-Pilot)

Tables:
  - pipeline_jobs        : tracks auto-pilot pipeline execution per stage
  - quotes               : supplier quotes keyed on normalized SKU
  - price_memory         : cached last-confirmed price per normalized SKU
  - evidence             : Field/Value/Confidence/Document/Page evidence records
  - boq_supplier_matches : supplier candidates matched to a BoQ item
  - tender_reports       : generated draft report payload

Business rules:
  - Never invent prices — unresolved items are recorded as UNKNOWN and block approval
  - Every extraction carries evidence (document, page, snippet, confidence)
  - Financial totals are computed in code, never by an LLM
"""
import uuid
from datetime import datetime, date

from sqlalchemy import (
    String, Text, DateTime, Date, ForeignKey, Boolean, Integer, Numeric, func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base


# Canonical stage order for the auto-pilot pipeline
PIPELINE_STAGES: list[str] = [
    "av_scan",
    "ocr_process",
    "extract_metadata",
    "extract_boq",
    "match_suppliers",
    "price_search",
    "cost_compute",
    "report_generate",
]

# Stages triggered by trigger_pipeline (av_scan runs at upload time)
TRIGGER_STAGES: list[str] = [
    "ocr_process",
    "extract_metadata",
    "extract_boq",
    "match_suppliers",
    "price_search",
    "cost_compute",
    "report_generate",
]

JOB_STATUSES: list[str] = ["pending", "running", "completed", "failed", "skipped"]


class PipelineJob(Base):
    """Tracks a single stage of auto-pilot pipeline execution."""

    __tablename__ = "pipeline_jobs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tender_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tender_documents.id", ondelete="SET NULL"), nullable=True, index=True
    )

    stage: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    sequence: Mapped[int] = mapped_column(Integer, default=0)
    attempts: Mapped[int] = mapped_column(Integer, default=0)

    payload_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    tender = relationship("Tender", backref="pipeline_jobs")

    def __repr__(self) -> str:
        return f"<PipelineJob {self.stage}>"

class Quote(Base):
    """Supplier quote for a normalized SKU (auto-pilot price waterfall source)."""

    __tablename__ = "quotes"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=True, index=True
    )
    normalized_sku: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    unit_price: Mapped[float] = mapped_column(Numeric(15, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="NAD")
    uom: Mapped[str | None] = mapped_column(String(50), nullable=True)

    source_kind: Mapped[str] = mapped_column(String(20), default="quote", index=True)
    # quote | catalog | osint | memory | rfq_response
    source_ref: Mapped[str | None] = mapped_column(Text, nullable=True)  # file path or url
    rfq_response_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("rfq_responses.id", ondelete="SET NULL"), nullable=True, index=True
    )
    evidence_ref: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    quote_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    confidence: Mapped[float] = mapped_column(Numeric(5, 4), default=0.5)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    supplier = relationship("Supplier", backref="pipeline_quotes")

    def __repr__(self) -> str:
        return f"<Quote {self.normalized_sku}>"

class PriceMemory(Base):
    """Cached last-confirmed price per normalized SKU for fast waterfall lookups."""

    __tablename__ = "price_memory"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    normalized_sku: Mapped[str] = mapped_column(String(500), nullable=False, unique=True, index=True)
    last_confirmed_price: Mapped[float] = mapped_column(Numeric(15, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="NAD")
    uom: Mapped[str | None] = mapped_column(String(50), nullable=True)
    as_of: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_ref: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float] = mapped_column(Numeric(5, 4), default=0.5)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    def __repr__(self) -> str:
        return f"<PriceMemory {self.normalized_sku}>"

class Evidence(Base):
    """Evidence record backing an extracted field (§11 Field/Value/Confidence/Document/Page)."""

    __tablename__ = "evidence"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tender_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tender_documents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    boq_item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("boq_items.id", ondelete="CASCADE"), nullable=True, index=True
    )

    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bbox: Mapped[str | None] = mapped_column(String(200), nullable=True)  # "x0,y0,x1,y1"
    snippet: Mapped[str | None] = mapped_column(Text, nullable=True)

    field: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    value: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float] = mapped_column(Numeric(5, 4), default=0.5)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self) -> str:
        return f"<Evidence {self.field}>"

class BoqSupplierMatch(Base):
    """Supplier candidate matched to a BoQ item by category/keyword scoring."""

    __tablename__ = "boq_supplier_matches"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    boq_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("boq_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tender_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    supplier_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False, index=True
    )

    match_score: Mapped[float] = mapped_column(Numeric(5, 4), default=0.0)
    matched_terms: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON list
    match_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    rank: Mapped[int] = mapped_column(Integer, default=0)
    rfq_suggested: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    def __repr__(self) -> str:
        return f"<BoqSupplierMatch score={self.match_score}>"

class TenderReport(Base):
    """Generated auto-pilot draft report for a tender."""

    __tablename__ = "tender_reports"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tender_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(30), default="DRAFT")
    # DRAFT, APPROVED, SUPERSEDED
    report_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    unknown_count: Mapped[int] = mapped_column(Integer, default=0)
    provisional_count: Mapped[int] = mapped_column(Integer, default=0)
    priced_count: Mapped[int] = mapped_column(Integer, default=0)

    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    def __repr__(self) -> str:
        return f"<TenderReport {self.status}>"