"""Non-invasive backend for demos, MCP wiring checks, and development."""

from __future__ import annotations

import threading
from collections import deque
from collections.abc import Iterable


class RecordingBackend:
    """Record requested input events without sending them to the operating system."""

    def __init__(
        self,
        width: int = 1920,
        height: int = 1080,
        *,
        origin_x: int = 0,
        origin_y: int = 0,
        max_events: int = 2000,
    ) -> None:
        if (
            isinstance(width, bool)
            or isinstance(height, bool)
            or not isinstance(width, int)
            or not isinstance(height, int)
            or width <= 0
            or height <= 0
        ):
            raise ValueError("Screen dimensions must be positive integers.")
        if isinstance(origin_x, bool) or not isinstance(origin_x, int):
            raise ValueError("origin_x must be an integer.")
        if isinstance(origin_y, bool) or not isinstance(origin_y, int):
            raise ValueError("origin_y must be an integer.")
        self.width = width
        self.height = height
        self.origin_x = origin_x
        self.origin_y = origin_y
        self.cursor_x = origin_x
        self.cursor_y = origin_y
        if type(max_events) is not int or not 1 <= max_events <= 100_000:
            raise ValueError("max_events must be an integer between 1 and 100000.")
        self._events: deque[tuple[object, ...]] = deque(maxlen=max_events)
        self._total_events = 0
        self._lock = threading.Lock()

    def _record(self, event: Iterable[object]) -> None:
        with self._lock:
            self._events.append(tuple(event))
            self._total_events += 1

    def key_down(self, key: str) -> None:
        self._record(("key_down", key))

    def key_up(self, key: str) -> None:
        self._record(("key_up", key))

    def type_text(self, text: str) -> None:
        # Never retain the user's text in dry-run diagnostics.
        self._record(("type_text", len(text)))

    def mouse_down(self, button: str) -> None:
        self._record(("mouse_down", button))

    def mouse_up(self, button: str) -> None:
        self._record(("mouse_up", button))

    def move_mouse_relative(self, dx: int, dy: int) -> None:
        with self._lock:
            self.cursor_x += dx
            self.cursor_y += dy
            self._events.append(("move_mouse_relative", dx, dy))
            self._total_events += 1

    def move_mouse(self, x: int, y: int) -> None:
        with self._lock:
            self.cursor_x = x
            self.cursor_y = y
            self._events.append(("move_mouse", x, y))
            self._total_events += 1

    def scroll_mouse(self, delta_y: int = 0, delta_x: int = 0) -> None:
        self._record(("scroll_mouse", delta_y, delta_x))

    def get_cursor_position(self) -> tuple[int, int]:
        with self._lock:
            return self.cursor_x, self.cursor_y

    def screen_bounds(self) -> tuple[int, int, int, int]:
        return self.origin_x, self.origin_y, self.width, self.height

    def screen_size(self) -> tuple[int, int]:
        return self.width, self.height

    def snapshot(self) -> list[tuple[object, ...]]:
        with self._lock:
            return list(self._events)

    @property
    def events(self) -> list[tuple[object, ...]]:
        """Compatibility snapshot; mutation does not change the backend."""
        return self.snapshot()

    def trace_summary(self) -> dict[str, int]:
        with self._lock:
            return {"total": self._total_events, "retained": len(self._events),
                    "dropped": self._total_events - len(self._events)}

    def clear_trace(self) -> None:
        with self._lock:
            self._events.clear()
            self._total_events = 0
