from types import SimpleNamespace

import numpy as np
from sqlalchemy import select

from src.models.contracts import Candidate, Point, Summary, TextBlock, UnreadItem, WindowRect
from src.orchestrator.runner import ScanOptions, ScanOrchestrator
from src.storage.db import ConversationRepository, Database, ScanRepository
from src.storage.models import Candidate as CandidateRow
from src.storage.models import Conversation, Message, Scan


class FakeSettings:
    window_title = "Mock Chat"
    scroll_pages = 1

    def load_regions(self):
        return SimpleNamespace(
            list_area=SimpleNamespace(bbox=(0, 0, 200, 120)),
            chat_area=SimpleNamespace(bbox=(200, 0, 300, 160)),
            card_area=SimpleNamespace(bbox=(200, 160, 300, 120)),
        )


class FakeWindowLocator:
    def find_window(self, title):
        assert title == "Mock Chat"
        return WindowRect(x=10, y=20, width=640, height=480, hwnd=1)


class FakeCapturer:
    def capture_region(self, _window_rect, bbox):
        width, height = bbox[2], bbox[3]
        return np.full((height, width, 3), 255, dtype=np.uint8)


class FakeDetector:
    def detect(self, _list_img):
        return [
            UnreadItem(
                row_bbox=(0, 0, 200, 60),
                badge_bbox=(180, 20, 12, 12),
                click_point=Point(x=80, y=30),
            ),
            UnreadItem(
                row_bbox=(0, 60, 200, 60),
                badge_bbox=(180, 80, 12, 12),
                click_point=Point(x=80, y=90),
            ),
        ]


class FakeBadgeCounter:
    def __init__(self):
        self.values = [2, 1]

    def count(self, _badge_img):
        return self.values.pop(0)


class FakeUI:
    def __init__(self):
        self.clicks = []
        self.scrolls = []

    def click(self, point):
        self.clicks.append(point)
        if len(self.clicks) == 2:
            raise RuntimeError("second item click failed")

    def wait_render(self, _ms):
        return None

    def scroll(self, area, pages):
        self.scrolls.append((area, pages))


class FakeOCR:
    def read(self, _img):
        return [
            TextBlock(text="Alice backend 5 years", bbox=(0, 0, 120, 20), confidence=0.95),
            TextBlock(text="Please send resume", bbox=(0, 30, 120, 20), confidence=0.92),
        ]

    def read_plain(self, _img):
        return "Alice backend 5 years 13800001234"


class FakeSummarizer:
    def summarize(self, messages):
        return Summary(text="Alice is a backend candidate.", model="fake")


class FakeExtractor:
    def extract(self, text):
        return Candidate(
            name="Alice",
            position="Backend",
            experience="5 years",
            contact="13800001234",
            raw_ocr=text,
            extracted_by="rule",
        )


def test_orchestrator_end_to_end_with_mocked_sensing_and_real_sqlite(tmp_path) -> None:
    database = Database(f"sqlite:///{(tmp_path / 'integration.db').as_posix()}")
    database.init()
    scans = ScanRepository(database)
    conversations = ConversationRepository(database)
    ui = FakeUI()
    orchestrator = ScanOrchestrator(
        settings=FakeSettings(),
        window_locator=FakeWindowLocator(),
        capturer=FakeCapturer(),
        detector=FakeDetector(),
        badge_counter=FakeBadgeCounter(),
        ui=ui,
        ocr=FakeOCR(),
        summarizer=FakeSummarizer(),
        extractor=FakeExtractor(),
        scans=scans,
        conversations=conversations,
    )

    result = orchestrator.run_scan(ScanOptions(scroll_pages=1, render_wait_ms=10))

    assert result.total == 2
    assert result.succeeded == 1
    assert result.failed == 1
    assert len(ui.clicks) == 2
    assert len(ui.scrolls) == 1

    with database.session() as session:
        scan = session.scalars(select(Scan)).one()
        rows = session.scalars(select(Conversation).order_by(Conversation.id)).all()
        messages = session.scalars(select(Message)).all()
        candidate = session.scalars(select(CandidateRow)).one()

        assert scan.status == "done"
        assert scan.total == 2
        assert scan.processed == 2
        assert [row.status for row in rows] == ["ok", "read_failed"]
        assert [row.unread_count for row in rows] == [2, 1]
        assert rows[0].contact == "Alice"
        assert len(messages) == 2
        assert candidate.name == "Alice"
        assert candidate.contact == "13800001234"
