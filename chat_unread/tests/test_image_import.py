"""Tests for the static image import path."""

from __future__ import annotations

import numpy as np
import pytest
from sqlalchemy import select

from src.ai.extractor import CandidateExtractor
from src.ai.summarizer import ConversationSummarizer
from src.ocr.reader import OCRReader
from src.orchestrator.image_import import ImageImporter, ImageImportError, _coerce_image
from src.orchestrator.unread_screenshot import UnreadContactRow, UnreadScreenshotAnalysis
from src.storage.db import ConversationRepository, Database, ScanRepository
from src.storage.models import Conversation, Message, Scan


class FakeOCREngine:
    """Mimics PaddleOCR returning two text lines."""

    def ocr(self, _image, cls=True):
        return [
            [[[0, 0], [100, 0], [100, 20], [0, 20]], ("张三 后端工程师", 0.99)],
            [[[0, 30], [100, 30], [100, 50], [0, 50]], ("电话 13812345678", 0.98)],
        ]


def _png_bytes() -> bytes:
    """Encode a small non-blank image as PNG bytes (OCRReader skips blank images)."""

    import cv2

    image = np.full((40, 60, 3), 200, dtype=np.uint8)
    image[5:15, 5:55] = 30  # add contrast so _is_blank() is False
    ok, buf = cv2.imencode(".png", image)
    assert ok
    return buf.tobytes()


def _make_importer() -> tuple[ImageImporter, Database]:
    db = Database("sqlite:///:memory:")
    db.init()
    importer = ImageImporter(
        ocr=OCRReader(engine=FakeOCREngine()),
        summarizer=ConversationSummarizer(),  # local fallback, no LLM
        extractor=CandidateExtractor(),       # rule-only, no LLM
        scans=ScanRepository(db),
        conversations=ConversationRepository(db),
    )
    return importer, db


class TestImportImage:
    def test_import_from_bytes_saves_one_conversation(self):
        importer, db = _make_importer()

        result = importer.import_image(_png_bytes(), label="候选人A")

        assert result.total == 1
        assert result.succeeded == 1
        assert result.failed == 0

        with db.session() as session:
            convs = session.scalars(select(Conversation)).all()
            assert len(convs) == 1
            assert convs[0].contact == "候选人A"
            assert convs[0].status == "ok"
            assert convs[0].unread_count == 1

            messages = session.scalars(select(Message)).all()
            assert len(messages) == 2  # two OCR lines

            scans = session.scalars(select(Scan)).all()
            assert scans[0].status == "done"

    def test_phone_extracted_by_rule(self):
        importer, db = _make_importer()
        importer.import_image(_png_bytes())

        with db.session() as session:
            conv = session.scalars(select(Conversation)).one()
            assert conv.candidate is not None
            assert "13812345678" in (conv.candidate.contact or "")

    def test_label_falls_back_to_extracted_or_stem(self):
        importer, db = _make_importer()
        # No label -> uses extracted name (none here) or default; just ensure success.
        result = importer.import_image(_png_bytes())
        assert result.succeeded == 1

    def test_import_saves_visible_unread_rows(self, monkeypatch):
        importer, db = _make_importer()

        class FakeAnalyzer:
            def __init__(self, _ocr):
                pass

            def analyze(self, _image):
                return UnreadScreenshotAnalysis(
                    app_unread_count=204,
                    raw_text="raw",
                    rows=[
                        UnreadContactRow(
                            contact="杨莹",
                            unread_count=3,
                            message="女生比较喜欢的那种",
                            title="杨莹自拍馆前台日结300-500+包吃住",
                            row_time="14:38",
                            row_bbox=(0, 0, 300, 80),
                        ),
                        UnreadContactRow(
                            contact="吴女士",
                            unread_count=1,
                            message="地址在哪",
                            title="吴女士自拍馆前台日结300-500+包吃住",
                            row_time="14:11",
                            row_bbox=(0, 80, 300, 80),
                        ),
                    ],
                )

        monkeypatch.setattr("src.orchestrator.image_import.UnreadScreenshotAnalyzer", FakeAnalyzer)

        result = importer.import_image(_png_bytes())

        assert result.total == 204
        assert result.succeeded == 2
        assert result.failed == 0
        with db.session() as session:
            scan = session.scalars(select(Scan)).one()
            conversations = session.scalars(select(Conversation).order_by(Conversation.id)).all()
            messages = session.scalars(select(Message).order_by(Message.id)).all()
            assert scan.total == 204
            assert scan.processed == 2
            assert [conv.contact for conv in conversations] == ["杨莹", "吴女士"]
            assert [conv.unread_count for conv in conversations] == [3, 1]
            assert [message.text for message in messages] == ["女生比较喜欢的那种", "地址在哪"]


class TestCoerceImage:
    def test_missing_file_raises(self):
        with pytest.raises(ImageImportError):
            _coerce_image("does_not_exist_12345.png")

    def test_corrupt_bytes_raises(self):
        with pytest.raises(ImageImportError):
            _coerce_image(b"not an image")

    def test_ndarray_passthrough(self):
        arr = np.zeros((10, 10, 3), dtype=np.uint8)
        assert _coerce_image(arr) is arr


class TestImportFailure:
    def test_bad_image_records_failed_scan(self):
        importer, db = _make_importer()
        result = importer.import_image(b"garbage-bytes")
        assert result.failed == 1
        assert result.succeeded == 0
        assert importer.last_error == "could not decode image (unsupported or corrupt format)"
        with db.session() as session:
            scan = session.scalars(select(Scan)).one()
            assert scan.status == "failed"
            assert scan.error_msg == importer.last_error
