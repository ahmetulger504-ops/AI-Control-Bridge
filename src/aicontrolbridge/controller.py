"""Safety-managed keyboard and mouse controller with concurrent input leases."""

from __future__ import annotations

import atexit
import logging
import math
import secrets
import threading
import time
from collections.abc import Sequence
from concurrent.futures import FIRST_EXCEPTION, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from aicontrolbridge.backends.base import InputBackend
from aicontrolbridge.backends.windows import WindowsInputBackend
from aicontrolbridge.keys import normalize_key, supported_keys

logger = logging.getLogger(__name__)

ALLOWED_MOUSE_BUTTONS = {"left", "right", "middle"}
MAX_HOLD_SECONDS = 30.0
MAX_SEQUENCE_STEPS = 25
MAX_SEQUENCE_RUNTIME_SECONDS = 120.0
MAX_CHORD_KEYS = 8
MAX_PERSISTENT_LEASES = 128
MAX_DRAG_STEPS = 240
MAX_PARALLEL_ACTIONS = 8
MAX_TEXT_CHARS = 1000
MAX_SCROLL_DELTA = 1200
MAX_RELATIVE_MOVE = 5000


class OperationCancelled(RuntimeError):
    """Raised when an emergency stop cancels an in-flight operation."""


@dataclass(slots=True)
class _LeaseState:
    """Owners and their independent watchdog deadlines for one physical input."""

    deadlines: dict[str, float] = field(default_factory=dict)


class InputController:
    """Manage synthetic input with bounded leases and automatic release.

    Each operation owns a lease. Overlapping holds of the same key therefore do
    not release one another prematurely. A public ``key_up`` is an explicit
    force-release and clears every lease for that physical key.
    """

    def __init__(
        self,
        backend: InputBackend | None = None,
        *,
        max_hold_seconds: float = MAX_HOLD_SECONDS,
        watchdog_interval: float = 0.05,
    ) -> None:
        if (
            isinstance(max_hold_seconds, bool)
            or not isinstance(max_hold_seconds, (int, float))
            or not math.isfinite(float(max_hold_seconds))
            or not 0.1 <= float(max_hold_seconds) <= MAX_HOLD_SECONDS
        ):
            raise ValueError(f"max_hold_seconds must be between 0.1 and {MAX_HOLD_SECONDS}.")
        if (
            isinstance(watchdog_interval, bool)
            or not isinstance(watchdog_interval, (int, float))
            or not math.isfinite(float(watchdog_interval))
            or not 0.01 <= float(watchdog_interval) <= 1.0
        ):
            raise ValueError("watchdog_interval must be between 0.01 and 1.0 seconds.")

        self.backend = backend if backend is not None else WindowsInputBackend()
        self.max_hold_seconds = float(max_hold_seconds)
        self.watchdog_interval = float(watchdog_interval)
        self._lock = threading.RLock()
        self._held_keys: dict[str, _LeaseState] = {}
        self._held_buttons: dict[str, _LeaseState] = {}
        # Opaque, caller-held tokens for persistent MCP/Python leases.
        self._leases: dict[str, dict[str, list[str]]] = {}
        self._generation = 0
        self._closed = False
        self._paused = False
        self._watchdog_stop = threading.Event()
        self._watchdog = threading.Thread(
            target=self._watchdog_loop,
            name="aicb-input-watchdog",
            daemon=True,
        )
        self._watchdog.start()
        atexit.register(self.close)

    @staticmethod
    def _validate_duration(
        duration: float,
        *,
        allow_zero: bool = False,
        maximum: float = MAX_HOLD_SECONDS,
    ) -> float:
        if isinstance(duration, bool) or not isinstance(duration, (int, float)):
            raise ValueError("Duration must be a number of seconds.")
        value = float(duration)
        minimum = 0.0 if allow_zero else 0.05
        if not math.isfinite(value) or not minimum <= value <= maximum:
            raise ValueError(f"Duration must be between {minimum} and {maximum} seconds.")
        return value

    def _validate_hold_duration(self, duration: float) -> float:
        return self._validate_duration(duration, maximum=self.max_hold_seconds)

    @staticmethod
    def _normalize_button(button: str) -> str:
        if not isinstance(button, str):
            raise ValueError("Mouse button must be a string.")
        normalized = button.strip().lower()
        if normalized not in ALLOWED_MOUSE_BUTTONS:
            raise ValueError("Mouse button must be left, right, or middle.")
        return normalized

    def _screen_bounds(self) -> tuple[int, int, int, int]:
        bounds_method = getattr(self.backend, "screen_bounds", None)
        if callable(bounds_method):
            left, top, width, height = bounds_method()
        else:  # Backward compatibility for third-party backends built against 0.2.
            width, height = self.backend.screen_size()
            left, top = 0, 0
        if width <= 0 or height <= 0:
            raise RuntimeError("The input backend returned invalid screen bounds.")
        return int(left), int(top), int(width), int(height)

    def _validate_coordinates(self, x: int, y: int) -> tuple[int, int]:
        if (
            isinstance(x, bool)
            or isinstance(y, bool)
            or not isinstance(x, int)
            or not isinstance(y, int)
        ):
            raise ValueError("Mouse coordinates must be integers.")
        left, top, width, height = self._screen_bounds()
        if not (left <= x < left + width and top <= y < top + height):
            raise ValueError(
                "Coordinates must be inside the virtual desktop: "
                f"x={left}..{left + width - 1}, y={top}..{top + height - 1}."
            )
        return x, y

    @staticmethod
    def _validate_text(text: str) -> str:
        if not isinstance(text, str):
            raise ValueError("text must be a string.")
        if len(text) > MAX_TEXT_CHARS:
            raise ValueError(f"Text is limited to {MAX_TEXT_CHARS} characters per call.")
        if "\x00" in text:
            raise ValueError("Text cannot contain a NUL character.")
        if any(ord(char) < 32 and char not in "\n\r\t" for char in text):
            raise ValueError("Text contains an unsupported control character.")
        try:
            text.encode("utf-16-le")
        except UnicodeEncodeError as exc:
            raise ValueError("Text contains invalid Unicode surrogate data.") from exc
        return text

    @staticmethod
    def _validate_relative_move(dx: int, dy: int) -> tuple[int, int]:
        for name, value in (("dx", dx), ("dy", dy)):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{name} must be an integer.")
            if not -MAX_RELATIVE_MOVE <= value <= MAX_RELATIVE_MOVE:
                raise ValueError(
                    f"{name} must be between {-MAX_RELATIVE_MOVE} and {MAX_RELATIVE_MOVE}."
                )
        return dx, dy

    @staticmethod
    def _validate_keys(keys: Sequence[str]) -> list[str]:
        if isinstance(keys, str | bytes) or not isinstance(keys, Sequence) or not keys:
            raise ValueError("keys must be a non-empty list of key names.")
        if len(keys) > MAX_CHORD_KEYS:
            raise ValueError(f"A chord can contain at most {MAX_CHORD_KEYS} keys.")
        return list(dict.fromkeys(normalize_key(key).name for key in keys))

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("The input controller is closed.")

    def _prune_leases_locked(self) -> None:
        active_owners = {
            owner
            for state in (*self._held_keys.values(), *self._held_buttons.values())
            for owner in state.deadlines
        }
        for lease_id in list(self._leases):
            if f"lease:{lease_id}" not in active_owners:
                self._leases.pop(lease_id, None)

    def _check_generation_locked(self, expected_generation: int | None) -> None:
        if expected_generation is not None and expected_generation != self._generation:
            raise OperationCancelled("Operation cancelled by emergency_stop.")
        if self._paused:
            raise OperationCancelled("Input is paused; a local operator must resume it.")

    def _capture_generation(self, expected_generation: int | None = None) -> int:
        with self._lock:
            self._ensure_open()
            generation = self._generation if expected_generation is None else expected_generation
            self._check_generation_locked(generation)
            return generation

    def _acquire_key_locked(self, key: str, owner: str, deadline: float) -> None:
        state = self._held_keys.get(key)
        if state is not None:
            now = time.monotonic()
            expired = [name for name, end in state.deadlines.items() if end <= now]
            for name in expired:
                state.deadlines.pop(name, None)
            if not state.deadlines:
                # Do not discard an expired lease until the physical key-up succeeds.
                # Otherwise a new key-down can overwrite the only record of a stuck key.
                try:
                    self.backend.key_up(key)
                except Exception:
                    state.deadlines["__release_retry__"] = time.monotonic()
                    raise
                self._held_keys.pop(key, None)
                state = None
        if state is None:
            self.backend.key_down(key)
            state = _LeaseState()
            self._held_keys[key] = state
        state.deadlines[owner] = deadline

    def _acquire_button_locked(self, button: str, owner: str, deadline: float) -> None:
        state = self._held_buttons.get(button)
        if state is not None:
            now = time.monotonic()
            expired = [name for name, end in state.deadlines.items() if end <= now]
            for name in expired:
                state.deadlines.pop(name, None)
            if not state.deadlines:
                try:
                    self.backend.mouse_up(button)
                except Exception:
                    state.deadlines["__release_retry__"] = time.monotonic()
                    raise
                self._held_buttons.pop(button, None)
                state = None
        if state is None:
            self.backend.mouse_down(button)
            state = _LeaseState()
            self._held_buttons[button] = state
        state.deadlines[owner] = deadline

    def _release_key_owner_locked(self, key: str, owner: str) -> bool:
        state = self._held_keys.get(key)
        if state is None or owner not in state.deadlines:
            return False
        state.deadlines.pop(owner)
        if not state.deadlines:
            try:
                self.backend.key_up(key)
            except Exception:
                state.deadlines[owner] = time.monotonic()
                raise
            self._held_keys.pop(key, None)
        return True

    def _release_button_owner_locked(self, button: str, owner: str) -> bool:
        state = self._held_buttons.get(button)
        if state is None or owner not in state.deadlines:
            return False
        state.deadlines.pop(owner)
        if not state.deadlines:
            try:
                self.backend.mouse_up(button)
            except Exception:
                state.deadlines[owner] = time.monotonic()
                raise
            self._held_buttons.pop(button, None)
        return True

    def _force_release_key_locked(self, key: str) -> bool:
        state = self._held_keys.get(key)
        if state is None:
            return False
        try:
            self.backend.key_up(key)
        except Exception:
            retry_at = time.monotonic()
            if not state.deadlines:
                state.deadlines["__release_retry__"] = retry_at
            else:
                for owner in state.deadlines:
                    state.deadlines[owner] = retry_at
            raise
        self._held_keys.pop(key, None)
        return True

    def _force_release_button_locked(self, button: str) -> bool:
        state = self._held_buttons.get(button)
        if state is None:
            return False
        try:
            self.backend.mouse_up(button)
        except Exception:
            retry_at = time.monotonic()
            if not state.deadlines:
                state.deadlines["__release_retry__"] = retry_at
            else:
                for owner in state.deadlines:
                    state.deadlines[owner] = retry_at
            raise
        self._held_buttons.pop(button, None)
        return True

    def _press_key(
        self,
        key: str,
        *,
        owner: str = "manual",
        expected_generation: int | None = None,
    ) -> dict[str, Any]:
        generation = self._capture_generation(expected_generation)
        normalized = normalize_key(key).name
        with self._lock:
            self._ensure_open()
            self._check_generation_locked(generation)
            self._acquire_key_locked(
                normalized, owner, time.monotonic() + self.max_hold_seconds
            )
        return {
            "ok": True,
            "key": normalized,
            "state": "down",
            "auto_release_in": self.max_hold_seconds,
        }

    def key_down(self, key: str) -> dict[str, Any]:
        """Acquire the caller's persistent (watchdog-bounded) key lease."""
        return self._press_key(key)

    def key_up(self, key: str) -> dict[str, Any]:
        """Force-release a key, clearing all active leases for that key."""
        normalized = normalize_key(key).name
        with self._lock:
            self._ensure_open()
            released = self._force_release_key_locked(normalized)
            self._prune_leases_locked()
        return {"ok": True, "key": normalized, "state": "up", "was_held": released}

    def _check_persistent_lease_limit_locked(self) -> None:
        if len(self._leases) >= MAX_PERSISTENT_LEASES:
            raise RuntimeError("Too many persistent input leases; release an existing lease first.")

    def acquire_keys(self, keys: Sequence[str]) -> dict[str, Any]:
        """Acquire a persistent key lease and return its opaque release token."""
        generation = self._capture_generation()
        normalized = self._validate_keys(keys)
        lease_id = secrets.token_urlsafe(24)
        owner = f"lease:{lease_id}"
        acquired: list[str] = []
        with self._lock:
            self._ensure_open()
            self._check_generation_locked(generation)
            self._check_persistent_lease_limit_locked()
            deadline = time.monotonic() + self.max_hold_seconds
            try:
                for key in normalized:
                    self._acquire_key_locked(key, owner, deadline)
                    acquired.append(key)
            except Exception:
                for key in reversed(acquired):
                    try:
                        self._release_key_owner_locked(key, owner)
                    except Exception:
                        logger.exception("Failed to roll back acquired key %s", key)
                raise
            self._leases[lease_id] = {"keys": acquired, "buttons": []}
        return {
            "ok": True,
            "lease_id": lease_id,
            "keys": normalized,
            "auto_release_in": self.max_hold_seconds,
        }

    def acquire_mouse(self, button: str = "left") -> dict[str, Any]:
        """Acquire a persistent mouse-button lease and return its release token."""
        generation = self._capture_generation()
        normalized = self._normalize_button(button)
        lease_id = secrets.token_urlsafe(24)
        owner = f"lease:{lease_id}"
        with self._lock:
            self._ensure_open()
            self._check_generation_locked(generation)
            self._check_persistent_lease_limit_locked()
            self._acquire_button_locked(
                normalized, owner, time.monotonic() + self.max_hold_seconds
            )
            self._leases[lease_id] = {"keys": [], "buttons": [normalized]}
        return {
            "ok": True,
            "lease_id": lease_id,
            "button": normalized,
            "auto_release_in": self.max_hold_seconds,
        }

    def release_lease(self, lease_id: str) -> dict[str, Any]:
        """Release only the keys/buttons owned by one previously issued lease token."""
        if not isinstance(lease_id, str) or not lease_id or len(lease_id) > 128:
            raise ValueError("lease_id must be a non-empty lease token.")
        owner = f"lease:{lease_id}"
        with self._lock:
            self._ensure_open()
            lease = self._leases.get(lease_id)
            if lease is None:
                return {"ok": True, "released": False, "lease_id": lease_id}
            remaining_keys: list[str] = []
            remaining_buttons: list[str] = []
            failures: list[str] = []
            for key in lease["keys"]:
                try:
                    self._release_key_owner_locked(key, owner)
                except Exception as exc:
                    remaining_keys.append(key)
                    failures.append(f"key:{key}:{type(exc).__name__}")
            for button in lease["buttons"]:
                try:
                    self._release_button_owner_locked(button, owner)
                except Exception as exc:
                    remaining_buttons.append(button)
                    failures.append(f"mouse:{button}:{type(exc).__name__}")
            if remaining_keys or remaining_buttons:
                self._leases[lease_id] = {"keys": remaining_keys, "buttons": remaining_buttons}
            else:
                self._leases.pop(lease_id, None)
            return {
                "ok": not failures,
                "released": not remaining_keys and not remaining_buttons,
                "lease_id": lease_id,
                "release_failures": failures,
            }

    def _wait_interruptibly(
        self,
        duration: float,
        generation: int,
        cancel_event: threading.Event | None = None,
    ) -> None:
        end = time.monotonic() + duration
        while True:
            with self._lock:
                if generation != self._generation:
                    raise OperationCancelled("Operation cancelled by emergency_stop.")
                self._ensure_open()
            if cancel_event is not None and cancel_event.is_set():
                raise OperationCancelled("Parallel action group cancelled after a peer failure.")
            remaining = end - time.monotonic()
            if remaining <= 0:
                return
            time.sleep(min(0.025, remaining))

    def hold_keys(self, keys: Sequence[str], duration: float) -> dict[str, Any]:
        """Hold a chord for a bounded duration without interfering with other leases."""
        return self._hold_keys(keys, duration)

    def _hold_keys(
        self,
        keys: Sequence[str],
        duration: float,
        *,
        expected_generation: int | None = None,
        cancel_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        generation = self._capture_generation(expected_generation)
        seconds = self._validate_hold_duration(duration)
        normalized = self._validate_keys(keys)
        if cancel_event is not None and cancel_event.is_set():
            raise OperationCancelled(
                "Parallel action group was cancelled before this action started."
            )
        owner = f"hold:{uuid4().hex}"
        pressed: list[str] = []
        with self._lock:
            self._ensure_open()
            self._check_generation_locked(generation)
            if cancel_event is not None and cancel_event.is_set():
                raise OperationCancelled(
                    "Parallel action group was cancelled before this action started."
                )
            try:
                deadline = time.monotonic() + self.max_hold_seconds
                for key in normalized:
                    self._acquire_key_locked(key, owner, deadline)
                    pressed.append(key)
            except Exception:
                for key in reversed(pressed):
                    try:
                        self._release_key_owner_locked(key, owner)
                    except Exception:
                        logger.exception("Failed to roll back partially acquired key %s", key)
                raise

        completed = False
        try:
            self._wait_interruptibly(seconds, generation, cancel_event)
            completed = True
        finally:
            with self._lock:
                for key in reversed(pressed):
                    try:
                        self._release_key_owner_locked(key, owner)
                    except Exception:
                        logger.exception("Failed to release held key %s; watchdog will retry", key)
        return {"ok": True, "keys": normalized, "duration": seconds, "completed": completed}

    def hold_key(self, key: str, duration: float) -> dict[str, Any]:
        return self.hold_keys([key], duration)

    def tap_key(self, key: str, duration: float = 0.08) -> dict[str, Any]:
        return self.hold_key(key, duration)

    def _press_mouse(
        self,
        button: str = "left",
        *,
        owner: str = "manual",
        expected_generation: int | None = None,
    ) -> dict[str, Any]:
        generation = self._capture_generation(expected_generation)
        normalized = self._normalize_button(button)
        with self._lock:
            self._ensure_open()
            self._check_generation_locked(generation)
            self._acquire_button_locked(
                normalized, owner, time.monotonic() + self.max_hold_seconds
            )
        return {
            "ok": True,
            "button": normalized,
            "state": "down",
            "auto_release_in": self.max_hold_seconds,
        }

    def mouse_down(self, button: str = "left") -> dict[str, Any]:
        return self._press_mouse(button)

    def mouse_up(self, button: str = "left") -> dict[str, Any]:
        normalized = self._normalize_button(button)
        with self._lock:
            self._ensure_open()
            released = self._force_release_button_locked(normalized)
            self._prune_leases_locked()
        return {"ok": True, "button": normalized, "state": "up", "was_held": released}

    def _hold_mouse(
        self,
        button: str = "left",
        duration: float = 0.1,
        *,
        expected_generation: int | None = None,
        cancel_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        generation = self._capture_generation(expected_generation)
        normalized = self._normalize_button(button)
        seconds = self._validate_hold_duration(duration)
        if cancel_event is not None and cancel_event.is_set():
            raise OperationCancelled(
                "Parallel action group was cancelled before this action started."
            )
        owner = f"hold-mouse:{uuid4().hex}"
        with self._lock:
            self._ensure_open()
            self._check_generation_locked(generation)
            if cancel_event is not None and cancel_event.is_set():
                raise OperationCancelled(
                    "Parallel action group was cancelled before this action started."
                )
            self._acquire_button_locked(
                normalized, owner, time.monotonic() + self.max_hold_seconds
            )
        try:
            self._wait_interruptibly(seconds, generation, cancel_event)
        finally:
            with self._lock:
                try:
                    self._release_button_owner_locked(normalized, owner)
                except Exception:
                    logger.exception("Failed to release held mouse button; watchdog will retry")
        return {"ok": True, "button": normalized, "duration": seconds, "completed": True}

    def _move_mouse(
        self,
        x: int,
        y: int,
        *,
        expected_generation: int | None = None,
    ) -> dict[str, Any]:
        generation = self._capture_generation(expected_generation)
        x, y = self._validate_coordinates(x, y)
        with self._lock:
            self._ensure_open()
            self._check_generation_locked(generation)
            self.backend.move_mouse(x, y)
        return {"ok": True, "x": x, "y": y}

    def move_mouse(self, x: int, y: int) -> dict[str, Any]:
        return self._move_mouse(x, y)

    def get_cursor_position(self) -> dict[str, Any]:
        """Return the current cursor coordinates reported by the active backend."""
        with self._lock:
            self._ensure_open()
            get_position = getattr(self.backend, "get_cursor_position", None)
            if not callable(get_position):
                raise RuntimeError(
                    "The configured backend does not support cursor-position queries."
                )
            x, y = get_position()
        return {
            "ok": True,
            "x": int(x),
            "y": int(y),
            "coordinate_space": "virtual_desktop_pixels",
        }

    def move_mouse_relative(
        self, dx: int, dy: int, *, expected_generation: int | None = None
    ) -> dict[str, Any]:
        """Move by a bounded relative delta within the virtual desktop."""
        generation = self._capture_generation(expected_generation)
        dx, dy = self._validate_relative_move(dx, dy)
        with self._lock:
            self._ensure_open()
            self._check_generation_locked(generation)
            get_position = getattr(self.backend, "get_cursor_position", None)
            if not callable(get_position):
                raise RuntimeError(
                    "The configured backend does not support relative pointer movement."
                )
            current_x, current_y = get_position()
            target_x, target_y = self._validate_coordinates(current_x + dx, current_y + dy)
            relative_move = getattr(self.backend, "move_mouse_relative", None)
            if callable(relative_move):
                relative_move(dx, dy)
            else:
                self.backend.move_mouse(target_x, target_y)
        return {"ok": True, "x": target_x, "y": target_y, "dx": dx, "dy": dy}

    @staticmethod
    def _validate_scroll_delta(delta_y: int, delta_x: int) -> tuple[int, int]:
        for name, value in (("delta_y", delta_y), ("delta_x", delta_x)):
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{name} must be an integer.")
            if abs(value) > MAX_SCROLL_DELTA:
                raise ValueError(f"{name} must be within +/-{MAX_SCROLL_DELTA}.")
        if delta_y == 0 and delta_x == 0:
            raise ValueError("At least one scroll delta must be non-zero.")
        return delta_y, delta_x

    def scroll_mouse(
        self,
        delta_y: int = 0,
        delta_x: int = 0,
        *,
        expected_generation: int | None = None,
    ) -> dict[str, Any]:
        """Scroll vertically and/or horizontally using bounded wheel deltas."""
        generation = self._capture_generation(expected_generation)
        delta_y, delta_x = self._validate_scroll_delta(delta_y, delta_x)
        with self._lock:
            self._ensure_open()
            self._check_generation_locked(generation)
            self.backend.scroll_mouse(delta_y, delta_x)
        return {"ok": True, "delta_y": delta_y, "delta_x": delta_x}

    def type_text(
        self, text: str, *, expected_generation: int | None = None
    ) -> dict[str, Any]:
        """Type bounded Unicode text without logging its contents."""
        generation = self._capture_generation(expected_generation)
        text = self._validate_text(text)
        if not text:
            raise ValueError("text must not be empty.")

        with self._lock:
            self._ensure_open()
            self._check_generation_locked(generation)
            held_modifiers = {
                "CTRL", "CONTROL", "LCTRL", "RCTRL", "ALT", "LALT", "RALT",
                "WIN", "META", "LWIN", "RWIN", "SHIFT", "LSHIFT", "RSHIFT",
            }
            active_modifiers = held_modifiers.intersection(self._held_keys)
            if active_modifiers:
                raise RuntimeError(
                    "Cannot type text while modifier keys are held: "
                    + ", ".join(sorted(active_modifiers))
                )
            type_text = getattr(self.backend, "type_text", None)
            if not callable(type_text):  # Compatibility with early 0.2 custom backends.
                type_text = getattr(self.backend, "unicode_text", None)
            if not callable(type_text):
                raise RuntimeError("The configured backend does not support Unicode text input.")
            type_text(text)
        # Intentionally do not return or log the text itself; callers can see its length.
        return {"ok": True, "characters": len(text), "encoding": "UTF-16 Unicode input"}

    def press_hotkey(self, keys: Sequence[str], duration: float = 0.08) -> dict[str, Any]:
        """Press a bounded key chord together, then release all keys it owns."""
        return self.hold_keys(keys, duration)

    def click_mouse(self, button: str = "left", duration: float = 0.08) -> dict[str, Any]:
        return self._click_mouse(button, duration)

    def _click_mouse(
        self,
        button: str = "left",
        duration: float = 0.08,
        *,
        expected_generation: int | None = None,
    ) -> dict[str, Any]:
        generation = self._capture_generation(expected_generation)
        normalized = self._normalize_button(button)
        seconds = self._validate_hold_duration(duration)
        owner = f"click:{uuid4().hex}"
        with self._lock:
            self._ensure_open()
            self._check_generation_locked(generation)
            self._acquire_button_locked(
                normalized, owner, time.monotonic() + self.max_hold_seconds
            )
        try:
            self._wait_interruptibly(seconds, generation)
        finally:
            with self._lock:
                try:
                    self._release_button_owner_locked(normalized, owner)
                except Exception:
                    logger.exception("Failed to release clicked button; watchdog will retry")
        return {"ok": True, "button": normalized, "duration": seconds}

    def drag_mouse(
        self,
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        duration: float = 1.0,
        button: str = "left",
    ) -> dict[str, Any]:
        return self._drag_mouse(x1, y1, x2, y2, duration, button)

    def _drag_mouse(
        self,
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        duration: float = 1.0,
        button: str = "left",
        *,
        expected_generation: int | None = None,
        cancel_event: threading.Event | None = None,
    ) -> dict[str, Any]:
        generation = self._capture_generation(expected_generation)
        seconds = self._validate_hold_duration(duration)
        normalized = self._normalize_button(button)
        x1, y1 = self._validate_coordinates(x1, y1)
        x2, y2 = self._validate_coordinates(x2, y2)
        if cancel_event is not None and cancel_event.is_set():
            raise OperationCancelled(
                "Parallel action group was cancelled before this action started."
            )
        owner = f"drag:{uuid4().hex}"
        with self._lock:
            self._ensure_open()
            self._check_generation_locked(generation)
            if cancel_event is not None and cancel_event.is_set():
                raise OperationCancelled(
                    "Parallel action group was cancelled before this action started."
                )
            self.backend.move_mouse(x1, y1)
            self._acquire_button_locked(
                normalized, owner, time.monotonic() + self.max_hold_seconds
            )

        try:
            steps = max(2, min(MAX_DRAG_STEPS, int(seconds / 0.01)))
            for index in range(1, steps + 1):
                ratio = index / steps
                x = round(x1 + (x2 - x1) * ratio)
                y = round(y1 + (y2 - y1) * ratio)
                self._move_mouse(x, y, expected_generation=generation)
                self._wait_interruptibly(seconds / steps, generation, cancel_event)
        finally:
            with self._lock:
                try:
                    self._release_button_owner_locked(normalized, owner)
                except Exception:
                    logger.exception("Failed to release dragged button; watchdog will retry")
        return {"ok": True, "from": [x1, y1], "to": [x2, y2], "button": normalized}

    def _validate_parallel_actions(
        self, actions: Sequence[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        if isinstance(actions, str | bytes) or not isinstance(actions, Sequence) or not actions:
            raise ValueError("actions must be a non-empty list.")
        if len(actions) > MAX_PARALLEL_ACTIONS:
            raise ValueError(
                f"A parallel group can contain at most {MAX_PARALLEL_ACTIONS} actions."
            )

        normalized: list[dict[str, Any]] = []
        mouse_actions = 0
        for index, raw in enumerate(actions, start=1):
            if not isinstance(raw, dict):
                raise ValueError(f"Parallel action {index} must be an object.")
            action = raw.get("action")
            if action == "hold_keys":
                if set(raw) != {"action", "keys", "duration"}:
                    raise ValueError(
                        f"Parallel action {index} requires only action, keys, duration."
                    )
                item = {
                    "action": action,
                    "keys": self._validate_keys(raw["keys"]),
                    "duration": self._validate_hold_duration(raw["duration"]),
                }
            elif action == "hold_mouse":
                if set(raw) - {"action", "button", "duration"} or "duration" not in raw:
                    raise ValueError(
                        f"Parallel action {index} requires action and duration; button is optional."
                    )
                item = {
                    "action": action,
                    "button": self._normalize_button(raw.get("button", "left")),
                    "duration": self._validate_hold_duration(raw["duration"]),
                }
                mouse_actions += 1
            elif action == "drag_mouse":
                if set(raw) - {"action", "x1", "y1", "x2", "y2", "duration", "button"}:
                    raise ValueError(f"Parallel action {index} contains unsupported fields.")
                required = {"action", "x1", "y1", "x2", "y2", "duration"}
                if not required.issubset(raw):
                    raise ValueError(f"Parallel action {index} is missing required drag fields.")
                x1, y1 = self._validate_coordinates(raw["x1"], raw["y1"])
                x2, y2 = self._validate_coordinates(raw["x2"], raw["y2"])
                item = {
                    "action": action,
                    "x1": x1,
                    "y1": y1,
                    "x2": x2,
                    "y2": y2,
                    "duration": self._validate_hold_duration(raw["duration"]),
                    "button": self._normalize_button(raw.get("button", "left")),
                }
                mouse_actions += 1
            else:
                raise ValueError(
                    f"Parallel action {index} is unsupported. "
                    "Use hold_keys, hold_mouse, or drag_mouse."
                )
            normalized.append(item)

        if mouse_actions > 1:
            raise ValueError("A parallel group can contain at most one mouse action.")
        return normalized

    def run_parallel(self, actions: Sequence[dict[str, Any]]) -> dict[str, Any]:
        """Run bounded keyboard holds alongside at most one mouse hold/drag action."""
        generation = self._capture_generation()
        normalized = self._validate_parallel_actions(actions)
        cancel_event = threading.Event()
        results: list[dict[str, Any] | None] = [None] * len(normalized)
        errors: list[Exception] = []

        def execute(item: dict[str, Any]) -> dict[str, Any]:
            action = item["action"]
            if action == "hold_keys":
                return self._hold_keys(
                    item["keys"],
                    item["duration"],
                    expected_generation=generation,
                    cancel_event=cancel_event,
                )
            if action == "hold_mouse":
                return self._hold_mouse(
                    item["button"],
                    item["duration"],
                    expected_generation=generation,
                    cancel_event=cancel_event,
                )
            return self._drag_mouse(
                item["x1"],
                item["y1"],
                item["x2"],
                item["y2"],
                item["duration"],
                item["button"],
                expected_generation=generation,
                cancel_event=cancel_event,
            )

        with ThreadPoolExecutor(
            max_workers=len(normalized), thread_name_prefix="aicb-parallel"
        ) as executor:
            futures = [executor.submit(execute, item) for item in normalized]
            done, _ = wait(futures, return_when=FIRST_EXCEPTION)
            if any(future.exception() is not None for future in done):
                cancel_event.set()
            for index, future in enumerate(futures):
                try:
                    results[index] = future.result()
                except Exception as exc:
                    errors.append(exc)
                    cancel_event.set()
                except BaseException:
                    cancel_event.set()
                    raise

        if errors:
            first = errors[0]
            raise RuntimeError(
                f"Parallel action group aborted: {type(first).__name__}: {first}"
            ) from first
        return {
            "ok": True,
            "actions_completed": len(results),
            "results": [dict(result or {}) for result in results],
        }

    def _validate_sequence(self, steps: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        if isinstance(steps, str | bytes) or not isinstance(steps, Sequence) or not steps:
            raise ValueError("steps must be a non-empty list.")
        if len(steps) > MAX_SEQUENCE_STEPS:
            raise ValueError(f"A sequence can contain at most {MAX_SEQUENCE_STEPS} steps.")

        schemas: dict[str, tuple[set[str], set[str]]] = {
            "key_down": ({"action", "key"}, {"action", "key"}),
            "key_up": ({"action", "key"}, {"action", "key"}),
            "mouse_down": ({"action", "button"}, {"action"}),
            "mouse_up": ({"action", "button"}, {"action"}),
            "tap_key": ({"action", "key", "duration"}, {"action", "key"}),
            "hold_keys": ({"action", "keys", "duration"}, {"action", "keys", "duration"}),
            "hotkey": ({"action", "keys", "duration"}, {"action", "keys"}),
            "type_text": ({"action", "text"}, {"action", "text"}),
            "scroll_mouse": (
                {"action", "delta_y", "delta_x"},
                {"action"},
            ),
            "move_mouse": ({"action", "x", "y"}, {"action", "x", "y"}),
            "move_mouse_relative": (
                {"action", "dx", "dy"},
                {"action", "dx", "dy"},
            ),
            "click_mouse": ({"action", "button", "duration"}, {"action"}),
            "drag_mouse": (
                {"action", "x1", "y1", "x2", "y2", "duration", "button"},
                {"action", "x1", "y1", "x2", "y2"},
            ),
            "wait": ({"action", "duration"}, {"action"}),
        }

        normalized_steps: list[dict[str, Any]] = []
        estimated_runtime = 0.0
        simulated_cursor: tuple[int, int] | None = None
        for index, raw_step in enumerate(steps, start=1):
            if not isinstance(raw_step, dict):
                raise ValueError(f"Step {index} must be an object.")
            action = raw_step.get("action")
            if not isinstance(action, str) or action not in schemas:
                raise ValueError(f"Unsupported action in step {index}.")
            allowed, required = schemas[action]
            if any(not isinstance(field, str) for field in raw_step):
                raise ValueError(f"Step {index} field names must be strings.")
            keys_present = set(raw_step)
            missing = required - keys_present
            extra = keys_present - allowed
            if missing:
                missing_fields = ", ".join(sorted(missing))
                raise ValueError(f"Step {index} ({action}) is missing: {missing_fields}.")
            if extra:
                raise ValueError(f"Step {index} ({action}) has unsupported fields.")

            step: dict[str, Any] = {"action": action}
            if action in {"key_down", "key_up", "tap_key"}:
                step["key"] = normalize_key(raw_step["key"]).name
            elif action in {"hold_keys", "hotkey"}:
                step["keys"] = self._validate_keys(raw_step["keys"])
            elif action == "type_text":
                text = self._validate_text(raw_step["text"])
                if not text:
                    raise ValueError(f"Step {index} text must be a non-empty string.")
                step["text"] = text
                estimated_runtime += min(30.0, max(0.05, len(text) * 0.02))
            elif action == "scroll_mouse":
                delta_y, delta_x = self._validate_scroll_delta(
                    raw_step.get("delta_y", 0), raw_step.get("delta_x", 0)
                )
                step["delta_y"] = delta_y
                step["delta_x"] = delta_x
            if action in {"mouse_down", "mouse_up", "click_mouse", "drag_mouse"}:
                step["button"] = self._normalize_button(raw_step.get("button", "left"))
            if action == "move_mouse":
                step["x"], step["y"] = self._validate_coordinates(raw_step["x"], raw_step["y"])
                simulated_cursor = (step["x"], step["y"])
            if action == "move_mouse_relative":
                step["dx"], step["dy"] = self._validate_relative_move(
                    raw_step["dx"], raw_step["dy"]
                )
                if simulated_cursor is None:
                    get_position = getattr(self.backend, "get_cursor_position", None)
                    if not callable(get_position):
                        raise ValueError(
                            "Relative movement in a sequence requires cursor-position support."
                        )
                    simulated_cursor = self._validate_coordinates(*get_position())
                simulated_cursor = self._validate_coordinates(
                    simulated_cursor[0] + step["dx"],
                    simulated_cursor[1] + step["dy"],
                )
            if action == "drag_mouse":
                step["x1"], step["y1"] = self._validate_coordinates(raw_step["x1"], raw_step["y1"])
                step["x2"], step["y2"] = self._validate_coordinates(raw_step["x2"], raw_step["y2"])
                simulated_cursor = (step["x2"], step["y2"])

            if action in {"tap_key", "hold_keys", "hotkey", "click_mouse", "drag_mouse"}:
                default_duration = 0.08 if action in {"tap_key", "hotkey", "click_mouse"} else 1.0
                duration = self._validate_hold_duration(raw_step.get("duration", default_duration))
                step["duration"] = duration
                estimated_runtime += duration
            elif action == "wait":
                duration = self._validate_duration(
                    raw_step.get("duration", 0.0), allow_zero=True
                )
                step["duration"] = duration
                estimated_runtime += duration
            if action in {"mouse_down", "mouse_up", "click_mouse", "drag_mouse"}:
                step.setdefault("button", "left")
            normalized_steps.append(step)

        if estimated_runtime > MAX_SEQUENCE_RUNTIME_SECONDS:
            raise ValueError(
                "The estimated sequence runtime exceeds "
                f"{MAX_SEQUENCE_RUNTIME_SECONDS:g} seconds."
            )
        return normalized_steps

    def preview_sequence(self, steps: Sequence[dict[str, Any]]) -> dict[str, Any]:
        """Validate without injecting input; omit text contents and key names from the report."""
        with self._lock:
            self._ensure_open()
            normalized = self._validate_sequence(steps)
            summary = []
            estimate = 0.0
            for step in normalized:
                item: dict[str, Any] = {"action": step["action"]}
                if "duration" in step:
                    item["duration"] = step["duration"]
                    estimate += step["duration"]
                if "text" in step:
                    item["character_count"] = len(step["text"])
                    estimate += min(30.0, max(0.05, len(step["text"]) * 0.02))
                if "keys" in step:
                    item["key_count"] = len(step["keys"])
                summary.append(item)
            return {"ok": True, "steps": summary, "step_count": len(summary),
                    "estimated_seconds": round(estimate, 3), "paused": self._paused,
                    "note": "Validation is not authorization; desktop state can change."}

    def run_sequence(self, steps: Sequence[dict[str, Any]]) -> dict[str, Any]:
        """Validate and execute a bounded sequence, cleaning up only its own leases."""
        generation = self._capture_generation()
        normalized_steps = self._validate_sequence(steps)
        owner = f"sequence:{uuid4().hex}"
        with self._lock:
            self._ensure_open()
            self._check_generation_locked(generation)

        results: list[dict[str, Any]] = []
        acquired_keys: set[str] = set()
        acquired_buttons: set[str] = set()
        try:
            for index, step in enumerate(normalized_steps, start=1):
                with self._lock:
                    self._check_generation_locked(generation)
                action = step["action"]
                if action == "key_down":
                    result = self._press_key(
                        step["key"], owner=owner, expected_generation=generation
                    )
                    acquired_keys.add(step["key"])
                elif action == "key_up":
                    with self._lock:
                        self._ensure_open()
                        self._check_generation_locked(generation)
                        released = self._release_key_owner_locked(step["key"], owner)
                    result = {"ok": True, "key": step["key"], "state": "up", "was_held": released}
                elif action == "mouse_down":
                    result = self._press_mouse(
                        step["button"], owner=owner, expected_generation=generation
                    )
                    acquired_buttons.add(step["button"])
                elif action == "mouse_up":
                    with self._lock:
                        self._ensure_open()
                        self._check_generation_locked(generation)
                        released = self._release_button_owner_locked(step["button"], owner)
                    result = {
                        "ok": True,
                        "button": step["button"],
                        "state": "up",
                        "was_held": released,
                    }
                elif action == "tap_key":
                    result = self._hold_keys(
                        [step["key"]], step["duration"], expected_generation=generation
                    )
                elif action in {"hold_keys", "hotkey"}:
                    result = self._hold_keys(
                        step["keys"], step["duration"], expected_generation=generation
                    )
                elif action == "type_text":
                    result = self.type_text(step["text"], expected_generation=generation)
                elif action == "scroll_mouse":
                    result = self.scroll_mouse(
                        step["delta_y"], step["delta_x"], expected_generation=generation
                    )
                elif action == "move_mouse":
                    result = self._move_mouse(
                        step["x"], step["y"], expected_generation=generation
                    )
                elif action == "move_mouse_relative":
                    result = self.move_mouse_relative(
                        step["dx"], step["dy"], expected_generation=generation
                    )
                elif action == "click_mouse":
                    result = self._click_mouse(
                        step["button"], step["duration"], expected_generation=generation
                    )
                elif action == "drag_mouse":
                    result = self._drag_mouse(
                        step["x1"],
                        step["y1"],
                        step["x2"],
                        step["y2"],
                        step["duration"],
                        step["button"],
                        expected_generation=generation,
                    )
                elif action == "wait":
                    self._wait_interruptibly(step["duration"], generation)
                    result = {"ok": True, "duration": step["duration"]}
                else:  # pragma: no cover - the validator makes this unreachable
                    raise AssertionError(f"Unhandled validated action: {action}")
                results.append({"step": index, **result})
        finally:
            with self._lock:
                for key in acquired_keys:
                    try:
                        self._release_key_owner_locked(key, owner)
                    except Exception:
                        logger.exception(
                            "Failed to clean up sequence key %s; watchdog will retry", key
                        )
                for button in acquired_buttons:
                    try:
                        self._release_button_owner_locked(button, owner)
                    except Exception:
                        logger.exception(
                            "Failed to clean up sequence button %s; watchdog will retry", button
                        )

        return {"ok": True, "steps_completed": len(results), "results": results}

    def get_status(self) -> dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            return {
                "ok": True,
                "closed": self._closed,
                "paused": self._paused,
                "platform_backend": type(self.backend).__name__,
                "held_keys": [
                    {
                        "key": key,
                        "lease_count": len(state.deadlines),
                        "auto_release_in": max(0.0, round(min(state.deadlines.values()) - now, 2)),
                    }
                    for key, state in self._held_keys.items()
                ],
                "managed_leases": len(self._leases),
                "held_mouse_buttons": [
                    {
                        "button": button,
                        "lease_count": len(state.deadlines),
                        "auto_release_in": max(0.0, round(min(state.deadlines.values()) - now, 2)),
                    }
                    for button, state in self._held_buttons.items()
                ],
                "max_hold_seconds": self.max_hold_seconds,
                "max_sequence_steps": MAX_SEQUENCE_STEPS,
                "max_sequence_runtime_seconds": MAX_SEQUENCE_RUNTIME_SECONDS,
                "max_chord_keys": MAX_CHORD_KEYS,
                "max_persistent_leases": MAX_PERSISTENT_LEASES,
                "max_text_chars": MAX_TEXT_CHARS,
                "max_scroll_delta": MAX_SCROLL_DELTA,
                "max_parallel_actions": MAX_PARALLEL_ACTIONS,
            }

    def get_capabilities(self) -> dict[str, Any]:
        """Describe the safe input surface exposed by this controller."""
        left, top, width, height = self._screen_bounds()
        return {
            "ok": True,
            "backend": type(self.backend).__name__,
            "platform": (
                "windows"
                if isinstance(self.backend, WindowsInputBackend)
                else "recording"
                if type(self.backend).__name__ == "RecordingBackend"
                else "custom"
            ),
            "screen": {
                "left": left,
                "top": top,
                "width": width,
                "height": height,
                "coordinate_space": "virtual_desktop_pixels",
            },
            "supported_keys": list(supported_keys()),
            "supported_mouse_buttons": sorted(ALLOWED_MOUSE_BUTTONS),
            "limits": {
                "max_hold_seconds": self.max_hold_seconds,
                "max_chord_keys": MAX_CHORD_KEYS,
                "max_persistent_leases": MAX_PERSISTENT_LEASES,
                "max_sequence_steps": MAX_SEQUENCE_STEPS,
                "max_sequence_runtime_seconds": MAX_SEQUENCE_RUNTIME_SECONDS,
                "max_text_chars": MAX_TEXT_CHARS,
                "max_scroll_delta": MAX_SCROLL_DELTA,
                "max_parallel_actions": MAX_PARALLEL_ACTIONS,
                "max_relative_mouse_delta": MAX_RELATIVE_MOVE,
            },
            "features": [
                "unicode_text_input",
                "vertical_and_horizontal_scroll",
                "relative_mouse_movement",
                "hotkey_chords",
                "tokenized_persistent_leases",
                "parallel_action_groups",
                "virtual_desktop_coordinates",
                "sequence_preview",
            ],
            "safety": [
                "watchdog_auto_release",
                "emergency_stop",
                "latched_input_pause",
                "per_operation_input_leases",
                "allow_list_only_actions",
                "opaque_persistent_lease_tokens",
                "bounded_unicode_text_injection",
                "virtual_desktop_coordinate_validation",
            ],
        }

    def pause_input(self) -> dict[str, Any]:
        """Latch input off and release tracked inputs. Safe to call more than once."""
        with self._lock:
            self._ensure_open()
            self._paused = True
            result = self.emergency_stop()
            return {**result, "paused": True}

    def resume_input(self) -> dict[str, Any]:
        """Local operator only: re-arm once all tracked inputs are released."""
        with self._lock:
            self._ensure_open()
            if self._held_keys or self._held_buttons:
                raise RuntimeError("Cannot resume while tracked inputs remain held.")
            if self._paused:
                self._generation += 1
                self._paused = False
            return {"ok": True, "paused": False}

    def emergency_stop(self) -> dict[str, Any]:
        """Cancel in-flight operations and force-release all tracked inputs."""
        with self._lock:
            self._generation += 1
            released_keys: list[str] = []
            released_buttons: list[str] = []
            failed_keys: list[str] = []
            failed_buttons: list[str] = []
            for key in list(self._held_keys):
                try:
                    if self._force_release_key_locked(key):
                        released_keys.append(key)
                except Exception:
                    logger.exception(
                        "Emergency stop could not release key %s; watchdog will retry", key
                    )
                    failed_keys.append(key)
            for button in list(self._held_buttons):
                try:
                    if self._force_release_button_locked(button):
                        released_buttons.append(button)
                except Exception:
                    logger.exception(
                        "Emergency stop could not release mouse button %s; watchdog will retry",
                        button,
                    )
                    failed_buttons.append(button)
            self._leases.clear()
        return {
            "ok": not failed_keys and not failed_buttons,
            "emergency_stop": True,
            "released_keys": released_keys,
            "released_mouse_buttons": released_buttons,
            "release_failures": {"keys": failed_keys, "mouse_buttons": failed_buttons},
        }

    def _watchdog_loop(self) -> None:
        while not self._watchdog_stop.wait(self.watchdog_interval):
            now = time.monotonic()
            with self._lock:
                for key, state in list(self._held_keys.items()):
                    expired = [
                        owner for owner, deadline in state.deadlines.items() if deadline <= now
                    ]
                    for owner in expired:
                        state.deadlines.pop(owner, None)
                    if not state.deadlines:
                        try:
                            self.backend.key_up(key)
                            self._held_keys.pop(key, None)
                            logger.warning("Watchdog auto-released stuck key: %s", key)
                        except Exception:
                            logger.exception("Watchdog failed to release key %s; will retry", key)
                            state.deadlines["__release_retry__"] = now
                for button, state in list(self._held_buttons.items()):
                    expired = [
                        owner for owner, deadline in state.deadlines.items() if deadline <= now
                    ]
                    for owner in expired:
                        state.deadlines.pop(owner, None)
                    if not state.deadlines:
                        try:
                            self.backend.mouse_up(button)
                            self._held_buttons.pop(button, None)
                            logger.warning("Watchdog auto-released stuck mouse button: %s", button)
                        except Exception:
                            logger.exception(
                                "Watchdog failed to release mouse button %s; will retry", button
                            )
                            state.deadlines["__release_retry__"] = now
                self._prune_leases_locked()

    def __enter__(self) -> InputController:
        with self._lock:
            self._ensure_open()
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

    def close(self) -> None:
        """Stop the watchdog and make several best-effort release attempts."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._generation += 1
        self._watchdog_stop.set()
        if threading.current_thread() is not self._watchdog:
            self._watchdog.join(timeout=max(0.2, self.watchdog_interval * 3))

        for attempt in range(3):
            with self._lock:
                for key in list(self._held_keys):
                    try:
                        self._force_release_key_locked(key)
                    except Exception:
                        logger.exception(
                            "Shutdown release attempt %s failed for key %s", attempt + 1, key
                        )
                for button in list(self._held_buttons):
                    try:
                        self._force_release_button_locked(button)
                    except Exception:
                        logger.exception(
                            "Shutdown release attempt %s failed for button %s", attempt + 1, button
                        )
                if not self._held_keys and not self._held_buttons:
                    self._leases.clear()
                    break
            time.sleep(0.02)
        try:
            atexit.unregister(self.close)
        except Exception:  # pragma: no cover - interpreter shutdown
            logger.debug("Input-controller shutdown hook could not be unregistered.")
