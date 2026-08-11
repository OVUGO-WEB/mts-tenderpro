"""
Tender Discovery Models (DISCOVER stage)

Tables:
  - discovery_sources:   configured Namibian procurement portals (CPBN, NamWater, ...)
  - discovered_tenders:  raw listings harvested from a source, before import
  - watchlists:          keyword sets per company used to match new listings
  - discovery_logs:      one row per fetch run (observability / audit)

Namibia only. Every discovered item keeps its source URL + raw payload so the
imported tender is always traceable back to the portal that published it.
"""
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..database import Base


class DiscoverySource(Base):
    """A configured procurement portal we harvest tender listings from."""

    __tablename__ = "discovery_sources"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(300), nullable=False, unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="html")  # html | api
    base_url: Mapped[str] = mapped_column(Text, nullable=False)
    config_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    entity: Mapped[str | None] = mapped_column(String(300), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    last_fetch_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_status: Mapped[str | None] = mapped_column(String(50), nullable=True)  # OK, ERROR, NEVER_RUN
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_items_found: Mapped[int] = mapped_column(Integer, default=0)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    discovered = relationship(
        "DiscoveredTender", back_populates="source", cascade="all, delete-orphan"
    )
    logs = relationship("DiscoveryLog", back_populates="source", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<DiscoverySource {self.name}>"

class DiscoveredTender(Base):
    """A raw tender listing harvested from a source (pre-import)."""

    __tablename__ = "discovered_tenders"
    __table_args__ = (UniqueConstraint("source_id", "url", name="uq_discovered_source_url"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("discovery_sources.id", ondelete="CASCADE"), nullable=False, index=True
    )

    title: Mapped[str] = mapped_column(String(1000), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closing_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reference: Mapped[str | None] = mapped_column(String(300), nullable=True, index=True)

    file_ext: Mapped[str | None] = mapped_column(String(20), nullable=True)
    raw_data_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="new", index=True
    )  # new | imported | dismissed
    matched_watchlist_ids: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON list
    match_score: Mapped[float | None] = mapped_column(Numeric(6, 3), nullable=True)

    imported_tender_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tenders.id", ondelete="SET NULL"), nullable=True
    )
    imported_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    source = relationship("DiscoverySource", back_populates="discovered")

    def __repr__(self) -> str:
        return f"<DiscoveredTender {self.title}>"

class Watchlist(Base):
    """Keyword watchlist used to flag relevant discovered tenders."""

    __tablename__ = "watchlists"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), nullable=True, index=True
    )
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )

    name: Mapped[str] = mapped_column(String(300), nullable=False)
    keywords_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    exclude_keywords_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    notify_instant: Mapped[bool] = mapped_column(Boolean, default=True)
    notify_digest: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    def __repr__(self) -> str:
        return f"<Watchlist {self.name}>"

class DiscoveryLog(Base):
    """One row per fetch run against a source."""

    __tablename__ = "discovery_logs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("discovery_sources.id", ondelete="CASCADE"), nullable=True, index=True
    )

    items_found: Mapped[int] = mapped_column(Integer, default=0)
    items_new: Mapped[int] = mapped_column(Integer, default=0)
    items_matched: Mapped[int] = mapped_column(Integer, default=0)
    notifications_sent: Mapped[int] = mapped_column(Integer, default=0)

    status: Mapped[str] = mapped_column(String(20), default="OK")  # OK | ERROR | PARTIAL
    errors_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_seconds: Mapped[float] = mapped_column(Numeric(10, 3), default=0)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    source = relationship("DiscoverySource", back_populates="logs")

    def __repr__(self) -> str:
        return f"<DiscoveryLog {self.status}>"