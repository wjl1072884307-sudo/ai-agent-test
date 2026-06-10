"""Database setup and repository methods for the storage layer."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload, sessionmaker

from src.models.contracts import (
    Candidate as CandidateContract,
    ConversationDTO,
    ConversationDetailDTO,
    MessageDTO,
    StatsDTO,
    Summary as SummaryContract,
    SummaryDTO,
)
from src.storage.models import Base
from src.storage.models import Candidate as CandidateModel
from src.storage.models import Conversation, Message, Scan, Summary


class StorageError(Exception):
    """Raised when storage operations fail."""


class Database:
    """SQLAlchemy engine and session factory wrapper."""

    def __init__(self, url: str = "sqlite:///data/chat_unread.db", *, echo: bool = False) -> None:
        self.url = url
        self.engine = create_engine(url, echo=echo, future=True)
        self._session_factory = sessionmaker(
            bind=self.engine,
            autoflush=False,
            expire_on_commit=False,
            future=True,
        )

    def init(self) -> None:
        """Create all configured tables."""

        try:
            _ensure_sqlite_parent_dir(self.url)
            Base.metadata.create_all(self.engine)
        except SQLAlchemyError as exc:
            raise StorageError("failed to initialize database") from exc

    @contextmanager
    def session(self) -> Any:
        """Yield a SQLAlchemy session and close it afterwards."""

        session = self._session_factory()
        try:
            yield session
        finally:
            session.close()

    @property
    def session_factory(self) -> sessionmaker[Session]:
        """Expose the session factory to repositories."""

        return self._session_factory


class ScanRepository:
    """Repository for scan batch records."""

    def __init__(self, database: Database) -> None:
        self._sessions = database.session_factory

    def create_scan(self, *, total: int = 0) -> Scan:
        try:
            with self._sessions.begin() as session:
                scan = Scan(status="running", total=total, processed=0)
                session.add(scan)
                session.flush()
                session.refresh(scan)
                return scan
        except SQLAlchemyError as exc:
            raise StorageError("failed to create scan") from exc

    def update_scan_progress(
        self,
        scan_id: int,
        processed: int,
        *,
        total: int | None = None,
        status: str | None = None,
        error_msg: str | None = None,
        finished_at: datetime | None = None,
    ) -> Scan:
        try:
            with self._sessions.begin() as session:
                scan = session.get(Scan, scan_id)
                if scan is None:
                    raise StorageError(f"scan not found: {scan_id}")

                scan.processed = processed
                if total is not None:
                    scan.total = total
                if status is not None:
                    scan.status = status
                if error_msg is not None:
                    scan.error_msg = error_msg
                if finished_at is not None:
                    scan.finished_at = finished_at

                session.flush()
                session.refresh(scan)
                return scan
        except StorageError:
            raise
        except SQLAlchemyError as exc:
            raise StorageError(f"failed to update scan progress: {scan_id}") from exc


class ConversationRepository:
    """Repository for conversations and their related records."""

    def __init__(self, database: Database) -> None:
        self._sessions = database.session_factory

    def save_conversation(
        self,
        conv: Mapping[str, Any],
        messages: Sequence[Mapping[str, Any] | str],
        summary: SummaryContract | Mapping[str, Any] | None,
        candidate: CandidateContract | Mapping[str, Any] | None,
    ) -> Conversation:
        """Persist one conversation, messages, summary and candidate atomically."""

        try:
            with self._sessions.begin() as session:
                scan_id = _required(conv, "scan_id")
                conversation_data = {
                    "scan_id": scan_id,
                    "contact": conv.get("contact"),
                    "unread_count": int(conv.get("unread_count", 1)),
                    "row_bbox": _json_or_none(conv.get("row_bbox")),
                    "status": str(conv.get("status", "ok")),
                }
                if conv.get("scanned_at") is not None:
                    conversation_data["scanned_at"] = conv["scanned_at"]
                conversation = Conversation(**conversation_data)
                session.add(conversation)
                session.flush()

                for index, item in enumerate(messages):
                    message_data = _message_data(item, index)
                    session.add(
                        Message(
                            conversation_id=conversation.id,
                            sender=message_data["sender"],
                            text=message_data["text"],
                            ocr_order=message_data["ocr_order"],
                        )
                    )

                summary_data = _model_dump(summary)
                if summary_data is not None:
                    summary_record = {
                        "conversation_id": conversation.id,
                        "text": summary_data["text"],
                        "model": summary_data["model"],
                    }
                    if summary_data.get("created_at") is not None:
                        summary_record["created_at"] = summary_data["created_at"]
                    session.add(Summary(**summary_record))

                candidate_data = _model_dump(candidate)
                if candidate_data is not None:
                    session.add(
                        CandidateModel(
                            conversation_id=conversation.id,
                            name=candidate_data.get("name"),
                            position=candidate_data.get("position"),
                            experience=candidate_data.get("experience"),
                            contact=candidate_data.get("contact"),
                            expectation=candidate_data.get("expectation"),
                            extra=_json_or_none(candidate_data.get("extra")),
                            raw_ocr=candidate_data["raw_ocr"],
                            extracted_by=candidate_data.get("extracted_by", "rule"),
                        )
                    )

                session.flush()
                session.refresh(conversation)
                return conversation
        except (KeyError, TypeError, ValueError) as exc:
            raise StorageError("invalid conversation payload") from exc
        except SQLAlchemyError as exc:
            raise StorageError("failed to save conversation") from exc

    def list_unread(self, limit: int = 50) -> list[ConversationDTO]:
        try:
            with self._sessions() as session:
                stmt = (
                    select(Conversation)
                    .options(joinedload(Conversation.summary))
                    .where(Conversation.unread_count > 0)
                    .order_by(Conversation.scanned_at.desc(), Conversation.id.desc())
                    .limit(limit)
                )
                rows = session.scalars(stmt).all()
                return [_conversation_to_dto(row) for row in rows]
        except SQLAlchemyError as exc:
            raise StorageError("failed to list unread conversations") from exc

    def get_detail(self, conv_id: int) -> ConversationDetailDTO:
        try:
            with self._sessions() as session:
                stmt = (
                    select(Conversation)
                    .options(
                        joinedload(Conversation.messages),
                        joinedload(Conversation.summary),
                        joinedload(Conversation.candidate),
                    )
                    .where(Conversation.id == conv_id)
                )
                conversation = session.scalars(stmt).unique().one_or_none()
                if conversation is None:
                    raise StorageError(f"conversation not found: {conv_id}")
                return _conversation_to_detail(conversation)
        except StorageError:
            raise
        except SQLAlchemyError as exc:
            raise StorageError(f"failed to get conversation detail: {conv_id}") from exc

    def get_stats(self) -> StatsDTO:
        try:
            with self._sessions() as session:
                unread_conversations = session.scalar(
                    select(func.count()).select_from(Conversation).where(Conversation.unread_count > 0)
                )
                visible_unread_messages = session.scalar(select(func.coalesce(func.sum(Conversation.unread_count), 0)))
                latest_scan_total = session.scalar(
                    select(Scan.total).order_by(Scan.started_at.desc(), Scan.id.desc()).limit(1)
                )
                candidates = session.scalar(select(func.count()).select_from(CandidateModel))
                last_scan_at = session.scalar(select(func.max(Scan.finished_at)))
                if last_scan_at is None:
                    last_scan_at = session.scalar(select(func.max(Scan.started_at)))
                unread_messages = max(int(visible_unread_messages or 0), int(latest_scan_total or 0))
                return StatsDTO(
                    unread_conversations=int(unread_conversations or 0),
                    unread_messages=unread_messages,
                    candidates=int(candidates or 0),
                    last_scan_at=last_scan_at,
                )
        except SQLAlchemyError as exc:
            raise StorageError("failed to get stats") from exc


def _ensure_sqlite_parent_dir(url: str) -> None:
    if not url.startswith("sqlite:///") or url == "sqlite:///:memory:":
        return
    path = Path(url.removeprefix("sqlite:///"))
    if path.parent != Path("."):
        path.parent.mkdir(parents=True, exist_ok=True)


def _required(data: Mapping[str, Any], key: str) -> Any:
    value = data[key]
    if value is None:
        raise KeyError(key)
    return value


def _json_or_none(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


def _json_dict(value: str | None) -> dict[str, Any]:
    if not value:
        return {}
    loaded = json.loads(value)
    return loaded if isinstance(loaded, dict) else {}


def _model_dump(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if hasattr(value, "model_dump"):
        return value.model_dump()
    return dict(value)


def _message_data(item: Mapping[str, Any] | str, index: int) -> dict[str, Any]:
    if isinstance(item, str):
        return {"sender": "unknown", "text": item, "ocr_order": index}
    return {
        "sender": str(item.get("sender", "unknown")),
        "text": str(_required(item, "text")),
        "ocr_order": int(item.get("ocr_order", index)),
    }


def _conversation_to_dto(conversation: Conversation) -> ConversationDTO:
    summary_text = conversation.summary.text if conversation.summary is not None else ""
    return ConversationDTO(
        id=conversation.id,
        contact=conversation.contact,
        unread_count=conversation.unread_count,
        summary_snippet=summary_text[:80],
        scanned_at=conversation.scanned_at,
    )


def _conversation_to_detail(conversation: Conversation) -> ConversationDetailDTO:
    summary = None
    if conversation.summary is not None:
        summary = SummaryDTO(
            text=conversation.summary.text,
            model=conversation.summary.model,
            created_at=conversation.summary.created_at,
        )

    candidate = None
    if conversation.candidate is not None:
        candidate = CandidateContract(
            name=conversation.candidate.name,
            position=conversation.candidate.position,
            experience=conversation.candidate.experience,
            contact=conversation.candidate.contact,
            expectation=conversation.candidate.expectation,
            extra=_json_dict(conversation.candidate.extra),
            raw_ocr=conversation.candidate.raw_ocr,
            extracted_by=conversation.candidate.extracted_by,
        )

    messages = [
        MessageDTO(sender=message.sender, text=message.text, ocr_order=message.ocr_order)
        for message in conversation.messages
    ]

    return ConversationDetailDTO(
        id=conversation.id,
        contact=conversation.contact,
        unread_count=conversation.unread_count,
        messages=messages,
        summary=summary,
        candidate=candidate,
    )
