"""Safe desktop UI actions."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from src.models.contracts import BBox, Point


class AutomationError(Exception):
    """Raised when UI automation is unsafe or fails."""


_STOP_REQUESTED = False


def request_stop() -> None:
    """Enable the global emergency stop switch."""

    global _STOP_REQUESTED
    _STOP_REQUESTED = True


def clear_stop() -> None:
    """Clear the global emergency stop switch."""

    global _STOP_REQUESTED
    _STOP_REQUESTED = False


def is_stop_requested() -> bool:
    """Return whether the global emergency stop switch is enabled."""

    return _STOP_REQUESTED


class UIController:
    """Execute safe click, scroll and wait operations."""

    def __init__(
        self,
        pyautogui_module: Any | None = None,
        *,
        action_delay_ms: int = 100,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._pyautogui = pyautogui_module
        self.action_delay_ms = action_delay_ms
        self._sleep = sleep

    def click(self, point: Point) -> None:
        """Click an absolute screen coordinate after safety checks."""

        self._ensure_not_stopped()
        gui = self._gui()
        self._ensure_point_on_screen(gui, point.x, point.y)

        try:
            gui.click(point.x, point.y)
        except Exception as exc:
            raise AutomationError(f"click failed at ({point.x}, {point.y})") from exc

        self._delay()

    def scroll(self, area: BBox, pages: int) -> None:
        """Move to the area center and scroll by page units."""

        self._ensure_not_stopped()
        x, y, width, height = _validate_bbox(area)
        gui = self._gui()

        center_x = x + width // 2
        center_y = y + height // 2
        self._ensure_point_on_screen(gui, center_x, center_y)
        if pages == 0:
            return

        try:
            gui.moveTo(center_x, center_y)
            gui.scroll(-pages)
        except Exception as exc:
            raise AutomationError(f"scroll failed in area {area}") from exc

        self._delay()

    def wait_render(self, ms: int) -> None:
        """Wait for UI rendering."""

        self._ensure_not_stopped()
        if ms < 0:
            raise AutomationError("render wait must be non-negative")
        self._sleep(ms / 1000)

    def _gui(self) -> Any:
        if self._pyautogui is not None:
            return self._pyautogui

        try:
            import pyautogui
        except ImportError as exc:
            raise AutomationError("pyautogui is required for UI automation") from exc
        return pyautogui

    def _ensure_not_stopped(self) -> None:
        if is_stop_requested():
            raise AutomationError("automation emergency stop is enabled")

    def _ensure_point_on_screen(self, gui: Any, x: int, y: int) -> None:
        try:
            width, height = gui.size()
        except Exception as exc:
            raise AutomationError("failed to read screen size") from exc

        if x < 0 or y < 0 or x >= width or y >= height:
            raise AutomationError(f"coordinate out of screen bounds: ({x}, {y})")

    def _delay(self) -> None:
        if self.action_delay_ms > 0:
            self._sleep(self.action_delay_ms / 1000)


def _validate_bbox(value: BBox) -> BBox:
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise AutomationError("bbox must contain exactly four values: x, y, width, height")
    x, y, width, height = value
    if any(not isinstance(item, int) for item in (x, y, width, height)):
        raise AutomationError("bbox values must be integers")
    if x < 0 or y < 0:
        raise AutomationError("bbox x/y must be non-negative")
    if width <= 0 or height <= 0:
        raise AutomationError("bbox width/height must be positive")
    return x, y, width, height
