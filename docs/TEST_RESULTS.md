# v0.1 candidate test evidence

Validation date: 2026-12-16. Linux x86-64, Python 3.12.16, MCP SDK 2.3.0.

| Check | Result |
| --- | --- |
| Pytest | 120 passed, 0 failed, 1 skipped |
| Official SDK integration | 2 in-process MCP tests passed |
| Line coverage | 83% (1,209 of 1,464 statements) |
| Installed wheel | Fresh venv install and `pip check` passed |
| MCP over actual subprocess stdio | 25 tools discovered; dry-run hold and release passed |
| Ruff and Bandit | Final lint passed; no Bandit source findings |
| Dependency audit | pip-audit found no known advisories in the 37 audited packages; the unpublished project itself was source-scanned separately |
| Win32 mocked unit tests | 6 passed |
| Real Tk UI | Skipped: isolated X server could not open a local socket |
| Physical Windows input, mixed DPI and focus | Not verified |
| Windows/Linux GitHub Actions | First CI: all six Python/OS matrix jobs passed ([run](https://github.com/ahmetulger504-ops/AI-Control-Bridge/actions/runs/49784781801)); release is gated by CI on the final commit |
| Actual Control Lab capture | Linux CI photo-free Xvfb capture; [PNG](images/control-lab.png) |

The original development archive reported 117 passed, 2 skipped and 87% coverage
with Xvfb. That is historical, not an independent result from this environment.
The lower coverage above excludes the virtual-display GUI test; the two MCP SDK
checks did run. See [Windows smoke test](WINDOWS_SMOKE_TEST.md) for a safe plan.

## Security and scope

Source-level review and a scoped secret-marker scan found no credential or personal
contact markers. The review added a raw chord bound, a persistent lease limit and
non-reflective error messages. This is not a security certification. Host logging,
focus changes and sudden process termination are outside the controller's guarantees.
