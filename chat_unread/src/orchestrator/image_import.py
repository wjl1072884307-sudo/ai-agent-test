"""Import a static chat screenshot (no live window) and persist one conversation.

This is a separate path from the live desktop scan: it skips window location,
screen capture, and per-row clicking. A dropped/selected image is OCR'd as a
whole, then summarized and run through candidate extraction, and saved as a
single conversation so it shows up on the dashboard.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from src.ai.extractor import CandidateExtractor
from src.ai.summarizer import ConversationSummarizer
from src.models.contracts import Candidate, ScanResult, Summary
from src.ocr.reader import OCRReader
from src.storage.db import ConversationRepository, ScanRepository
from src.orchestrator.unread_screenshot import UnreadScreenshotAnalyzer


class ImageImportError(Exception):
    """Raised when an image cannot be decoded or imported."""


@dataclass
class ImageImporter:
    """Import one screenshot image into storage as a single conversation."""

    ocr: OCRReader
    summarizer: ConversationSummarizer
    extractor: CandidateExtractor
    scans: ScanRepository
    conversations: ConversationRepository
    last_error: str | None = field(default=None, init=False)

    def import_image(
        self,
        source: str | Path | bytes | bytearray | np.ndarray,
        *,
        label: str | None = None,
    ) -> ScanResult:
        """OCR an image, extract fields, and save one conversation.

        Args:
            source: image file path, raw bytes, or a decoded BGR ndarray.
            label: optional contact label; falls back to extracted name or file stem.

        Returns:
            ScanResult with total=1 and succeeded/failed reflecting the outcome.
        """

        self.last_error = None
        scan = self.scans.create_scan(total=0)
        try:
            image = _coerce_image(source)
            analysis = UnreadScreenshotAnalyzer(self.ocr).analyze(image)
            if analysis.rows:
                return self._save_unread_rows(scan.id, analysis)

            blocks = self.ocr.read(image)
            messages = [
                {"sender": "unknown", "text": block.text, "ocr_order": index}
                for index, block in enumerate(blocks)
            ]
            plain_text = "\n".join(message["text"] for message in messages)

            summary = self._summarize([message["text"] for message in messages])
            candidate = self._extract_candidate(plain_text)
            candidate.extra = {**candidate.extra, "source": "image_import"}
            contact = label or candidate.name or _default_label(source)

            self.conversations.save_conversation(
                {
                    "scan_id": scan.id,
                    "contact": contact,
                    "unread_count": 1,
                    "row_bbox": None,
                    "status": "ok",
                },
                messages,
                summary,
                candidate,
            )
        except ImageImportError as exc:
            self.last_error = str(exc)
            self.scans.update_scan_progress(
                scan.id, processed=0, total=1, status="failed",
                error_msg=str(exc), finished_at=_now(),
            )
            return ScanResult(scan_id=scan.id, total=1, succeeded=0, failed=1)
        except Exception as exc:  # noqa: BLE001 - record any failure on the scan row
            self.last_error = f"{type(exc).__name__}: {exc}"
            self.scans.update_scan_progress(
                scan.id, processed=0, total=1, status="failed",
                error_msg=self.last_error, finished_at=_now(),
            )
            return ScanResult(scan_id=scan.id, total=1, succeeded=0, failed=1)

        self.scans.update_scan_progress(
            scan.id, processed=1, total=1, status="done", finished_at=_now(),
        )
        return ScanResult(scan_id=scan.id, total=1, succeeded=1, failed=0)

    def _save_unread_rows(self, scan_id: int, analysis: Any) -> ScanResult:
        total = analysis.app_unread_count or len(analysis.rows)
        self.scans.update_scan_progress(scan_id, processed=0, total=total, status="running")

        succeeded = 0
        failed = 0
        for row in analysis.rows:
            try:
                message_text = row.message or row.title
                summary = Summary(text=message_text, model="screenshot-parser")
                candidate = Candidate(
                    name=row.contact,
                    raw_ocr="\n".join(part for part in (row.title, row.message) if part),
                    extracted_by="rule",
                    extra={
                        "source": "image_import",
                        "app_unread_count": analysis.app_unread_count,
                        "row_time": row.row_time,
                    },
                )
                self.conversations.save_conversation(
                    {
                        "scan_id": scan_id,
                        "contact": row.contact,
                        "unread_count": row.unread_count,
                        "row_bbox": row.row_bbox,
                        "status": "ok",
                    },
                    [{"sender": "unknown", "text": message_text, "ocr_order": 0}],
                    summary,
                    candidate,
                )
                succeeded += 1
            except Exception:
                failed += 1

        self.scans.update_scan_progress(
            scan_id,
            processed=succeeded + failed,
            total=total,
            status="done" if succeeded else "failed",
            finished_at=_now(),
        )
        return ScanResult(scan_id=scan_id, total=total, succeeded=succeeded, failed=failed)

    def _summarize(self, messages: list[str]) -> Summary:
        try:
            return self.summarizer.summarize(messages)
        except Exception:  # noqa: BLE001 - summary is best-effort
            return Summary(text="", model="unavailable")

    def _extract_candidate(self, text: str):
        from src.models.contracts import Candidate

        try:
            return self.extractor.extract(text)
        except Exception:  # noqa: BLE001 - fall back to raw text only
            return Candidate(raw_ocr=text, extracted_by="rule")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _default_label(source: Any) -> str | None:
    if isinstance(source, (str, Path)):
        return Path(source).stem
    return None


def _coerce_image(source: str | Path | bytes | bytearray | np.ndarray) -> np.ndarray:
    """Decode any supported source into a BGR uint8 ndarray."""

    if isinstance(source, np.ndarray):
        return source

    if isinstance(source, (bytes, bytearray)):
        buffer = np.frombuffer(bytes(source), dtype=np.uint8)
        return _decode_buffer(buffer)

    path = Path(source)
    if not path.exists():
        raise ImageImportError(f"image file not found: {path}")
    try:
        # np.fromfile handles non-ASCII paths that cv2.imread cannot on Windows.
        buffer = np.fromfile(str(path), dtype=np.uint8)
    except OSError as exc:
        raise ImageImportError(f"failed to read image file: {path}") from exc
    if buffer.size == 0:
        raise ImageImportError(f"image file is empty: {path}")
    return _decode_buffer(buffer)


def _decode_buffer(buffer: np.ndarray) -> np.ndarray:
    cv2 = _load_cv2()
    image = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
    if image is None:
        raise ImageImportError("could not decode image (unsupported or corrupt format)")
    return image


def _load_cv2() -> Any:
    try:
        import cv2
    except ImportError as exc:
        raise ImageImportError("opencv-python is required to decode images") from exc
    return cv2
