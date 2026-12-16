"""Exercise real Tk widgets when an X/Windows display is available."""
from __future__ import annotations

import time

import pytest

from aicontrolbridge.dashboard import launch_dashboard


def test_dashboard_widgets_preview_stop_resume(monkeypatch):
    tk = pytest.importorskip('tkinter')
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('Tk display unavailable; run with xvfb-run on Linux.')
    errors = []
    seen = []
    original_mainloop = root.mainloop
    monkeypatch.setattr(tk, 'Tk', lambda: root)

    def walk(widget):
        for child in widget.winfo_children():
            yield child
            yield from walk(child)

    def run_flow():
        try:
            widgets = list(walk(root))
            buttons = {w.cget('text'): w for w in widgets if w.winfo_class() == 'TButton'}
            buttons['Preview'].invoke()
            assert any('Validated 3 steps' in w.cget('text') for w in widgets
                       if w.winfo_class() == 'TLabel')
            review = next(w for w in widgets
                          if w.winfo_class() == 'Text' and str(w.cget('state')) == 'disabled')
            assert 'Hold keys (2 keys, 2 s)' in review.get('1.0', 'end-1c')
            assert 'SHIFT' not in review.get('1.0', 'end-1c')
            editor = next(w for w in widgets
                          if w.winfo_class() == 'Text' and str(w.cget('state')) == 'normal')
            editor.insert('end', '\n')
            root.update()
            assert 'Plan changed' in review.get('1.0', 'end-1c')
            buttons['Preview'].invoke()
            assert 'Hold keys (2 keys, 2 s)' in review.get('1.0', 'end-1c')
            buttons['Run simulation'].invoke()
            deadline = time.monotonic() + 1
            while time.monotonic() < deadline:
                root.update()
                if any('Keys: W' in w.cget('text') for w in widgets
                       if w.winfo_class() == 'TLabel'):
                    seen.append('running')
                    break
                time.sleep(.02)
            assert seen == ['running']
            buttons['STOP / LOCK'].invoke()
            root.after(200, finish)
        except BaseException as exc:
            errors.append(exc)
            root.destroy()

    def finish():
        try:
            widgets = list(walk(root))
            assert any('LOCKED' in w.cget('text') for w in widgets
                       if w.winfo_class() == 'TLabel')
            for w in widgets:
                if w.winfo_class() == 'TButton' and w.cget('text') == 'Resume':
                    w.invoke()
            root.update()
            seen.append('resumed')
        except BaseException as exc:
            errors.append(exc)
        finally:
            close_cmd = root.protocol('WM_DELETE_WINDOW')
            root.tk.call(close_cmd)

    def mainloop():
        root.after(150, run_flow)
        root.after(5000, root.destroy)
        original_mainloop()

    monkeypatch.setattr(root, 'mainloop', mainloop)
    launch_dashboard()
    assert not errors, errors
    assert seen == ['running', 'resumed']
