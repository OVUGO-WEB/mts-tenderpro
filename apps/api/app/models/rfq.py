"""
RFQ (Request for Quotation) models.

Two generations live side by side and share the `rfqs` / `rfq_items` tables:

  * Legacy single-supplier RFQ (``rfqs.supplier_id`` + ``rfq_number``) used by
    ``routers/rfqs.py``.
  * RFQ *package* system (``rfqs.ref`` + ``rfq_recipients``) used by
    ``routers/rfq.py`` — one RFQ per tender fanned out to many suppliers, each
    receiving only the BoQ lines they were matched against.

Package flow:
    generate  -> RFQ + RFQRecipient(s) + RFQItem(s)
    send      -> RFQMessage(direction="out") with the generated XLSX attached
    reply     -> RFQResponse (parsed by hidden Line ID) + RFQMessage(direction="in")
    accept    -> Quote / SupplierQuote rows carrying evidence_ref back to the file
"""
import uuid
from sqlalchemy import String, Text, DateTime, func, ForeignKey, Boolean, Numeric, Integer, Date
from sqlalchemy.orm import Mapped, mapped_column, relationship
from datetime import datetime, date
from ..database import Base

# Package-system status vocabularies (lowercase). The legacy router uses
# uppercase values on the same columns; both are tolerated.
RFQ_STATUSES: list[str] = ["draft", "sent", "closed"]
RECIPIENT_STATUSES: list[str] = ["draft", "sent", "replied", "imported", "closed"]
MESSAGE_DIRECTIONS: list[str] = ["out", "in"]


class RFQ(Base):
    __tablename__ = "rfqs"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    tender_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, index=True)
    # Legacy single-supplier RFQs pin a supplier here; package RFQs leave it NULL
    # and fan out through rfq_recipients instead.
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=True, index=True)
    rfq_number: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    ref: Mapped[str | None] = mapped_column(String(100), nullable=True, unique=True, index=True)
    status: Mapped[str] = mapped_column(String(50), default="DRAFT")  # legacy: DRAFT..CLOSED / package: draft|sent|closed
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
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
    recipients = relationship("RFQRecipient", back_populates="rfq", cascade="all, delete-orphan")
    supplier = relationship("Supplier")

    def __repr__(self) -> str:
        return f"<RFQ {self.rfq_number}>"

class RFQRecipient(Base):
    """One supplier on an RFQ package — owns its own line subset and mailbox thread."""

    __tablename__ = "rfq_recipients"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    rfq_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("rfqs.id", ondelete="CASCADE"), nullable=False, index=True)
    supplier_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False, index=True)
    to_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reply_alias: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    # Soft reference to rfq_messages.id — deliberately not a FK to avoid a
    # circular table dependency (rfq_messages.recipient_id -> rfq_recipients.id).
    last_email_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    rfq = relationship("RFQ", back_populates="recipients")
    supplier = relationship("Supplier")
    items = relationship(
        "RFQItem", back_populates="recipient", cascade="all, delete-orphan",
        foreign_keys="RFQItem.recipient_id",
    )
    messages = relationship(
        "RFQMessage", back_populates="recipient", cascade="all, delete-orphan",
        foreign_keys="RFQMessage.recipient_id",
    )
    responses = relationship("RFQResponse", back_populates="recipient", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<RFQRecipient rfq={self.rfq_id}>"

class RFQItem(Base):
    __tablename__ = "rfq_items"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    rfq_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("rfqs.id", ondelete="CASCADE"), nullable=False, index=True)
    recipient_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("rfq_recipients.id", ondelete="CASCADE"), nullable=True, index=True)
    boq_item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("boq_items.id"), nullable=True)
    line_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    specification: Mapped[str | None] = mapped_column(Text, nullable=True)
    quantity: Mapped[float | None] = mapped_column(Numeric(12, 3), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # Package-system aliases (kept in sync with quantity/unit on write)
    qty: Mapped[float | None] = mapped_column(Numeric(12, 3), nullable=True)
    uom: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # response
    quoted_price: Mapped[float | None] = mapped_column(Numeric(15, 2), nullable=True)
    quoted_vat: Mapped[float | None] = mapped_column(Numeric(15, 2), nullable=True)
    quoted_delivery: Mapped[float | None] = mapped_column(Numeric(15, 2), nullable=True)
    quoted_lead_time: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_quoted: Mapped[bool] = mapped_column(Boolean, default=False)

    rfq = relationship("RFQ", back_populates="items")
    recipient = relationship("RFQRecipient", back_populates="items", foreign_keys=[recipient_id])

    def __repr__(self) -> str:
        return f"<RFQItem {self.description}>"

class RFQMessage(Base):
    """Outbound/inbound email log for an RFQ recipient (audit trail of what was sent)."""

    __tablename__ = "rfq_messages"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    recipient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("rfq_recipients.id", ondelete="CASCADE"), nullable=False, index=True)
    direction: Mapped[str] = mapped_column(String(10), default="out", index=True)  # out | in
    subject: Mapped[str | None] = mapped_column(String(500), nullable=True)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    attachments_json: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON list of {filename, path, size}
    provider_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="queued")  # queued|sent|failed|received
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    recipient = relationship("RFQRecipient", back_populates="messages", foreign_keys=[recipient_id])

    def __repr__(self) -> str:
        return f"<RFQMessage {self.subject}>"

class RFQResponse(Base):
    """A supplier reply attachment plus its parse outcome."""

    __tablename__ = "rfq_responses"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    recipient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("rfq_recipients.id", ondelete="CASCADE"), nullable=False, index=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    attachment_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    attachment_name: Mapped[str | None] = mapped_column(String(500), nullable=True)
    parsed: Mapped[bool] = mapped_column(Boolean, default=False)
    parsed_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    errors_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    recipient = relationship("RFQRecipient", back_populates="responses")

    def __repr__(self) -> str:
        return f"<RFQResponse {self.attachment_name}>"