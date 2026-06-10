"""PaddleOCR reader wrapper."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, ClassVar

import numpy as np

from src.models.contracts import TextBlock


class OCRError(Exception):
    """Raised when OCR processing fails."""


class OCRReader:
    """Read text blocks from images with a lazily initialized OCR engine."""

    _shared_engine: ClassVar[Any | None] = None

    def __init__(
        self,
        *,
        engine: Any | None = None,
        engine_factory: Callable[[], Any] | None = None,
        use_angle_cls: bool = True,
        lang: str = "ch",
    ) -> None:
        self._engine = engine
        self._engine_factory = engine_factory
        self.use_angle_cls = use_angle_cls
        self.lang = lang

    @classmethod
    def reset_engine_cache(cls) -> None:
        """Reset the lazy singleton. Intended for tests and explicit reloads."""

        cls._shared_engine = None

    def read(self, img: np.ndarray) -> list[TextBlock]:
        """Read image text and return OCR text blocks sorted by position."""

        image = _validate_image(img)
        if _is_blank(image):
            return []

        try:
            raw = self._run_engine(self._get_engine(), image)
            blocks = [_to_text_block(item) for item in _iter_ocr_items(raw)]
            blocks = [block for block in blocks if block is not None]
            return _sort_blocks(blocks)
        except OCRError:
            raise
        except Exception as exc:
            raise OCRError(f"OCR failed: {exc}") from exc

    def _run_engine(self, engine: Any, image: np.ndarray) -> Any:
        """Call the OCR engine across PaddleOCR versions.

        New PaddleOCR deprecates ``ocr(cls=...)`` in favor of ``predict(image)``;
        older versions only expose ``ocr``. Prefer ``predict`` when available.
        """

        if hasattr(engine, "predict"):
            return list(engine.predict(image))
        return engine.ocr(image)

    def read_plain(self, img: np.ndarray) -> str:
        """Return plain text joined in top-to-bottom, left-to-right order."""

        return "\n".join(block.text for block in self.read(img))

    def _get_engine(self) -> Any:
        if self._engine is not None:
            return self._engine

        if OCRReader._shared_engine is None:
            if self._engine_factory is not None:
                OCRReader._shared_engine = self._engine_factory()
            else:
                OCRReader._shared_engine = self._create_paddleocr()
        return OCRReader._shared_engine

    def _create_paddleocr(self) -> Any:
        try:
            from paddleocr import PaddleOCR
        except ImportError as exc:
            raise OCRError("paddleocr is required for OCRReader") from exc

        # enable_mkldnn=False avoids a oneDNN crash on newer PaddleOCR/Paddle
        # (NotImplementedError: ConvertPirAttribute2RuntimeAttribute). Fall back
        # to the older constructor signature if these kwargs are unsupported.
        try:
            return PaddleOCR(lang=self.lang, enable_mkldnn=False)
        except (TypeError, ValueError):
            try:
                return PaddleOCR(use_angle_cls=self.use_angle_cls, lang=self.lang)
            except (TypeError, ValueError):
                return PaddleOCR(lang=self.lang)


def _validate_image(image: np.ndarray) -> np.ndarray:
    if not isinstance(image, np.ndarray):
        raise OCRError("img must be a numpy ndarray")
    if image.size == 0:
        return image
    if image.ndim not in (2, 3):
        raise OCRError("img must be grayscale or BGR")
    if image.ndim == 3 and image.shape[2] not in (1, 3, 4):
        raise OCRError("img channel count must be 1, 3 or 4")
    if image.dtype != np.uint8:
        raise OCRError("img dtype must be uint8")
    return image


def _is_blank(image: np.ndarray) -> bool:
    if image.size == 0:
        return True
    return bool(np.max(image) == np.min(image))


def _iter_ocr_items(raw: Any) -> list[Any]:
    if raw is None:
        return []
    if isinstance(raw, dict):
        return _items_from_dict(raw)
    if not isinstance(raw, list):
        return []
    if not raw:
        return []

    if _looks_like_ocr_item(raw[0]):
        return raw

    items = []
    for page in raw:
        if page is None:
            continue
        if isinstance(page, dict):
            items.extend(_items_from_dict(page))
        elif isinstance(page, list):
            if page and _looks_like_ocr_item(page[0]):
                items.extend(page)
            elif _looks_like_ocr_item(page):
                items.append(page)
    return items


def _items_from_dict(raw: dict[str, Any]) -> list[Any]:
    texts = raw.get("rec_texts") or raw.get("texts") or []
    scores = raw.get("rec_scores") or raw.get("scores") or []
    boxes = raw.get("dt_polys") or raw.get("rec_polys") or raw.get("boxes") or []
    return [[box, (text, score)] for box, text, score in zip(boxes, texts, scores)]


def _looks_like_ocr_item(value: Any) -> bool:
    if not isinstance(value, (list, tuple)) or len(value) < 2:
        return False
    if not isinstance(value[1], (list, tuple)) or len(value[1]) < 2:
        return False
    return isinstance(value[1][0], str) and isinstance(value[1][1], (int, float, np.number))


def _to_text_block(item: Any) -> TextBlock | None:
    if not _looks_like_ocr_item(item):
        return None

    points = item[0]
    text = str(item[1][0]).strip()
    if not text:
        return None
    confidence = float(item[1][1])
    confidence = min(1.0, max(0.0, confidence))

    bbox = _points_to_bbox(points)
    return TextBlock(text=text, bbox=bbox, confidence=confidence)


def _points_to_bbox(points: Any) -> tuple[int, int, int, int]:
    arr = np.asarray(points, dtype=float)
    if arr.ndim != 2 or arr.shape[1] != 2:
        raise OCRError("OCR box must contain x/y points")

    min_x = int(np.floor(np.min(arr[:, 0])))
    min_y = int(np.floor(np.min(arr[:, 1])))
    max_x = int(np.ceil(np.max(arr[:, 0])))
    max_y = int(np.ceil(np.max(arr[:, 1])))
    width = max(1, max_x - min_x)
    height = max(1, max_y - min_y)
    return max(0, min_x), max(0, min_y), width, height


def _sort_blocks(blocks: list[TextBlock]) -> list[TextBlock]:
    return sorted(blocks, key=lambda block: (block.bbox[1], block.bbox[0]))
