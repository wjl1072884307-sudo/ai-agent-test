import numpy as np

from src.detector.badge_count import BadgeCounter


def _fixture_badge() -> np.ndarray:
    cv2 = _cv2()
    image = cv2.imread("tests/fixtures/badge_12.png")
    assert image is not None
    return image


def _badge(number: int) -> np.ndarray:
    cv2 = _cv2()
    image = np.zeros((28, 42, 3), dtype=np.uint8)
    image[:, :] = (0, 0, 255)
    text = str(number)
    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = 0.72 if number < 10 else 0.62
    thickness = 2
    (text_w, text_h), baseline = cv2.getTextSize(text, font, scale, thickness)
    x = max(1, (image.shape[1] - text_w) // 2)
    y = max(text_h + 1, (image.shape[0] + text_h) // 2 - baseline)
    cv2.putText(image, text, (x, y), font, scale, (255, 255, 255), thickness, cv2.LINE_AA)
    return image


def _cv2():
    import pytest

    return pytest.importorskip("cv2")


def test_badge_counter_recognizes_digits_1_to_99() -> None:
    counter = BadgeCounter()

    assert counter.count(_badge(1)) == 1
    assert counter.count(_fixture_badge()) == 12
    assert counter.count(_badge(9)) == 9
    assert counter.count(_badge(12)) == 12
    assert counter.count(_badge(99)) == 99


def test_badge_counter_blurry_badge_falls_back_to_one() -> None:
    cv2 = _cv2()
    image = cv2.GaussianBlur(_badge(42), (21, 21), 0)

    assert BadgeCounter(min_score=0.99).count(image) == 1


def test_badge_counter_never_raises_on_invalid_input() -> None:
    counter = BadgeCounter()

    assert counter.count(None) == 1
    assert counter.count(np.zeros((0, 0), dtype=np.uint8)) == 1
