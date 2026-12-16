from __future__ import annotations

import json
import time

import pytest

from aicontrolbridge.backends.recording import RecordingBackend
from aicontrolbridge.controller import InputController, OperationCancelled
from aicontrolbridge.dashboard import DEMO, LabSession
from aicontrolbridge.plans import load_plan, parse_plan, save_plan, serialize_plan


def plan(steps):
    return json.dumps({'schema_version': 1, 'steps': steps})


def test_aliases_share_physical_lease():
    backend = RecordingBackend()
    with InputController(backend) as ctl:
        a = ctl.acquire_keys(['CTRL', 'CONTROL'])
        b = ctl.acquire_keys(['control'])
        assert backend.snapshot() == [('key_down', 'CTRL')]
        ctl.release_lease(a['lease_id'])
        assert backend.snapshot() == [('key_down', 'CTRL')]
        ctl.release_lease(b['lease_id'])
        assert backend.snapshot()[-1] == ('key_up', 'CTRL')


@pytest.mark.parametrize('call', [
    lambda c: c.key_down('W'), lambda c: c.acquire_keys(['W']),
    lambda c: c.mouse_down(), lambda c: c.acquire_mouse(),
    lambda c: c.type_text('sample'), lambda c: c.move_mouse(10, 10),
    lambda c: c.move_mouse_relative(2, 2), lambda c: c.scroll_mouse(120),
    lambda c: c.hold_key('W', .05), lambda c: c.run_sequence([{'action': 'wait'}]),
    lambda c: c.run_parallel([{'action': 'hold_keys', 'keys': ['W'], 'duration': .05}]),
    lambda c: c.drag_mouse(0, 0, 10, 10, .1),
])
def test_pause_blocks_input_and_resume_restores(call):
    backend = RecordingBackend()
    with InputController(backend) as ctl:
        ctl.pause_input()
        assert ctl.get_status()['paused']
        with pytest.raises(OperationCancelled):
            call(ctl)
        assert backend.snapshot() == []
        ctl.emergency_stop()
        assert ctl.get_status()['paused']
        ctl.resume_input()
        ctl.tap_key('F24', .05)
        assert backend.snapshot() == [('key_down', 'F24'), ('key_up', 'F24')]


def test_pause_cleans_leases_and_read_only_still_works():
    with InputController(RecordingBackend()) as ctl:
        lease = ctl.acquire_keys(['W'])
        ctl.acquire_mouse()
        result = ctl.pause_input()
        assert result['ok'] and result['paused']
        assert not ctl.get_status()['held_keys']
        assert not ctl.get_status()['held_mouse_buttons']
        assert not ctl.release_lease(lease['lease_id'])['released']
        assert ctl.preview_sequence([{'action': 'wait'}])['paused']
        assert ctl.get_cursor_position()['ok']


def test_resume_requires_released_inputs():
    class Failing(RecordingBackend):
        def key_up(self, key):
            raise OSError('release failed')

    with InputController(Failing()) as ctl:
        ctl.key_down('W')
        assert not ctl.pause_input()['ok']
        with pytest.raises(RuntimeError, match='remain held'):
            ctl.resume_input()
        assert ctl.get_status()['paused']


def test_preview_is_redacted_and_noninvasive():
    backend = RecordingBackend()
    with InputController(backend) as ctl:
        result = ctl.preview_sequence([
            {'action': 'type_text', 'text': 'secret example'},
            {'action': 'hold_keys', 'keys': ['W', 'SHIFT'], 'duration': 2},
        ])
        assert result['step_count'] == 2
        assert result['estimated_seconds'] == 2.28
        assert result['steps'][0]['character_count'] == 14
        assert 'secret' not in repr(result)
        assert 'SHIFT' not in repr(result)
        assert not backend.snapshot()


def test_invalid_preview_never_injects():
    backend = RecordingBackend()
    with InputController(backend) as ctl:
        with pytest.raises(ValueError):
            ctl.preview_sequence([{'action': 'key_down', 'key': 'W'},
                                  {'action': 'move_mouse', 'x': 99999, 'y': 0}])
    assert not backend.snapshot()


@pytest.mark.parametrize('source', [
    '{}', '{"schema_version":true,"steps":[{}]}',
    '{"schema_version":2,"steps":[{}]}',
    '{"schema_version":1,"steps":[],"steps":[{}]}',
    '{"schema_version":1,"steps":[{"action":"wait","duration":NaN}]}',
    plan([{'action': 'type_text', 'text': 'secret'}]),
    plan([{'action': 'wait', 'text': 'secret'}]),
    plan([{'action': 'wait'}] * 26),
    plan([None]), ' ' * 32769, '[' * 1500 + ']' * 1500,
])
def test_plan_rejects_invalid_documents(source):
    with pytest.raises(ValueError):
        parse_plan(source)


def test_plan_save_and_load_without_overwrite(tmp_path):
    target = tmp_path / 'plan.json'
    steps = [{'action': 'hold_keys', 'keys': ['W'], 'duration': .05}]
    with InputController(RecordingBackend()) as ctl:
        assert parse_plan(serialize_plan(steps, ctl)) == steps
        save_plan(target, steps, ctl)
        assert load_plan(target) == steps
        with pytest.raises(FileExistsError):
            save_plan(target, steps, ctl)
        with pytest.raises(ValueError):
            save_plan(tmp_path / 'invalid.json', [{'action': 'shell'}], ctl)
    assert not (tmp_path / 'invalid.json').exists()


def test_oversized_file_rejected(tmp_path):
    target = tmp_path / 'huge.json'
    target.write_bytes(b' ' * 32769)
    with pytest.raises(ValueError):
        load_plan(target)


def test_recording_trace_is_bounded_and_snapshot_independent():
    backend = RecordingBackend(max_events=2)
    backend.key_down('W')
    backend.move_mouse(1, 1)
    backend.type_text('secret')
    assert backend.trace_summary() == {'total': 3, 'retained': 2, 'dropped': 1}
    assert backend.snapshot() == [('move_mouse', 1, 1), ('type_text', 6)]
    backend.events.clear()
    assert len(backend.snapshot()) == 2
    backend.clear_trace()
    assert backend.trace_summary() == {'total': 0, 'retained': 0, 'dropped': 0}


@pytest.mark.parametrize('limit', [0, -1, True, 1.5, 100001])
def test_recording_invalid_limits(limit):
    with pytest.raises(ValueError):
        RecordingBackend(max_events=limit)


def test_lab_preview_run_stop_resume():
    lab = LabSession()
    try:
        assert lab.preview(json.dumps(DEMO))['step_count'] == 3
        long_plan = plan([{'action': 'hold_keys', 'keys': ['W'], 'duration': 5}])
        lab.start(long_plan)
        deadline = time.monotonic() + 1
        while not lab.controller.get_status()['held_keys'] and time.monotonic() < deadline:
            time.sleep(.005)
        assert lab.controller.get_status()['held_keys']
        with pytest.raises(RuntimeError):
            lab.start(long_plan)
        lab.stop()
        assert lab.results.get(timeout=1) == (False, 'OperationCancelled')
        lab.worker.join(timeout=1)
        assert lab.controller.get_status()['paused']
        assert not lab.controller.get_status()['held_keys']
        with pytest.raises(RuntimeError):
            lab.start(long_plan)
        lab.resume()
        lab.start(plan([{'action': 'tap_key', 'key': 'F24', 'duration': .05}]))
        assert lab.results.get(timeout=1)[0]
    finally:
        lab.close()


def test_cli_preview_and_replay(monkeypatch, capsys, tmp_path):
    import sys

    from aicontrolbridge.cli import main

    file = tmp_path / 'plan.json'
    file.write_text(plan([{'action': 'tap_key', 'key': 'F24', 'duration': .05}]))
    for command in ('preview', 'replay'):
        monkeypatch.setattr(sys, 'argv', ['aicb', command, '--plan', str(file)])
        main()
        result = json.loads(capsys.readouterr().out)
        assert result['ok']
        if command == 'replay':
            assert result['mode'] == 'dry-run'
            assert result['trace']['total'] == 2


def test_diagnostics_excludes_personal_details(monkeypatch, capsys):
    import sys

    from aicontrolbridge.cli import main

    monkeypatch.setattr(sys, 'argv', ['aicb', 'diagnostics'])
    main()
    data = json.loads(capsys.readouterr().out)
    assert set(data) == {'version', 'python', 'platform', 'mcp_sdk', 'tkinter_available',
                         'windows_backend_supported', 'live_input_tested'}
    assert data['live_input_tested'] is False


def test_lab_review_reports_lock_and_actions_without_recording_inputs():
    lab = LabSession()
    try:
        lab.stop()
        before = lab.backend.snapshot()
        report, review = lab.review(plan([
            {"action": "mouse_down"},
            {"action": "mouse_up", "button": " LEFT "},
            {"action": "move_mouse", "x": 320, "y": 189},
        ]))
        assert report["paused"]
        assert "Input is locked" in review
        assert "3. Move the pointer" in review
        assert "Review warnings" not in review
        assert "LEFT" not in review and "320" not in review and "189" not in review
        assert lab.backend.snapshot() == before
    finally:
        lab.close()


def test_invalid_lab_review_cannot_generate_events():
    lab = LabSession()
    try:
        with pytest.raises(ValueError):
            lab.review(plan([
                {"action": "key_down", "key": "F24"},
                {"action": "move_mouse", "x": 999999, "y": 0},
            ]))
        assert not lab.backend.snapshot()
    finally:
        lab.close()
