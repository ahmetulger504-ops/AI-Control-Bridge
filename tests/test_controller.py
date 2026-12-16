from __future__ import annotations

import threading
import time

import pytest

from aicontrolbridge.controller import (
    InputController,
    OperationCancelled,
)
from tests.fakes import FakeBackend


def make_controller(**kwargs):
    backend = FakeBackend()
    controller = InputController(backend, watchdog_interval=0.01, **kwargs)
    return controller, backend


def test_hold_keys_presses_together_and_releases():
    controller, backend = make_controller()
    try:
        result = controller.hold_keys(["w", "SHIFT"], 0.06)
        assert result["completed"] is True
        assert backend.events[0] == ("key_down", "W")
        assert backend.events[1] == ("key_down", "SHIFT")
        assert backend.events[-2:] == [("key_up", "SHIFT"), ("key_up", "W")]
        assert controller.get_status()["held_keys"] == []
    finally:
        controller.close()


def test_key_down_is_auto_released_by_watchdog():
    controller, backend = make_controller(max_hold_seconds=0.1)
    try:
        controller.key_down("W")
        time.sleep(0.18)
        assert ("key_up", "W") in backend.events
        assert controller.get_status()["held_keys"] == []
    finally:
        controller.close()


def test_emergency_stop_cancels_hold_and_releases_keys():
    controller, backend = make_controller()
    errors: list[Exception] = []

    def hold():
        try:
            controller.hold_keys(["W", "SHIFT"], 2.0)
        except Exception as exc:
            errors.append(exc)

    thread = threading.Thread(target=hold)
    try:
        thread.start()
        time.sleep(0.06)
        stopped = controller.emergency_stop()
        thread.join(timeout=1.0)
        assert not thread.is_alive()
        assert stopped["emergency_stop"] is True
        assert set(stopped["released_keys"]) == {"W", "SHIFT"}
        assert errors and isinstance(errors[0], OperationCancelled)
        assert controller.get_status()["held_keys"] == []
    finally:
        controller.close()


def test_sequence_can_hold_key_while_moving_mouse():
    controller, backend = make_controller()
    try:
        result = controller.run_sequence(
            [
                {"action": "key_down", "key": "W"},
                {"action": "move_mouse", "x": 400, "y": 300},
                {"action": "wait", "duration": 0.05},
                {"action": "key_up", "key": "W"},
            ]
        )
        assert result["steps_completed"] == 4
        assert ("key_down", "W") in backend.events
        assert ("move_mouse", 400, 300) in backend.events
        assert backend.events[-1] == ("key_up", "W")
    finally:
        controller.close()


def test_mouse_click_releases_button():
    controller, backend = make_controller()
    try:
        controller.click_mouse("right", 0.05)
        assert backend.events == [("mouse_down", "right"), ("mouse_up", "right")]
    finally:
        controller.close()


def test_rejects_out_of_bounds_coordinates():
    controller, _ = make_controller()
    try:
        with pytest.raises(ValueError):
            controller.move_mouse(1920, 10)
    finally:
        controller.close()


def test_rejects_too_many_steps_and_invalid_chord():
    controller, _ = make_controller()
    try:
        with pytest.raises(ValueError):
            controller.hold_keys(list("ABCDEFGHI"), 0.1)
        with pytest.raises(ValueError):
            controller.run_sequence([{"action": "wait", "duration": 0}] * 26)
    finally:
        controller.close()


def test_sequence_rejects_unknown_actions_without_partial_side_effects():
    controller, backend = make_controller()
    try:
        with pytest.raises(ValueError):
            controller.run_sequence(
                [
                    {"action": "key_down", "key": "W"},
                    {"action": "run_shell", "command": "whoami"},
                ]
            )
        assert backend.events == []
    finally:
        controller.close()


def test_sequence_releases_its_newly_held_keys_on_completion():
    controller, backend = make_controller()
    try:
        result = controller.run_sequence(
            [
                {"action": "key_down", "key": "W"},
                {"action": "wait", "duration": 0.02},
            ]
        )
        assert result["steps_completed"] == 2
        assert backend.events[-1] == ("key_up", "W")
        assert controller.get_status()["held_keys"] == []
    finally:
        controller.close()


def test_emergency_stop_prevents_sequence_from_starting_a_late_key_press():
    controller, backend = make_controller()
    try:
        errors: list[Exception] = []

        def sequence():
            try:
                controller.run_sequence(
                    [
                        {"action": "wait", "duration": 1.0},
                        {"action": "key_down", "key": "W"},
                    ]
                )
            except Exception as exc:
                errors.append(exc)

        thread = threading.Thread(target=sequence)
        thread.start()
        time.sleep(0.05)
        controller.emergency_stop()
        thread.join(timeout=1.0)
        assert not thread.is_alive()
        assert errors and isinstance(errors[0], OperationCancelled)
        assert ("key_down", "W") not in backend.events
    finally:
        controller.close()


def test_emergency_stop_releases_held_mouse_button_and_key():
    controller, backend = make_controller()
    try:
        controller.key_down("W")
        controller.mouse_down("left")
        result = controller.emergency_stop()
        assert result["released_keys"] == ["W"]
        assert result["released_mouse_buttons"] == ["left"]
        assert backend.events[-2:] == [("key_up", "W"), ("mouse_up", "left")]
        assert controller.get_status()["held_keys"] == []
        assert controller.get_status()["held_mouse_buttons"] == []
    finally:
        controller.close()


def test_drag_moves_pointer_and_releases_button():
    controller, backend = make_controller()
    try:
        result = controller.drag_mouse(10, 20, 40, 60, duration=0.05)
        assert result["to"] == [40, 60]
        assert backend.events[0] == ("move_mouse", 10, 20)
        assert ("mouse_down", "left") in backend.events
        assert backend.events[-1] == ("mouse_up", "left")
    finally:
        controller.close()


def test_manual_key_lease_survives_a_temporary_hold_of_same_key():
    controller, backend = make_controller(max_hold_seconds=1.0)
    try:
        controller.key_down("W")
        controller.hold_key("W", 0.06)
        assert controller.get_status()["held_keys"][0]["key"] == "W"
        assert backend.events.count(("key_down", "W")) == 1
        assert backend.events.count(("key_up", "W")) == 0
        controller.key_up("W")
        assert backend.events[-1] == ("key_up", "W")
    finally:
        controller.close()


def test_overlapping_holds_do_not_release_each_other_early():
    controller, backend = make_controller(max_hold_seconds=1.0)
    first_done = threading.Event()

    def first_hold():
        controller.hold_key("W", 0.12)
        first_done.set()

    second_thread = None
    try:
        first_thread = threading.Thread(target=first_hold)
        first_thread.start()
        time.sleep(0.03)

        def second_hold():
            controller.hold_key("W", 0.3)

        second_thread = threading.Thread(target=second_hold)
        second_thread.start()
        assert first_done.wait(timeout=0.5)
        assert controller.get_status()["held_keys"]
        assert backend.events.count(("key_down", "W")) == 1
        assert backend.events.count(("key_up", "W")) == 0
        second_thread.join(timeout=1.0)
        assert not second_thread.is_alive()
        assert backend.events.count(("key_up", "W")) == 1
    finally:
        controller.close()
        if second_thread is not None:
            second_thread.join(timeout=1.0)


def test_sequence_cleanup_does_not_release_an_external_manual_lease():
    controller, backend = make_controller(max_hold_seconds=1.0)
    try:
        controller.key_down("W")
        controller.run_sequence(
            [
                {"action": "key_down", "key": "W"},
                {"action": "wait", "duration": 0.05},
            ]
        )
        assert controller.get_status()["held_keys"]
        assert backend.events.count(("key_down", "W")) == 1
        assert backend.events.count(("key_up", "W")) == 0
        controller.key_up("W")
        assert backend.events[-1] == ("key_up", "W")
    finally:
        controller.close()


def test_sequence_rejects_unknown_fields_before_executing_anything():
    controller, backend = make_controller()
    try:
        with pytest.raises(ValueError, match="unsupported fields"):
            controller.run_sequence(
                [
                    {"action": "key_down", "key": "W", "shell": "not-allowed"},
                ]
            )
        assert backend.events == []
    finally:
        controller.close()


def test_sequence_total_runtime_is_bounded():
    controller, backend = make_controller()
    try:
        steps = [{"action": "wait", "duration": 30.0}] * 5
        with pytest.raises(ValueError, match="120 seconds"):
            controller.run_sequence(steps)
        assert backend.events == []
    finally:
        controller.close()


def test_hold_duration_cannot_exceed_configured_watchdog_limit():
    controller, backend = make_controller(max_hold_seconds=0.2)
    try:
        with pytest.raises(ValueError):
            controller.hold_key("W", 0.3)
        assert backend.events == []
    finally:
        controller.close()


def test_emergency_stop_reports_release_failures_and_watchdog_retries():
    controller, backend = make_controller()
    try:
        controller.key_down("W")
        backend.fail_key_up = 1
        result = controller.emergency_stop()
        assert result["ok"] is False
        assert result["release_failures"]["keys"] == ["W"]
        deadline = time.monotonic() + 0.5
        while controller.get_status()["held_keys"] and time.monotonic() < deadline:
            time.sleep(0.01)
        assert controller.get_status()["held_keys"] == []
        assert backend.events.count(("key_up", "W")) >= 2
    finally:
        controller.close()


def test_mouse_release_failure_is_retried_by_watchdog():
    controller, backend = make_controller()
    try:
        controller.mouse_down("left")
        backend.fail_mouse_up = 1
        with pytest.raises(OSError):
            controller.mouse_up("left")
        deadline = time.monotonic() + 0.5
        while controller.get_status()["held_mouse_buttons"] and time.monotonic() < deadline:
            time.sleep(0.01)
        assert controller.get_status()["held_mouse_buttons"] == []
    finally:
        controller.close()


def test_get_capabilities_describes_safe_surface():
    controller, _ = make_controller()
    try:
        capabilities = controller.get_capabilities()
        assert capabilities["ok"] is True
        assert capabilities["screen"] == {
            "left": 0,
            "top": 0,
            "width": 1920,
            "height": 1080,
            "coordinate_space": "virtual_desktop_pixels",
        }
        assert "W" in capabilities["supported_keys"]
        assert capabilities["limits"]["max_sequence_steps"] == 25
    finally:
        controller.close()


def test_close_releases_all_tracked_inputs_and_rejects_new_actions():
    controller, backend = make_controller()
    controller.key_down("W")
    controller.mouse_down("left")
    controller.close()
    assert backend.events[-2:] == [("key_up", "W"), ("mouse_up", "left")]
    with pytest.raises(RuntimeError, match="closed"):
        controller.key_down("A")


def test_mouse_manual_lease_survives_a_temporary_click():
    controller, backend = make_controller(max_hold_seconds=1.0)
    try:
        controller.mouse_down("left")
        controller.click_mouse("left", 0.05)
        assert controller.get_status()["held_mouse_buttons"]
        assert backend.events.count(("mouse_down", "left")) == 1
        assert backend.events.count(("mouse_up", "left")) == 0
        controller.mouse_up("left")
        assert backend.events[-1] == ("mouse_up", "left")
    finally:
        controller.close()


def test_sequence_mouse_cleanup_does_not_release_external_mouse_lease():
    controller, backend = make_controller(max_hold_seconds=1.0)
    try:
        controller.mouse_down("right")
        controller.run_sequence(
            [
                {"action": "mouse_down", "button": "right"},
                {"action": "wait", "duration": 0.05},
            ]
        )
        assert controller.get_status()["held_mouse_buttons"]
        assert backend.events.count(("mouse_down", "right")) == 1
        assert backend.events.count(("mouse_up", "right")) == 0
        controller.mouse_up("right")
        assert backend.events[-1] == ("mouse_up", "right")
    finally:
        controller.close()


def test_reacquiring_after_failed_release_reasserts_physical_key_down():
    backend = FakeBackend()
    controller = InputController(backend, watchdog_interval=0.5)
    try:
        controller.key_down("W")
        backend.fail_key_up = 1
        with pytest.raises(OSError):
            controller.key_up("W")
        controller.key_down("W")
        assert backend.events.count(("key_down", "W")) == 2
        assert controller.get_status()["held_keys"][0]["lease_count"] == 1
        controller.key_up("W")
    finally:
        controller.close()


def test_emergency_stop_during_sequence_validation_prevents_later_start(monkeypatch):
    controller, backend = make_controller()
    validation_started = threading.Event()
    continue_validation = threading.Event()
    errors: list[Exception] = []
    original_validator = controller._validate_sequence

    def delayed_validator(steps):
        validation_started.set()
        continue_validation.wait(timeout=1.0)
        return original_validator(steps)

    monkeypatch.setattr(controller, "_validate_sequence", delayed_validator)

    def sequence():
        try:
            controller.run_sequence([{"action": "key_down", "key": "W"}])
        except Exception as exc:
            errors.append(exc)

    thread = threading.Thread(target=sequence)
    try:
        thread.start()
        assert validation_started.wait(timeout=0.5)
        controller.emergency_stop()
        continue_validation.set()
        thread.join(timeout=1.0)
        assert not thread.is_alive()
        assert errors and isinstance(errors[0], OperationCancelled)
        assert ("key_down", "W") not in backend.events
    finally:
        continue_validation.set()
        controller.close()
        thread.join(timeout=1.0)


def test_reacquiring_expired_key_lease_releases_before_new_key_down():
    backend = FakeBackend()
    controller = InputController(backend, watchdog_interval=0.5)
    try:
        controller.key_down("W")
        with controller._lock:
            controller._held_keys["W"].deadlines["manual"] = time.monotonic() - 1.0

        controller.key_down("W")
        assert backend.events == [
            ("key_down", "W"),
            ("key_up", "W"),
            ("key_down", "W"),
        ]
        assert controller.get_status()["held_keys"][0]["lease_count"] == 1
    finally:
        controller.close()


def test_reacquiring_expired_mouse_lease_releases_before_new_mouse_down():
    backend = FakeBackend()
    controller = InputController(backend, watchdog_interval=0.5)
    try:
        controller.mouse_down("left")
        with controller._lock:
            controller._held_buttons["left"].deadlines["manual"] = time.monotonic() - 1.0

        controller.mouse_down("left")
        assert backend.events == [
            ("mouse_down", "left"),
            ("mouse_up", "left"),
            ("mouse_down", "left"),
        ]
    finally:
        controller.close()


def test_failed_expired_lease_release_keeps_state_for_watchdog_retry():
    backend = FakeBackend()
    controller = InputController(backend, watchdog_interval=0.01)
    try:
        controller.key_down("W")
        with controller._lock:
            controller._held_keys["W"].deadlines["manual"] = time.monotonic() - 1.0
        backend.fail_key_up = 1
        with pytest.raises(OSError, match="simulated key-up failure"):
            controller.key_down("W")
        assert "W" in [item["key"] for item in controller.get_status()["held_keys"]]
        deadline = time.monotonic() + 0.5
        while controller.get_status()["held_keys"] and time.monotonic() < deadline:
            time.sleep(0.01)
        assert controller.get_status()["held_keys"] == []
    finally:
        controller.close()


def test_type_text_records_length_only_and_supports_unicode():
    controller, backend = make_controller()
    try:
        result = controller.type_text("Merhaba dünya 🌍")
        assert result["ok"] is True
        assert result["characters"] == len("Merhaba dünya 🌍")
        assert backend.events == [("type_text", len("Merhaba dünya 🌍"))]
        assert "Merhaba" not in repr(backend.events)
    finally:
        controller.close()


def test_type_text_rejects_invalid_or_oversized_payloads():
    controller, backend = make_controller()
    try:
        with pytest.raises(ValueError, match="string"):
            controller.type_text(123)  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="empty"):
            controller.type_text("")
        with pytest.raises(ValueError, match="1000"):
            controller.type_text("x" * 1001)
        with pytest.raises(ValueError, match="surrogate"):
            controller.type_text("\ud800")
        assert backend.events == []
    finally:
        controller.close()


def test_type_text_is_blocked_while_control_modifier_is_held():
    controller, backend = make_controller()
    try:
        controller.key_down("CTRL")
        with pytest.raises(RuntimeError, match="modifier keys"):
            controller.type_text("not a shortcut")
        assert not any(event[0] == "type_text" for event in backend.events)
    finally:
        controller.close()


def test_scroll_mouse_supports_vertical_and_horizontal_deltas():
    controller, backend = make_controller()
    try:
        result = controller.scroll_mouse(delta_y=120, delta_x=-240)
        assert result == {"ok": True, "delta_y": 120, "delta_x": -240}
        assert backend.events == [("scroll_mouse", 120, -240)]
    finally:
        controller.close()


def test_scroll_mouse_rejects_zero_boolean_and_unbounded_deltas():
    controller, backend = make_controller()
    try:
        for args in ((0, 0), (True, 0), (1201, 0)):
            with pytest.raises(ValueError):
                controller.scroll_mouse(*args)
        assert backend.events == []
    finally:
        controller.close()


def test_cursor_position_and_relative_movement():
    controller, backend = make_controller()
    try:
        controller.move_mouse(100, 200)
        assert controller.get_cursor_position()["x"] == 100
        assert controller.get_cursor_position()["y"] == 200
        controller.move_mouse_relative(-20, 30)
        assert backend.events[-1] == ("move_mouse_relative", -20, 30)
        with pytest.raises(ValueError, match="inside the virtual desktop"):
            controller.move_mouse_relative(-100, 0)
    finally:
        controller.close()


def test_press_hotkey_holds_and_releases_chord():
    controller, backend = make_controller()
    try:
        result = controller.press_hotkey(["CTRL", "SHIFT", "S"], 0.05)
        assert result["completed"] is True
        assert backend.events[:3] == [
            ("key_down", "CTRL"),
            ("key_down", "SHIFT"),
            ("key_down", "S"),
        ]
        assert backend.events[-3:] == [
            ("key_up", "S"),
            ("key_up", "SHIFT"),
            ("key_up", "CTRL"),
        ]
    finally:
        controller.close()


def test_sequence_supports_unicode_text_scroll_and_hotkey():
    controller, backend = make_controller()
    try:
        result = controller.run_sequence(
            [
                {"action": "type_text", "text": "Hello 🌍"},
                {"action": "scroll_mouse", "delta_y": 120},
                {"action": "hotkey", "keys": ["CTRL", "S"]},
            ]
        )
        assert result["steps_completed"] == 3
        assert backend.events[0] == ("type_text", len("Hello 🌍"))
        assert backend.events[1] == ("scroll_mouse", 120, 0)
        assert backend.events[2:4] == [("key_down", "CTRL"), ("key_down", "S")]
    finally:
        controller.close()


def test_persistent_key_leases_are_isolated_and_release_by_token():
    controller, backend = make_controller(max_hold_seconds=1.0)
    try:
        first = controller.acquire_keys(["W"])
        second = controller.acquire_keys(["W", "SHIFT"])
        assert first["lease_id"] != second["lease_id"]
        assert controller.get_status()["managed_leases"] == 2
        assert backend.events == [("key_down", "W"), ("key_down", "SHIFT")]

        released_first = controller.release_lease(first["lease_id"])
        assert released_first["released"] is True
        assert controller.get_status()["held_keys"]
        assert backend.events.count(("key_up", "W")) == 0

        released_second = controller.release_lease(second["lease_id"])
        assert released_second["released"] is True
        assert controller.get_status()["held_keys"] == []
        assert controller.get_status()["managed_leases"] == 0
        assert backend.events[-2:] == [("key_up", "W"), ("key_up", "SHIFT")]
    finally:
        controller.close()


def test_persistent_mouse_lease_can_be_released_independently():
    controller, backend = make_controller(max_hold_seconds=1.0)
    try:
        lease = controller.acquire_mouse("right")
        assert backend.events == [("mouse_down", "right")]
        result = controller.release_lease(lease["lease_id"])
        assert result["released"] is True
        assert backend.events[-1] == ("mouse_up", "right")
    finally:
        controller.close()


def test_persistent_lease_token_is_pruned_after_watchdog_expiry():
    controller, backend = make_controller(max_hold_seconds=0.1)
    try:
        lease = controller.acquire_keys(["W"])
        assert controller.get_status()["managed_leases"] == 1
        deadline = time.monotonic() + 0.5
        while controller.get_status()["managed_leases"] and time.monotonic() < deadline:
            time.sleep(0.01)
        assert controller.get_status()["managed_leases"] == 0
        assert controller.get_status()["held_keys"] == []
        assert controller.release_lease(lease["lease_id"])["released"] is False
    finally:
        controller.close()


def test_emergency_stop_invalidates_all_persistent_lease_tokens():
    controller, backend = make_controller(max_hold_seconds=1.0)
    try:
        key_lease = controller.acquire_keys(["W"])
        mouse_lease = controller.acquire_mouse("left")
        result = controller.emergency_stop()
        assert result["ok"] is True
        assert result["released_keys"] == ["W"]
        assert result["released_mouse_buttons"] == ["left"]
        assert controller.get_status()["managed_leases"] == 0
        assert controller.release_lease(key_lease["lease_id"])["released"] is False
        assert controller.release_lease(mouse_lease["lease_id"])["released"] is False
    finally:
        controller.close()


def test_parallel_keyboard_holds_can_run_with_one_mouse_drag():
    controller, backend = make_controller(max_hold_seconds=1.0)
    try:
        result = controller.run_parallel(
            [
                {"action": "hold_keys", "keys": ["W"], "duration": 0.12},
                {"action": "hold_keys", "keys": ["SHIFT"], "duration": 0.06},
                {
                    "action": "drag_mouse",
                    "x1": 10,
                    "y1": 10,
                    "x2": 80,
                    "y2": 80,
                    "duration": 0.10,
                },
            ]
        )
        assert result["ok"] is True
        assert result["actions_completed"] == 3
        assert controller.get_status()["held_keys"] == []
        assert controller.get_status()["held_mouse_buttons"] == []
        assert ("key_down", "W") in backend.events
        assert ("key_down", "SHIFT") in backend.events
        assert ("key_up", "W") in backend.events
        assert ("key_up", "SHIFT") in backend.events
        assert ("mouse_up", "left") in backend.events
    finally:
        controller.close()


def test_parallel_group_rejects_conflicting_mouse_actions_before_input():
    controller, backend = make_controller()
    try:
        with pytest.raises(ValueError, match="at most one mouse action"):
            controller.run_parallel(
                [
                    {"action": "hold_mouse", "button": "left", "duration": 0.1},
                    {
                        "action": "drag_mouse",
                        "x1": 0,
                        "y1": 0,
                        "x2": 5,
                        "y2": 5,
                        "duration": 0.1,
                    },
                ]
            )
        assert backend.events == []
    finally:
        controller.close()


def test_virtual_desktop_coordinates_support_negative_secondary_monitor_origin():
    from aicontrolbridge.backends.recording import RecordingBackend

    backend = RecordingBackend(width=3840, height=1080, origin_x=-1920, origin_y=0)
    controller = InputController(backend)
    try:
        controller.move_mouse(-1000, 300)
        result = controller.move_mouse_relative(1500, 100)
        assert result["x"] == 500
        assert result["y"] == 400
        assert backend.events[-1] == ("move_mouse_relative", 1500, 100)
        with pytest.raises(ValueError, match="virtual desktop"):
            controller.move_mouse(1920, 400)
        caps = controller.get_capabilities()
        assert caps["screen"] == {
            "left": -1920,
            "top": 0,
            "width": 3840,
            "height": 1080,
            "coordinate_space": "virtual_desktop_pixels",
        }
    finally:
        controller.close()


def test_text_input_rejects_unsupported_control_characters_without_logging_text():
    controller, backend = make_controller()
    try:
        with pytest.raises(ValueError, match="control character"):
            controller.type_text("hello\x01world")
        assert backend.events == []
    finally:
        controller.close()


def test_persistent_key_lease_token_releases_only_its_own_inputs():
    controller, backend = make_controller(max_hold_seconds=1.0)
    try:
        manual = controller.key_down("W")
        lease = controller.acquire_keys(["W", "SHIFT"])
        assert lease["ok"] is True
        assert lease["lease_id"]
        result = controller.release_lease(lease["lease_id"])
        assert result["released"] is True
        assert controller.get_status()["held_keys"] == [
            {
                "key": "W",
                "lease_count": 1,
                "auto_release_in": controller.get_status()["held_keys"][0]["auto_release_in"],
            }
        ]
        assert backend.events.count(("key_down", "W")) == 1
        assert backend.events.count(("key_up", "W")) == 0
        controller.key_up("W")
        assert backend.events[-1] == ("key_up", "W")
        assert manual["ok"] is True
    finally:
        controller.close()


def test_persistent_mouse_lease_token_can_be_released():
    controller, backend = make_controller()
    try:
        lease = controller.acquire_mouse("right")
        result = controller.release_lease(lease["lease_id"])
        assert result["released"] is True
        assert backend.events == [("mouse_down", "right"), ("mouse_up", "right")]
        assert controller.get_status()["managed_leases"] == 0
    finally:
        controller.close()


def test_emergency_stop_invalidates_persistent_lease_tokens():
    controller, backend = make_controller()
    try:
        lease = controller.acquire_keys(["W", "SHIFT"])
        stopped = controller.emergency_stop()
        assert stopped["ok"] is True
        assert controller.release_lease(lease["lease_id"])["released"] is False
        assert controller.get_status()["managed_leases"] == 0
        assert controller.get_status()["held_keys"] == []
        assert backend.events[-2:] == [("key_up", "W"), ("key_up", "SHIFT")]
    finally:
        controller.close()


def test_run_parallel_holds_keyboard_and_mouse_concurrently():
    controller, backend = make_controller()
    try:
        result = controller.run_parallel(
            [
                {"action": "hold_keys", "keys": ["W", "SHIFT"], "duration": 0.08},
                {"action": "hold_mouse", "button": "left", "duration": 0.08},
            ]
        )
        assert result["ok"] is True
        assert result["actions_completed"] == 2
        assert ("key_down", "W") in backend.events
        assert ("key_down", "SHIFT") in backend.events
        assert ("mouse_down", "left") in backend.events
        assert ("mouse_up", "left") in backend.events
        assert controller.get_status()["held_keys"] == []
        assert controller.get_status()["held_mouse_buttons"] == []
    finally:
        controller.close()


def test_run_parallel_rejects_more_than_one_mouse_action_before_side_effects():
    controller, backend = make_controller()
    try:
        with pytest.raises(ValueError, match="at most one mouse action"):
            controller.run_parallel(
                [
                    {"action": "hold_mouse", "button": "left", "duration": 0.1},
                    {"action": "hold_mouse", "button": "right", "duration": 0.1},
                ]
            )
        assert backend.events == []
    finally:
        controller.close()


def test_parallel_group_cancels_peer_actions_after_backend_failure():
    controller, backend = make_controller(max_hold_seconds=1.0)
    backend.fail_key_down_for = "SHIFT"
    try:
        with pytest.raises(RuntimeError, match="Parallel action group aborted"):
            controller.run_parallel(
                [
                    {"action": "hold_keys", "keys": ["W"], "duration": 0.5},
                    {"action": "hold_keys", "keys": ["SHIFT"], "duration": 0.5},
                ]
            )
        assert controller.get_status()["held_keys"] == []
        assert ("key_up", "W") in backend.events
    finally:
        controller.close()


def test_emergency_stop_interrupts_parallel_hold_group():
    controller, backend = make_controller(max_hold_seconds=1.0)
    errors: list[Exception] = []

    def run_group():
        try:
            controller.run_parallel(
                [
                    {"action": "hold_keys", "keys": ["W"], "duration": 0.8},
                    {"action": "hold_keys", "keys": ["SHIFT"], "duration": 0.8},
                ]
            )
        except Exception as exc:
            errors.append(exc)

    thread = threading.Thread(target=run_group)
    try:
        thread.start()
        deadline = time.monotonic() + 0.5
        while (
            not any(event[0] == "key_down" for event in backend.events)
            and time.monotonic() < deadline
        ):
            time.sleep(0.005)
        controller.emergency_stop()
        thread.join(timeout=1.0)
        assert not thread.is_alive()
        assert errors
        assert controller.get_status()["held_keys"] == []
    finally:
        controller.close()


def test_sequence_supports_relative_mouse_movement():
    controller, backend = make_controller()
    try:
        controller.move_mouse(100, 200)
        result = controller.run_sequence(
            [
                {"action": "move_mouse_relative", "dx": 30, "dy": -10},
            ]
        )
        assert result["steps_completed"] == 1
        assert result["results"][0]["x"] == 130
        assert result["results"][0]["y"] == 190
        assert backend.events[-1] == ("move_mouse_relative", 30, -10)
    finally:
        controller.close()


def test_sequence_runtime_budget_includes_unicode_text_estimate():
    controller, backend = make_controller()
    try:
        steps = [{"action": "type_text", "text": "x" * 1000}] * 7
        with pytest.raises(ValueError, match="120 seconds"):
            controller.run_sequence(steps)
        assert backend.events == []
    finally:
        controller.close()


def test_type_text_is_blocked_while_shift_modifier_is_held():
    controller, backend = make_controller()
    try:
        controller.key_down("SHIFT")
        with pytest.raises(RuntimeError, match="modifier keys"):
            controller.type_text("text")
        assert not any(event[0] == "unicode_text" for event in backend.events)
    finally:
        controller.close()


def test_sequence_prevalidates_relative_destination_before_any_input():
    controller, backend = make_controller()
    try:
        controller.move_mouse(10, 10)
        event_count = len(backend.events)
        with pytest.raises(ValueError, match="inside the virtual desktop"):
            controller.run_sequence(
                [
                    {"action": "key_down", "key": "W"},
                    {"action": "move_mouse_relative", "dx": -20, "dy": 0},
                ]
            )
        assert backend.events[event_count:] == []
    finally:
        controller.close()
