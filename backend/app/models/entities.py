"""SQLAlchemy ORM models defined by Section 8 of the SRS."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class Contact(Base):
    """Represents a unique WhatsApp contact interacting with the assistant."""

    __tablename__ = "contacts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    whatsapp_number: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    first_greeting_sent: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    language_preference: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    conversations: Mapped[list["Conversation"]] = relationship(
        back_populates="contact", cascade="all, delete-orphan"
    )
    memories: Mapped[list["ContactMemory"]] = relationship(
        back_populates="contact", cascade="all, delete-orphan"
    )
    tuition_requests: Mapped[list["TuitionRequest"]] = relationship(
        back_populates="contact", cascade="all, delete-orphan"
    )


class Conversation(Base):
    """Represents a conversation thread belonging to a single contact."""

    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conversations_contact_updated", "contact_id", "updated_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    contact_id: Mapped[int] = mapped_column(
        ForeignKey("contacts.id", ondelete="CASCADE"), index=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    contact: Mapped["Contact"] = relationship(back_populates="conversations")
    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan"
    )


class Message(Base):
    """Stores incoming and outgoing messages with delivery status and deduplication ID."""

    __tablename__ = "messages"
    __table_args__ = (Index("ix_messages_conversation_timestamp", "conversation_id", "timestamp"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    sender: Mapped[str] = mapped_column(String(32), nullable=False)
    message_text: Mapped[str] = mapped_column(Text, nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="received", nullable=False)
    external_message_id: Mapped[str | None] = mapped_column(
        String(128), unique=True, index=True, nullable=True
    )

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")


class ContactMemory(Base):
    """Stores strictly isolated per-contact key/value memories."""

    __tablename__ = "contact_memories"
    __table_args__ = (
        UniqueConstraint("contact_id", "memory_key", name="uq_contact_memory_key"),
        Index("ix_contact_memories_contact_updated", "contact_id", "updated_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    contact_id: Mapped[int] = mapped_column(
        ForeignKey("contacts.id", ondelete="CASCADE"), index=True, nullable=False
    )
    memory_key: Mapped[str] = mapped_column(String(120), nullable=False)
    memory_value: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    contact: Mapped["Contact"] = relationship(back_populates="memories")


class TuitionRequest(Base):
    """Tracks tuition inquiries and schedule change requests through approval states."""

    __tablename__ = "tuition_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    contact_id: Mapped[int] = mapped_column(
        ForeignKey("contacts.id", ondelete="CASCADE"), index=True, nullable=False
    )
    student_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    class_level: Mapped[str | None] = mapped_column(String(80), nullable=True)
    institution: Mapped[str | None] = mapped_column(String(160), nullable=True)
    subjects: Mapped[str | None] = mapped_column(Text, nullable=True)
    preferred_days: Mapped[str | None] = mapped_column(String(120), nullable=True)
    preferred_time: Mapped[str | None] = mapped_column(String(120), nullable=True)
    proposed_days: Mapped[str | None] = mapped_column(String(120), nullable=True)
    proposed_time: Mapped[str | None] = mapped_column(String(120), nullable=True)
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    teaching_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(40), default="collecting", index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    contact: Mapped["Contact"] = relationship(back_populates="tuition_requests")
    approvals: Mapped[list["Approval"]] = relationship(
        back_populates="tuition_request", cascade="all, delete-orphan"
    )
    approved_schedules: Mapped[list["ApprovedSchedule"]] = relationship(
        back_populates="tuition_request", cascade="all, delete-orphan"
    )


class Approval(Base):
    """Records authenticated owner approval/rejection/alternate-time decisions."""

    __tablename__ = "approvals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    tuition_request_id: Mapped[int] = mapped_column(
        ForeignKey("tuition_requests.id", ondelete="CASCADE"), index=True, nullable=False
    )
    owner_id: Mapped[str] = mapped_column(String(80), nullable=False)
    decision: Mapped[str] = mapped_column(String(40), nullable=False)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    tuition_request: Mapped["TuitionRequest"] = relationship(back_populates="approvals")


class ApprovedSchedule(Base):
    """Stores confirmed tuition schedules only after required owner approval."""

    __tablename__ = "approved_schedules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    tuition_request_id: Mapped[int] = mapped_column(
        ForeignKey("tuition_requests.id", ondelete="CASCADE"), index=True, nullable=False
    )
    contact_id: Mapped[int] = mapped_column(
        ForeignKey("contacts.id", ondelete="CASCADE"), index=True, nullable=False
    )
    schedule_details: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="confirmed", nullable=False)
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    tuition_request: Mapped["TuitionRequest"] = relationship(back_populates="approved_schedules")


class AuditLog(Base):
    """Immutable audit log of sensitive owner and administrative actions."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    owner_id: Mapped[str] = mapped_column(String(80), nullable=False)
    action: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    target_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_id: Mapped[str] = mapped_column(String(64), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    # Column is named "metadata" in DB; mapped to metadata_json to avoid clashing with Base.metadata.
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSON, nullable=True)


class ProviderConfig(Base):
    """Stores non-secret AI provider settings and fallback priority (no API keys)."""

    __tablename__ = "provider_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    provider_name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    settings_json: Mapped[dict[str, Any] | None] = mapped_column("settings", JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


class KnowledgeDocument(Base):
    """Uploaded document (PDF/text) stored for reading and scoped RAG retrieval."""

    __tablename__ = "knowledge_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    contact_id: Mapped[int | None] = mapped_column(
        ForeignKey("contacts.id", ondelete="CASCADE"), index=True, nullable=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[str] = mapped_column(String(32), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    extracted_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    chunks: Mapped[list["DocumentChunk"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class DocumentChunk(Base):
    """Chunked passage and embedding vector linked to a KnowledgeDocument."""

    __tablename__ = "document_chunks"
    __table_args__ = (Index("ix_document_chunks_doc_idx", "document_id", "chunk_index"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("knowledge_documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    contact_id: Mapped[int | None] = mapped_column(
        ForeignKey("contacts.id", ondelete="CASCADE"), index=True, nullable=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding_json: Mapped[list[float]] = mapped_column("embedding", JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    document: Mapped["KnowledgeDocument"] = relationship(back_populates="chunks")
