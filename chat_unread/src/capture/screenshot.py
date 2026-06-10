"""Screen capture helpers built on top of mss."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

from src.models.contracts import BBox, WindowRect


class CaptureError(Exception):
    """Raised when screenshot capture fails or a region is invalid."""


class ScreenCapturer:
    """Capture whole windows or regions as numpy BGR images."""

    def __init__(self, mss_factory: Callable[[], Any] | None = None) -> None:
        self._mss_factory = mss_factory

    def capture_window(self, rect: WindowRect) -> np.ndarray:
        """Capture a whole window and return a BGR ndarray."""

        monitor = {
            "left": rect.x,
            "top": rect.y,
            "width": rect.width,
            "height": rect.height,
        }
        return self._grab(monitor)

    def capture_region(self, rect: WindowRect, bbox: BBox) -> np.ndarray:
        """Capture a window-relative region and return a BGR ndarray."""

        x, y, width, height = _validate_bbox(bbox)
        if x + width > rect.width or y + height > rect.height:
            raise CaptureError("capture region is outside the window bounds")

        monitor = {
            "left": rect.x + x,
            "top": rect.y + y,
            "width": width,
            "height": height,
        }
        return self._grab(monitor)

    def _grab(self, monitor: dict[str, int]) -> np.ndarray:
        try:
            with self._make_mss() as screen:
                shot = screen.grab(monitor)
            image = np.asarray(shot)
        except Exception as exc:
            raise CaptureError("screenshot capture failed") from exc

        if image.ndim != 3 or image.shape[2] < 3:
            raise CaptureError("screenshot returned an invalid image")

        bgr = image[:, :, :3].copy()
        expected_shape = (monitor["height"], monitor["width"], 3)
        if bgr.shape != expected_shape:
            raise CaptureError(
                f"screenshot size mismatch: expected {expected_shape}, got {bgr.shape}"
            )
        return bgr

    def _make_mss(self) -> Any:
        if self._mss_factory is not None:
            return self._mss_factory()

        try:
            from mss import mss
        except ImportError as exc:
            raise CaptureError("mss is required for screenshot capture") from exc
        return mss()


def _validate_bbox(value: BBox) -> BBox:
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise CaptureError("bbox must contain exactly four values: x, y, width, height")

    x, y, width, height = value
    if any(not isinstance(item, int) for item in (x, y, width, height)):
        raise CaptureError("bbox values must be integers")
    if x < 0 or y < 0:
        raise CaptureError("bbox x/y must be non-negative")
    if width <= 0 or height <= 0:
        raise CaptureError("bbox width/height must be positive")
    return x, y, width, height
