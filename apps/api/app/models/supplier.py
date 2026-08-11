import uuid
from sqlalchemy import String, Text, DateTime, func, ForeignKey, Boolean, Numeric, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from datetime import datetime, date
from ..database import Base

class Supplier(Base):
    __tablename__ = "suppliers"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    company_name: Mapped[str] = mapped_column(String(300), nullable=False)
    contact_person: Mapped[str | None] = mapped_column(String(300), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    whatsapp: Mapped[str | None] = mapped_column(String(50), nullable=True)
    location: Mapped[str | None] = mapped_column(String(300), nullable=True)  # Windhoek, Swakopmund etc
    product_categories: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON or comma
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reliability_score: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 1-5
    response_rate: Mapped[str | None] = mapped_column(String(50), nullable=True)  # Excellent, Good, Poor
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    contacts = relationship("SupplierContact", back_populates="supplier", cascade="all, delete-orphan")
    quotes = relationship("SupplierQuote", back_populates="supplier", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Supplier {self.company_name}>"

class SupplierContact(Base):
    __tablename__ = "supplier_contacts"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    supplier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[str | None] = mapped_column(String(100), nullable=True)
    supplier = relationship("Supplier", back_populates="contacts")

    def __repr__(self) -> str:
        return f"<SupplierContact {self.name}>"

class SupplierQuote(Base):
    __tablename__ = "supplier_quotes"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    supplier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False, index=True)
    tender_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tenders.id"), nullable=True, index=True)
    boq_item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("boq_items.id"), nullable=True, index=True)
    product_name: Mapped[str] = mapped_column(String(500), nullable=False)
    specification: Mapped[str | None] = mapped_column(Text, nullable=True)
    quantity: Mapped[float | None] = mapped_column(Numeric(12,3), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    unit_price: Mapped[float] = mapped_column(Numeric(15,2), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="NAD")
    vat_inclusive: Mapped[bool] = mapped_column(Boolean, default=False)
    vat_amount: Mapped[float | None] = mapped_column(Numeric(15,2), nullable=True)
    delivery_cost: Mapped[float | None] = mapped_column(Numeric(15,2), nullable=True)
    lead_time_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    warranty: Mapped[str | None] = mapped_column(String(200), nullable=True)
    valid_until: Mapped[date | None] = mapped_column(nullable=True)
    source_type: Mapped[str] = mapped_column(String(50), default="SUPPLIER_QUOTE")  # HISTORICAL, SUPPLIER_QUOTE, PHONE_CONFIRMED, ONLINE, MANUAL
    # Provenance (§57.9 — every price traceable to a source)
    source_kind: Mapped[str] = mapped_column(String(20), default="quote", index=True)  # quote|catalog|osint|memory|rfq_response
    rfq_response_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("rfq_responses.id", ondelete="SET NULL"), nullable=True, index=True)
    evidence_ref: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Numeric(5,4), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    supplier = relationship("Supplier", back_populates="quotes")

    def __repr__(self) -> str:
        return f"<SupplierQuote {self.product_name}>"

class SupplierPriceHistory(Base):
    __tablename__ = "supplier_price_history"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("suppliers.id"), nullable=True)
    product_normalized: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    product_original: Mapped[str] = mapped_column(String(500), nullable=False)
    price: Mapped[float] = mapped_column(Numeric(15,2), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), default="NAD")
    vat_status: Mapped[str | None] = mapped_column(String(50), nullable=True)
    quantity: Mapped[float | None] = mapped_column(Numeric(12,3), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)
    source_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)
    verified_date: Mapped[date | None] = mapped_column(nullable=True)
    confidence: Mapped[float | None] = mapped_column(Numeric(5,4), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        UniqueConstraint("supplier_id", "product_normalized", "source_reference", name="uq_price_history"),
    )


    def __repr__(self) -> str:
        return f"<SupplierPriceHistory {self.product_normalized}>"