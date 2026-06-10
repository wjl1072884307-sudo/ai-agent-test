"""SQLAlchemy ORM entities for scans, conversations, messages and analysis data."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> datetime:
    """Return an aware UTC timestamp for persisted records."""

    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Base class for all ORM entities."""


class Scan(Base):
    """scans - scan batch."""

    __tablename__ = "scans"
    __table_args__ = (
        CheckConstraint("status IN ('running', 'done', 'failed')", name="ck_scans_status"),
        CheckConstraint("total >= 0", name="ck_scans_total_non_negative"),
        CheckConstraint("processed >= 0", name="ck_scans_processed_non_negative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="running")
    total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_msg: Mapped[str | None] = mapped_column(Text, nullable=True)

    conversations: Mapped[list["Conversation"]] = relationship(
        back_populates="scan", cascade="all, delete-orphan"
    )


class Conversation(Base):
    """conversations - one chat item processed during a scan."""

    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint("unread_count >= 0", name="ck_conversations_unread_count_non_negative"),
        CheckConstraint("status IN ('ok', 'read_failed')", name="ck_conversations_status"),
        Index("ix_conversations_scan_id", "scan_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey("scans.id"), nullable=False)
    contact: Mapped[str | None] = mapped_column(String(255), nullable=True)
    unread_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    row_bbox: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="ok")
    scanned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    scan: Mapped[Scan] = relationship(back_populates="conversations")
    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.ocr_order",
    )
    summary: Mapped["Summary | None"] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        uselist=False,
    )
    candidate: Mapped["Candidate | None"] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        uselist=False,
    )


class Message(Base):
    """messages - OCR-extracted chat message."""

    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint("sender IN ('them', 'me', 'unknown')", name="ck_messages_sender"),
        CheckConstraint("ocr_order >= 0", name="ck_messages_ocr_order_non_negative"),
        Index("ix_messages_conversation_id", "conversation_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), nullable=False)
    sender: Mapped[str] = mapped_column(String(20), nullable=False, default="unknown")
    text: Mapped[str] = mapped_column(Text, nullable=False)
    ocr_order: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class Summary(Base):
    """summaries - one generated summary per conversation."""

    __tablename__ = "summaries"
    __table_args__ = (
        UniqueConstraint("conversation_id", name="uq_summaries_conversation_id"),
        Index("ix_summaries_conversation_id", "conversation_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    conversation: Mapped[Conversation] = relationship(back_populates="summary")


class Candidate(Base):
    """candidates - one structured candidate card per conversation."""

    __tablename__ = "candidates"
    __table_args__ = (
        UniqueConstraint("conversation_id", name="uq_candidates_conversation_id"),
        CheckConstraint("extracted_by IN ('rule', 'llm', 'mixed')", name="ck_candidates_extracted_by"),
        Index("ix_candidates_conversation_id", "conversation_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"), nullable=False)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    position: Mapped[str | None] = mapped_column(String(255), nullable=True)
    experience: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contact: Mapped[str | None] = mapped_column(String(255), nullable=True)
    expectation: Mapped[str | None] = mapped_column(String(255), nullable=True)
    extra: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_ocr: Mapped[str] = mapped_column(Text, nullable=False)
    extracted_by: Mapped[str] = mapped_column(String(20), nullable=False, default="rule")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    conversation: Mapped[Conversation] = relationship(back_populates="candidate")
