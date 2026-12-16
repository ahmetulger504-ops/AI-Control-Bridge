from __future__ import annotations

import threading


class FakeBackend:
    def __init__(self, width: int = 1920, height: int = 1080) -> None:
        self.width = width
        self.height = height
        self.events: list[tuple] = []
        self.cursor_x = 0
        self.cursor_y = 0
        self.lock = threading.Lock()
        self.fail_key_up = 0
        self.fail_mouse_up = 0
        self.fail_key_down_for: str | None = None

    def key_down(self, key: str) -> None:
        with self.lock:
            if self.fail_key_down_for == key:
                raise OSError(f"simulated key-down failure for {key}")
            self.events.append(("key_down", key))

    def key_up(self, key: str) -> None:
        with self.lock:
            self.events.append(("key_up", key))
            if self.fail_key_up:
                self.fail_key_up -= 1
                raise OSError("simulated key-up failure")

    def type_text(self, text: str) -> None:
        with self.lock:
            self.events.append(("type_text", len(text)))

    def unicode_text(self, text: str) -> None:
        self.type_text(text)

    def mouse_down(self, button: str) -> None:
        with self.lock:
            self.events.append(("mouse_down", button))

    def mouse_up(self, button: str) -> None:
        with self.lock:
            self.events.append(("mouse_up", button))
            if self.fail_mouse_up:
                self.fail_mouse_up -= 1
                raise OSError("simulated mouse-up failure")

    def move_mouse(self, x: int, y: int) -> None:
        with self.lock:
            self.cursor_x = x
            self.cursor_y = y
            self.events.append(("move_mouse", x, y))

    def move_mouse_relative(self, dx: int, dy: int) -> None:
        with self.lock:
            self.cursor_x += dx
            self.cursor_y += dy
            self.events.append(("move_mouse_relative", dx, dy))

    def get_cursor_position(self) -> tuple[int, int]:
        with self.lock:
            return self.cursor_x, self.cursor_y

    def scroll_mouse(self, delta_y: int = 0, delta_x: int = 0) -> None:
        with self.lock:
            self.events.append(("scroll_mouse", delta_y, delta_x))

    def screen_bounds(self) -> tuple[int, int, int, int]:
        return 0, 0, self.width, self.height

    def screen_size(self) -> tuple[int, int]:
        return self.width, self.height
