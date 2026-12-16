from __future__ import annotations

import asyncio

import pytest

from aicontrolbridge.controller import InputController
from aicontrolbridge.server import create_server
from tests.fakes import FakeBackend


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_official_mcp_client_discovers_and_calls_bridge_tools():
    try:
        from mcp import Client
    except ImportError:
        pytest.skip("The official MCP Python SDK is not installed in this environment.")

    controller = InputController(FakeBackend())
    server = create_server(controller)
    try:
        async with Client(server, raise_exceptions=True) as client:
            tools = await client.list_tools()
            names = {tool.name for tool in tools.tools}
            tools_by_name = {tool.name: tool for tool in tools.tools}
            assert tools_by_name["get_status"].annotations.read_only_hint is True
            assert tools_by_name["run_sequence"].annotations.destructive_hint is True
            assert "get_capabilities" in names
            assert "hold_key" in names
            assert "run_sequence" in names
            assert "type_text" in names
            assert "scroll_mouse" in names
            assert "press_hotkey" in names
            assert "acquire_keys" in names
            assert "acquire_mouse" in names
            assert "release_lease" in names
            assert "run_parallel" in names
            assert "emergency_stop" in names
            assert "preview_sequence" in names
            assert "pause_input" in names
            assert "resume_input" not in names
            preview = await client.call_tool("preview_sequence", {"steps": [{"action": "wait"}]})
            assert preview.is_error is not True

            result = await client.call_tool(
                "hold_key",
                {"key": "F24", "duration": 0.05},
            )
            assert result.is_error is not True

            lease_result = await client.call_tool("acquire_keys", {"keys": ["F24"]})
            assert lease_result.is_error is not True
            lease_data = lease_result.structured_content or {}
            if isinstance(lease_data.get("result"), dict):
                lease_data = lease_data["result"]
            assert lease_data.get("lease_id")
            released = await client.call_tool(
                "release_lease", {"lease_id": lease_data["lease_id"]}
            )
            assert released.is_error is not True
    finally:
        controller.close()


@pytest.mark.anyio
async def test_emergency_stop_can_interrupt_an_active_mcp_hold():
    try:
        from mcp import Client
    except ImportError:
        pytest.skip("The official MCP Python SDK is not installed in this environment.")

    controller = InputController(FakeBackend())
    server = create_server(controller)
    try:
        async with Client(server, raise_exceptions=True) as client:
            hold_task = asyncio.create_task(
                client.call_tool("hold_key", {"key": "F24", "duration": 5.0})
            )
            await asyncio.sleep(0.1)
            stop_result = await client.call_tool("emergency_stop", {})
            hold_result = await asyncio.wait_for(hold_task, timeout=1.0)

            assert stop_result.is_error is not True
            assert hold_result.is_error is True
            assert controller.get_status()["held_keys"] == []
    finally:
        controller.close()
