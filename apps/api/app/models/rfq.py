import uuid
from sqlalchemy import String, Text, DateTime, func, ForeignKey, Boolean, Numeric, Integer, Date
from sqlalchemy.orm import Mapped, mapped_column, relationship
from datetime import datetime, date
from ..database import Base

class RFQ(Base):
    __tablename__ = "rfqs"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    tender_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True)
    supplier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False, index=True)
    rfq_number: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(50), default="DRAFT")  # DRAFT, SENT, DELIVERED, REPLIED, PARTIAL, OVERDUE, CLOSED
    required_by: Mapped[date | None] = mapped_column(nullable=True)
    quote_deadline: Mapped[date | None] = mapped_column(nullable=True)
    vat_required: Mapped[bool] = mapped_column(Boolean, default=True)
    delivery_required: Mapped[bool] = mapped_column(Boolean, default=True)
    warranty_required: Mapped[str | None] = mapped_column(String(200), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    items = relationship("RFQItem", back_populates="rfq", cascade="all, delete-orphan")
    supplier = relationship("Supplier")

class RFQItem(Base):
    __tablename__ = "rfq_items"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    rfq_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("rfqs.id", ondelete="CASCADE"), nullable=False, index=True)
    boq_item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("boq_items.id"), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    specification: Mapped[str | None] = mapped_column(Text, nullable=True)
    quantity: Mapped[float | None] = mapped_column(Numeric(12,3), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # response
    quoted_price: Mapped[float | None] = mapped_column(Numeric(15,2), nullable=True)
    quoted_vat: Mapped[float | None] = mapped_column(Numeric(15,2), nullable=True)
    quoted_delivery: Mapped[float | None] = mapped_column(Numeric(15,2), nullable=True)
    quoted_lead_time: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_quoted: Mapped[bool] = mapped_column(Boolean, default=False)

    rfq = relationship("RFQ", back_populates="items")
