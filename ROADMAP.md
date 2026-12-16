# Roadmap

## 0.3.x - Input ownership and concurrency alpha (completed in source)
- [x] Tokenized persistent key/button leases with isolated release
- [x] Parallel bounded key holds plus one mouse action
- [x] Peer cancellation when a parallel action fails
- [x] Virtual-desktop coordinate bounds and negative secondary-monitor origins
- [x] Relative pointer movement
- [x] Bounded Unicode text entry with no text-content logging
- [x] Vertical and horizontal scrolling
- [x] Win32 Unicode partial-send recovery tests
- [x] Expanded controller and backend tests
- [ ] Run official MCP in-memory tests in CI and a real host on Windows
- [ ] Verify physical Windows 10/11 behavior across DPI scales and monitor layouts

## 0.4.x - Windows integration and usability (current)
- [ ] Explicit, user-confirmed Windows smoke-test utility
- [ ] Optional tray/status UI with a visible emergency-stop affordance
- [x] Standalone simulated JSON plan editor and replay (no physical recording)
- [x] Latched pause and redacted preview
- [x] Bounded synthetic event history
- [ ] Shared live session dashboard with local operator authorization
- [x] Privacy-minimized CLI diagnostics (stdout; can be redirected to a file)
- [ ] Host-specific setup guides and example configurations

## 0.5.x - Developer ecosystem
- [ ] Publish a typed, versioned Python API reference
- [ ] Add compatibility tests for selected MCP hosts
- [ ] Add contributor onboarding issues and first-good-issue labels
- [ ] Publish signed release artifacts and checksums

## Later
- [ ] Evaluate macOS and Linux input backends independently
- [ ] Add screen-reading/OCR only after a separate privacy and permission design
- [ ] Consider remote transports only after authentication and threat-model review
