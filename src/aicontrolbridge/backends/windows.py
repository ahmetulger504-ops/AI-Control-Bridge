"""Windows SendInput backend using fixed-width Win32 structures."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes

from aicontrolbridge.keys import normalize_key

# Use explicit Win32 widths even when unit tests import this module on Linux/macOS.
WORD = ctypes.c_uint16
DWORD = ctypes.c_uint32
LONG = ctypes.c_int32
UINT = ctypes.c_uint32
ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", LONG),
        ("dy", LONG),
        ("mouseData", DWORD),
        ("dwFlags", DWORD),
        ("time", DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", WORD),
        ("wScan", WORD),
        ("dwFlags", DWORD),
        ("time", DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", DWORD),
        ("wParamL", WORD),
        ("wParamH", WORD),
    ]


class INPUT_UNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("union",)
    _fields_ = [("type", DWORD), ("union", INPUT_UNION)]


class POINT(ctypes.Structure):
    _fields_ = [("x", LONG), ("y", LONG)]


class WindowsInputBackend:
    """Inject input into the current Windows desktop using documented Win32 APIs."""

    INPUT_MOUSE = 0
    INPUT_KEYBOARD = 1
    KEYEVENTF_KEYUP = 0x0002
    KEYEVENTF_UNICODE = 0x0004
    MOUSEEVENTF_WHEEL = 0x0800
    MOUSEEVENTF_HWHEEL = 0x1000

    MOUSE_FLAGS = {
        "left": (0x0002, 0x0004),
        "right": (0x0008, 0x0010),
        "middle": (0x0020, 0x0040),
    }

    SM_XVIRTUALSCREEN = 76
    SM_YVIRTUALSCREEN = 77
    SM_CXVIRTUALSCREEN = 78
    SM_CYVIRTUALSCREEN = 79
    SM_CXSCREEN = 0
    SM_CYSCREEN = 1

    def __init__(self) -> None:
        if os.name != "nt":
            raise OSError("The real input backend is available only on Windows 10/11.")
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._user32.SendInput.argtypes = (UINT, ctypes.POINTER(INPUT), ctypes.c_int)
        self._user32.SendInput.restype = UINT
        self._user32.SetCursorPos.argtypes = (ctypes.c_int, ctypes.c_int)
        self._user32.SetCursorPos.restype = wintypes.BOOL
        self._user32.GetCursorPos.argtypes = (ctypes.POINTER(POINT),)
        self._user32.GetCursorPos.restype = wintypes.BOOL
        self._user32.GetSystemMetrics.argtypes = (ctypes.c_int,)
        self._user32.GetSystemMetrics.restype = ctypes.c_int

    @staticmethod
    def _win_error(api_name: str) -> OSError:
        error = ctypes.get_last_error()
        if error:
            return ctypes.WinError(error)
        return OSError(
            f"Windows {api_name} rejected the synthetic input. The target may be elevated, "
            "protected, or outside the current interactive desktop."
        )

    def _send(self, item: INPUT) -> None:
        sent = int(self._user32.SendInput(1, ctypes.byref(item), ctypes.sizeof(INPUT)))
        if sent != 1:
            raise self._win_error("SendInput")

    def _send_many(self, items: list[INPUT]) -> None:
        if not items:
            return
        array_type = INPUT * len(items)
        array = array_type(*items)
        sent = int(self._user32.SendInput(len(items), array, ctypes.sizeof(INPUT)))
        if sent == len(items):
            return

        # Unicode text is emitted as DOWN/UP pairs. If Windows accepted an odd
        # prefix, repair the one unmatched DOWN before reporting the partial send.
        cleanup_error: Exception | None = None
        if sent > 0 and sent % 2 == 1:
            last = items[sent - 1]
            if (
                last.type == self.INPUT_KEYBOARD
                and last.ki.dwFlags & self.KEYEVENTF_UNICODE
                and not last.ki.dwFlags & self.KEYEVENTF_KEYUP
            ):
                cleanup = INPUT(
                    type=self.INPUT_KEYBOARD,
                    ki=KEYBDINPUT(
                        0,
                        last.ki.wScan,
                        self.KEYEVENTF_UNICODE | self.KEYEVENTF_KEYUP,
                        0,
                        0,
                    ),
                )
                try:
                    self._send(cleanup)
                except Exception as exc:  # pragma: no cover - requires real API failure
                    cleanup_error = exc
        message = f"Windows SendInput accepted {sent} of {len(items)} input events."
        if cleanup_error:
            message += f" Unicode key-up recovery also failed: {cleanup_error}"
        raise OSError(message)

    def key_down(self, key: str) -> None:
        spec = normalize_key(key)
        item = INPUT(type=self.INPUT_KEYBOARD, ki=KEYBDINPUT(spec.virtual_key, 0, 0, 0, 0))
        self._send(item)

    def key_up(self, key: str) -> None:
        spec = normalize_key(key)
        item = INPUT(
            type=self.INPUT_KEYBOARD,
            ki=KEYBDINPUT(spec.virtual_key, 0, self.KEYEVENTF_KEYUP, 0, 0),
        )
        self._send(item)

    def type_text(self, text: str) -> None:
        """Type Unicode text as paired UTF-16 code-unit events."""
        encoded = text.encode("utf-16-le", errors="strict")
        units = [
            encoded[index] | (encoded[index + 1] << 8)
            for index in range(0, len(encoded), 2)
        ]
        for offset in range(0, len(units), 128):
            events: list[INPUT] = []
            for unit in units[offset : offset + 128]:
                events.append(
                    INPUT(
                        type=self.INPUT_KEYBOARD,
                        ki=KEYBDINPUT(0, unit, self.KEYEVENTF_UNICODE, 0, 0),
                    )
                )
                events.append(
                    INPUT(
                        type=self.INPUT_KEYBOARD,
                        ki=KEYBDINPUT(
                            0,
                            unit,
                            self.KEYEVENTF_UNICODE | self.KEYEVENTF_KEYUP,
                            0,
                            0,
                        ),
                    )
                )
            self._send_many(events)

    # Compatibility name used by the 0.2 Python API.
    def unicode_text(self, text: str) -> None:
        self.type_text(text)

    def mouse_down(self, button: str) -> None:
        try:
            down_flag, _ = self.MOUSE_FLAGS[button.lower()]
        except KeyError as exc:
            raise ValueError("Mouse button must be left, right, or middle.") from exc
        self._send(INPUT(type=self.INPUT_MOUSE, mi=MOUSEINPUT(0, 0, 0, down_flag, 0, 0)))

    def mouse_up(self, button: str) -> None:
        try:
            _, up_flag = self.MOUSE_FLAGS[button.lower()]
        except KeyError as exc:
            raise ValueError("Mouse button must be left, right, or middle.") from exc
        self._send(INPUT(type=self.INPUT_MOUSE, mi=MOUSEINPUT(0, 0, 0, up_flag, 0, 0)))

    def move_mouse(self, x: int, y: int) -> None:
        if not self._user32.SetCursorPos(x, y):
            raise self._win_error("SetCursorPos")

    def move_mouse_relative(self, dx: int, dy: int) -> None:
        x, y = self.get_cursor_position()
        self.move_mouse(x + dx, y + dy)

    def scroll_mouse(self, delta_y: int = 0, delta_x: int = 0) -> None:
        if delta_y:
            self._send(
                INPUT(
                    type=self.INPUT_MOUSE,
                    mi=MOUSEINPUT(0, 0, delta_y & 0xFFFFFFFF, self.MOUSEEVENTF_WHEEL, 0, 0),
                )
            )
        if delta_x:
            self._send(
                INPUT(
                    type=self.INPUT_MOUSE,
                    mi=MOUSEINPUT(0, 0, delta_x & 0xFFFFFFFF, self.MOUSEEVENTF_HWHEEL, 0, 0),
                )
            )

    def get_cursor_position(self) -> tuple[int, int]:
        point = POINT()
        if not self._user32.GetCursorPos(ctypes.byref(point)):
            raise self._win_error("GetCursorPos")
        return int(point.x), int(point.y)

    def screen_bounds(self) -> tuple[int, int, int, int]:
        left = int(self._user32.GetSystemMetrics(self.SM_XVIRTUALSCREEN))
        top = int(self._user32.GetSystemMetrics(self.SM_YVIRTUALSCREEN))
        width = int(self._user32.GetSystemMetrics(self.SM_CXVIRTUALSCREEN))
        height = int(self._user32.GetSystemMetrics(self.SM_CYVIRTUALSCREEN))
        if width <= 0 or height <= 0:
            left = top = 0
            width = int(self._user32.GetSystemMetrics(self.SM_CXSCREEN))
            height = int(self._user32.GetSystemMetrics(self.SM_CYSCREEN))
        return left, top, width, height

    def screen_size(self) -> tuple[int, int]:
        _, _, width, height = self.screen_bounds()
        return width, height
