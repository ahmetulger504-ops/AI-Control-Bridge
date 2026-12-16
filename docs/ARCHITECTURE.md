# Architecture

```text
MCP host (local process)
        |
        | MCP / stdio
        v
MCPServer (official MCP Python SDK 2.x)
        |
        v
InputController
  - key/button lease manager
  - opaque persistent lease tokens
  - strict sequence and parallel-action validators
  - emergency-stop generation counter
  - watchdog and release retry loop
        |
        v
InputBackend protocol
        |
        +--> WindowsInputBackend
        |      - SendInput keyboard/mouse events
        |      - UTF-16 Unicode input
        |      - SetCursorPos / GetCursorPos
        |      - virtual-desktop bounds and wheel input
        |
        +--> RecordingBackend
               - non-invasive event recording
               - stores text length, never typed text
```

## Trust boundary

The MCP host can request local input, so the server is a desktop-control boundary. The official MCP Python SDK 2.x executes synchronous tool handlers away from the event loop, allowing an `emergency_stop` call to run while a separate bounded hold is waiting. The server uses local `stdio` by default and does not expose an HTTP listener. Tool arguments are validated and bounded; the sequence engine is not a general-purpose scripting language.

## Input leases and ownership

- Every temporary hold/click/drag has an internal owner and a monotonic watchdog deadline.
- `acquire_keys` and `acquire_mouse` create persistent, caller-addressable leases with cryptographically random opaque tokens.
- `release_lease(token)` releases only the inputs held by that token. This is the preferred interface when independent MCP calls may overlap.
- Legacy `key_down` / `mouse_down` use a shared manual owner for compatibility. `key_up` / `mouse_up` are force-release operations and clear all owners for that physical input.
- A physical key/button is sent down only when the first lease is acquired and sent up when the final lease is removed.
- The watchdog expires leases and releases the physical input when no active owner remains. Failed release attempts remain tracked and are retried.
- `emergency_stop` invalidates all tokens, increments a generation counter, cancels in-flight waits, and force-releases all tracked inputs.

## Parallel actions

`run_parallel` validates the complete action group before starting any worker. It allows up to eight actions:

- Any number of bounded `hold_keys` actions.
- At most one `hold_mouse` or `drag_mouse` action.

Each worker owns its own leases. If one worker fails, a shared cancellation event stops peer waits so each worker can clean up its own inputs. An external `emergency_stop` also cancels the entire group through the generation counter. Parallel mouse actions are deliberately restricted to one per group to avoid ambiguous pointer/button ownership.

## Coordinates and input backends

The controller uses `(left, top, width, height)` virtual-desktop bounds. Windows obtains these from `GetSystemMetrics(SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN)`. Negative origins are valid for monitors positioned left of or above the primary display. A backend built against the earlier 0.2 protocol may fall back to a primary-screen `(0, 0, width, height)` rectangle.

The controller validates every destination before calling the backend. The Windows implementation uses `SetCursorPos`, `GetCursorPos`, `SendInput`, and documented mouse wheel flags. Mixed-DPI coordinate behavior still requires physical Windows validation.

## Text input and privacy

`type_text` accepts up to 1,000 Unicode characters, rejects NUL and unsupported control characters, and blocks while a tracked Ctrl/Alt/Windows modifier is held. The Windows backend emits UTF-16 code-unit down/up pairs. If a batch is partially accepted and ends on an unmatched Unicode key-down, it attempts a matching key-up before reporting the failure. Typed contents are never logged or retained by the recording backend; only the character count is recorded.

## Action sequences

1. The complete sequence is validated before the first side effect.
2. Unknown actions, unknown fields, invalid keys, invalid coordinates, invalid durations, and invalid text are rejected.
3. A sequence can contain at most 25 steps.
4. Timed actions have a 120-second estimated runtime cap; text entry contributes a conservative estimate.
5. A sequence owns only the leases it creates and cleans them up in `finally`.
6. `emergency_stop` prevents later steps from starting and interrupts active waits.

## Safety model

- Maximum individual hold: configurable from 0.1 to 30 seconds.
- Maximum chord: 8 keys.
- Maximum sequence: 25 steps / 120 seconds estimated timed runtime.
- Maximum parallel group: 8 actions / one mouse action.
- Text input: 1,000 characters per call.
- Supported keys and mouse buttons are allow-listed.
- No shell, arbitrary code, process-launch, file, or credential tools are exposed.
- Default transport is local `stdio`; no network listener is opened.
- `RecordingBackend` is available for non-invasive development.

The watchdog is best-effort protection while the process is alive. It cannot guarantee release after power loss, kernel failure, forced process termination, or desktop-session changes.

## Platform scope

The controller depends on an `InputBackend` protocol. Unit tests use fake/recording backends. The first production backend uses documented Windows APIs. The controller suite must pass on Windows and Linux before a release; real Win32 behavior, DPI scaling, mixed-monitor layouts, elevated-window behavior, and real MCP host interoperability require physical Windows tests.
