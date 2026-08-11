import uuid
from sqlalchemy import String, Text, DateTime, func, ForeignKey, Numeric, Date
from sqlalchemy.orm import Mapped, mapped_column
from datetime import datetime, date
from ..database import Base

class TenderAward(Base):
    __tablename__ = "tender_awards"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    tender_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenders.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    outcome: Mapped[str] = mapped_column(String(50), nullable=False)  # AWARDED, LOST, CANCELLED, DISQUALIFIED, WITHDRAWN, NO_DECISION
    awarded_value: Mapped[float | None] = mapped_column(Numeric(15,2), nullable=True)
    bid_value: Mapped[float | None] = mapped_column(Numeric(15,2), nullable=True)
    actual_cost: Mapped[float | None] = mapped_column(Numeric(15,2), nullable=True)
    profit: Mapped[float | None] = mapped_column(Numeric(15,2), nullable=True)
    margin: Mapped[float | None] = mapped_column(Numeric(5,2), nullable=True)
    winning_supplier: Mapped[str | None] = mapped_column(String(500), nullable=True)
    reason_for_loss: Mapped[str | None] = mapped_column(Text, nullable=True)
    lessons_learned: Mapped[str | None] = mapped_column(Text, nullable=True)
    award_date: Mapped[date | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    def __repr__(self) -> str:
        return f"<TenderAward {self.outcome}>"

class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    tender_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tenders.id"), nullable=True, index=True)
    type: Mapped[str] = mapped_column(String(100), nullable=False)  # TENDER_CLOSING, RFQ_OVERDUE, EXPIRY, AWARD, etc.
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_read: Mapped[bool] = mapped_column(default=False)
    channel: Mapped[str] = mapped_column(String(50), default="in_app")  # in_app, email, whatsapp
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


    def __repr__(self) -> str:
        return f"<Notification {self.title}>"