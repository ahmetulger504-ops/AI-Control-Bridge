from __future__ import annotations

import ctypes
from types import SimpleNamespace

import pytest

from aicontrolbridge.backends import windows


class FakeProc:
    def __init__(self, callback):
        self.callback = callback
        self.argtypes = None
        self.restype = None

    def __call__(self, *args):
        return self.callback(*args)


class FakeUser32:
    def __init__(self):
        self.inputs = []
        self.cursor = (25, 40)
        self.cursor_moves = []
        self.screen = {
            windows.WindowsInputBackend.SM_XVIRTUALSCREEN: 0,
            windows.WindowsInputBackend.SM_YVIRTUALSCREEN: 0,
            windows.WindowsInputBackend.SM_CXVIRTUALSCREEN: 1920,
            windows.WindowsInputBackend.SM_CYVIRTUALSCREEN: 1080,
            windows.WindowsInputBackend.SM_CXSCREEN: 1920,
            windows.WindowsInputBackend.SM_CYSCREEN: 1080,
        }
        self.send_limit = None
        self.SendInput = FakeProc(self._send_input)
        self.SetCursorPos = FakeProc(self._set_cursor)
        self.GetSystemMetrics = FakeProc(self._get_metric)
        self.GetCursorPos = FakeProc(self._get_cursor)

    def _send_input(self, count, pointer, _size):
        accepted = count if self.send_limit is None else min(count, self.send_limit)
        if count == 1:
            items = [ctypes.cast(pointer, ctypes.POINTER(windows.INPUT)).contents]
        else:
            array_type = windows.INPUT * count
            items = list(ctypes.cast(pointer, ctypes.POINTER(array_type)).contents)
        for item in items[:accepted]:
            if item.type == 1:
                self.inputs.append(("keyboard", item.ki.wVk, item.ki.wScan, item.ki.dwFlags))
            else:
                self.inputs.append(
                    ("mouse", item.mi.dx, item.mi.dy, item.mi.mouseData, item.mi.dwFlags)
                )
        return accepted

    def _set_cursor(self, x, y):
        self.cursor = (x, y)
        self.cursor_moves.append((x, y))
        return 1

    def _get_metric(self, index):
        return self.screen.get(index, 0)

    def _get_cursor(self, pointer):
        point = ctypes.cast(pointer, ctypes.POINTER(windows.POINT)).contents
        point.x, point.y = self.cursor
        return 1


def make_backend(monkeypatch):
    fake = FakeUser32()
    monkeypatch.setattr(windows, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(windows.ctypes, "WinDLL", lambda *_args, **_kwargs: fake, raising=False)
    return windows.WindowsInputBackend(), fake


def test_windows_backend_declares_win32_compatible_fixed_width_structures():
    assert ctypes.sizeof(windows.DWORD) == 4
    assert ctypes.sizeof(windows.LONG) == 4
    assert ctypes.sizeof(windows.WORD) == 2
    assert ctypes.sizeof(windows.INPUT) in {28, 40}


def test_windows_backend_key_mouse_cursor_and_scroll(monkeypatch):
    backend, fake = make_backend(monkeypatch)
    backend.key_down("W")
    backend.key_up("W")
    backend.mouse_down("left")
    backend.mouse_up("left")
    backend.move_mouse(200, 300)
    backend.scroll_mouse(delta_y=120, delta_x=-120)

    assert [item[0] for item in fake.inputs[:4]] == ["keyboard", "keyboard", "mouse", "mouse"]
    assert fake.cursor_moves == [(200, 300)]
    assert backend.get_cursor_position() == (200, 300)
    assert backend.screen_size() == (1920, 1080)
    assert fake.inputs[-2][4] == backend.MOUSEEVENTF_WHEEL
    assert fake.inputs[-2][3] == 120
    assert fake.inputs[-1][4] == backend.MOUSEEVENTF_HWHEEL
    assert fake.inputs[-1][3] == (0xFFFFFFFF - 119)
    assert backend.screen_bounds() == (0, 0, 1920, 1080)


def test_windows_backend_unicode_input_handles_surrogate_pairs(monkeypatch):
    backend, fake = make_backend(monkeypatch)
    backend.type_text("A🌍")

    # A is one UTF-16 code unit; the emoji is represented by a surrogate pair.
    assert len(fake.inputs) == 6
    assert [item[2] for item in fake.inputs] == [0x0041, 0x0041, 0xD83C, 0xD83C, 0xDF0D, 0xDF0D]
    assert [item[3] for item in fake.inputs] == [
        backend.KEYEVENTF_UNICODE,
        backend.KEYEVENTF_UNICODE | backend.KEYEVENTF_KEYUP,
        backend.KEYEVENTF_UNICODE,
        backend.KEYEVENTF_UNICODE | backend.KEYEVENTF_KEYUP,
        backend.KEYEVENTF_UNICODE,
        backend.KEYEVENTF_UNICODE | backend.KEYEVENTF_KEYUP,
    ]


def test_windows_backend_releases_partial_unicode_keydown_before_error(monkeypatch):
    backend, fake = make_backend(monkeypatch)
    fake.send_limit = 1
    monkeypatch.setattr(windows.ctypes, "get_last_error", lambda: 0, raising=False)

    with pytest.raises(OSError, match="accepted 1 of 2"):
        backend.type_text("A")

    assert len(fake.inputs) == 2
    assert fake.inputs[-1][3] == backend.KEYEVENTF_UNICODE | backend.KEYEVENTF_KEYUP


def test_windows_backend_rejects_non_windows_platform(monkeypatch):
    monkeypatch.setattr(windows, "os", SimpleNamespace(name="posix"))
    with pytest.raises(OSError, match="only on Windows"):
        windows.WindowsInputBackend()


def test_windows_backend_reports_negative_origin_virtual_desktop(monkeypatch):
    backend, fake = make_backend(monkeypatch)
    fake.screen.update(
        {
            windows.WindowsInputBackend.SM_XVIRTUALSCREEN: -1920,
            windows.WindowsInputBackend.SM_YVIRTUALSCREEN: -200,
            windows.WindowsInputBackend.SM_CXVIRTUALSCREEN: 3840,
            windows.WindowsInputBackend.SM_CYVIRTUALSCREEN: 1280,
        }
    )
    assert backend.screen_bounds() == (-1920, -200, 3840, 1280)
