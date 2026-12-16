"""Demonstrate persistent input ownership and token-scoped release safely."""

from __future__ import annotations

import json

from aicontrolbridge.backends.recording import RecordingBackend
from aicontrolbridge.controller import InputController

backend = RecordingBackend()
with InputController(backend) as desktop:
    lease = desktop.acquire_keys(["W", "SHIFT"])
    try:
        desktop.move_mouse(900, 500)
        status_while_held = desktop.get_status()
    finally:
        released = desktop.release_lease(lease["lease_id"])

print(
    json.dumps(
        {
            "status_while_held": status_while_held,
            "release_result": released,
            "events": backend.snapshot(),
        },
        indent=2,
    )
)
