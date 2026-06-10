import numpy as np
import pytest

from src.capture.screenshot import CaptureError, ScreenCapturer
from src.capture.window import WindowLocator, WindowNotFoundError
from src.models.contracts import WindowRect


class FakeWin32Gui:
    def __init__(self, windows):
        self.windows = windows

    def EnumWindows(self, callback, extra):
        for hwnd in self.windows:
            callback(hwnd, extra)

    def GetWindowText(self, hwnd):
        return self.windows[hwnd]["title"]

    def IsWindowVisible(self, hwnd):
        return self.windows[hwnd].get("visible", True)

    def IsIconic(self, hwnd):
        return self.windows[hwnd].get("minimized", False)

    def GetWindowRect(self, hwnd):
        return self.windows[hwnd]["rect"]


class FakeMSS:
    def __init__(self):
        self.monitors = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def grab(self, monitor):
        self.monitors.append(monitor)
        height = monitor["height"]
        width = monitor["width"]
        return np.zeros((height, width, 4), dtype=np.uint8)


def test_find_window_by_title_returns_window_rect() -> None:
    fake = FakeWin32Gui(
        {
            100: {"title": "Other Window", "rect": (0, 0, 100, 100)},
            101: {"title": "My Chat Window", "rect": (10, 20, 510, 420)},
        }
    )

    rect = WindowLocator(fake).find_window("chat")

    assert rect == WindowRect(x=10, y=20, width=500, height=400, hwnd=101)


def test_find_window_missing_raises_window_not_found() -> None:
    fake = FakeWin32Gui({100: {"title": "Other Window", "rect": (0, 0, 100, 100)}})

    with pytest.raises(WindowNotFoundError, match="window not found"):
        WindowLocator(fake).find_window("chat")


def test_find_window_minimized_raises_window_not_found() -> None:
    fake = FakeWin32Gui(
        {100: {"title": "My Chat Window", "rect": (0, 0, 100, 100), "minimized": True}}
    )

    with pytest.raises(WindowNotFoundError, match="minimized"):
        WindowLocator(fake).find_window("chat")


def test_capture_window_returns_bgr_image_with_window_size() -> None:
    fake_mss = FakeMSS()
    capturer = ScreenCapturer(lambda: fake_mss)
    rect = WindowRect(x=10, y=20, width=200, height=100, hwnd=1)

    image = capturer.capture_window(rect)

    assert image.shape == (100, 200, 3)
    assert image.dtype == np.uint8
    assert fake_mss.monitors == [{"left": 10, "top": 20, "width": 200, "height": 100}]


def test_capture_region_returns_bgr_image_with_region_size() -> None:
    fake_mss = FakeMSS()
    capturer = ScreenCapturer(lambda: fake_mss)
    rect = WindowRect(x=10, y=20, width=200, height=100, hwnd=1)

    image = capturer.capture_region(rect, (5, 6, 50, 40))

    assert image.shape == (40, 50, 3)
    assert fake_mss.monitors == [{"left": 15, "top": 26, "width": 50, "height": 40}]


def test_capture_region_out_of_bounds_raises_capture_error() -> None:
    capturer = ScreenCapturer(lambda: FakeMSS())
    rect = WindowRect(x=10, y=20, width=200, height=100, hwnd=1)

    with pytest.raises(CaptureError, match="outside"):
        capturer.capture_region(rect, (180, 90, 50, 20))
