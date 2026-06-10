"""Desktop UI automation package."""

from src.automation.actions import (
    AutomationError,
    UIController,
    clear_stop,
    is_stop_requested,
    request_stop,
)

__all__ = [
    "AutomationError",
    "UIController",
    "clear_stop",
    "is_stop_requested",
    "request_stop",
]
