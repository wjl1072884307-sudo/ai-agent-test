from __future__ import annotations

from datetime import datetime, timezone

import pytest

from src.models.contracts import (
    Candidate,
    ConversationDTO,
    ConversationDetailDTO,
    MessageDTO,
    ScanResult,
    StatsDTO,
    SummaryDTO,
)
from src.web.app import _format_datetime, _sender_role, render_dashboard


class RerunCalled(Exception):
    pass


class FakeContext:
    def __init__(self, app: FakeStreamlit):
        self.app = app

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def __getattr__(self, name: str):
        return getattr(self.app, name)


class FakeColumn(FakeContext):
    pass


class FakeStreamlit:
    def __init__(self, pressed: set[str] | None = None):
        self.calls: list[tuple[str, tuple, dict]] = []
        self.pressed = pressed or set()
        self.query_params: dict[str, str] = {}

    def _record(self, name: str, *args, **kwargs):
        self.calls.append((name, args, kwargs))

    def columns(self, spec):
        self._record("columns", spec)
        count = spec if isinstance(spec, int) else len(spec)
        return [FakeColumn(self) for _ in range(count)]

    def container(self, **kwargs):
        self._record("container", **kwargs)
        return FakeContext(self)

    def spinner(self, text: str):
        self._record("spinner", text)
        return FakeContext(self)

    def expander(self, label: str):
        self._record("expander", label)
        return FakeContext(self)

    def chat_message(self, role: str):
        self._record("chat_message", role)
        return FakeContext(self)

    def button(self, label: str, **kwargs):
        self._record("button", label, **kwargs)
        return label in self.pressed or kwargs.get("key") in self.pressed

    def rerun(self):
        self._record("rerun")
        raise RerunCalled

    def title(self, text: str):
        self._record("title", text)

    def caption(self, text: str):
        self._record("caption", text)

    def metric(self, label: str, value):
        self._record("metric", label, value)

    def subheader(self, text: str):
        self._record("subheader", text)

    def info(self, text: str):
        self._record("info", text)

    def markdown(self, text: str):
        self._record("markdown", text)

    def write(self, value):
        self._record("write", value)

    def json(self, value):
        self._record("json", value)

    def success(self, text: str):
        self._record("success", text)


class FakeConversationRepository:
    def __init__(self, item: ConversationDTO, detail: ConversationDetailDTO):
        self.item = item
        self.detail = detail
        self.list_limit = None
        self.detail_id = None

    def list_unread(self, limit: int):
        self.list_limit = limit
        return [self.item]

    def get_detail(self, conversation_id: int):
        self.detail_id = conversation_id
        return self.detail


def _fixture_data():
    now = datetime(2026, 6, 10, 12, 30, tzinfo=timezone.utc)
    item = ConversationDTO(
        id=7,
        contact="Alice",
        unread_count=2,
        summary_snippet="Interested in the role",
        scanned_at=now,
    )
    detail = ConversationDetailDTO(
        id=7,
        contact="Alice",
        unread_count=2,
        messages=[
            MessageDTO(sender="them", text="Hello, is this role open?", ocr_order=0),
            MessageDTO(sender="me", text="Yes, please send your resume.", ocr_order=1),
        ],
        summary=SummaryDTO(text="Alice asked about the role.", model="mock", created_at=now),
        candidate=Candidate(
            name="Alice",
            position="Backend engineer",
            experience="5 years",
            contact="alice@example.com",
            expectation="Remote",
            extra={"city": "Shanghai"},
            raw_ocr="Alice Backend engineer 5 years alice@example.com",
            extracted_by="mixed",
        ),
    )
    stats = StatsDTO(unread_conversations=1, unread_messages=2, candidates=1, last_scan_at=now)
    return item, detail, stats


def test_render_dashboard_lists_unread_conversations() -> None:
    item, detail, stats = _fixture_data()
    repo = FakeConversationRepository(item, detail)
    fake_st = FakeStreamlit()

    render_dashboard(conversations=repo, stats=stats, run_scan=lambda: ScanResult(scan_id=1, total=0, succeeded=0, failed=0), st_module=fake_st)

    assert repo.list_limit == 50
    assert repo.detail_id is None
    assert ("metric", ("Unread chats", 1), {}) in fake_st.calls
    assert any(call[0] == "markdown" and "Alice" in call[1][0] for call in fake_st.calls)
    assert any(call[0] == "write" and call[1][0] == "Interested in the role" for call in fake_st.calls)


def test_render_dashboard_shows_detail_from_query_param() -> None:
    item, detail, stats = _fixture_data()
    repo = FakeConversationRepository(item, detail)
    fake_st = FakeStreamlit()
    fake_st.query_params["conversation_id"] = "7"

    render_dashboard(conversations=repo, stats=stats, run_scan=lambda: ScanResult(scan_id=1, total=0, succeeded=0, failed=0), st_module=fake_st)

    assert repo.list_limit is None
    assert repo.detail_id == 7
    assert any(call[0] == "write" and call[1][0] == "Hello, is this role open?" for call in fake_st.calls)
    assert any(call[0] == "write" and call[1][0] == "Alice asked about the role." for call in fake_st.calls)
    assert any(call[0] == "write" and call[1][0] == "Name: Alice" for call in fake_st.calls)


def test_render_dashboard_start_scan_button_runs_scan_and_reruns() -> None:
    item, detail, stats = _fixture_data()
    repo = FakeConversationRepository(item, detail)
    fake_st = FakeStreamlit(pressed={"Start Scan"})
    calls = {"scan": 0}

    def run_scan() -> ScanResult:
        calls["scan"] += 1
        return ScanResult(scan_id=3, total=2, succeeded=2, failed=0)

    with pytest.raises(RerunCalled):
        render_dashboard(conversations=repo, stats=stats, run_scan=run_scan, st_module=fake_st)

    assert calls["scan"] == 1
    assert any(call[0] == "success" and "total 2" in call[1][0] for call in fake_st.calls)


def test_format_helpers() -> None:
    value = datetime(2026, 6, 10, 9, 5, tzinfo=timezone.utc)

    assert _format_datetime(value) == "2026-06-10 09:05"
    assert _format_datetime(None) == "-"
    assert _sender_role("me") == "user"
    assert _sender_role("them") == "assistant"
