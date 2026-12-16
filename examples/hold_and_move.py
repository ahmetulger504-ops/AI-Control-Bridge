"""Run a safe, non-invasive example of holding a key while moving the pointer."""

from __future__ import annotations

import json

from aicontrolbridge.backends.recording import RecordingBackend
from aicontrolbridge.controller import InputController

backend = RecordingBackend(width=1920, height=1080)

with InputController(backend) as desktop:
    desktop.run_sequence(
        [
            {"action": "key_down", "key": "W"},
            {"action": "move_mouse", "x": 900, "y": 500},
            {"action": "wait", "duration": 0.2},
            {"action": "move_mouse", "x": 1100, "y": 520},
            {"action": "key_up", "key": "W"},
        ]
    )

print(json.dumps(backend.snapshot(), indent=2))
