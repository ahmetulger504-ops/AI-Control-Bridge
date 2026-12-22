# Changelog

## v0.1.0-alpha.3 (release candidate)

- Localize Codex setup and per-session real-input consent in Turkish for Turkish locales; retain English otherwise.

- Preserve UTF-8 BOM, Windows line endings, and unrelated entries when managing a local Codex connection.
- Explain invalid UTF-8, malformed TOML, and oversized settings without exposing
  the contents or replacing the existing file.
- Refuse to replace a settings path that is a symbolic link or directory.
- Create private backup files on POSIX; on Windows, backups inherit folder permissions.
- Run the Windows installer workflow on the Codex diagnostics development branch.

## v0.1 (Python 0.1.0a1)

First public alpha candidate from the supplied 0.4 development snapshot.
Bounds persistent leases and raw chords, redacts invalid input errors, and
adds installation and genuine MCP stdio smoke checks. Not a stable release.

## 0.4.0a1 - 2026-12-16

- Add standalone Tk Control Lab for non-invasive preview, simulated replay, status and stop/lock/resume.
- Add versioned JSON plan import/export, size/shape limits, duplicate-field rejection and exclusive file creation; reject text entry in saved plans.
- Add MCP `preview_sequence` and latched `pause_input`; local-only Python re-arm.
- Canonicalize duplicate virtual-key aliases to prevent competing leases for the same key.
- Bound dry-run event retention, with dropped-event counters and clear controls.
- Add privacy-minimized CLI diagnostics and dry-run plan commands.
- Add regression and real Tk widget tests (Xvfb); 117 pass, 2 SDK tests skip locally.
- Preserve live Windows backend and existing MCP tool surface. Windows/MCP validation is still pending.

## 0.3.0a1 - 2026-12-16

- Added opaque token-based persistent input leases (`acquire_keys`, `acquire_mouse`, `release_lease`) for isolated ownership across overlapping MCP calls.
- Added bounded concurrent action groups (`run_parallel`) for up to eight keyboard holds and at most one mouse hold/drag action.
- Added virtual-desktop coordinate bounds, including negative origins for secondary monitors.
- Added relative pointer movement with bounded deltas.
- Added bounded Unicode text input and ensured the recording backend stores only the text length, never the content.
- Added vertical and horizontal wheel input.
- Hardened Unicode `SendInput` batching and partial-send key-up recovery.
- Extended sequence validation to account for estimated Unicode text-entry time and simulated relative-pointer destinations before side effects.
- Added controller, backend, concurrency, privacy, and MCP integration tests.
- Updated bilingual documentation, security model, tool reference, and Windows test plan.

## 0.2.0a1 - 2026-12-16

- Reworked key and mouse state tracking into independent per-operation leases.
- Prevented overlapping holds and action-sequence cleanup from releasing another operation's inputs.
- Added full sequence pre-validation, strict field allow-lists, and a 120-second aggregate runtime budget.
- Enforced the configured watchdog limit on bounded holds.
- Improved emergency-stop reporting and retry behavior after a backend release failure.
- Added a non-invasive recording backend and `--dry-run` server mode.
- Added capability discovery, expanded CLI diagnostics, and a context-manager API.
- Added additional concurrency, cleanup, validation, and recovery tests.

## 0.1.0a1 - 2026-12-16

- Initial Windows-first alpha scaffold.
- Added allow-listed key and mouse input operations.
- Added bounded holds, sequence limits, watchdog auto-release, and emergency stop.
- Added local MCP `stdio` server and bilingual setup documentation.
- Added mock-backend unit tests and cross-platform CI workflow.
