import pytest

from src.automation.actions import (
    AutomationError,
    UIController,
    clear_stop,
    request_stop,
)
from src.models.contracts import Point


class FakePyAutoGUI:
    def __init__(self, size=(800, 600), fail_click=False):
        self._size = size
        self.fail_click = fail_click
        self.calls = []

    def size(self):
        self.calls.append(("size",))
        return self._size

    def click(self, x, y):
        self.calls.append(("click", x, y))
        if self.fail_click:
            raise RuntimeError("click failed")

    def moveTo(self, x, y):
        self.calls.append(("moveTo", x, y))

    def scroll(self, clicks):
        self.calls.append(("scroll", clicks))


class SleepRecorder:
    def __init__(self):
        self.calls = []

    def __call__(self, seconds):
        self.calls.append(seconds)


@pytest.fixture(autouse=True)
def reset_stop_switch():
    clear_stop()
    yield
    clear_stop()


def test_click_calls_pyautogui_and_delays() -> None:
    gui = FakePyAutoGUI()
    sleep = SleepRecorder()
    controller = UIController(gui, action_delay_ms=150, sleep=sleep)

    controller.click(Point(x=10, y=20))

    assert gui.calls == [("size",), ("click", 10, 20)]
    assert sleep.calls == [0.15]


def test_click_out_of_bounds_raises_automation_error() -> None:
    gui = FakePyAutoGUI(size=(100, 100))
    controller = UIController(gui, sleep=SleepRecorder())

    with pytest.raises(AutomationError, match="out of screen"):
        controller.click(Point(x=100, y=20))

    assert gui.calls == [("size",)]


def test_scroll_moves_to_area_center_scrolls_and_delays() -> None:
    gui = FakePyAutoGUI()
    sleep = SleepRecorder()
    controller = UIController(gui, action_delay_ms=50, sleep=sleep)

    controller.scroll((10, 20, 100, 40), pages=3)

    assert gui.calls == [("size",), ("moveTo", 60, 40), ("scroll", -3)]
    assert sleep.calls == [0.05]


def test_wait_render_uses_requested_delay() -> None:
    sleep = SleepRecorder()
    controller = UIController(FakePyAutoGUI(), sleep=sleep)

    controller.wait_render(250)

    assert sleep.calls == [0.25]


def test_emergency_stop_blocks_actions() -> None:
    gui = FakePyAutoGUI()
    controller = UIController(gui, sleep=SleepRecorder())
    request_stop()

    with pytest.raises(AutomationError, match="emergency stop"):
        controller.click(Point(x=10, y=20))

    assert gui.calls == []


def test_click_failure_is_wrapped() -> None:
    controller = UIController(FakePyAutoGUI(fail_click=True), sleep=SleepRecorder())

    with pytest.raises(AutomationError, match="click failed"):
        controller.click(Point(x=10, y=20))
