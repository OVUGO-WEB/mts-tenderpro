import uuid
from sqlalchemy import String, Text, DateTime, func, ForeignKey, Boolean, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from datetime import datetime, date
from ..database import Base

class Company(Base):
    __tablename__ = "companies"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    registered_name: Mapped[str] = mapped_column(String(300), nullable=False)
    trading_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    registration_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    bipa_info: Mapped[str | None] = mapped_column(Text, nullable=True)
    company_type: Mapped[str | None] = mapped_column(String(100), nullable=True)  # Close Corp, Pty Ltd, Sole etc
    date_established: Mapped[date | None] = mapped_column(nullable=True)
    physical_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    postal_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # encrypted banking
    bank_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    bank_account_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    bank_account_number_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    bank_branch: Mapped[str | None] = mapped_column(String(200), nullable=True)
    bank_branch_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    bank_account_type: Mapped[str | None] = mapped_column(String(50), nullable=True)

    tin: Mapped[str | None] = mapped_column(String(50), nullable=True)
    vat_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    vat_status: Mapped[str | None] = mapped_column(String(50), nullable=True)

    industries: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON array string
    product_categories: Mapped[str | None] = mapped_column(Text, nullable=True)
    services: Mapped[str | None] = mapped_column(Text, nullable=True)
    areas_of_operation: Mapped[str | None] = mapped_column(Text, nullable=True)
    capabilities_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    # relationships
    directors = relationship("CompanyDirector", back_populates="company", cascade="all, delete-orphan")
    certificates = relationship("CompanyCertificate", back_populates="company", cascade="all, delete-orphan")
    documents = relationship("CompanyDocument", back_populates="company", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Company {self.registered_name}>"

class CompanyDirector(Base):
    __tablename__ = "company_directors"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(300), nullable=False)
    id_number: Mapped[str | None] = mapped_column(String(100), nullable=True)
    role: Mapped[str | None] = mapped_column(String(100), nullable=True)
    share_percentage: Mapped[float | None] = mapped_column(Numeric(5,2), nullable=True)
    is_shareholder: Mapped[bool] = mapped_column(Boolean, default=False)
    company = relationship("Company", back_populates="directors")

    def __repr__(self) -> str:
        return f"<CompanyDirector {self.full_name}>"

class CompanyCertificate(Base):
    __tablename__ = "company_certificates"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    certificate_type: Mapped[str] = mapped_column(String(100), nullable=False)  # TAX_CLEARANCE, GOOD_STANDING, SOCIAL_SECURITY, etc
    certificate_number: Mapped[str | None] = mapped_column(String(200), nullable=True)
    issued_date: Mapped[date | None] = mapped_column(nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="VALID")  # VALID, EXPIRING, EXPIRED, MISSING
    document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("company_documents.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    company = relationship("Company", back_populates="certificates")

    def __repr__(self) -> str:
        return f"<CompanyCertificate {self.certificate_type}>"

class CompanyDocument(Base):
    __tablename__ = "company_documents"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True)
    filename: Mapped[str] = mapped_column(String(500), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(500), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(200), nullable=False)
    size_bytes: Mapped[int] = mapped_column(nullable=False)
    hash_sha256: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    storage_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    document_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    version: Mapped[int] = mapped_column(default=1)
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    company = relationship("Company", back_populates="documents")

    def __repr__(self) -> str:
        return f"<CompanyDocument {self.filename}>"
