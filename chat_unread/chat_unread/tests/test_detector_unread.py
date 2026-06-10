import numpy as np
import pytest

from src.detector.unread import DetectionError, UnreadDetector


def _fixture_image(name: str) -> np.ndarray:
    cv2 = pytest.importorskip("cv2")
    path = f"tests/fixtures/{name}"
    image = cv2.imread(path)
    assert image is not None
    return image


def _synthetic_list_image() -> np.ndarray:
    cv2 = pytest.importorskip("cv2")
    image = np.full((240, 320, 3), 245, dtype=np.uint8)
    cv2.circle(image, (285, 36), 8, (0, 0, 255), thickness=-1)
    cv2.circle(image, (285, 180), 8, (0, 0, 255), thickness=-1)
    return image


def test_detect_finds_unread_badges_from_synthetic_fixture() -> None:
    detector = UnreadDetector(row_height=60)

    items = detector.detect(_fixture_image("unread_list.png"))

    assert len(items) == 2
    assert [item.row_bbox for item in items] == [(0, 0, 320, 60), (0, 180, 320, 60)]
    assert all(item.badge_bbox[2] > 0 and item.badge_bbox[3] > 0 for item in items)
    assert [item.click_point.y for item in items] == [30, 210]


def test_detect_no_unread_returns_empty_list() -> None:
    assert UnreadDetector(row_height=60).detect(_fixture_image("empty_list.png")) == []


def test_detect_invalid_image_raises_detection_error() -> None:
    with pytest.raises(DetectionError, match="HxWx3"):
        UnreadDetector().detect(np.zeros((10, 10), dtype=np.uint8))


class EmptyContourCv2:
    COLOR_BGR2HSV = 40
    MORPH_OPEN = 2
    MORPH_CLOSE = 3
    RETR_EXTERNAL = 0
    CHAIN_APPROX_SIMPLE = 0

    def cvtColor(self, image, _code):
        return image

    def inRange(self, image, _lower, _upper):
        return np.zeros(image.shape[:2], dtype=np.uint8)

    def bitwise_or(self, left, right):
        return np.maximum(left, right)

    def morphologyEx(self, mask, _op, _kernel, iterations=1):
        return mask

    def findContours(self, _mask, _mode, _method):
        return [], None


def test_detect_fallback_uses_fixed_row_height() -> None:
    image = np.zeros((180, 320, 3), dtype=np.uint8)
    detector = UnreadDetector(
        row_height=60,
        fallback_enabled=True,
        fallback_rows=2,
        cv2_module=EmptyContourCv2(),
    )

    items = detector.detect(image)

    assert [item.row_bbox for item in items] == [(0, 0, 320, 60), (0, 60, 320, 60)]
    assert [item.unread_count for item in items] == [1, 1]
