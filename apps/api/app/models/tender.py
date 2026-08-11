import uuid
from sqlalchemy import String, Text, DateTime, Date, Time, func, ForeignKey, Boolean, Numeric, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship
from datetime import datetime, date, time
from ..database import Base

class Tender(Base):
    __tablename__ = "tenders"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("companies.id"), nullable=True, index=True)  # assigned company
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    tender_number: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(1000), nullable=False)
    procuring_entity: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source: Mapped[str | None] = mapped_column(String(300), nullable=True)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    publication_date: Mapped[date | None] = mapped_column(nullable=True)
    closing_date: Mapped[date | None] = mapped_column(nullable=True)
    closing_time: Mapped[time | None] = mapped_column(nullable=True)
    site_visit_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    clarification_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    submission_method: Mapped[str | None] = mapped_column(String(200), nullable=True)
    submission_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    estimated_value: Mapped[float | None] = mapped_column(Numeric(15,2), nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="NAD")
    procurement_category: Mapped[str | None] = mapped_column(String(200), nullable=True)
    location: Mapped[str | None] = mapped_column(String(300), nullable=True)

    status: Mapped[str] = mapped_column(String(50), default="DISCOVERED", index=True)  # 16-state workflow
    bid_decision: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)  # BID, BID_WITH_CONDITIONS, REVIEW_REQUIRED, NO_BID
    bid_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    risk_score: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)  # LOW, MEDIUM, HIGH

    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    documents = relationship("TenderDocument", back_populates="tender", cascade="all, delete-orphan")
    boq_items = relationship("BoqItem", back_populates="tender", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Tender {self.title}>"

class TenderDocument(Base):
    __tablename__ = "tender_documents"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tender_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True)
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(500), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(200), nullable=False)
    size_bytes: Mapped[int] = mapped_column(nullable=False)
    hash_sha256: Mapped[str] = mapped_column(String(128), nullable=False)
    storage_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    document_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    version: Mapped[int] = mapped_column(default=1)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ocr_status: Mapped[str] = mapped_column(String(50), default="PENDING", index=True)  # PENDING, PROCESSING, DONE, FAILED, REQUIRES_REVIEW
    ocr_confidence: Mapped[float | None] = mapped_column(Numeric(5,4), nullable=True)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    tender = relationship("Tender", back_populates="documents")

    def __repr__(self) -> str:
        return f"<TenderDocument {self.filename}>"

class BoqItem(Base):
    __tablename__ = "boq_items"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tender_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True)
    item_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    specification: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    quantity: Mapped[float | None] = mapped_column(Numeric(12,3), nullable=True)
    unit_price: Mapped[float | None] = mapped_column(Numeric(15,2), nullable=True)
    total_price: Mapped[float | None] = mapped_column(Numeric(15,2), nullable=True)
    vat_included: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    source_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Numeric(5,4), nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="UNPRICED", index=True)  # UNPRICED, PRICED, VERIFIED, NOT_VERIFIED
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    tender = relationship("Tender", back_populates="boq_items")


    def __repr__(self) -> str:
        return f"<BoqItem {self.description}>"