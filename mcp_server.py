"""MCP Inspector entry point (simulation unless AICB_DRY_RUN=0)."""

from __future__ import annotations

import os

from aicontrolbridge.backends.recording import RecordingBackend
from aicontrolbridge.controller import InputController
from aicontrolbridge.server import create_server

if os.environ.get("AICB_DRY_RUN", "1").strip() != "0":
    _backend = RecordingBackend()
    _controller = InputController(_backend)
else:
    _controller = InputController()

mcp = create_server(_controller)

if __name__ == "__main__":
    try:
        mcp.run()
    finally:
        _controller.close()
