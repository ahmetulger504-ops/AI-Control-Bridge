from __future__ import annotations

import sys

from aicontrolbridge import __version__
from aicontrolbridge.cli import main


def run_cli(monkeypatch, capsys, *arguments):
    monkeypatch.setattr(sys, "argv", ["aicb", *arguments])
    main()
    return capsys.readouterr().out


def test_cli_version_command(monkeypatch, capsys):
    assert run_cli(monkeypatch, capsys, "version").strip() == __version__


def test_cli_doctor_reports_platform_and_sdk(monkeypatch, capsys):
    output = run_cli(monkeypatch, capsys, "doctor")
    assert "AI Control Bridge" in output
    assert "Python:" in output
    assert "MCP SDK:" in output


def test_cli_keys_command_lists_supported_keys(monkeypatch, capsys):
    output = run_cli(monkeypatch, capsys, "keys")
    assert "W" in output.splitlines()
    assert "F24" in output.splitlines()


def test_cli_serve_forwards_dry_run_and_safety_limit(monkeypatch):
    import aicontrolbridge.server as server_module

    captured = {}

    def fake_serve(*, dry_run, max_hold_seconds):
        captured["dry_run"] = dry_run
        captured["max_hold_seconds"] = max_hold_seconds

    monkeypatch.setattr(server_module, "main", fake_serve)
    monkeypatch.setattr(sys, "argv", ["aicb", "serve", "--dry-run", "--max-hold-seconds", "5"])
    main()
    assert captured == {"dry_run": True, "max_hold_seconds": 5.0}


def test_module_cli_version_runs_in_subprocess():
    import os
    import subprocess
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    env = {**os.environ, "PYTHONPATH": str(root / "src")}
    result = subprocess.run([sys.executable, "-m", "aicontrolbridge", "version"],
                            env=env, capture_output=True, text=True, check=True)
    assert result.stdout.strip() == __version__
