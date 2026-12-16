from __future__ import annotations

import sys
import types

from aicontrolbridge.controller import InputController
from aicontrolbridge.server import create_server
from tests.fakes import FakeBackend


class FakeToolAnnotations:
    def __init__(self, **kwargs):
        self.kwargs = kwargs


class FakeMCPServer:
    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs
        self.tools = {}
        self.tool_registration_order = []
        self.tool_annotations = {}

    def tool(self, **decorator_kwargs):
        def register(function):
            self.tool_registration_order.append(function.__name__)
            self.tools[function.__name__] = function
            self.tool_annotations[function.__name__] = decorator_kwargs.get("annotations")
            return function

        return register


def test_mcp_server_registers_expected_tools_without_real_sdk(monkeypatch):
    mcp_package = types.ModuleType("mcp")
    mcp_package.__path__ = []
    server_module = types.ModuleType("mcp.server")
    server_module.MCPServer = FakeMCPServer
    types_module = types.ModuleType("mcp.types")
    types_module.ToolAnnotations = FakeToolAnnotations
    monkeypatch.setitem(sys.modules, "mcp", mcp_package)
    monkeypatch.setitem(sys.modules, "mcp.server", server_module)
    monkeypatch.setitem(sys.modules, "mcp.types", types_module)

    controller = InputController(FakeBackend())
    try:
        server = create_server(controller)
        expected = {
            "get_status",
            "get_capabilities",
            "key_down",
            "key_up",
            "acquire_keys",
            "acquire_mouse",
            "release_lease",
            "tap_key",
            "hold_key",
            "hold_keys",
            "mouse_down",
            "mouse_up",
            "move_mouse",
            "get_cursor_position",
            "move_mouse_relative",
            "scroll_mouse",
            "type_text",
            "press_hotkey",
            "click_mouse",
            "drag_mouse",
            "run_sequence",
            "preview_sequence",
            "pause_input",
            "run_parallel",
            "emergency_stop",
        }
        assert set(server.tools) == expected
        assert len(server.tool_registration_order) == len(set(server.tool_registration_order))
        assert server.kwargs["version"]
        assert server.tool_annotations["get_status"].kwargs["read_only_hint"] is True
        assert server.tool_annotations["run_sequence"].kwargs["destructive_hint"] is True
        assert server.tool_annotations["emergency_stop"].kwargs["idempotent_hint"] is True
        assert server.tools["get_status"]()["held_keys"] == []
        assert server.tools["hold_key"]("F24", 0.05)["completed"] is True
        assert server.tools["preview_sequence"]([{"action": "wait"}])["step_count"] == 1
        assert server.tools["pause_input"]()["paused"] is True
        assert server.tools["get_status"]()["paused"] is True
        assert "resume_input" not in server.tools
    finally:
        controller.close()


def test_server_main_uses_recording_backend_and_closes_controller(monkeypatch):
    import aicontrolbridge.server as server_module

    state = {}

    class FakeController:
        def __init__(self, backend, *, max_hold_seconds):
            self.backend = backend
            state["backend"] = backend
            state["max_hold_seconds"] = max_hold_seconds
            state["closed"] = False

        def close(self):
            state["closed"] = True

    class FakeServer:
        def run(self):
            state["ran"] = True

    monkeypatch.setattr(server_module, "InputController", FakeController)
    monkeypatch.setattr(server_module, "create_server", lambda controller: FakeServer())
    server_module.main(dry_run=True, max_hold_seconds=4.0)

    from aicontrolbridge.backends.recording import RecordingBackend

    assert isinstance(state["backend"], RecordingBackend)
    assert state["max_hold_seconds"] == 4.0
    assert state["ran"] is True
    assert state["closed"] is True
