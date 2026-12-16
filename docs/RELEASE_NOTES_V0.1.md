# AI Control Bridge v0.1 (pre-release)

First public alpha candidate. It preserves the supplied development snapshot's
timed and overlapping keyboard/mouse actions, token-scoped leases, Unicode input,
JSON plans, CLI/Python SDK, local stdio MCP, and simulation-only Control Lab.

This version limits raw chord size and the number of persistent leases, and
avoids reflecting unexpected fields and malformed key names in errors.
The MCP Inspector launcher now defaults to simulation.

## Install and test

Use Python 3.11 or newer. Install the wheel, then start with dry-run:

```sh
python -m pip install ./ai_control_bridge-0.1.0a1-py3-none-any.whl
aicb version
aicb serve --dry-run
```

From source: `python -m pip install -e ".[dev]"`, `ruff check .`, and
`python -m pytest --cov=aicontrolbridge`. See the repository's test report for
conditions and results specific to the candidate commit.

## Known limits

Physical Windows input has not been verified. Real input is Windows-only;
Linux and macOS do not have real-input backends. The standalone Tk Control Lab
never emits physical input. Input depends on application focus and OS policy;
it does not bypass app or OS controls. A hard kill or power loss can prevent
watchdog cleanup. This project does not modify the built-in ChatGPT Computer
Use system. The first release must be marked pre-release, not stable.
