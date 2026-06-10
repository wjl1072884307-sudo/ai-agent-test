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
from src.web.app import _format_datetime, _sender_role, main, render_dashboard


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
    def __init__(self, pressed: set[str] | None = None, uploaded: object | None = None):
        self.calls: list[tuple[str, tuple, dict]] = []
        self.pressed = pressed or set()
        self.query_params: dict[str, str] = {}
        self.session_state: dict[str, object] = {}
        self.uploaded = uploaded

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

    def error(self, text: str):
        self._record("error", text)

    def file_uploader(self, label: str, **kwargs):
        self._record("file_uploader", label, **kwargs)
        return self.uploaded


class FakeUpload:
    def __init__(self, data: bytes, name: str):
        self._data = data
        self.name = name

    def getvalue(self) -> bytes:
        return self._data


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


def _result() -> ScanResult:
    return ScanResult(scan_id=1, total=1, succeeded=1, failed=0)


def test_render_dashboard_lists_unread_conversations() -> None:
    item, detail, stats = _fixture_data()
    repo = FakeConversationRepository(item, detail)
    fake_st = FakeStreamlit()

    render_dashboard(conversations=repo, stats=stats, import_image=lambda _data, _name: _result(), st_module=fake_st)

    assert repo.list_limit == 50
    assert repo.detail_id is None
    assert ("metric", ("Unread contacts", 1), {}) in fake_st.calls
    assert any(call[0] == "markdown" and "Alice" in call[1][0] for call in fake_st.calls)
    assert any(call[0] == "write" and call[1][0] == "Interested in the role" for call in fake_st.calls)


def test_render_dashboard_shows_detail_from_query_param() -> None:
    item, detail, stats = _fixture_data()
    repo = FakeConversationRepository(item, detail)
    fake_st = FakeStreamlit()
    fake_st.query_params["conversation_id"] = "7"

    render_dashboard(conversations=repo, stats=stats, import_image=lambda _data, _name: _result(), st_module=fake_st)

    assert repo.list_limit is None
    assert repo.detail_id == 7
    assert any(call[0] == "write" and call[1][0] == "Hello, is this role open?" for call in fake_st.calls)
    assert any(call[0] == "write" and call[1][0] == "Alice asked about the role." for call in fake_st.calls)
    assert any(call[0] == "write" and call[1][0] == "Name: Alice" for call in fake_st.calls)


def test_render_dashboard_import_button_imports_and_reruns() -> None:
    item, detail, stats = _fixture_data()
    repo = FakeConversationRepository(item, detail)
    fake_st = FakeStreamlit(pressed={"Import Image"}, uploaded=FakeUpload(b"img-bytes", "shot.png"))
    calls = {"import": 0, "last_args": None}

    def import_image(data: bytes, name: str) -> ScanResult:
        calls["import"] += 1
        calls["last_args"] = (data, name)
        return ScanResult(scan_id=3, total=1, succeeded=1, failed=0)

    with pytest.raises(RerunCalled):
        render_dashboard(conversations=repo, stats=stats, import_image=import_image, st_module=fake_st)

    assert calls["import"] == 1
    assert calls["last_args"] == (b"img-bytes", "shot.png")
    assert fake_st.session_state["import_notice"] == {
        "level": "success",
        "message": "Import complete: detected 1 total unread messages; saved 1 visible unread contacts (scan 3)",
    }


def test_render_dashboard_preserves_import_failure_notice() -> None:
    item, detail, stats = _fixture_data()
    repo = FakeConversationRepository(item, detail)
    fake_st = FakeStreamlit(pressed={"Import Image"}, uploaded=FakeUpload(b"bad-bytes", "bad.png"))

    def import_image(_data: bytes, _name: str) -> tuple[ScanResult, str]:
        return ScanResult(scan_id=4, total=1, succeeded=0, failed=1), "OCR failed: boom"

    with pytest.raises(RerunCalled):
        render_dashboard(conversations=repo, stats=stats, import_image=import_image, st_module=fake_st)

    assert fake_st.session_state["import_notice"] == {
        "level": "error",
        "message": "Import failed: OCR failed: boom",
    }


def test_render_dashboard_displays_saved_import_notice() -> None:
    item, detail, stats = _fixture_data()
    repo = FakeConversationRepository(item, detail)
    fake_st = FakeStreamlit()
    fake_st.session_state["import_notice"] = {"level": "error", "message": "Import failed: OCR failed"}

    render_dashboard(conversations=repo, stats=stats, import_image=lambda _data, _name: _result(), st_module=fake_st)

    assert any(call[0] == "error" and call[1][0] == "Import failed: OCR failed" for call in fake_st.calls)
    assert "import_notice" not in fake_st.session_state


def test_main_import_callback_tolerates_importer_without_last_error(monkeypatch: pytest.MonkeyPatch) -> None:
    captured = {}

    class FakeSettings:
        database_url = "sqlite:///:memory:"

    class FakeConversations:
        def get_stats(self):
            return StatsDTO(unread_conversations=0, unread_messages=0, candidates=0)

    class FakeRepositories:
        conversations = FakeConversations()

    class FakeImporter:
        def import_image(self, _data: bytes, label: str):
            assert label == "shot.png"
            return ScanResult(scan_id=9, total=1, succeeded=0, failed=1)

    def fake_render_dashboard(**kwargs):
        captured.update(kwargs)

    monkeypatch.setattr("src.web.app.st.set_page_config", lambda **_kwargs: None)
    monkeypatch.setattr("src.web.app.get_settings", lambda: FakeSettings())
    monkeypatch.setattr("src.web.app.get_repositories", lambda _url: FakeRepositories())
    monkeypatch.setattr("src.web.app.build_default_importer", lambda _settings, _repositories: FakeImporter())
    monkeypatch.setattr("src.web.app.render_dashboard", fake_render_dashboard)

    main()
    result, error = captured["import_image"](b"img", "shot.png")

    assert result.failed == 1
    assert error is None


def test_format_helpers() -> None:
    value = datetime(2026, 6, 10, 9, 5, tzinfo=timezone.utc)

    assert _format_datetime(value) == "2026-06-10 09:05"
    assert _format_datetime(None) == "-"
    assert _sender_role("me") == "user"
    assert _sender_role("them") == "assistant"
