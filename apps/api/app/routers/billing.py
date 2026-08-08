"""
Billing & Subscription Router

Endpoints:
  POST /api/v1/auth/signup — create owner + company + subscription + onboarding invoice
  GET  /api/v1/plans/default — get default plan with VAT details
  GET  /api/v1/bank-details/active — get active EFT instructions
  GET  /api/v1/subscription — company subscription status
  GET  /api/v1/invoices — list invoices
  GET  /api/v1/invoices/{id} — invoice detail
  POST /api/v1/invoices/{id}/payments — upload proof of payment
  GET  /api/v1/admin/subscriptions — admin: list subscriptions
  POST /api/v1/admin/payments/{id}/confirm — admin: confirm payment
  POST /api/v1/admin/subscriptions/{id}/suspend|activate|cancel — admin: manage
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..dependencies import get_current_user
from ..models.user import User
from ..models.company import Company
from ..models.billing import Plan, Subscription, Invoice, Payment, BankDetail
from ..models.audit import AuditLog
from ..services.audit import log_audit

router = APIRouter(prefix="/api/v1", tags=["billing"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class SignupRequest(BaseModel):
    full_name: str
    email: str
    password: str
    company_name: str
    company_registration_no: str | None = None
    company_vat_no: str | None = None
    trading_name: str | None = None
    accept_terms: bool = False


class PaymentUploadRequest(BaseModel):
    reference: str | None = None
    source_note: str | None = None


class AdminSubscriptionAction(BaseModel):
    reason: str | None = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _generate_invoice_no(db: Session, kind: str = "onboarding") -> str:
    """Generate sequential invoice number per fiscal year."""
    year = date.today().year
    prefix = "INV" if kind == "onboarding" else "REC"
    count = db.query(Invoice).filter(Invoice.invoice_no.like(f"{prefix}-{year}-%")).count()
    return f"{prefix}-{year}-{count + 1:04d}"


def _generate_unique_reference(invoice_no: str) -> str:
    """Generate unique EFT reference."""
    suffix = uuid.uuid4().hex[:6].upper()
    return f"{invoice_no}-{suffix}"


def _calculate_vat(amount_cents: int, vat_rate_bps: int) -> int:
    """Calculate VAT amount from rate in basis points."""
    return (amount_cents * vat_rate_bps) // 10000


# ---------------------------------------------------------------------------
# Public endpoints
# ---------------------------------------------------------------------------

@router.get("/plans/default")
def get_default_plan(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Get the default subscription plan."""
    plan = db.query(Plan).filter(Plan.is_default == True, Plan.active == True).first()
    if not plan:
        return {"plan": None, "message": "No plan configured"}

    return {
        "plan": {
            "id": str(plan.id),
            "name": plan.name,
            "currency": plan.currency,
            "onboarding_fee_cents": plan.onboarding_fee_cents,
            "monthly_fee_cents": plan.monthly_fee_cents,
            "vat_rate_bps": plan.vat_rate_bps,
            "vat_rate_percent": plan.vat_rate_bps / 100,
            "vat_inclusive": plan.vat_inclusive,
            "storage_quota_gb": plan.storage_quota_gb,
            "training_sessions": plan.training_sessions,
            "activation_sla_days": plan.activation_sla_days,
        }
    }


@router.get("/bank-details/active")
def get_active_bank_details(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Get active EFT bank details."""
    details = db.query(BankDetail).filter(BankDetail.is_active == True).first()
    if not details:
        return {"bank_details": None}

    return {
        "bank_details": {
            "display_name": details.display_name,
            "bank_name": details.bank_name,
            "account_name": details.account_name,
            "account_number": details.account_number,
            "branch_code": details.branch_code,
            "swift_bic": details.swift_bic,
            "instructions": details.instructions,
        }
    }


@router.post("/auth/signup", status_code=201)
def signup(
    body: SignupRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Create owner user, company, subscription, and onboarding invoice."""
    from ..core.security import hash_password, create_access_token

    if not body.accept_terms:
        raise HTTPException(status_code=400, detail="Terms must be accepted")

    # Check if user exists
    existing = db.query(User).filter(User.email == body.email.lower()).first()
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    # Get or create user
    user = User(
        email=body.email.lower(),
        hashed_password=hash_password(body.password),
        full_name=body.full_name,
        role="owner",
        is_active=True,
    )
    db.add(user)
    db.flush()

    # Create company
    company = Company(
        owner_id=user.id,
        registered_name=body.company_name,
        trading_name=body.trading_name,
        registration_number=body.company_registration_no,
        vat_number=body.company_vat_no,
    )
    db.add(company)
    db.flush()

    # Get default plan
    plan = db.query(Plan).filter(Plan.is_default == True, Plan.active == True).first()
    if not plan:
        # Create default plan if none exists
        plan = Plan(
            name="TenderPro Namibia",
            is_default=True,
            onboarding_fee_cents=25000000,  # NAD 250,000
            monthly_fee_cents=250000,  # NAD 2,500
            vat_rate_bps=1500,  # 15%
            vat_inclusive=False,
            storage_quota_gb=5,
            training_sessions=2,
            activation_sla_days=2,
        )
        db.add(plan)
        db.flush()

    # Create subscription (pending onboarding)
    subscription = Subscription(
        company_id=company.id,
        plan_id=plan.id,
        status="pending_onboarding",
        grace_days=7,
        payment_terms_days=0,
    )
    db.add(subscription)
    db.flush()

    # Create onboarding invoice
    vat_cents = _calculate_vat(plan.onboarding_fee_cents, plan.vat_rate_bps)
    invoice = Invoice(
        company_id=company.id,
        subscription_id=subscription.id,
        invoice_no=_generate_invoice_no(db, "onboarding"),
        kind="onboarding",
        amount_cents=plan.onboarding_fee_cents,
        vat_cents=vat_cents,
        total_cents=plan.onboarding_fee_cents + vat_cents,
        due_at=date.today() + timedelta(days=7),
        status="issued",
        unique_reference=_generate_unique_reference(invoice_no=_generate_invoice_no(db, "onboarding")),
    )
    db.add(invoice)
    db.flush()

    # Update subscription with onboarding invoice
    subscription.onboarding_invoice_id = invoice.id
    db.commit()

    # Generate token
    token = create_access_token({"sub": str(user.id), "email": user.email, "role": user.role})

    log_audit(
        db, user.id,
        "SIGNUP_COMPLETED",
        "subscriptions", str(subscription.id),
        None, f"Company: {company.registered_name}",
        request_id=getattr(request.state, "request_id", None),
    )

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": str(user.id),
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
        },
        "subscription": {
            "id": str(subscription.id),
            "status": subscription.status,
        },
        "onboarding_invoice": {
            "id": str(invoice.id),
            "invoice_no": invoice.invoice_no,
            "amount_cents": invoice.amount_cents,
            "vat_cents": invoice.vat_cents,
            "total_cents": invoice.total_cents,
            "due_at": str(invoice.due_at),
            "unique_reference": invoice.unique_reference,
        },
        "message": "Signup complete. Please pay the onboarding invoice to activate.",
    }


# ---------------------------------------------------------------------------
# Authenticated endpoints
# ---------------------------------------------------------------------------

@router.get("/subscription")
def get_subscription(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Get company subscription status."""
    company = db.query(Company).filter(Company.owner_id == user.id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    subscription = db.query(Subscription).filter(
        Subscription.company_id == company.id
    ).first()

    if not subscription:
        return {"subscription": None}

    plan = db.query(Plan).filter(Plan.id == subscription.plan_id).first()

    return {
        "subscription": {
            "id": str(subscription.id),
            "status": subscription.status,
            "activated_at": str(subscription.activated_at) if subscription.activated_at else None,
            "next_billing_at": str(subscription.next_billing_at) if subscription.next_billing_at else None,
            "grace_days": subscription.grace_days,
            "special_approval": subscription.special_approval,
        },
        "plan": {
            "name": plan.name if plan else None,
            "monthly_fee_cents": plan.monthly_fee_cents if plan else 0,
            "vat_rate_bps": plan.vat_rate_bps if plan else 0,
        },
    }


@router.get("/invoices")
def list_invoices(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """List company invoices."""
    company = db.query(Company).filter(Company.owner_id == user.id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    invoices = db.query(Invoice).filter(
        Invoice.company_id == company.id
    ).order_by(Invoice.created_at.desc()).all()

    return {
        "invoices": [
            {
                "id": str(inv.id),
                "invoice_no": inv.invoice_no,
                "kind": inv.kind,
                "amount_cents": inv.amount_cents,
                "vat_cents": inv.vat_cents,
                "total_cents": inv.total_cents,
                "status": inv.status,
                "due_at": str(inv.due_at),
                "paid_at": str(inv.paid_at) if inv.paid_at else None,
                "unique_reference": inv.unique_reference,
            }
            for inv in invoices
        ],
        "count": len(invoices),
    }


@router.post("/invoices/{invoice_id}/payments")
def upload_payment(
    invoice_id: uuid.UUID,
    body: PaymentUploadRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Upload proof of payment for an invoice."""
    company = db.query(Company).filter(Company.owner_id == user.id).first()
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")

    invoice = db.query(Invoice).filter(
        Invoice.id == invoice_id,
        Invoice.company_id == company.id,
    ).first()
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")

    if invoice.status == "paid":
        raise HTTPException(status_code=400, detail="Invoice already paid")

    payment = Payment(
        invoice_id=invoice.id,
        provider="manual_eft",
        amount_cents=invoice.total_cents,
        status="pending",
        reference=body.reference,
        source_note=body.source_note,
    )
    db.add(payment)
    db.commit()

    return {
        "payment_id": str(payment.id),
        "status": "pending",
        "message": "Payment proof submitted. Awaiting admin confirmation.",
    }


# ---------------------------------------------------------------------------
# Admin endpoints
# ---------------------------------------------------------------------------

@router.get("/admin/subscriptions")
def admin_list_subscriptions(
    status_filter: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Admin: list all subscriptions."""
    if user.role != "owner":
        raise HTTPException(status_code=403, detail="Admin access required")

    query = db.query(Subscription)
    if status_filter:
        query = query.filter(Subscription.status == status_filter)

    subscriptions = query.order_by(Subscription.created_at.desc()).all()

    return {
        "subscriptions": [
            {
                "id": str(sub.id),
                "company_id": str(sub.company_id),
                "status": sub.status,
                "activated_at": str(sub.activated_at) if sub.activated_at else None,
                "next_billing_at": str(sub.next_billing_at) if sub.next_billing_at else None,
                "grace_days": sub.grace_days,
                "special_approval": sub.special_approval,
                "created_at": str(sub.created_at),
            }
            for sub in subscriptions
        ],
        "count": len(subscriptions),
    }


@router.post("/admin/payments/{payment_id}/confirm")
def admin_confirm_payment(
    payment_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Admin: confirm payment, issue receipt, activate if onboarding."""
    if user.role != "owner":
        raise HTTPException(status_code=403, detail="Admin access required")

    payment = db.query(Payment).filter(Payment.id == payment_id).first()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found")

    invoice = db.query(Invoice).filter(Invoice.id == payment.invoice_id).first()
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")

    # Mark payment confirmed
    payment.status = "confirmed"
    payment.reviewed_by = user.email
    payment.reviewed_at = datetime.utcnow()
    payment.received_at = datetime.utcnow()

    # Mark invoice paid
    invoice.status = "paid"
    invoice.paid_at = datetime.utcnow()

    # If onboarding invoice, activate subscription
    if invoice.kind == "onboarding":
        subscription = db.query(Subscription).filter(
            Subscription.onboarding_invoice_id == invoice.id
        ).first()
        if subscription:
            subscription.status = "active"
            subscription.activated_at = datetime.utcnow()
            subscription.next_billing_at = date.today() + timedelta(days=30)

    db.commit()

    log_audit(
        db, user.id,
        "PAYMENT_CONFIRMED",
        "payments", str(payment_id),
        "pending", "confirmed",
        request_id=getattr(request.state, "request_id", None),
    )

    return {
        "message": "Payment confirmed",
        "invoice_status": "paid",
        "subscription_status": "active" if invoice.kind == "onboarding" else None,
    }


@router.post("/admin/subscriptions/{subscription_id}/{action}")
def admin_subscription_action(
    subscription_id: uuid.UUID,
    action: str,
    body: AdminSubscriptionAction,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Admin: suspend, activate, or cancel subscription."""
    if user.role != "owner":
        raise HTTPException(status_code=403, detail="Admin access required")

    if action not in ("suspend", "activate", "cancel"):
        raise HTTPException(status_code=400, detail="Invalid action")

    subscription = db.query(Subscription).filter(Subscription.id == subscription_id).first()
    if not subscription:
        raise HTTPException(status_code=404, detail="Subscription not found")

    old_status = subscription.status

    if action == "suspend":
        subscription.status = "suspended"
    elif action == "activate":
        subscription.status = "active"
    elif action == "cancel":
        subscription.status = "canceled"
        subscription.canceled_at = datetime.utcnow()

    db.commit()

    log_audit(
        db, user.id,
        f"SUBSCRIPTION_{action.upper()}",
        "subscriptions", str(subscription.id),
        old_status, subscription.status,
        source=body.reason,
        request_id=getattr(request.state, "request_id", None),
    )

    return {
        "message": f"Subscription {action}ed",
        "status": subscription.status,
    }
