# Control Lab / Kontrol Laboratuvarı (0.4 alpha)

Control Lab is a **standalone simulation**, not a live monitor of an MCP server.
It uses an isolated RecordingBackend and does not inject operating-system input.
No global keyboard hooks, physical input recording, screenshots or remote connections are used.

## Launch

```powershell
python -m pip install -e . --no-deps
aicb dashboard
```

The core, plans and lab use the Python standard library. A Python build with Tk is required for the GUI. Install the declared MCP dependency separately for `aicb serve`.

- Open: load a local versioned JSON plan, validate before displaying it.
- Save new: save a plan only to a new filename, never overwrite an existing file.
- Preview: validate all steps without sending input. The read-only review panel lists actions, timings and review warnings. Editing the plan clears the previous review.
- Run simulation: simulate the edited plan on a worker thread.
- STOP / LOCK (or Escape while the window has focus): release tracked simulated input and reject new input until Resume.
- Resume: re-arm only after cancellation completes and all tracked input is released.
- Clear trace: remove the current in-memory simulation history when idle.

The display lists held keys/buttons, estimated watchdog release time and recent synthetic events.
The trace retains at most 2,000 events by default; older events are dropped and counted.
Do not enter sensitive key sequences. While text entry fields are rejected in saved plans, sequences of individual keys can still reveal sensitive information.

## CLI

```powershell
aicb preview --plan examples/control-lab.json
aicb preview --plan examples/control-lab.json --format text
aicb replay --plan examples/control-lab.json
aicb diagnostics
```

Preview and replay always use an isolated recording backend (1920×1080 default virtual desktop).
Preview prints JSON by default; `--format text` lists plain-language action names, durations and counts without exposing key names, pointer coordinates or file paths. It does not execute the plan. The text review identifies repeated explicit presses, releases with no previous matching press, and presses left to sequence cleanup. These are structural warnings, not evidence of the real keyboard/mouse state. The JSON output and MCP preview shape are unchanged.
The estimate is not a hard runtime guarantee; desktop state can change. A valid plan is not user authorization to run it against a real application.
Diagnostics reports package version, Python version, platform, dependency availability and whether Windows is supported; it does not include hostnames, account information, file paths or input histories. It does not certify real Windows tests.

## MCP/Python safety controls

`preview_sequence` is a read-only MCP tool. It returns action names, durations and counts without echoing entered text or specific key names in successful output. Validation errors can still identify invalid input fields, so do not include secrets.
`pause_input` cancels active operations, releases tracked input and latches the controller paused. It is distinct from the existing transient `emergency_stop`. The MCP server intentionally does not expose `resume_input`; a local operator must stop/restart the server. Python owners may explicitly call `resume_input()` after inputs are released. Pause is not a global OS kill switch; it cannot undo actions already delivered or guarantee cleanup after a crash, abrupt termination or an unresponsive backend.

## Current limitations

- No physical keyboard recording or real desktop playback in the lab.
- The lab does not share state with a separately launched MCP server.
- Real Windows input still requires an appropriately authorized local MCP client or Python owner. A ChatGPT-hosted browser cannot directly access a local stdio server by default.
- Real Windows and official MCP client verification remain release gates.
