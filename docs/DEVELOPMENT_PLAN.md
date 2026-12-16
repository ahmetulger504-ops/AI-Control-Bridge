# Development Plan

## Previous milestone: 0.3.0a1 input ownership and concurrency alpha

### Completed

- Independent per-operation key/button leases.
- Persistent opaque tokens for `acquire_keys`, `acquire_mouse`, and `release_lease`.
- Bounded parallel groups for keyboard holds and one mouse action.
- Peer cancellation after a worker failure and global emergency-stop interruption.
- Virtual desktop coordinate model with negative secondary-monitor origins.
- Relative pointer movement, vertical/horizontal scrolling, and bounded Unicode text input.
- Recording backend that retains only text length, not text content.
- Win32 Unicode partial-send recovery and fixed-width structure tests.
- Expanded automated test suite and bilingual documentation.

### Next milestone: real Windows integration

1. Install on a physical Windows 10/11 machine.
2. Run all automated tests and Ruff lint; ensure MCP integration tests do not skip.
3. Validate F24, modifier chords, overlapping leases, token release, and emergency stop.
4. Validate parallel key holds plus one mouse drag and peer cancellation.
5. Verify Unicode text, wheel input, and relative pointer motion in a harmless text editor/desktop.
6. Confirm virtual desktop coordinates across all monitors and display scaling settings.
7. Run MCP Inspector and at least one real MCP host end-to-end.
8. Record environment details and publish a reproducible test report.

### Following milestone: usability

- Optional tray app with visible held-input status and emergency stop.
- Action recorder with reviewable/editable sequences.
- Exportable diagnostics that exclude typed text and screen contents.
- Clear host setup guides and first-time setup checks.

### Explicit non-goals

- No screen capture, OCR, webcam, or microphone access in this milestone.
- No arbitrary shell/process execution.
- No remote HTTP listener.
- No stealth or anti-cheat bypass.
- No unattended game automation.

## Current milestone: 0.4.0a1

Standalone dry-run lab, versioned plans, bounded trace, latched pause and safe diagnostic output. See CONTROL_LAB.md and TEST_RESULTS.md.
