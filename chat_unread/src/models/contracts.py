"""Shared data contracts passed between application modules."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

BBox = tuple[int, int, int, int]


class ContractModel(BaseModel):
    """Base model for strict-ish DTO validation and JSON-safe serialization."""

    model_config = ConfigDict(extra="forbid", strict=True)


def _validate_bbox(value: Any) -> BBox:
    if not isinstance(value, (list, tuple)):
        raise ValueError("bbox must be a list or tuple of four integers")
    if len(value) != 4:
        raise ValueError("bbox must contain exactly four values: x, y, width, height")

    x, y, width, height = value
    if any(not isinstance(item, int) for item in (x, y, width, height)):
        raise ValueError("bbox values must be integers")
    if x < 0 or y < 0:
        raise ValueError("bbox x/y must be non-negative")
    if width <= 0 or height <= 0:
        raise ValueError("bbox width/height must be positive")

    return x, y, width, height


class Point(ContractModel):
    """Absolute screen coordinate."""

    x: int = Field(ge=0)
    y: int = Field(ge=0)


class WindowRect(ContractModel):
    """Located desktop window rectangle."""

    x: int
    y: int
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    hwnd: int = Field(ge=0)


class UnreadItem(ContractModel):
    """Unread conversation row detected from the chat list."""

    row_bbox: BBox
    badge_bbox: BBox
    click_point: Point
    unread_count: int = Field(default=1, ge=1)

    @field_validator("row_bbox", "badge_bbox", mode="before")
    @classmethod
    def _validate_bboxes(cls, value: Any) -> BBox:
        return _validate_bbox(value)


class TextBlock(ContractModel):
    """OCR text block with screen-relative bounding box."""

    text: str = Field(min_length=1)
    bbox: BBox
    confidence: float = Field(ge=0.0, le=1.0)

    @field_validator("bbox", mode="before")
    @classmethod
    def _validate_text_bbox(cls, value: Any) -> BBox:
        return _validate_bbox(value)


class Summary(ContractModel):
    """Chinese summary generated for a conversation."""

    text: str
    model: str = Field(min_length=1)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Candidate(ContractModel):
    """Structured candidate fields persisted by storage.candidates."""

    name: str | None = None
    position: str | None = None
    experience: str | None = None
    contact: str | None = None
    expectation: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)
    raw_ocr: str
    extracted_by: Literal["rule", "llm", "mixed"] = "rule"


class ConversationDTO(ContractModel):
    """Conversation list item returned from storage to web."""

    id: int = Field(ge=1)
    contact: str | None = None
    unread_count: int = Field(ge=0)
    summary_snippet: str = ""
    scanned_at: datetime


class MessageDTO(ContractModel):
    """Message row returned in conversation detail."""

    sender: Literal["them", "me", "unknown"]
    text: str
    ocr_order: int = Field(ge=0)


class SummaryDTO(ContractModel):
    """Summary returned in conversation detail."""

    text: str
    model: str
    created_at: datetime


class ConversationDetailDTO(ContractModel):
    """Full conversation detail returned from storage to web."""

    id: int = Field(ge=1)
    contact: str | None = None
    unread_count: int = Field(ge=0)
    messages: list[MessageDTO] = Field(default_factory=list)
    summary: SummaryDTO | None = None
    candidate: Candidate | None = None


class StatsDTO(ContractModel):
    """Dashboard statistics returned from storage to web."""

    unread_conversations: int = Field(ge=0)
    unread_messages: int = Field(ge=0)
    candidates: int = Field(ge=0)
    last_scan_at: datetime | None = None


class ScanResult(ContractModel):
    """Final scan counters returned from orchestrator to web."""

    scan_id: int = Field(ge=1)
    total: int = Field(ge=0)
    succeeded: int = Field(ge=0)
    failed: int = Field(ge=0)

    @field_validator("failed")
    @classmethod
    def _validate_counts(cls, value: int, info: Any) -> int:
        data = info.data
        total = data.get("total")
        succeeded = data.get("succeeded")
        if total is not None and succeeded is not None and succeeded + value > total:
            raise ValueError("succeeded + failed cannot exceed total")
        return value
