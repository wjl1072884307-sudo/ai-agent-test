"""Unread badge detection using OpenCV HSV thresholding."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from src.models.contracts import Point, UnreadItem


class DetectionError(Exception):
    """Raised when unread detection cannot process the input image."""


HSVRange = tuple[int, int, int, int, int, int]


@dataclass(frozen=True)
class UnreadDetector:
    """Detect unread conversation rows from a chat list screenshot."""

    hsv_ranges: tuple[HSVRange, ...] = (
        (0, 70, 50, 10, 255, 255),
        (170, 70, 50, 180, 255, 255),
    )
    row_height: int = 72
    min_badge_area: int = 20
    max_badge_area: int = 2_500
    fallback_enabled: bool = False
    fallback_rows: int | None = None
    cv2_module: Any | None = None

    def detect(self, list_img: np.ndarray) -> list[UnreadItem]:
        """Return unread items detected in a list-area BGR image."""

        image = _validate_image(list_img)
        self._validate_options()
        cv2 = self.cv2_module or _load_cv2()

        mask = self._red_mask(cv2, image)
        mask = self._denoise(cv2, mask)
        contours = self._find_contours(cv2, mask)
        items = self._contours_to_items(cv2, contours, image.shape)

        if not items and self.fallback_enabled:
            return self._fallback_items(image.shape)
        return items

    def _validate_options(self) -> None:
        if self.row_height <= 0:
            raise DetectionError("row_height must be positive")
        if not self.hsv_ranges:
            raise DetectionError("at least one HSV range is required")
        for hsv_range in self.hsv_ranges:
            if not isinstance(hsv_range, (list, tuple)) or len(hsv_range) != 6:
                raise DetectionError("each HSV range must contain six values")
            if any(not isinstance(value, int) for value in hsv_range):
                raise DetectionError("HSV range values must be integers")

    def _red_mask(self, cv2: Any, image: np.ndarray) -> np.ndarray:
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        masks = []
        for h1, s1, v1, h2, s2, v2 in self.hsv_ranges:
            lower = np.array([h1, s1, v1], dtype=np.uint8)
            upper = np.array([h2, s2, v2], dtype=np.uint8)
            masks.append(cv2.inRange(hsv, lower, upper))

        merged = masks[0]
        for mask in masks[1:]:
            merged = cv2.bitwise_or(merged, mask)
        return merged

    def _denoise(self, cv2: Any, mask: np.ndarray) -> np.ndarray:
        kernel = np.ones((3, 3), dtype=np.uint8)
        opened = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel, iterations=1)
        return cv2.morphologyEx(opened, cv2.MORPH_CLOSE, kernel, iterations=2)

    def _find_contours(self, cv2: Any, mask: np.ndarray) -> list[Any]:
        result = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        contours = result[0] if len(result) == 2 else result[1]
        return list(contours)

    def _contours_to_items(self, cv2: Any, contours: list[Any], shape: tuple[int, ...]) -> list[UnreadItem]:
        height, width = shape[:2]
        items_by_row: dict[int, UnreadItem] = {}

        for contour in contours:
            area = cv2.contourArea(contour)
            if area < self.min_badge_area or area > self.max_badge_area:
                continue

            x, y, w, h = cv2.boundingRect(contour)
            if w <= 0 or h <= 0:
                continue

            aspect = w / h
            if aspect < 0.5 or aspect > 2.0:
                continue

            center_y = y + h // 2
            row_top = max(0, (center_y // self.row_height) * self.row_height)
            row_height = min(self.row_height, height - row_top)
            if row_height <= 0:
                continue

            row_index = row_top // self.row_height
            candidate = UnreadItem(
                row_bbox=(0, row_top, width, row_height),
                badge_bbox=(x, y, w, h),
                click_point=Point(x=width // 2, y=row_top + row_height // 2),
                unread_count=1,
            )

            existing = items_by_row.get(row_index)
            if existing is None or _bbox_area(candidate.badge_bbox) > _bbox_area(existing.badge_bbox):
                items_by_row[row_index] = candidate

        return [items_by_row[index] for index in sorted(items_by_row)]

    def _fallback_items(self, shape: tuple[int, ...]) -> list[UnreadItem]:
        height, width = shape[:2]
        if self.row_height <= 0:
            raise DetectionError("row_height must be positive")

        rows = self.fallback_rows
        if rows is None:
            rows = height // self.row_height
        rows = max(0, rows)

        items = []
        for index in range(rows):
            row_top = index * self.row_height
            if row_top >= height:
                break
            actual_height = min(self.row_height, height - row_top)
            items.append(
                UnreadItem(
                    row_bbox=(0, row_top, width, actual_height),
                    badge_bbox=(max(0, width - 24), row_top + 8, 16, 16),
                    click_point=Point(x=width // 2, y=row_top + actual_height // 2),
                    unread_count=1,
                )
            )
        return items


def _validate_image(image: np.ndarray) -> np.ndarray:
    if not isinstance(image, np.ndarray):
        raise DetectionError("list_img must be a numpy ndarray")
    if image.ndim != 3 or image.shape[2] != 3:
        raise DetectionError("list_img must be a BGR image with shape HxWx3")
    if image.shape[0] <= 0 or image.shape[1] <= 0:
        raise DetectionError("list_img must not be empty")
    if image.dtype != np.uint8:
        raise DetectionError("list_img dtype must be uint8")
    return image


def _bbox_area(bbox: tuple[int, int, int, int]) -> int:
    return bbox[2] * bbox[3]


def _load_cv2() -> Any:
    try:
        import cv2
    except ImportError as exc:
        raise DetectionError("opencv-python is required for unread detection") from exc
    return cv2
