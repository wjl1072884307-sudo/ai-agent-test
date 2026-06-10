"""Window lookup helpers built on top of pywin32."""

from __future__ import annotations

from typing import Any

from src.models.contracts import WindowRect


class WindowNotFoundError(Exception):
    """Raised when the target window cannot be located or is minimized."""


class WindowLocator:
    """Locate a desktop window by title."""

    def __init__(self, win32gui: Any | None = None) -> None:
        self._win32gui = win32gui

    def find_window(self, title: str) -> WindowRect:
        """Return the first visible non-minimized window whose title contains title."""

        query = title.strip()
        if not query:
            raise WindowNotFoundError("window title must not be empty")

        win32gui = self._win32gui or _load_win32gui()
        matches: list[int] = []
        minimized_matches: list[int] = []

        def collect(hwnd: int, _extra: Any) -> None:
            window_title = win32gui.GetWindowText(hwnd) or ""
            if query.lower() not in window_title.lower():
                return
            if not win32gui.IsWindowVisible(hwnd):
                return
            if win32gui.IsIconic(hwnd):
                minimized_matches.append(hwnd)
                return
            matches.append(hwnd)

        win32gui.EnumWindows(collect, None)

        if not matches:
            if minimized_matches:
                raise WindowNotFoundError(f"window is minimized: {query}")
            raise WindowNotFoundError(f"window not found: {query}")

        hwnd = matches[0]
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        width = right - left
        height = bottom - top
        if width <= 0 or height <= 0:
            raise WindowNotFoundError(f"window has invalid bounds: {query}")

        return WindowRect(x=left, y=top, width=width, height=height, hwnd=hwnd)


def _load_win32gui() -> Any:
    try:
        import win32gui
    except ImportError as exc:
        raise WindowNotFoundError("pywin32 is required for window lookup") from exc
    return win32gui
