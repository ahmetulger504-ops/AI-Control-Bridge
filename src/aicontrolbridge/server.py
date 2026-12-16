"""MCP server factory and local stdio entry point."""

from __future__ import annotations

import logging
from typing import Any

from aicontrolbridge import __version__
from aicontrolbridge.backends.recording import RecordingBackend
from aicontrolbridge.controller import InputController

logger = logging.getLogger(__name__)

SERVER_INSTRUCTIONS = """\
You control the user's local desktop through bounded keyboard and mouse tools.
Only perform actions the user has explicitly requested. Prefer short, observable
sequences. Use get_status before and after complex actions when useful. Use
emergency_stop immediately if an action behaves unexpectedly. Text entry is
limited to 1,000 Unicode characters per call and its contents are never logged.
Persistent input leases return opaque release tokens; use release_lease rather
than guessing which key or button another action owns. run_parallel supports
concurrent keyboard holds and at most one mouse action. Do not attempt to bypass
anti-cheat, operating-system security prompts, access controls, or app restrictions.
pause_input latches the server off; only a local operator can re-arm it by restarting
the local server. preview_sequence validates without injecting input.
This server does not inspect screen contents; coordinates use virtual-desktop pixels.
"""


def create_server(controller: InputController) -> Any:
    """Create and register the MCP server against an injected controller.

    Importing this module does not start a Windows input backend. This keeps
    controller tests importable on non-Windows platforms and makes the server
    factory straightforward to exercise with an MCP test host.
    """
    try:
        from mcp.server import MCPServer
        from mcp.types import ToolAnnotations
    except ImportError as exc:  # pragma: no cover - dependency error path
        raise RuntimeError(
            "The MCP Python SDK is not installed. Install the project with "
            '`python -m pip install -e ".[dev]".'
        ) from exc

    mcp = MCPServer(
        "AI Control Bridge",
        instructions=SERVER_INSTRUCTIONS,
        version=__version__,
    )
    read_only = ToolAnnotations(read_only_hint=True, open_world_hint=False)
    state_changing = ToolAnnotations(
        destructive_hint=True, idempotent_hint=False, open_world_hint=False
    )
    cleanup_action = ToolAnnotations(
        destructive_hint=False, idempotent_hint=True, open_world_hint=False
    )

    @mcp.tool(annotations=read_only)
    def get_status() -> dict[str, Any]:
        """Return active input leases and the controller's safety limits."""
        return controller.get_status()

    @mcp.tool(annotations=read_only)
    def get_capabilities() -> dict[str, Any]:
        """List supported keys/buttons, virtual desktop bounds, and safety limits."""
        return controller.get_capabilities()

    @mcp.tool(annotations=state_changing)
    def key_down(key: str) -> dict[str, Any]:
        """Press and hold one supported key; the watchdog releases it within the safety limit."""
        return controller.key_down(key)

    @mcp.tool(annotations=cleanup_action)
    def key_up(key: str) -> dict[str, Any]:
        """Force-release a key and clear all active leases for it."""
        return controller.key_up(key)

    @mcp.tool(annotations=state_changing)
    def acquire_keys(keys: list[str]) -> dict[str, Any]:
        """Acquire a persistent key/chord lease and return its opaque release token."""
        return controller.acquire_keys(keys)

    @mcp.tool(annotations=state_changing)
    def acquire_mouse(button: str = "left") -> dict[str, Any]:
        """Acquire a persistent mouse-button lease and return its opaque release token."""
        return controller.acquire_mouse(button)

    @mcp.tool(annotations=cleanup_action)
    def release_lease(lease_id: str) -> dict[str, Any]:
        """Release only the keys/buttons owned by the supplied lease token."""
        return controller.release_lease(lease_id)

    @mcp.tool(annotations=state_changing)
    def tap_key(key: str, duration: float = 0.08) -> dict[str, Any]:
        """Press a key briefly, then release it. Duration is in seconds."""
        return controller.tap_key(key, duration)

    @mcp.tool(annotations=state_changing)
    def hold_key(key: str, duration: float) -> dict[str, Any]:
        """Hold one key for a bounded duration, up to the configured safety limit."""
        return controller.hold_key(key, duration)

    @mcp.tool(annotations=state_changing)
    def hold_keys(keys: list[str], duration: float) -> dict[str, Any]:
        """Hold up to eight keys simultaneously for a bounded duration."""
        return controller.hold_keys(keys, duration)

    @mcp.tool(annotations=state_changing)
    def mouse_down(button: str = "left") -> dict[str, Any]:
        """Press and hold the left, right, or middle mouse button."""
        return controller.mouse_down(button)

    @mcp.tool(annotations=cleanup_action)
    def mouse_up(button: str = "left") -> dict[str, Any]:
        """Force-release a mouse button and clear all active leases for it."""
        return controller.mouse_up(button)

    @mcp.tool(annotations=state_changing)
    def move_mouse(x: int, y: int) -> dict[str, Any]:
        """Move the pointer to validated virtual-desktop pixel coordinates."""
        return controller.move_mouse(x, y)

    @mcp.tool(annotations=read_only)
    def get_cursor_position() -> dict[str, Any]:
        """Return the current pointer position in virtual-desktop pixel coordinates."""
        return controller.get_cursor_position()

    @mcp.tool(annotations=state_changing)
    def move_mouse_relative(dx: int, dy: int) -> dict[str, Any]:
        """Move the pointer by a bounded relative pixel delta."""
        return controller.move_mouse_relative(dx, dy)

    @mcp.tool(annotations=state_changing)
    def scroll_mouse(delta_y: int = 0, delta_x: int = 0) -> dict[str, Any]:
        """Scroll vertically and/or horizontally using bounded wheel deltas."""
        return controller.scroll_mouse(delta_y, delta_x)

    @mcp.tool(annotations=state_changing)
    def type_text(text: str) -> dict[str, Any]:
        """Type up to 1,000 Unicode characters; text contents are not logged."""
        return controller.type_text(text)

    @mcp.tool(annotations=state_changing)
    def press_hotkey(keys: list[str], duration: float = 0.08) -> dict[str, Any]:
        """Press a key chord simultaneously for a short, bounded duration."""
        return controller.press_hotkey(keys, duration)

    @mcp.tool(annotations=state_changing)
    def click_mouse(button: str = "left", duration: float = 0.08) -> dict[str, Any]:
        """Click a mouse button and release it after a short bounded interval."""
        return controller.click_mouse(button, duration)

    @mcp.tool(annotations=state_changing)
    def drag_mouse(
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        duration: float = 1.0,
        button: str = "left",
    ) -> dict[str, Any]:
        """Drag between two virtual-desktop coordinates over a bounded duration."""
        return controller.drag_mouse(x1, y1, x2, y2, duration, button)

    @mcp.tool(annotations=read_only)
    def preview_sequence(steps: list[dict[str, Any]]) -> dict[str, Any]:
        """Validate a sequence without input; return a redacted timing/action summary."""
        return controller.preview_sequence(steps)

    @mcp.tool(annotations=state_changing)
    def run_sequence(steps: list[dict[str, Any]]) -> dict[str, Any]:
        """Run up to 25 validated keyboard/mouse steps; arbitrary code is never executed."""
        return controller.run_sequence(steps)

    @mcp.tool(annotations=state_changing)
    def run_parallel(actions: list[dict[str, Any]]) -> dict[str, Any]:
        """Run up to eight keyboard holds alongside at most one mouse hold or drag."""
        return controller.run_parallel(actions)

    @mcp.tool(annotations=cleanup_action)
    def emergency_stop() -> dict[str, Any]:
        """Cancel in-flight actions and immediately release all tracked inputs."""
        return controller.emergency_stop()

    @mcp.tool(annotations=cleanup_action)
    def pause_input() -> dict[str, Any]:
        """Stop and latch input off; local server restart is required to re-arm."""
        return controller.pause_input()

    return mcp


def main(*, dry_run: bool = False, max_hold_seconds: float = 30.0) -> None:
    """Run the local MCP server over stdio."""
    backend = RecordingBackend() if dry_run else None
    controller = InputController(backend, max_hold_seconds=max_hold_seconds)
    try:
        server = create_server(controller)
        logger.info(
            "Starting AI Control Bridge %s (%s backend)",
            __version__,
            type(controller.backend).__name__,
        )
        server.run()
    finally:
        controller.close()
