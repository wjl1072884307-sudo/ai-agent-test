"""Parse unread-contact rows from a static chat screenshot."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

from src.models.contracts import BBox, TextBlock
from src.ocr.reader import OCRReader


@dataclass(frozen=True)
class UnreadContactRow:
    """One visible unread contact row from the chat list."""

    contact: str
    unread_count: int
    message: str
    title: str
    row_time: str | None
    row_bbox: BBox


@dataclass(frozen=True)
class UnreadScreenshotAnalysis:
    """Structured unread data parsed from one screenshot."""

    app_unread_count: int | None
    rows: list[UnreadContactRow]
    raw_text: str


class UnreadScreenshotAnalyzer:
    """Combine OCR text blocks and red badge detection for imported screenshots."""

    def __init__(
        self,
        ocr: OCRReader,
        *,
        badge_reader: Callable[[np.ndarray], int | None] | None = None,
        cv2_module: Any | None = None,
    ) -> None:
        self.ocr = ocr
        self.badge_reader = badge_reader
        self.cv2 = cv2_module

    def analyze(self, image: np.ndarray) -> UnreadScreenshotAnalysis:
        blocks = self.ocr.read(image)
        raw_text = "\n".join(block.text for block in blocks)
        red_boxes = _red_boxes(image, self._cv2())
        app_unread_count = self._detect_app_unread_count(image, red_boxes)
        rows = self._detect_rows(image, blocks, red_boxes)
        return UnreadScreenshotAnalysis(
            app_unread_count=app_unread_count,
            rows=rows,
            raw_text=raw_text,
        )

    def _detect_app_unread_count(
        self,
        image: np.ndarray,
        red_boxes: list[tuple[int, int, int, int, float]],
    ) -> int | None:
        height, width = image.shape[:2]
        candidates = [
            box
            for box in red_boxes
            if box[0] < width * 0.12
            and height * 0.08 < box[1] < height * 0.45
            and box[2] >= 18
            and box[3] >= 12
            and box[2] / max(1, box[3]) >= 1.25
        ]
        if not candidates:
            return None

        box = max(candidates, key=lambda item: (item[2] / max(1, item[3]), item[2] * item[3]))
        return self._read_badge(image, _expand_box(box[:4], image.shape, pad=6), default=None)

    def _detect_rows(
        self,
        image: np.ndarray,
        blocks: list[TextBlock],
        red_boxes: list[tuple[int, int, int, int, float]],
    ) -> list[UnreadContactRow]:
        height, width = image.shape[:2]
        time_blocks = [
            block
            for block in blocks
            if re.fullmatch(r"\d{2}:\d{2}", block.text.strip())
            and block.bbox[0] < width * 0.42
            and block.bbox[1] > height * 0.12
        ]
        rows = []
        for time_block in sorted(time_blocks, key=lambda block: block.bbox[1]):
            title_block = _nearest_title_block(blocks, time_block)
            if title_block is None:
                continue
            rows.append((title_block, time_block))

        parsed: list[UnreadContactRow] = []
        for index, (title_block, time_block) in enumerate(rows):
            next_y = rows[index + 1][0].bbox[1] if index + 1 < len(rows) else min(height, title_block.bbox[1] + 90)
            message = _row_message(blocks, title_block, next_y)
            unread_count = self._row_unread_count(image, red_boxes, title_block, next_y)
            parsed.append(
                UnreadContactRow(
                    contact=_contact_from_title(title_block.text),
                    unread_count=unread_count,
                    message=message,
                    title=title_block.text,
                    row_time=time_block.text,
                    row_bbox=_row_bbox(title_block, time_block, next_y, width),
                )
            )
        return parsed

    def _row_unread_count(
        self,
        image: np.ndarray,
        red_boxes: list[tuple[int, int, int, int, float]],
        title_block: TextBlock,
        next_y: int,
    ) -> int:
        title_x, title_y, _title_w, title_h = title_block.bbox
        row_top = max(0, title_y - 25)
        row_bottom = max(next_y, title_y + title_h + 35)
        candidates = []
        for box in red_boxes:
            x, y, width, height, area = box
            center_x = x + width / 2
            center_y = y + height / 2
            if not (title_x + 35 <= center_x <= title_x + 110):
                continue
            if not (row_top <= center_y <= row_bottom):
                continue
            if width > 90 or height > 80 or area > 1600:
                continue
            candidates.append(box)

        if not candidates:
            return 1

        box = _best_row_badge_candidate(candidates, title_y)
        # One OCR attempt per row keeps imports from timing out on large screenshots.
        return (
            self._read_badge(
                image,
                _expand_row_badge_box(box[:4], image.shape),
                default=1,
                shape_fallback=True,
            )
            or 1
        )

    def _read_badge(
        self,
        image: np.ndarray,
        bbox: BBox,
        *,
        default: int | None,
        shape_fallback: bool = False,
    ) -> int | None:
        x, y, width, height = bbox
        crop = image[y : y + height, x : x + width]
        if crop.size == 0:
            return default
        if self.badge_reader is not None:
            value = self.badge_reader(crop)
            return value if value is not None and value > 0 else default

        cv2 = self._cv2()
        enlarged = cv2.resize(crop, None, fx=8, fy=8, interpolation=cv2.INTER_CUBIC)
        try:
            text = self.ocr.read_plain(enlarged)
        except Exception:
            return default
        match = re.search(r"\d{1,4}", text)
        if not match:
            if shape_fallback:
                shape_value = _read_single_digit_by_shape(crop, cv2)
                if shape_value is not None:
                    return shape_value
            return default
        value = int(match.group(0))
        return value if value > 0 else default

    def _cv2(self) -> Any:
        if self.cv2 is not None:
            return self.cv2
        import cv2

        return cv2


def _red_boxes(image: np.ndarray, cv2: Any) -> list[tuple[int, int, int, int, float]]:
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    lower_1 = np.array([0, 70, 50], dtype=np.uint8)
    upper_1 = np.array([10, 255, 255], dtype=np.uint8)
    lower_2 = np.array([170, 70, 50], dtype=np.uint8)
    upper_2 = np.array([180, 255, 255], dtype=np.uint8)
    mask = cv2.bitwise_or(cv2.inRange(hsv, lower_1, upper_1), cv2.inRange(hsv, lower_2, upper_2))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((3, 3), dtype=np.uint8), iterations=1)
    contours, _hierarchy = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    boxes = []
    for contour in contours:
        x, y, width, height = cv2.boundingRect(contour)
        area = float(cv2.contourArea(contour))
        if area < 10 or width < 3 or height < 3:
            continue
        boxes.append((x, y, width, height, area))
    return boxes


def _nearest_title_block(blocks: list[TextBlock], time_block: TextBlock) -> TextBlock | None:
    time_x, time_y, _time_w, _time_h = time_block.bbox
    candidates = [
        block
        for block in blocks
        if 80 <= block.bbox[0] < time_x
        and abs(block.bbox[1] - time_y) <= 16
        and len(block.text.strip()) >= 2
        and not re.fullmatch(r"\d{2}:\d{2}", block.text.strip())
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda block: (block.bbox[2], -abs(block.bbox[1] - time_y)))


def _row_message(blocks: list[TextBlock], title_block: TextBlock, next_y: int) -> str:
    title_x, title_y, _title_w, _title_h = title_block.bbox
    candidates = [
        block
        for block in blocks
        if title_x - 20 <= block.bbox[0] <= title_x + 280
        and title_y + 18 <= block.bbox[1] < next_y
        and not re.fullmatch(r"\d{2}:\d{2}", block.text.strip())
    ]
    if not candidates:
        return ""
    candidates.sort(key=lambda block: (block.bbox[1], block.bbox[0]))
    return " ".join(block.text for block in candidates).strip()


def _contact_from_title(title: str) -> str:
    text = re.sub(r"\s+", "", title.strip())
    for keyword in ("自拍", "日结", "前台", "招聘", "兼职", "全职", "客服", "店员", "包吃", "沟通职位"):
        index = text.find(keyword)
        if index > 0:
            return text[:index]
    return re.split(r"[_｜|\s]", text, maxsplit=1)[0] or text


def _row_bbox(title_block: TextBlock, time_block: TextBlock, next_y: int, image_width: int) -> BBox:
    left = max(0, min(title_block.bbox[0] - 80, time_block.bbox[0] - 420))
    top = max(0, title_block.bbox[1] - 25)
    right = min(image_width, time_block.bbox[0] + time_block.bbox[2] + 20)
    bottom = max(top + 1, next_y)
    return left, top, right - left, bottom - top


def _expand_box(box: tuple[int, int, int, int], shape: tuple[int, ...], *, pad: int) -> BBox:
    x, y, width, height = box
    image_height, image_width = shape[:2]
    left = max(0, x - pad)
    top = max(0, y - pad)
    right = min(image_width, x + width + pad)
    bottom = min(image_height, y + height + pad)
    return left, top, max(1, right - left), max(1, bottom - top)


def _expand_row_badge_box(box: tuple[int, int, int, int], shape: tuple[int, ...]) -> BBox:
    x, y, width, height = box
    image_height, image_width = shape[:2]
    left = max(0, x - 8)
    top = max(0, y - 8)
    right = min(image_width, x + width + 7)
    bottom = min(image_height, y + height + 6)
    return left, top, max(1, right - left), max(1, bottom - top)


def _best_row_badge_candidate(
    candidates: list[tuple[int, int, int, int, float]],
    title_y: int,
) -> tuple[int, int, int, int, float]:
    def score(box: tuple[int, int, int, int, float]) -> tuple[float, float, float]:
        x, y, width, height, area = box
        center_y = y + height / 2
        aspect_penalty = abs((width / max(1, height)) - 1.0)
        return (-abs(center_y - (title_y - 5)), -aspect_penalty, area)

    return max(candidates, key=score)


def _read_single_digit_by_shape(crop: np.ndarray, cv2: Any) -> int | None:
    badge = _tight_bright_red_badge_crop(crop, cv2)
    if badge is None:
        return None

    digit = _digit_mask_from_badge(badge, cv2)
    if digit is None:
        return None

    height, width = digit.shape[:2]
    area = int(np.count_nonzero(digit))
    if area < 10 or height < 5 or width < 3:
        return None

    row_third = max(1, height // 3)
    col_half = max(1, width // 2)
    left = int(np.count_nonzero(digit[:, :col_half]))
    right = int(np.count_nonzero(digit[:, col_half:]))
    top = int(np.count_nonzero(digit[:row_third, :]))
    middle = int(np.count_nonzero(digit[row_third : row_third * 2, :]))
    bottom = int(np.count_nonzero(digit[row_third * 2 :, :]))

    # The small BOSS badge font makes 4 and 5 the common OCR failures:
    # 4 is compact and right-heavy; 5 has a tall top-heavy stroke.
    if height <= 10 and area >= 18 and right >= left * 2 and middle >= top:
        return 4
    if height >= 10 and top >= middle + bottom and left >= right:
        return 5
    return None


def _tight_bright_red_badge_crop(crop: np.ndarray, cv2: Any) -> np.ndarray | None:
    blue, green, red = cv2.split(crop)
    mask = ((red > 220) & (green < 170) & (blue < 190)).astype(np.uint8) * 255
    count, _labels, stats, _centroids = cv2.connectedComponentsWithStats(mask)

    candidates: list[tuple[int, int, int, int, int]] = []
    for index in range(1, count):
        x, y, width, height, area = stats[index]
        if area < 40:
            continue
        if not (8 <= width <= 35 and 8 <= height <= 35):
            continue
        aspect = width / max(1, height)
        if not (0.55 <= aspect <= 1.9):
            continue
        candidates.append((int(x), int(y), int(width), int(height), int(area)))

    if not candidates:
        return None

    x, y, width, height, _area = max(
        candidates,
        key=lambda item: (item[4], -item[1], -abs(item[2] - item[3])),
    )
    pad = 2
    left = max(0, x - pad)
    top = max(0, y - pad)
    right = min(crop.shape[1], x + width + pad)
    bottom = min(crop.shape[0], y + height + pad)
    return crop[top:bottom, left:right]


def _digit_mask_from_badge(badge: np.ndarray, cv2: Any) -> np.ndarray | None:
    blue, green, red = cv2.split(badge)
    red_mask = ((red > 220) & (green < 170) & (blue < 190)).astype(np.uint8) * 255
    red_mask = cv2.morphologyEx(red_mask, cv2.MORPH_CLOSE, np.ones((3, 3), dtype=np.uint8), iterations=1)
    contours, _hierarchy = cv2.findContours(red_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None

    filled = np.zeros(red_mask.shape, dtype=np.uint8)
    cv2.drawContours(filled, [max(contours, key=cv2.contourArea)], -1, 255, thickness=-1)

    hsv = cv2.cvtColor(badge, cv2.COLOR_BGR2HSV)
    white = cv2.inRange(hsv, np.array([0, 0, 170], dtype=np.uint8), np.array([180, 90, 255], dtype=np.uint8))
    digit = cv2.bitwise_and(white, filled)
    digit = _remove_border_components(digit, cv2)

    points = cv2.findNonZero(digit)
    if points is None:
        return None
    x, y, width, height = cv2.boundingRect(points)
    return digit[y : y + height, x : x + width]


def _remove_border_components(mask: np.ndarray, cv2: Any) -> np.ndarray:
    count, labels, stats, _centroids = cv2.connectedComponentsWithStats(mask)
    cleaned = np.zeros(mask.shape, dtype=np.uint8)
    for index in range(1, count):
        x, y, width, height, area = stats[index]
        touches_border = x == 0 or y == 0 or x + width >= mask.shape[1] or y + height >= mask.shape[0]
        if area >= 3 and not touches_border:
            cleaned[labels == index] = 255
    return cleaned if np.count_nonzero(cleaned) else mask
