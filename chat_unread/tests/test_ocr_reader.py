import numpy as np
import pytest

from src.ocr.reader import OCRError, OCRReader


class FakeEngine:
    def __init__(self, result):
        self.result = result
        self.calls = 0

    def ocr(self, image, cls=True):
        self.calls += 1
        return self.result


class FailingEngine:
    def ocr(self, _image):
        raise RuntimeError("engine exploded")


def test_read_returns_text_blocks_sorted_by_position() -> None:
    engine = FakeEngine(
        [
            [
                [[[60, 30], [120, 30], [120, 50], [60, 50]], ("line 2", 0.96)],
                [[[10, 10], [50, 10], [50, 25], [10, 25]], ("line 1", 0.98)],
            ]
        ]
    )
    image = np.full((80, 160, 3), 255, dtype=np.uint8)
    image[0, 0] = 0

    blocks = OCRReader(engine=engine).read(image)

    assert [block.text for block in blocks] == ["line 1", "line 2"]
    assert blocks[0].bbox == (10, 10, 40, 15)
    assert blocks[0].confidence == 0.98
    assert engine.calls == 1


def test_read_plain_joins_sorted_text() -> None:
    engine = FakeEngine(
        [
            [
                [[[80, 40], [120, 40], [120, 60], [80, 60]], ("bottom right", 0.9)],
                [[[10, 10], [60, 10], [60, 30], [10, 30]], ("top left", 0.9)],
            ]
        ]
    )
    image = np.full((80, 160, 3), 255, dtype=np.uint8)
    image[0, 0] = 0

    assert OCRReader(engine=engine).read_plain(image) == "top left\nbottom right"


def test_read_accepts_fixture_image_with_mocked_engine() -> None:
    cv2 = pytest.importorskip("cv2")
    image = cv2.imread("tests/fixtures/ocr_sample.png")
    assert image is not None
    engine = FakeEngine(
        [
            [
                [[[10, 10], [120, 10], [120, 35], [10, 35]], ("Alice 5 years", 0.93)],
                [[[10, 45], [150, 45], [150, 70], [10, 70]], ("13800001234", 0.91)],
            ]
        ]
    )

    assert OCRReader(engine=engine).read_plain(image) == "Alice 5 years\n13800001234"
    assert engine.calls == 1


def test_blank_image_returns_empty_list_without_initializing_engine() -> None:
    calls = 0

    def factory():
        nonlocal calls
        calls += 1
        return FakeEngine([])

    image = np.zeros((20, 20, 3), dtype=np.uint8)

    assert OCRReader(engine_factory=factory).read(image) == []
    assert calls == 0


def test_engine_singleton_lazy_loads_once() -> None:
    OCRReader.reset_engine_cache()
    calls = 0

    def factory():
        nonlocal calls
        calls += 1
        return FakeEngine([[[[[0, 0], [10, 0], [10, 10], [0, 10]], ("text", 0.8)]]])

    image = np.full((20, 20, 3), 255, dtype=np.uint8)
    image[0, 0] = 0
    first = OCRReader(engine_factory=factory)
    second = OCRReader(engine_factory=factory)

    assert first.read_plain(image) == "text"
    assert second.read_plain(image) == "text"
    assert calls == 1
    OCRReader.reset_engine_cache()


def test_invalid_image_raises_ocr_error() -> None:
    with pytest.raises(OCRError, match="dtype"):
        OCRReader(engine=FakeEngine([])).read(np.zeros((10, 10), dtype=np.float32))


def test_ocr_error_includes_underlying_reason() -> None:
    image = np.full((20, 20, 3), 255, dtype=np.uint8)
    image[0, 0] = 0

    with pytest.raises(OCRError, match="engine exploded"):
        OCRReader(engine=FailingEngine()).read(image)
