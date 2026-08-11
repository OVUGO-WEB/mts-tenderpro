"""
Billing & Subscription Models (§P3 Enhancement)

Tables:
  - plans: subscription plan definitions
  - subscriptions: company subscriptions
  - invoices: billing invoices
  - payments: payment records
  - bank_details: EFT payment instructions
"""
import uuid
from sqlalchemy import String, Text, DateTime, Date, ForeignKey, Boolean, Integer, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship
from datetime import datetime, date
from ..database import Base


class Plan(Base):
    """Subscription plan definition."""
    __tablename__ = "plans"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    currency: Mapped[str] = mapped_column(String(10), default="NAD")
    onboarding_fee_cents: Mapped[int] = mapped_column(Integer, default=0)
    monthly_fee_cents: Mapped[int] = mapped_column(Integer, default=0)
    vat_rate_bps: Mapped[int] = mapped_column(Integer, default=1500)  # 15% = 1500 bps
    vat_inclusive: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Quota fields
    storage_quota_gb: Mapped[int] = mapped_column(Integer, default=5)  # GB
    training_sessions: Mapped[int] = mapped_column(Integer, default=2)
    activation_sla_days: Mapped[int] = mapped_column(Integer, default=2)  # business days
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self) -> str:
        return f"<Plan {self.name}>"

class Subscription(Base):
    """Company subscription."""
    __tablename__ = "subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), nullable=False, index=True)
    plan_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("plans.id"), nullable=False)

    status: Mapped[str] = mapped_column(String(50), default="pending_onboarding", index=True)
    # pending_onboarding, active, past_due, suspended, canceled
    onboarding_invoice_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("invoices.id"), nullable=True)
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_billing_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    grace_days: Mapped[int] = mapped_column(Integer, default=7)
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Dunning tracking
    last_dunning_stage: Mapped[str] = mapped_column(String(50), default="none")
    # none, reminder, warning, suspend_notice
    last_comm_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Special approval override (admin only)
    special_approval: Mapped[bool] = mapped_column(Boolean, default=False)
    special_approval_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    special_approval_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    special_approval_deadline: Mapped[date | None] = mapped_column(Date, nullable=True)

    # Payment terms
    payment_terms_days: Mapped[int] = mapped_column(Integer, default=0)  # 0=due on receipt, 7=Net 7, 14=Net 14

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow)

    plan = relationship("Plan")

    def __repr__(self) -> str:
        return f"<Subscription {self.status}>"

class Invoice(Base):
    """Billing invoice with sequential numbering."""
    __tablename__ = "invoices"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), nullable=False, index=True)
    subscription_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("subscriptions.id"), nullable=True)

    # Sequential invoice number (per fiscal year)
    invoice_no: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    kind: Mapped[str] = mapped_column(String(50), default="onboarding")
    # onboarding, recurring

    # Amounts (all in cents)
    amount_cents: Mapped[int] = mapped_column(Integer, default=0)
    vat_cents: Mapped[int] = mapped_column(Integer, default=0)
    total_cents: Mapped[int] = mapped_column(Integer, default=0)

    # Dates
    due_at: Mapped[date] = mapped_column(Date, nullable=False)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    email_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Status
    status: Mapped[str] = mapped_column(String(50), default="draft", index=True)
    # draft, issued, paid, void

    # References
    unique_reference: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    issued_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    def __repr__(self) -> str:
        return f"<Invoice {self.invoice_no}>"

class Payment(Base):
    """Payment record."""
    __tablename__ = "payments"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    invoice_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("invoices.id"), nullable=False, index=True)

    provider: Mapped[str] = mapped_column(String(50), default="manual_eft")
    # manual_eft, gateway_dpo, gateway_paygate
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="pending")
    # pending, confirmed, failed

    # EFT specific
    reference: Mapped[str | None] = mapped_column(String(200), nullable=True)
    proof_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    provider_txn_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    source_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Review
    reviewed_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    def __repr__(self) -> str:
        return f"<Payment {self.provider}>"

class BankDetail(Base):
    """Bank account details for EFT payments."""
    __tablename__ = "bank_details"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    bank_name: Mapped[str] = mapped_column(String(200), nullable=False)
    account_name: Mapped[str] = mapped_column(String(300), nullable=False)
    account_number: Mapped[str] = mapped_column(String(100), nullable=False)
    branch_code: Mapped[str] = mapped_column(String(50), nullable=False)
    swift_bic: Mapped[str | None] = mapped_column(String(50), nullable=True)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    def __repr__(self) -> str:
        return f"<BankDetail {self.display_name}>"