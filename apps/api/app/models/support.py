"""
AI Support Concierge Models

Tables:
  - support_articles: knowledge base source documents (help docs, guides)
  - support_chunks: retrievable chunks of an article (embedding stored as JSON string — no pgvector dependency)
  - support_threads: a conversation thread with the concierge
  - support_messages: individual turns (user/assistant/system) with sources + confidence
  - support_feedback: thumbs up/down on an assistant message

Principle: every assistant answer is traceable to a source article (§11, §43).
"""
import uuid
from sqlalchemy import String, Text, DateTime, ForeignKey, Boolean, Integer, Float
from sqlalchemy.orm import Mapped, mapped_column, relationship
from datetime import datetime
from ..database import Base


class SupportArticle(Base):
    """Knowledge base article — the citable source of truth for support answers."""
    __tablename__ = "support_articles"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)

    # Null = global article visible to all companies (RBAC scoping)
    company_scope: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), nullable=True, index=True
    )

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow
    )

    chunks = relationship("SupportChunk", back_populates="article", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<SupportArticle {self.title}>"

class SupportChunk(Base):
    """Retrievable chunk of an article.

    `embedding` is a JSON string (list of floats) so we stay portable across
    SQLite/Postgres without a pgvector dependency. Null until embeddings are generated —
    keyword retrieval works without it.
    """
    __tablename__ = "support_chunks"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    article_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("support_articles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[str | None] = mapped_column(Text, nullable=True)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    article = relationship("SupportArticle", back_populates="chunks")

    def __repr__(self) -> str:
        return f"<SupportChunk idx={self.chunk_index}>"

class SupportThread(Base):
    """A support conversation. Anonymous threads allowed (user_id nullable)."""
    __tablename__ = "support_threads"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("companies.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False, default="New conversation")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.utcnow, onupdate=datetime.utcnow
    )

    messages = relationship(
        "SupportMessage", back_populates="thread", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<SupportThread {self.title}>"

class SupportMessage(Base):
    """One turn in a support thread.

    `sources` is a JSON string list of {title, href}. `confidence` 0..1.
    `fallback` True when confidence below threshold and human handoff was offered.
    """
    __tablename__ = "support_messages"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    thread_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("support_threads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user | assistant | system
    content: Mapped[str] = mapped_column(Text, nullable=False)
    sources: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON string
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    fallback: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    thread = relationship("SupportThread", back_populates="messages")

    def __repr__(self) -> str:
        return f"<SupportMessage {self.role}>"

class SupportFeedback(Base):
    """Thumbs up/down on an assistant message — drives answer quality review."""
    __tablename__ = "support_feedback"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    thread_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("support_threads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("support_messages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    vote: Mapped[str] = mapped_column(String(10), nullable=False)  # up | down
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow)

    def __repr__(self) -> str:
        return f"<SupportFeedback {self.vote}>"