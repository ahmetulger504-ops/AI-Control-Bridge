# Test Plan

## Automated checks

Run on every change:

```powershell
python -m pytest
ruff check .
```

The automated suite uses fake and recording backends. It validates controller behavior without injecting real input. CI runs on Windows and Ubuntu with Python 3.11, 3.12, and 3.13. CI installs the declared official MCP SDK dependency so the in-memory integration tests should execute rather than skip.

## Manual Windows integration checks

Perform only in a safe, visible desktop session. Save work first and keep the MCP host's `emergency_stop` tool available. Do not test in a game with anti-cheat, an elevated/security desktop, a password field, or an application where accidental input could cause loss. Start with dry-run mode before real input.

1. Run `aicb doctor`; record Windows edition/build, Python version, and MCP SDK version.
2. Run `aicb serve --dry-run` or set `AICB_DRY_RUN=1` for MCP Inspector; verify the server starts and tools are discoverable.
3. Call `get_capabilities`; verify virtual-desktop left/top/width/height and supported keys.
4. Stop the dry-run server and start the real server in a visible desktop session.
5. Call `get_status`; confirm no held inputs are reported.
6. Call `hold_key` with `F24` for 1 second; confirm the tool returns and the key is released.
7. Call `hold_keys` with `SHIFT` and `W` for 1 second; confirm both are released.
8. Call `acquire_keys` for `W`, store the returned token, and verify `get_status` shows the key. Call `release_lease` with the token and verify only its owned input is released.
9. Acquire two leases that both include `W`; release the first token and confirm `W` remains held until the second token is released.
10. Call `run_parallel` with a short `W` hold, a shorter `SHIFT` hold, and a short mouse drag in a harmless blank area. Verify all actions complete and all inputs are released.
11. Repeat a `run_parallel` group and call `emergency_stop` while it is active. Verify all inputs are released and the group terminates.
12. Call `type_text` in a harmless blank text editor with non-sensitive text containing Turkish characters and an emoji. Confirm exact Unicode output and confirm the text does not appear in application logs or dry-run history.
13. Call `scroll_mouse` with vertical and horizontal deltas; verify direction and bounded movement.
14. Test a short relative pointer movement and a drag on each monitor, including a secondary monitor with negative origin if present.
15. Test 100%, 125%, 150%, and 200% display scaling where available. Record any coordinate mismatch.
16. Deliberately omit `release_lease` and verify the watchdog releases the tokenized input at its configured deadline. Do not exceed 30 seconds.
17. Close the MCP host; verify the server exits and attempts to release tracked inputs.
18. Test in a second supported MCP host and record schema/tool discovery differences.

Never run the real-input test matrix unattended. If any key or button appears stuck, use `emergency_stop` and then close the server.
