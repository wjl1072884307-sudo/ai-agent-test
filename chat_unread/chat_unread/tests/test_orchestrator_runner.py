from types import SimpleNamespace

import numpy as np
from sqlalchemy import select

from src.capture.window import WindowNotFoundError
from src.models.contracts import Candidate, Point, Summary, TextBlock, UnreadItem, WindowRect
from src.orchestrator.runner import ScanOptions, ScanOrchestrator
from src.storage.db import ConversationRepository, Database, ScanRepository
from src.storage.models import Conversation, Scan


class FakeSettings:
    window_title = "Chat App"
    scroll_pages = 0

    def load_regions(self):
        return SimpleNamespace(
            list_area=SimpleNamespace(bbox=(0, 0, 100, 200)),
            chat_area=SimpleNamespace(bbox=(100, 0, 200, 200)),
            card_area=SimpleNamespace(bbox=(300, 0, 100, 200)),
        )


class FakeWindowLocator:
    def __init__(self, error=None):
        self.error = error

    def find_window(self, title):
        if self.error:
            raise self.error
        return WindowRect(x=10, y=20, width=500, height=300, hwnd=1)


class FakeCapturer:
    def __init__(self):
        self.calls = []

    def capture_region(self, rect, bbox):
        self.calls.append(bbox)
        if bbox == (0, 0, 100, 200):
            return np.ones((200, 100, 3), dtype=np.uint8)
        return np.ones((200, bbox[2], 3), dtype=np.uint8)


class FakeDetector:
    def __init__(self, items):
        self.items = items

    def detect(self, list_img):
        return self.items


class FakeBadgeCounter:
    def __init__(self, counts):
        self.counts = list(counts)

    def count(self, badge_img):
        return self.counts.pop(0)


class FakeUI:
    def __init__(self, fail_on_click_index=None):
        self.clicks = []
        self.waits = []
        self.scrolls = []
        self.fail_on_click_index = fail_on_click_index

    def click(self, point):
        self.clicks.append(point)
        if self.fail_on_click_index == len(self.clicks):
            raise RuntimeError("click failed")

    def wait_render(self, ms):
        self.waits.append(ms)

    def scroll(self, area, pages):
        self.scrolls.append((area, pages))


class FakeOCR:
    def read(self, img):
        return [TextBlock(text="Alice 5 years 13800001234", bbox=(0, 0, 50, 10), confidence=0.9)]

    def read_plain(self, img):
        return "Alice Java backend remote"


class FakeSummarizer:
    def summarize(self, messages):
        return Summary(text="Alice summary", model="fake")


class FakeExtractor:
    def extract(self, text):
        return Candidate(name="Alice", position="Java backend", raw_ocr=text, extracted_by="rule")


def _storage(tmp_path):
    database = Database(f"sqlite:///{(tmp_path / 'orchestrator.db').as_posix()}")
    database.init()
    return database, ScanRepository(database), ConversationRepository(database)


def _items():
    return [
        UnreadItem(
            row_bbox=(0, 0, 100, 50),
            badge_bbox=(80, 10, 10, 10),
            click_point=Point(x=50, y=25),
            unread_count=1,
        ),
        UnreadItem(
            row_bbox=(0, 50, 100, 50),
            badge_bbox=(80, 60, 10, 10),
            click_point=Point(x=50, y=75),
            unread_count=1,
        ),
    ]


def _orchestrator(tmp_path, *, locator=None, ui=None, items=None, counts=None):
    database, scans, conversations = _storage(tmp_path)
    orchestrator = ScanOrchestrator(
        settings=FakeSettings(),
        window_locator=locator or FakeWindowLocator(),
        capturer=FakeCapturer(),
        detector=FakeDetector(items or _items()),
        badge_counter=FakeBadgeCounter(counts or [2, 1]),
        ui=ui or FakeUI(),
        ocr=FakeOCR(),
        summarizer=FakeSummarizer(),
        extractor=FakeExtractor(),
        scans=scans,
        conversations=conversations,
    )
    return database, orchestrator


def test_run_scan_window_not_found_marks_scan_failed(tmp_path) -> None:
    database, orchestrator = _orchestrator(
        tmp_path,
        locator=FakeWindowLocator(WindowNotFoundError("missing")),
        items=[],
        counts=[],
    )

    result = orchestrator.run_scan()

    assert result.total == 0
    assert result.succeeded == 0
    assert result.failed == 0
    with database.session() as session:
        scan = session.scalars(select(Scan)).one()
        assert scan.status == "failed"
        assert scan.error_msg == "missing"


def test_run_scan_processes_all_items_and_updates_progress(tmp_path) -> None:
    database, orchestrator = _orchestrator(tmp_path)

    result = orchestrator.run_scan(ScanOptions(render_wait_ms=50))

    assert result.total == 2
    assert result.succeeded == 2
    assert result.failed == 0
    with database.session() as session:
        scan = session.scalars(select(Scan)).one()
        conversations = session.scalars(select(Conversation).order_by(Conversation.id)).all()
        assert scan.status == "done"
        assert scan.total == 2
        assert scan.processed == 2
        assert [conversation.status for conversation in conversations] == ["ok", "ok"]
        assert [conversation.unread_count for conversation in conversations] == [2, 1]
        assert [conversation.contact for conversation in conversations] == ["Alice", "Alice"]


def test_run_scan_isolates_single_conversation_failure(tmp_path) -> None:
    database, orchestrator = _orchestrator(tmp_path, ui=FakeUI(fail_on_click_index=1))

    result = orchestrator.run_scan()

    assert result.total == 2
    assert result.succeeded == 1
    assert result.failed == 1
    with database.session() as session:
        scan = session.scalars(select(Scan)).one()
        conversations = session.scalars(select(Conversation).order_by(Conversation.id)).all()
        assert scan.status == "done"
        assert scan.processed == 2
        assert [conversation.status for conversation in conversations] == ["read_failed", "ok"]
