from __future__ import annotations

from aicontrolbridge.backends.recording import RecordingBackend
from aicontrolbridge.controller import InputController


def test_recording_backend_records_without_touching_real_desktop():
    backend = RecordingBackend(width=1280, height=720)
    with InputController(backend) as desktop:
        desktop.key_down("W")
        desktop.move_mouse(500, 400)
        desktop.key_up("W")
    assert backend.snapshot() == [
        ("key_down", "W"),
        ("move_mouse", 500, 400),
        ("key_up", "W"),
    ]


def test_recording_backend_rejects_invalid_screen_size():
    try:
        RecordingBackend(width=0, height=720)
    except ValueError as exc:
        assert "positive" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("Expected invalid screen dimensions to be rejected")


def test_recording_backend_does_not_store_text_contents():
    backend = RecordingBackend()
    with InputController(backend) as desktop:
        desktop.type_text("private text should not be retained")
    assert backend.snapshot() == [("type_text", len("private text should not be retained"))]
    assert "private text" not in repr(backend.snapshot())


def test_recording_backend_reports_virtual_desktop_bounds_and_relative_moves():
    backend = RecordingBackend(width=800, height=600, origin_x=-800, origin_y=0)
    with InputController(backend) as desktop:
        desktop.move_mouse(-700, 100)
        desktop.move_mouse_relative(50, 25)
        assert desktop.get_cursor_position()["x"] == -650
        assert desktop.get_capabilities()["screen"] == {
            "left": -800,
            "top": 0,
            "width": 800,
            "height": 600,
            "coordinate_space": "virtual_desktop_pixels",
        }
    assert backend.snapshot()[-1] == ("move_mouse_relative", 50, 25)


def test_recording_backend_never_keeps_typed_text_contents():
    backend = RecordingBackend()
    with InputController(backend) as desktop:
        desktop.type_text("private text 🌍")
    assert backend.snapshot() == [("type_text", len("private text 🌍"))]
    assert "private text" not in repr(backend.snapshot())
