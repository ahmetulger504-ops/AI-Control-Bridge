# AI Control Bridge

**A safety-first local desktop input layer for AI agents.**

AI Control Bridge gives MCP-capable agents a bounded, auditable way to control keyboard and mouse input on the user's local Windows desktop. It is designed around reliable held inputs, independent input leases, multi-monitor coordinates, Unicode text entry, and explicit emergency release.

> **Status:** early alpha · **Real input:** Windows 10/11 · **Transport:** local MCP stdio

## Windows installer (x64)

**[Download the published Windows x64 installer (alpha.2)](https://github.com/ahmetulger504-ops/AI-Control-Bridge/releases/download/v0.1.0-alpha.2/AI-Control-Bridge-Windows-x64-Setup.exe)** · [Release notes and SHA-256](https://github.com/ahmetulger504-ops/AI-Control-Bridge/releases/tag/v0.1.0-alpha.2) · [Türkçe](README.tr.md#windows-kurulumu-x64)

To try the released version with local Codex, use the setup file, not the
source ZIP. You do not need Python, PowerShell, an administrator account,
or a public endpoint.

1. Run setup, then choose **Start → AI Control Bridge → Connect to Codex**.
2. Choose **Connect to Codex (simulation)** and restart the local Codex app.
3. Ask Codex to run `get_status` on `ai-control-bridge-windows`; the backend
   should be `RecordingBackend`. A simulated hold does not send Windows input.
4. For a real-key test in a non-sensitive window, reopen **Connect to Codex**,
   select the real-key approval option, then restart Codex. Each server start
   asks for local approval. No or an unavailable prompt means simulation.
   The Codex entry exposes timed holds and emergency controls, and each hold
   is capped at ten seconds. Game compatibility is not guaranteed.

The alpha installer is unsigned. Do not bypass OS or organization security
restrictions. The setup only manages its named Codex MCP entry; remove it
through **Connect to Codex → Remove this Codex connection** before uninstalling.

## Control Lab (simulation only)

Run `aicb dashboard` for a standalone, **simulation-only** desktop UI with plan editing, preview, replay, current held keys, bounded history, and STOP/LOCK + Resume. It does not monitor a separate MCP server and cannot emit real Windows input. You can use it without MCP by installing the local package with `--no-deps`.

```powershell
aicb preview --plan examples/control-lab.json
aicb preview --plan examples/control-lab.json --format text
aicb replay --plan examples/control-lab.json
aicb diagnostics
```

The new MCP tools `preview_sequence` and `pause_input` validate or latch input off, respectively. Only a local Python owner can resume or a local operator can restart the server. Saved plans contain only explicit input actions, not recorded physical keystrokes. See [Control Lab guide](docs/CONTROL_LAB.md) and [verified tests](docs/TEST_RESULTS.md).

![Control Lab simulation-only Tk window, captured in Linux CI](docs/images/control-lab.png)

## Architecture

```mermaid
flowchart LR
    host["Trusted MCP host"] -->|local stdio| server["MCP argument validation"]
    server --> ctrl["Controller: leases, safety limits, cancellation"]
    sdk["Python SDK"] --> ctrl
    ctrl --> win["Win32 SendInput (Windows)"]
    ctrl --> rec["Recording backend (simulation)"]
    lab["Control Lab (Tk)"] --> rec
```

[Turkish documentation](README.tr.md) · [Architecture](docs/ARCHITECTURE.md) ·
[Security](docs/SECURITY_MODEL.md) · [Roadmap](ROADMAP.md)

## Why it exists

Many computer-control interfaces can click or tap keys but do not expose a dependable way to hold multiple keys while the pointer moves, release only the inputs owned by one task, or cancel an action group safely. AI Control Bridge adds that missing control layer without exposing a shell or arbitrary-code execution.

## Feature set

### Keyboard
- Allow-listed virtual-key names, including letters, digits, function keys, navigation keys, and modifiers.
- Short taps, bounded holds, simultaneous chords, and hotkeys.
- Unicode text injection through the Windows `SendInput` API.
- Persistent key leases with opaque release tokens.

### Mouse
- Left, right, and middle button holds and clicks.
- Absolute and relative pointer movement.
- Virtual-desktop coordinates, including monitors positioned left or above the primary display.
- Bounded vertical and horizontal scrolling.
- Interpolated drag operations.

### Orchestration
- Strictly validated action sequences (maximum 25 steps).
- Parallel action groups (maximum 8 actions, at most one mouse action in a group).
- Independent per-operation input leases.
- Emergency stop, generation-based cancellation, watchdog auto-release, and release retries.
- Non-invasive `RecordingBackend` for tests and dry-run workflows.

### MCP and developer interface
- Official MCP Python SDK 2.x server over local stdio.
- Python `InputController` API and CLI (`aicb`).
- English and Turkish documentation.
- Windows/Linux CI matrix for Python 3.11, 3.12, and 3.13.

## Safety limits

| Limit | Default |
|---|---:|
| Maximum lifetime of a held input | 30 seconds |
| Active persistent leases | 128 |
| Chord size | 8 keys |
| Sequence size | 25 steps |
| Estimated timed sequence runtime | 120 seconds |
| Parallel group size | 8 actions |
| Mouse actions per parallel group | 1 |
| Text per call | 1,000 Unicode characters |
| Scroll delta per axis | ±1,200 wheel units |
| Relative pointer delta per axis | ±5,000 pixels |

- `stdio` is the only enabled MCP transport. No network listener is opened.
- No shell, PowerShell, arbitrary Python, process-launch, file-system, screenshot, microphone, or credential tools are exposed.
- `type_text` rejects tracked Ctrl/Alt/Windows modifier holds and never writes text contents to the server's diagnostic log or recording backend.
- `key_up` and `mouse_up` are explicit force-release operations. Prefer `release_lease` when you only want to release one task's inputs.
- Watchdog cleanup is best-effort while the process is alive. It cannot guarantee release after power loss, OS failure, or abrupt process termination.
- The bridge does not bypass anti-cheat, secure desktop, UAC, application access controls, or other OS restrictions.

## Requirements for running from source

- Python 3.11 or newer.
- Windows 10/11 for real desktop input.
- An MCP host compatible with the official MCP Python SDK 2.x.

The controller and recording backend can be tested on Linux. Real input is Windows-only.

## Install from source (PowerShell)

```powershell
git clone https://github.com/ahmetulger504-ops/AI-Control-Bridge.git
cd AI-Control-Bridge
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

## First checks

```powershell
aicb doctor
aicb version
aicb keys
python -m pytest
ruff check .
```

## Try safely first

Dry-run never sends input to Windows. It records action types and safe metadata; typed text is represented by its length, not its contents.

```powershell
aicb serve --dry-run
```

For MCP Inspector:

```powershell
$env:AICB_DRY_RUN = "1"
uv run mcp dev mcp_server.py
```

The Inspector entry point stays in simulation unless you explicitly set `AICB_DRY_RUN=0`.

## Start real Windows control

After dry-run testing, run only in a visible, non-sensitive desktop session:

```powershell
aicb serve
```

Example MCP host configuration:

```json
{
  "mcpServers": {
    "ai-control-bridge": {
      "command": "C:\\path\\to\\AI-Control-Bridge\\.venv\\Scripts\\python.exe",
      "args": ["-m", "aicontrolbridge"],
      "cwd": "C:\\path\\to\\AI-Control-Bridge"
    }
  }
}
```

Host configuration locations vary. This does **not** modify ChatGPT's built-in Computer Use controls; it adds tools to MCP-capable hosts where the local server is configured.

## MCP tools

| Tool | Purpose |
|---|---|
| `get_status` / `get_capabilities` | Inspect active input leases, screen bounds, supported keys, and limits |
| `key_down` / `key_up` | Acquire a bounded manual key hold / force-release all owners of that key |
| `hold_key` / `hold_keys` / `tap_key` / `press_hotkey` | Timed key presses and chords |
| `acquire_keys` / `acquire_mouse` | Create a persistent, watchdog-bounded lease and return an opaque token |
| `release_lease` | Release only the inputs owned by one lease token |
| `mouse_down` / `mouse_up` / `click_mouse` | Mouse button control |
| `move_mouse` / `move_mouse_relative` / `get_cursor_position` | Pointer control and position query |
| `scroll_mouse` | Vertical and horizontal wheel input |
| `type_text` | Bounded Unicode text entry (maximum 1,000 characters) |
| `drag_mouse` | Bounded pointer drag |
| `run_sequence` | Execute up to 25 validated sequential actions |
| `run_parallel` | Run up to 8 keyboard/mouse actions concurrently, with at most one mouse action |
| `emergency_stop` | Cancel active waits, invalidate leases, and release tracked inputs |

### Example: hold W while moving the pointer

```json
[
  {"action": "key_down", "key": "W"},
  {"action": "move_mouse_relative", "dx": 120, "dy": -20},
  {"action": "wait", "duration": 1.0},
  {"action": "key_up", "key": "W"}
]
```

### Example: keyboard and mouse at the same time

```json
[
  {"action": "hold_keys", "keys": ["W", "SHIFT"], "duration": 2.0},
  {"action": "hold_mouse", "button": "right", "duration": 2.0}
]
```

Pass that list to `run_parallel`. A parallel group may contain several keyboard holds but only one mouse hold or drag.

### Example: persistent lease token

```python
from aicontrolbridge import InputController

with InputController() as desktop:
    lease = desktop.acquire_keys(["W", "SHIFT"])
    try:
        desktop.move_mouse_relative(40, 0)
    finally:
        desktop.release_lease(lease["lease_id"])
```

The lease automatically expires within the configured maximum hold time if the caller never releases it.

## Python API and safe demo

```python
from aicontrolbridge import InputController
from aicontrolbridge.backends.recording import RecordingBackend

with InputController(RecordingBackend()) as desktop:
    desktop.press_hotkey(["CTRL", "S"])
    desktop.type_text("Hello from a dry run")
    desktop.scroll_mouse(delta_y=120)
    print(desktop.get_status())
```

Run the included examples:

```powershell
python examples/hold_and_move.py
python examples/parallel_control.py
python examples/type_text_and_scroll.py
```

## Verification status

The current development workspace has automated controller and mocked Win32 tests. The official MCP in-memory integration tests are included but may be skipped in offline development environments if the MCP SDK is unavailable. **No physical Windows desktop test has been claimed by this package build.** See:

- `docs/STATUS.md`
- `docs/TEST_RESULTS.md`
- `docs/TEST_PLAN.md`
- `docs/WINDOWS_SMOKE_TEST.md`
- `docs/ARCHITECTURE.md`
- `docs/SECURITY_MODEL.md`

## Runnable examples

The following examples use `RecordingBackend`, so they never move the real pointer or press real keys:

```powershell
python examples/parallel_actions.py
python examples/parallel_control.py
python examples/tokenized_lease.py
python examples/type_text_and_scroll.py
```

## Known limitations

- Real input is Windows-only. macOS and Linux backends are not implemented.
- No screen capture, OCR, window enumeration/focus, or visual verification is provided.
- Synthetic input can be rejected by elevated apps, secure desktop, remote sessions, or protected games. The bridge will not bypass those boundaries.
- Physical Windows behavior, display scaling, multi-monitor edge cases, and real MCP host compatibility still require manual verification.

## Contributing

See `CONTRIBUTING.md`. Please include a focused test for every bug fix or new controller behavior. Never add credentials, screenshots, or captured user text to tests or fixtures.

## License

MIT. See `LICENSE`.
