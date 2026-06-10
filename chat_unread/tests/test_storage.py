from datetime import datetime, timezone

import pytest
from sqlalchemy import func, inspect, select

from src.models.contracts import Candidate, Summary
from src.storage.db import ConversationRepository, Database, ScanRepository, StorageError
from src.storage.models import Candidate as CandidateModel
from src.storage.models import Conversation, Message


def _database(tmp_path) -> Database:
    db_path = tmp_path / "storage.db"
    database = Database(f"sqlite:///{db_path.as_posix()}")
    database.init()
    return database


def _payload(scan_id: int) -> tuple[dict, list[dict], Summary, Candidate]:
    conv = {
        "scan_id": scan_id,
        "contact": "Alice",
        "unread_count": 3,
        "row_bbox": [0, 0, 320, 80],
        "status": "ok",
        "scanned_at": datetime.now(timezone.utc),
    }
    messages = [
        {"sender": "them", "text": "Hello, I saw your job post.", "ocr_order": 0},
        {"sender": "me", "text": "Could you send a resume?", "ocr_order": 1},
    ]
    summary = Summary(text="Java backend engineer with 5 years experience.", model="claude-test")
    candidate = Candidate(
        name="Alice",
        position="Java backend",
        experience="5 years",
        contact="138****1234",
        expectation="Shenzhen/remote",
        extra={"source": "chat"},
        raw_ocr="Alice Java backend 5 years 138****1234",
        extracted_by="mixed",
    )
    return conv, messages, summary, candidate


def test_database_init_creates_tables(tmp_path) -> None:
    database = _database(tmp_path)
    inspector = inspect(database.engine)

    assert set(inspector.get_table_names()) == {
        "scans",
        "conversations",
        "messages",
        "summaries",
        "candidates",
    }
    assert "ix_conversations_scan_id" in {index["name"] for index in inspector.get_indexes("conversations")}
    assert "ix_messages_conversation_id" in {index["name"] for index in inspector.get_indexes("messages")}


def test_save_conversation_writes_related_records_and_returns_dtos(tmp_path) -> None:
    database = _database(tmp_path)
    scans = ScanRepository(database)
    conversations = ConversationRepository(database)
    scan = scans.create_scan(total=1)
    conv, messages, summary, candidate = _payload(scan.id)

    saved = conversations.save_conversation(conv, messages, summary, candidate)
    items = conversations.list_unread(limit=10)
    detail = conversations.get_detail(saved.id)
    stats = conversations.get_stats()

    assert saved.id == 1
    assert len(items) == 1
    assert items[0].contact == "Alice"
    assert items[0].summary_snippet.startswith("Java backend")
    assert detail.unread_count == 3
    assert [message.sender for message in detail.messages] == ["them", "me"]
    assert detail.summary is not None
    assert detail.summary.model == "claude-test"
    assert detail.candidate is not None
    assert detail.candidate.raw_ocr == "Alice Java backend 5 years 138****1234"
    assert detail.candidate.extra == {"source": "chat"}
    assert stats.unread_conversations == 1
    assert stats.unread_messages == 3
    assert stats.candidates == 1
    assert stats.last_scan_at is not None


def test_save_conversation_rolls_back_on_failure(tmp_path) -> None:
    database = _database(tmp_path)
    scans = ScanRepository(database)
    conversations = ConversationRepository(database)
    scan = scans.create_scan(total=1)
    conv, messages, summary, _candidate = _payload(scan.id)

    with pytest.raises(StorageError):
        conversations.save_conversation(conv, messages, summary, {"name": "missing raw_ocr"})

    with database.session() as session:
        assert session.scalar(select(func.count()).select_from(Conversation)) == 0
        assert session.scalars(select(Conversation)).all() == []
        assert session.scalars(select(Message)).all() == []
        assert session.scalars(select(CandidateModel)).all() == []


def test_update_scan_progress(tmp_path) -> None:
    database = _database(tmp_path)
    scans = ScanRepository(database)
    scan = scans.create_scan(total=2)

    updated = scans.update_scan_progress(scan.id, processed=1, status="running")

    assert updated.processed == 1
    assert updated.total == 2
    assert updated.status == "running"
