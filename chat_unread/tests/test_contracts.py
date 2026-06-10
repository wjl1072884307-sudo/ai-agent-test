from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from src.models.contracts import (
    Candidate,
    ConversationDTO,
    Point,
    ScanResult,
    Summary,
    TextBlock,
    UnreadItem,
    WindowRect,
)


def test_contract_models_can_be_instantiated_and_serialized() -> None:
    now = datetime.now(timezone.utc)

    window = WindowRect(x=0, y=0, width=1280, height=900, hwnd=100)
    unread = UnreadItem(
        row_bbox=[0, 0, 320, 80],
        badge_bbox=[280, 10, 24, 24],
        click_point=Point(x=120, y=40),
        unread_count=2,
    )
    text = TextBlock(text="hello", bbox=[10, 20, 100, 24], confidence=0.95)
    summary = Summary(text="候选人咨询岗位", model="claude-test", created_at=now)
    candidate = Candidate(
        name="张三",
        position="后端工程师",
        experience="5年",
        contact="13800000000",
        expectation="面议",
        extra={"city": "上海"},
        raw_ocr="张三 后端工程师 5年 13800000000",
        extracted_by="mixed",
    )
    conversation = ConversationDTO(
        id=1,
        contact="张三",
        unread_count=2,
        summary_snippet="候选人咨询岗位",
        scanned_at=now,
    )
    result = ScanResult(scan_id=1, total=2, succeeded=1, failed=1)

    assert window.model_dump()["width"] == 1280
    assert unread.model_dump()["row_bbox"] == (0, 0, 320, 80)
    assert text.model_dump_json()
    assert summary.model_dump_json()
    assert candidate.model_dump()["extra"] == {"city": "上海"}
    assert conversation.model_dump()["id"] == 1
    assert result.model_dump() == {
        "scan_id": 1,
        "total": 2,
        "succeeded": 1,
        "failed": 1,
    }


def test_candidate_fields_match_storage_candidates_contract() -> None:
    expected_fields = {
        "name",
        "position",
        "experience",
        "contact",
        "expectation",
        "extra",
        "raw_ocr",
        "extracted_by",
    }

    assert set(Candidate.model_fields) == expected_fields


def test_contract_type_validation_is_enforced() -> None:
    with pytest.raises(ValidationError):
        Point(x="1", y=1)

    with pytest.raises(ValidationError):
        WindowRect(x=0, y=0, width=0, height=900, hwnd=100)

    with pytest.raises(ValidationError):
        TextBlock(text="hello", bbox=[10, 20, 100], confidence=0.9)

    with pytest.raises(ValidationError):
        TextBlock(text="hello", bbox=[10, 20, 100, 24], confidence=1.5)

    with pytest.raises(ValidationError):
        Candidate(raw_ocr="raw text", extracted_by="unknown")

    with pytest.raises(ValidationError):
        ScanResult(scan_id=1, total=1, succeeded=1, failed=1)
