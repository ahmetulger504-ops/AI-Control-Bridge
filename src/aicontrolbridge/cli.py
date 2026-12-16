"""Command-line utilities for AI Control Bridge."""

from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import json
import os
import sys
from pathlib import Path

from aicontrolbridge import __version__
from aicontrolbridge.keys import supported_keys


def _mcp_version() -> str:
    try:
        return importlib.metadata.version("mcp")
    except importlib.metadata.PackageNotFoundError:
        return "not installed"


def _doctor() -> None:
    print(f"AI Control Bridge: {__version__}")
    print(f"Python: {sys.version.split()[0]}")
    print(f"Platform: {sys.platform}")
    print(f"MCP SDK: {_mcp_version()}")
    print(f"Supported key names: {len(supported_keys())}")
    if os.name == "nt":
        print("Windows input backend: supported (runtime initialization not yet tested here)")
    else:
        print("Windows input backend: unavailable on this platform")
        print("Use --dry-run for a non-invasive MCP wiring check.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="aicb", description="AI Control Bridge utilities")
    parser.add_argument(
        "command",
        nargs="?",
        choices=(
            "version", "doctor", "keys", "serve", "dashboard", "preview", "replay", "diagnostics",
            "codex-setup",
        ),
        default="doctor",
    )
    parser.add_argument("--plan", type=Path, help="Local JSON plan for preview or replay.")
    parser.add_argument(
        "--format", choices=("json", "text"), default=None,
        help="Preview output: json (default) or a redacted human-readable text summary.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--confirm-real", action="store_true",
        help="Ask locally before allowing real desktop input (serve only).",
    )
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Record requested input without controlling the real desktop (serve only).",
    )
    parser.add_argument(
        "--max-hold-seconds",
        type=float,
        default=30.0,
        help="Maximum lifetime of any held input (0.1 to 30 seconds).",
    )
    args = parser.parse_args()
    if args.format is not None and args.command != "preview":
        parser.error("--format is only available for preview.")

    if args.confirm_real and args.command != "serve":
        parser.error("--confirm-real is only available for serve.")
    if args.command == "codex-setup":
        from aicontrolbridge.codex_setup import launch_setup

        try:
            launch_setup()
        except ValueError as exc:
            parser.error(str(exc))
        return

    if args.command == "version":
        print(__version__)
        return
    if args.command == "keys":
        print("\n".join(supported_keys()))
        return
    if args.command == "doctor":
        _doctor()
        return
    if args.command == "diagnostics":
        # Intentionally omit hostnames, account data, paths, screen layout and input history.
        print(json.dumps({"version": __version__, "python": sys.version.split()[0],
                          "platform": sys.platform, "mcp_sdk": _mcp_version(),
                          "tkinter_available": importlib.util.find_spec("tkinter") is not None,
                          "windows_backend_supported": os.name == "nt",
                          "live_input_tested": False}, indent=2))
        return
    if args.command == "dashboard":
        from aicontrolbridge.dashboard import launch_dashboard

        launch_dashboard()
        return
    if args.command in {"preview", "replay"}:
        from aicontrolbridge.backends.recording import RecordingBackend
        from aicontrolbridge.controller import InputController
        from aicontrolbridge.plan_review import format_plan_review
        from aicontrolbridge.plans import load_plan

        if args.plan is None:
            parser.error("--plan is required for preview and replay.")
        try:
            backend = RecordingBackend()
            with InputController(backend, max_hold_seconds=args.max_hold_seconds) as ctl:
                steps = load_plan(args.plan)
                output = ctl.preview_sequence(steps)
                if args.command == "replay":
                    result = ctl.run_sequence(steps)
                    output = {"ok": True, "mode": "dry-run", "steps_completed":
                              result["steps_completed"], "trace": backend.trace_summary()}
            if args.format == "text":
                print(format_plan_review(output, steps))
            else:
                print(json.dumps(output, indent=2))
        except (ValueError, OSError, RuntimeError) as exc:
            parser.error(f"Plan rejected: {type(exc).__name__}")
        return
    if args.command == "serve":
        from aicontrolbridge.server import main as serve

        dry_run = args.dry_run or bool(getattr(sys, "frozen", False))
        max_hold = args.max_hold_seconds
        if args.confirm_real:
            from aicontrolbridge.codex_setup import confirm_real

            dry_run = not confirm_real()
            max_hold = min(max_hold, 10.0)
        serve(dry_run=dry_run, max_hold_seconds=max_hold)


if __name__ == "__main__":
    main()
