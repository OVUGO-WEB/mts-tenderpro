"""
Addendum Version Intelligence Models (§13)

Tables:
  - tender_document_versions: tracks each version of a tender document with evidence
  - tender_addenda: tracks detected addenda with change details and re-run tracking

Spec: Version → Diff → Recompute → Notify
"""
import uuid
from sqlalchemy import String, Text, DateTime, Date, ForeignKey, Boolean, Integer, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from datetime import datetime
from ..database import Base


class TenderDocumentVersion(Base):
    """Snapshot of a tender document at a specific version.

    Stores evidence: field, value, confidence, document_id, page, section, source_text, status (§11).
    """
    __tablename__ = "tender_document_versions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tender_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tender_documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    hash_sha256: Mapped[str] = mapped_column(String(128), nullable=False)
    document_type: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # Evidence snapshot (JSON string of extracted fields)
    evidence_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Metadata
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ocr_confidence: Mapped[float | None] = mapped_column(Numeric(5, 4), nullable=True)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    change_type: Mapped[str] = mapped_column(String(50), default="INITIAL")
    # INITIAL, ADDENDUM, CORRECTION, REVISION
    change_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Audit
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    detected_by: Mapped[str] = mapped_column(String(50), default="SYSTEM")
    # SYSTEM, USER, AI
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    tender = relationship("Tender", backref="document_versions")

    def __repr__(self) -> str:
        return f"<TenderDocumentVersion v{self.version}>"

class TenderAddendum(Base):
    """Detected addendum or document change with diff details.

    Tracks what changed and whether compliance/pricing/risk have been re-run.
    """
    __tablename__ = "tender_addenda"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tender_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tender_documents.id", ondelete="CASCADE"), nullable=True, index=True
    )

    # Addendum identification
    addendum_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    title: Mapped[str] = mapped_column(String(500), nullable=False, default="Untitled Addendum")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    # What changed
    change_type: Mapped[str] = mapped_column(String(50), default="UNKNOWN")
    # CLOSING_DATE, BOQ_QUANTITY, SPECIFICATION, SCOPE, NEW_DOCUMENT, OTHER
    field_changed: Mapped[str | None] = mapped_column(String(200), nullable=True)
    old_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    boq_item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("boq_items.id", ondelete="SET NULL"), nullable=True
    )

    # Source evidence
    source_document: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_section: Mapped[str | None] = mapped_column(String(300), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Numeric(5, 4), nullable=True)

    # Conflict detection
    is_conflict: Mapped[bool] = mapped_column(Boolean, default=False)
    conflict_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolution: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # USE_LATEST, USE_ORIGINAL, MANUAL_REVIEW

    # Re-run tracking (§13 auto re-run)
    compliance_rerun: Mapped[bool] = mapped_column(Boolean, default=False)
    pricing_rerun: Mapped[bool] = mapped_column(Boolean, default=False)
    risk_rerun: Mapped[bool] = mapped_column(Boolean, default=False)
    notified: Mapped[bool] = mapped_column(Boolean, default=False)

    # Action
    action_required: Mapped[str] = mapped_column(String(50), default="NONE")
    # NONE, REVIEW, RECOMPLY, REPRICE, REASSESS_RISK

    # Audit
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    detected_by: Mapped[str] = mapped_column(String(50), default="AI")
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_by: Mapped[str | None] = mapped_column(String(50), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    tender = relationship("Tender", backref="addenda")

    def __repr__(self) -> str:
        return f"<TenderAddendum {self.title}>"