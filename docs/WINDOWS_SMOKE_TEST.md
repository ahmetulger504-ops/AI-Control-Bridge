# Windows 10/11 Smoke-Test Record

This is a fill-in test record for a physical Windows machine. The current development container is Linux and cannot claim these tests have passed.

## Environment

- Windows edition/build: _not yet recorded_
- Python version: _not yet recorded_
- MCP Python SDK version: _not yet recorded_
- CPU architecture: _not yet recorded_
- Displays and layout: _not yet recorded_
- Scaling percentages: _not yet recorded_
- MCP host / Inspector version: _not yet recorded_

## Test results

| Test | Expected result | Result | Notes |
|---|---|---|---|
| `aicb doctor` | Reports environment and SDK | Not run | |
| MCP tool discovery | All documented tools appear | Not run | |
| F24 one-second hold | Key-up follows key-down | Not run | |
| Modifier hotkey | All chord keys release | Not run | |
| Unicode text | Turkish characters and emoji type correctly | Not run | |
| Vertical scroll | Page scrolls in expected direction | Not run | |
| Horizontal scroll | Horizontal content moves | Not run | |
| Relative pointer move | Pointer moves by requested delta | Not run | |
| Multi-monitor bounds | Negative origins and edges work | Not run | |
| Persistent lease | Only selected token's inputs release | Not run | |
| Parallel keyboard + mouse | Both actions overlap and clean up | Not run | |
| Emergency stop | Active holds cancel and release | Not run | |
| Watchdog timeout | Omitted key-up is repaired | Not run | |
| Shutdown cleanup | Server attempts to release all inputs | Not run | |

Do not mark a test passed without performing it on the target Windows system. Attach no screenshots containing private information.
