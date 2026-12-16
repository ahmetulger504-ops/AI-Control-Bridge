"""Demonstrate parallel keyboard and mouse holds without touching the OS."""

from __future__ import annotations

import json

from aicontrolbridge.backends.recording import RecordingBackend
from aicontrolbridge.controller import InputController

backend = RecordingBackend()
with InputController(backend) as desktop:
    result = desktop.run_parallel(
        [
            {"action": "hold_keys", "keys": ["W", "SHIFT"], "duration": 0.15},
            {"action": "hold_mouse", "button": "right", "duration": 0.15},
        ]
    )

print(json.dumps({"result": result, "events": backend.snapshot()}, indent=2))
