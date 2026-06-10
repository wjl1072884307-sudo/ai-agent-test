"""Main scan workflow orchestration."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from src.automation.actions import UIController
from src.capture.screenshot import ScreenCapturer
from src.capture.window import WindowLocator, WindowNotFoundError
from src.detector.badge_count import BadgeCounter
from src.detector.unread import UnreadDetector
from src.models.contracts import Candidate, Point, ScanResult, Summary, TextBlock, UnreadItem
from src.ocr.reader import OCRReader
from src.storage.db import ConversationRepository, ScanRepository


@dataclass(frozen=True)
class ScanOptions:
    """Runtime options for one scan."""

    scroll_pages: int | None = None
    render_wait_ms: int = 300


class ScanOrchestrator:
    """Coordinate one full unread scan with per-conversation isolation."""

    def __init__(
        self,
        *,
        settings: Any,
        window_locator: WindowLocator,
        capturer: ScreenCapturer,
        detector: UnreadDetector,
        badge_counter: BadgeCounter,
        ui: UIController,
        ocr: OCRReader,
        summarizer: Any,
        extractor: Any,
        scans: ScanRepository,
        conversations: ConversationRepository,
    ) -> None:
        self.settings = settings
        self.window_locator = window_locator
        self.capturer = capturer
        self.detector = detector
        self.badge_counter = badge_counter
        self.ui = ui
        self.ocr = ocr
        self.summarizer = summarizer
        self.extractor = extractor
        self.scans = scans
        self.conversations = conversations

    def run_scan(self, options: ScanOptions | None = None) -> ScanResult:
        """Run a complete scan and return aggregate counters."""

        options = options or ScanOptions()
        scan = self.scans.create_scan(total=0)
        succeeded = 0
        failed = 0

        try:
            regions = self.settings.load_regions()
            window_rect = self.window_locator.find_window(self.settings.window_title)
            list_img = self.capturer.capture_region(window_rect, regions.list_area.bbox)
            unread_items = self._detect_items(list_img)
            total = len(unread_items)
            self.scans.update_scan_progress(scan.id, processed=0, total=total, status="running")
        except WindowNotFoundError as exc:
            self.scans.update_scan_progress(
                scan.id,
                processed=0,
                total=0,
                status="failed",
                error_msg=str(exc),
                finished_at=_now(),
            )
            return ScanResult(scan_id=scan.id, total=0, succeeded=0, failed=0)
        except Exception as exc:
            self.scans.update_scan_progress(
                scan.id,
                processed=0,
                total=0,
                status="failed",
                error_msg=str(exc),
                finished_at=_now(),
            )
            return ScanResult(scan_id=scan.id, total=0, succeeded=0, failed=0)

        for index, item in enumerate(unread_items, start=1):
            try:
                self._process_unread_item(scan.id, window_rect, regions, item, options)
                succeeded += 1
            except Exception:
                failed += 1
                self._save_failed_conversation(scan.id, item)
            finally:
                self.scans.update_scan_progress(scan.id, processed=index, total=total, status="running")

        self.scans.update_scan_progress(
            scan.id,
            processed=total,
            total=total,
            status="done",
            finished_at=_now(),
        )
        return ScanResult(scan_id=scan.id, total=total, succeeded=succeeded, failed=failed)

    def _detect_items(self, list_img: Any) -> list[UnreadItem]:
        items = self.detector.detect(list_img)
        counted = []
        for item in items:
            x, y, width, height = item.badge_bbox
            badge_img = list_img[y : y + height, x : x + width]
            unread_count = self.badge_counter.count(badge_img)
            counted.append(item.model_copy(update={"unread_count": unread_count}))
        return counted

    def _process_unread_item(
        self,
        scan_id: int,
        window_rect: Any,
        regions: Any,
        item: UnreadItem,
        options: ScanOptions,
    ) -> None:
        click_point = _absolute_point(window_rect, regions.list_area.bbox, item.click_point)
        self.ui.click(click_point)
        self.ui.wait_render(options.render_wait_ms)

        chat_img = self.capturer.capture_region(window_rect, regions.chat_area.bbox)
        message_blocks = self.ocr.read(chat_img)

        scroll_pages = options.scroll_pages
        if scroll_pages is None:
            scroll_pages = getattr(self.settings, "scroll_pages", 0)
        if scroll_pages:
            self.ui.scroll(_absolute_bbox(window_rect, regions.chat_area.bbox), scroll_pages)

        card_text = ""
        try:
            card_img = self.capturer.capture_region(window_rect, regions.card_area.bbox)
            card_text = self.ocr.read_plain(card_img)
        except Exception:
            card_text = ""

        messages = _blocks_to_messages(message_blocks)
        plain_text = "\n".join(message["text"] for message in messages)
        extraction_text = "\n".join(part for part in (plain_text, card_text) if part)

        summary = self._summarize([message["text"] for message in messages])
        candidate = self._extract_candidate(extraction_text)

        self.conversations.save_conversation(
            {
                "scan_id": scan_id,
                "contact": candidate.name,
                "unread_count": item.unread_count,
                "row_bbox": item.row_bbox,
                "status": "ok",
            },
            messages,
            summary,
            candidate,
        )

    def _summarize(self, messages: list[str]) -> Summary:
        try:
            return self.summarizer.summarize(messages)
        except Exception:
            return Summary(text="", model="unavailable")

    def _extract_candidate(self, text: str) -> Candidate:
        try:
            return self.extractor.extract(text)
        except Exception:
            return Candidate(raw_ocr=text, extracted_by="rule")

    def _save_failed_conversation(self, scan_id: int, item: UnreadItem) -> None:
        try:
            self.conversations.save_conversation(
                {
                    "scan_id": scan_id,
                    "contact": None,
                    "unread_count": item.unread_count,
                    "row_bbox": item.row_bbox,
                    "status": "read_failed",
                },
                [],
                None,
                None,
            )
        except Exception:
            pass


def _absolute_point(window_rect: Any, list_bbox: tuple[int, int, int, int], point: Point) -> Point:
    return Point(x=window_rect.x + list_bbox[0] + point.x, y=window_rect.y + list_bbox[1] + point.y)


def _absolute_bbox(window_rect: Any, bbox: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    return window_rect.x + bbox[0], window_rect.y + bbox[1], bbox[2], bbox[3]


def _blocks_to_messages(blocks: list[TextBlock]) -> list[dict[str, Any]]:
    return [
        {"sender": "unknown", "text": block.text, "ocr_order": index}
        for index, block in enumerate(blocks)
    ]


def _now() -> datetime:
    return datetime.now(timezone.utc)
