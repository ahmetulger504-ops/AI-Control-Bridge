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

def test_cli_plan_text_preview_summarizes_without_injecting(monkeypatch, capsys, tmp_path):
    import json

    from aicontrolbridge.backends.recording import RecordingBackend

    def unexpected_input(*args, **kwargs):
        raise AssertionError("Preview attempted to execute a plan")

    monkeypatch.setattr(RecordingBackend, "key_down", unexpected_input)
    monkeypatch.setattr(RecordingBackend, "move_mouse", unexpected_input)
    plan = tmp_path / "do-not-print-path.json"
    plan.write_text(json.dumps({
        "schema_version": 1,
        "steps": [
            {"action": "hold_keys", "keys": ["F24", "SHIFT"], "duration": 0.4},
            {"action": "move_mouse", "x": 432, "y": 123},
            {"action": "wait", "duration": 0.1},
        ],
    }), encoding="utf-8")
    output = run_cli(monkeypatch, capsys, "preview", "--plan", str(plan), "--format", "text")
    assert "no keyboard or mouse input sent" in output
    assert "Steps: 3 | Estimated duration: 0.5 s" in output
    assert "1. Hold keys (2 keys, 0.4 s)" in output
    assert "2. Move the pointer" in output
    assert "3. Wait (0.1 s)" in output
    assert "Validation is not authorization" in output
    for secret in ("F24", "SHIFT", "432", "123", plan.name):
        assert secret not in output
    raw_preview = json.loads(run_cli(monkeypatch, capsys, "preview", "--plan", str(plan)))
    assert raw_preview["step_count"] == 3
    assert raw_preview["steps"][0] == {"action": "hold_keys", "duration": 0.4, "key_count": 2}


def test_cli_plan_preview_text_rejects_bad_plan_without_leaking(monkeypatch, capsys, tmp_path):
    import pytest

    plan = tmp_path / "secret-path.json"
    plan.write_text(
        '{"schema_version":1,"steps":[{"action":"hold_keys","keys":["DO-NOT-ECHO"],"duration":2}]}',
        encoding="utf-8",
    )
    with pytest.raises(SystemExit) as caught:
        run_cli(monkeypatch, capsys, "preview", "--plan", str(plan), "--format", "text")
    assert caught.value.code == 2
    output = capsys.readouterr()
    assert output.out == ""
    assert "Plan rejected" in output.err
    assert "DO-NOT-ECHO" not in output.err
    assert plan.name not in output.err


def test_cli_text_format_requires_preview(monkeypatch, capsys):
    import pytest

    with pytest.raises(SystemExit) as caught:
        run_cli(monkeypatch, capsys, "replay", "--format", "text")
    assert caught.value.code == 2
    assert "only available for preview" in capsys.readouterr().err


def test_cli_plan_review_warns_about_unpaired_steps_and_hides_inputs(
    monkeypatch, capsys, tmp_path,
):
    import json

    plan = tmp_path / "do-not-expose.json"
    plan.write_text(json.dumps({
        "schema_version": 1,
        "steps": [
            {"action": "key_down", "key": "CONTROL"},
            {"action": "key_up", "key": "CTRL"},
            {"action": "mouse_up", "button": "right"},
            {"action": "key_down", "key": "F24"},
            {"action": "key_down", "key": "f24"},
            {"action": "mouse_down", "button": "middle"},
        ],
    }), encoding="utf-8")
    output = run_cli(monkeypatch, capsys, "preview", "--plan", str(plan), "--format", "text")
    assert "Step 3: releases a mouse button not previously pressed in this plan." in output
    assert "Step 4: presses a key with no explicit release before cleanup." in output
    assert "Step 5: repeats a key press before a release." in output
    assert "Step 6: presses a mouse button with no explicit release before cleanup." in output
    assert "Step 2:" not in output
    for hidden in ("CONTROL", "CTRL", "F24", "right", "middle", plan.name):
        assert hidden not in output
    plain_json = json.loads(run_cli(monkeypatch, capsys, "preview", "--plan", str(plan)))
    assert plain_json["step_count"] == 6
    assert "warnings" not in plain_json
