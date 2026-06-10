"""Unread badge number recognition."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass(frozen=True)
class BadgeCounter:
    """Recognize unread badge numbers with template matching."""

    scale: int = 4
    threshold: int = 160
    min_digit_area: int = 8
    min_score: float = 0.40
    cv2_module: Any | None = None

    def count(self, badge_img: np.ndarray) -> int:
        """Return unread count; fall back to 1 on any recognition failure."""

        try:
            cv2 = self.cv2_module or _load_cv2()
            binary = self._preprocess(cv2, badge_img)
            digit_boxes = self._digit_boxes(cv2, binary)
            if not digit_boxes:
                return 1

            templates = _digit_templates(cv2, binary.shape[0])
            digits = []
            for x, y, width, height in digit_boxes:
                digit_img = binary[y : y + height, x : x + width]
                digit, score = _match_digit(cv2, digit_img, templates)
                if score < self.min_score:
                    return 1
                digits.append(str(digit))

            value = int("".join(digits))
            if value < 1 or value > 99:
                return 1
            return value
        except Exception:
            return 1

    def _preprocess(self, cv2: Any, badge_img: np.ndarray) -> np.ndarray:
        image = _validate_image(badge_img)
        if image.ndim == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image

        resized = cv2.resize(
            gray,
            None,
            fx=self.scale,
            fy=self.scale,
            interpolation=cv2.INTER_CUBIC,
        )
        _ret, binary = cv2.threshold(resized, self.threshold, 255, cv2.THRESH_BINARY)
        return binary

    def _digit_boxes(self, cv2: Any, binary: np.ndarray) -> list[tuple[int, int, int, int]]:
        contours_result = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        contours = contours_result[0] if len(contours_result) == 2 else contours_result[1]

        boxes = []
        height, _width = binary.shape[:2]
        for contour in contours:
            x, y, w, h = cv2.boundingRect(contour)
            area = w * h
            if area < self.min_digit_area:
                continue
            if h < height * 0.25:
                continue
            boxes.append((x, y, w, h))

        boxes.sort(key=lambda box: box[0])
        boxes = _split_wide_digit_box(binary, boxes)
        return boxes[:2]


def _validate_image(image: np.ndarray) -> np.ndarray:
    if not isinstance(image, np.ndarray):
        raise ValueError("badge_img must be a numpy ndarray")
    if image.ndim not in (2, 3):
        raise ValueError("badge_img must be grayscale or BGR")
    if image.shape[0] <= 0 or image.shape[1] <= 0:
        raise ValueError("badge_img must not be empty")
    if image.dtype != np.uint8:
        raise ValueError("badge_img dtype must be uint8")
    return image


def _split_wide_digit_box(binary: np.ndarray, boxes: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]:
    if len(boxes) != 1:
        return boxes

    x, y, width, height = boxes[0]
    if width <= height:
        return boxes

    component = binary[y : y + height, x : x + width]
    projection = np.count_nonzero(component, axis=0)
    center = width // 2
    search_radius = max(2, width // 5)
    start = max(1, center - search_radius)
    end = min(width - 1, center + search_radius)
    if start >= end:
        return boxes

    split = start + int(np.argmin(projection[start:end]))
    left_width = split
    right_width = width - split
    min_width = max(4, width // 5)
    if left_width < min_width or right_width < min_width:
        split = center
        left_width = split
        right_width = width - split

    return [(x, y, left_width, height), (x + split, y, right_width, height)]


def _digit_templates(cv2: Any, target_height: int) -> dict[int, np.ndarray]:
    templates = {}
    width = max(16, target_height)
    height = max(24, target_height)

    for digit in range(10):
        canvas = np.zeros((height, width), dtype=np.uint8)
        text = str(digit)
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = max(0.6, target_height / 28)
        thickness = max(1, target_height // 18)
        (text_w, text_h), baseline = cv2.getTextSize(text, font, font_scale, thickness)
        x = max(0, (width - text_w) // 2)
        y = max(text_h, (height + text_h) // 2 - baseline)
        cv2.putText(canvas, text, (x, y), font, font_scale, 255, thickness, cv2.LINE_AA)
        templates[digit] = _crop_nonzero(cv2, canvas)

    return templates


def _match_digit(cv2: Any, digit_img: np.ndarray, templates: dict[int, np.ndarray]) -> tuple[int, float]:
    normalized = _normalize_digit(cv2, digit_img)
    best_digit = 1
    best_score = -1.0

    for digit, template in templates.items():
        resized_template = cv2.resize(template, (normalized.shape[1], normalized.shape[0]))
        score = cv2.matchTemplate(normalized, resized_template, cv2.TM_CCOEFF_NORMED)[0][0]
        if score > best_score:
            best_digit = digit
            best_score = float(score)

    return best_digit, best_score


def _normalize_digit(cv2: Any, digit_img: np.ndarray) -> np.ndarray:
    cropped = _crop_nonzero(cv2, digit_img)
    return cv2.resize(cropped, (24, 32), interpolation=cv2.INTER_AREA)


def _crop_nonzero(cv2: Any, image: np.ndarray) -> np.ndarray:
    points = cv2.findNonZero(image)
    if points is None:
        return np.zeros((32, 24), dtype=np.uint8)
    x, y, w, h = cv2.boundingRect(points)
    return image[y : y + h, x : x + w]


def _load_cv2() -> Any:
    try:
        import cv2
    except ImportError as exc:
        raise RuntimeError("opencv-python is required for badge counting") from exc
    return cv2
