# MCP Tool Reference

Durations are seconds. Absolute coordinates are integer pixels in the virtual desktop rectangle returned by `get_capabilities`; `left` and `top` may be negative. Every action is subject to the controller's configured hold and sequence limits.

## Tools

| Tool | Required inputs | Optional inputs | Notes |
|---|---|---|---|
| `get_capabilities` | none | none | Returns supported keys/buttons, virtual desktop bounds, and limits. |
| `get_status` | none | none | Reports held keys/buttons, per-input owner counts, and tokenized lease count. Does not reveal lease tokens. |
| `key_down` | `key` | none | Legacy manual owner; watchdog-bounded. |
| `key_up` | `key` | none | Force-releases all owners for the key. |
| `acquire_keys` | `keys` | none | Creates a unique persistent key/chord lease and returns `lease_id`. |
| `acquire_mouse` | none | `button="left"` | Creates a unique persistent mouse lease and returns `lease_id`. |
| `release_lease` | `lease_id` | none | Releases only inputs owned by the token. Unknown/expired tokens return `released=false`. |
| `tap_key` | `key` | `duration=0.08` | Presses and releases one key. |
| `hold_key` | `key`, `duration` | none | Holds one key for a bounded duration. |
| `hold_keys` | `keys`, `duration` | none | Holds up to eight distinct keys together. |
| `press_hotkey` | `keys` | `duration=0.08` | Bounded simultaneous key chord. |
| `mouse_down` | none | `button="left"` | Legacy manual owner; watchdog-bounded. |
| `mouse_up` | none | `button="left"` | Force-releases all owners for the button. |
| `move_mouse` | `x`, `y` | none | Moves to a validated virtual-desktop coordinate. |
| `get_cursor_position` | none | none | Returns current desktop pixel coordinates. |
| `move_mouse_relative` | `dx`, `dy` | none | Moves by a bounded relative delta, constrained to virtual desktop bounds. |
| `scroll_mouse` | none | `delta_y=0`, `delta_x=0` | Vertical/horizontal wheel input; at least one delta must be non-zero. |
| `type_text` | `text` | none | Types up to 1,000 Unicode characters; content is not logged. |
| `click_mouse` | none | `button="left"`, `duration=0.08` | Bounded click. |
| `drag_mouse` | `x1`, `y1`, `x2`, `y2` | `duration=1.0`, `button="left"` | Interpolated drag. |
| `run_sequence` | `steps` | none | Maximum 25 validated steps and 120 seconds estimated timed runtime. |
| `run_parallel` | `actions` | none | Up to eight concurrent actions: keyboard holds plus at most one mouse hold/drag. |
| `emergency_stop` | none | none | Cancels in-flight work, invalidates persistent tokens, and force-releases tracked inputs. |

## Sequence actions

Allowed action names:

- `key_down`: requires `key`.
- `key_up`: requires `key`.
- `mouse_down`: optional `button`.
- `mouse_up`: optional `button`.
- `tap_key`: requires `key`, optional `duration`.
- `hold_keys`: requires `keys` and `duration`.
- `hotkey`: requires `keys`, optional `duration`.
- `type_text`: requires `text`; text is bounded and not logged.
- `scroll_mouse`: optional `delta_y` and `delta_x`, but at least one must be non-zero.
- `move_mouse`: requires `x` and `y`.
- `move_mouse_relative`: requires bounded `dx` and `dy`; its destination is checked before the sequence starts.
- `click_mouse`: optional `button` and `duration`.
- `drag_mouse`: requires `x1`, `y1`, `x2`, `y2`; optional `button` and `duration`.
- `wait`: optional `duration`, defaults to zero.

Unknown actions and unknown fields are rejected before the first input event. A sequence owns its own key/button leases and releases them in cleanup. A `key_up`/`mouse_up` step releases only that sequence's lease; standalone public release tools are force-release operations.

## Parallel action groups

Allowed action names:

- `hold_keys`: requires `keys` and `duration`.
- `hold_mouse`: requires `duration`, optional `button`.
- `drag_mouse`: requires `x1`, `y1`, `x2`, `y2`, and `duration`; optional `button`.

A group contains at most eight actions and at most one mouse action. All actions are validated before any worker starts. If a worker fails, a cancellation event asks peer workers to stop and release their own leases. `emergency_stop` interrupts the group as well.

## Token lifecycle example

1. Call `acquire_keys` with `keys=["W", "SHIFT"]`.
2. Store the returned `lease_id` in the calling workflow.
3. Perform the required actions.
4. Call `release_lease` with that exact token in a `finally`/cleanup step.
5. If the caller disappears, the watchdog releases the lease at its deadline. `emergency_stop` invalidates all tokens immediately.

## Important semantics

- `key_up` and `mouse_up` are global force-release operations for that physical input. They may interrupt another active owner. Prefer `release_lease` when ownership matters.
- The status response exposes counts and deadlines, not opaque token values.
- `type_text` is sent to the currently focused window; focus is not inspected or verified.
- The server exposes no shell, process, file, credential, or screen-reading tool.

## Added in 0.4 alpha

- `preview_sequence(steps)`: read-only, validates all steps without sending input. Returns redacted summary and estimated duration.
- `pause_input()`: cancels actions, releases tracked input and locks future commands. MCP does not expose a resume tool; restart locally to re-arm.
