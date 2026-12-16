"""Demonstrate Unicode typing and wheel scrolling using the recording backend."""

from __future__ import annotations

import json

from aicontrolbridge.backends.recording import RecordingBackend
from aicontrolbridge.controller import InputController

backend = RecordingBackend()
with InputController(backend) as desktop:
    text_result = desktop.type_text("Merhaba dünya 🌍")
    scroll_result = desktop.scroll_mouse(delta_y=120, delta_x=-120)

print(
    json.dumps(
        {"text_result": text_result, "scroll_result": scroll_result, "events": backend.snapshot()},
        indent=2,
    )
)
