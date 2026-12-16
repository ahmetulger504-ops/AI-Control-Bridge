# Contributing

Thanks for considering a contribution to AI Control Bridge.

## Development setup

1. Use Windows 10/11 for real input integration. Unit tests also run on other platforms because they use a mock backend.
2. Install Python 3.11 or newer.
3. Create and activate a virtual environment.
4. Run `python -m pip install -e ".[dev]"`.
5. Run `python -m pytest` and `ruff check .`.

## Contribution guidelines

- Open an issue before large architectural changes.
- Add tests for behavior changes.
- Keep the default transport local `stdio`; do not add a network listener without a security design review.
- Never add shell execution, arbitrary process launching, credential collection, stealth, or security-control bypasses.
- Keep input release and emergency-stop behavior reliable.
- Add concurrency tests for tokenized leases and parallel action groups.
- Never store or log typed text; recording backends may store only non-sensitive summaries.
- Document platform-specific limitations, especially mixed-DPI multi-monitor behavior.

## Pull requests

Describe the problem, the change, the tests run, and any Windows-only manual checks. Include screenshots or short recordings only when they materially help review.
