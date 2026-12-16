# Alpha Release Checklist

## Before publishing

- [ ] Run `python -m pip install -e ".[dev]"` on Windows 10/11.
- [ ] Run `python -m pytest` and confirm both official MCP integration tests execute (not skip).
- [ ] Run `ruff check .`.
- [ ] Run the complete real-input checklist in `TEST_PLAN.md`.
- [ ] Verify `F24`, `SHIFT + W`, overlapping holds, tokenized leases, and emergency stop.
- [ ] Verify `run_parallel` with concurrent keyboard holds and one mouse action.
- [ ] Verify Unicode text input, scroll, relative movement, and virtual desktop coordinates.
- [ ] Verify watchdog cleanup after omitted `release_lease` / `key_up` / `mouse_up`.
- [ ] Verify one MCP Inspector session and one real MCP host.
- [ ] Record Windows build, Python/MCP versions, DPI scale, and monitor arrangement.
- [ ] Review `SECURITY_MODEL.md` and `SECURITY.md`.
- [ ] Update version and changelog.
- [ ] Build wheel and source archive.
- [ ] Publish SHA-256 checksums with the release artifacts.

## Do not publish a stable release if

- Any key or mouse button remains stuck after a successful emergency-stop test.
- The MCP integration tests fail or are skipped in the release environment.
- The release requires bypassing a Windows security boundary or anti-cheat mechanism.
- The only evidence is a fake-backend test; real Windows input must be verified first.
