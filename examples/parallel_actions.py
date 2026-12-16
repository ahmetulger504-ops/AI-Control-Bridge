"""Demonstrate overlapping keyboard holds and one mouse drag without real input."""

from __future__ import annotations

import json

from aicontrolbridge.backends.recording import RecordingBackend
from aicontrolbridge.controller import InputController

backend = RecordingBackend(width=1920, height=1080)
with InputController(backend) as desktop:
    result = desktop.run_parallel(
        [
            {"action": "hold_keys", "keys": ["W"], "duration": 0.2},
            {"action": "hold_keys", "keys": ["SHIFT"], "duration": 0.1},
            {
                "action": "drag_mouse",
                "x1": 300,
                "y1": 300,
                "x2": 600,
                "y2": 450,
                "duration": 0.15,
            },
        ]
    )

print(json.dumps({"result": result, "events": backend.snapshot()}, indent=2))
