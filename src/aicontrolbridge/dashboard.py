"""Standalone dry-run control lab. Uses no live input, hooks, or network listener."""
from __future__ import annotations

import json
import queue
import threading
from pathlib import Path
from typing import Any

from aicontrolbridge.backends.recording import RecordingBackend
from aicontrolbridge.controller import InputController
from aicontrolbridge.plan_review import format_plan_review
from aicontrolbridge.plans import load_plan, parse_plan, save_plan, serialize_plan

DEMO = {"schema_version": 1, "steps": [
    {"action": "hold_keys", "keys": ["W", "SHIFT"], "duration": 2},
    {"action": "move_mouse_relative", "dx": 100, "dy": 40},
    {"action": "wait", "duration": 0.2},
]}


class LabSession:
    """One isolated simulation session, usable without a graphical display."""

    def __init__(self) -> None:
        self.backend = RecordingBackend()
        self.controller = InputController(self.backend)
        self.results: queue.Queue[tuple[bool, str]] = queue.Queue()
        self.worker: threading.Thread | None = None

    @property
    def busy(self) -> bool:
        return self.worker is not None and self.worker.is_alive()

    def preview(self, source: str) -> dict[str, Any]:
        return self.controller.preview_sequence(parse_plan(source))

    def review(self, source: str) -> tuple[dict[str, Any], str]:
        """Validate once and produce the same redacted review as the CLI."""
        steps = parse_plan(source)
        report = self.controller.preview_sequence(steps)
        return report, format_plan_review(report, steps)

    def start(self, source: str) -> None:
        if self.busy:
            raise RuntimeError("A simulation is already running.")
        steps = parse_plan(source)
        self.controller.preview_sequence(steps)
        if self.controller.get_status()['paused']:
            raise RuntimeError("Resume the session before starting another simulation.")

        def run() -> None:
            try:
                result = self.controller.run_sequence(steps)
                self.results.put((True, f"Completed {result['steps_completed']} steps."))
            except Exception as exc:
                self.results.put((False, type(exc).__name__))

        self.worker = threading.Thread(target=run, daemon=True, name='aicb-lab')
        self.worker.start()

    def stop(self) -> dict[str, Any]:
        return self.controller.pause_input()

    def resume(self) -> None:
        if self.busy:
            raise RuntimeError("Wait for cancellation to complete before resuming.")
        self.controller.resume_input()

    def close(self) -> None:
        self.controller.close()
        if self.worker is not None:
            self.worker.join(timeout=1)


def launch_dashboard() -> None:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title('AI Control Bridge | Control Lab')
    root.geometry('1020x690')
    root.minsize(760, 560)
    lab = LabSession()
    root.columnconfigure(0, weight=1)
    root.rowconfigure(1, weight=1)
    heading = ttk.Frame(root, padding=12)
    heading.grid(row=0, column=0, sticky='ew')
    ttk.Label(heading, text='AI CONTROL BRIDGE  /  CONTROL LAB',
              font=('TkDefaultFont', 17, 'bold')).pack(anchor='w')
    ttk.Label(heading, text='SIMULATION ONLY • No real keyboard or mouse input').pack(anchor='w')
    panes = ttk.Panedwindow(root, orient='horizontal')
    panes.grid(row=1, column=0, sticky='nsew', padx=12)
    left, right = ttk.Frame(panes, padding=8), ttk.Frame(panes, padding=8)
    panes.add(left, weight=3)
    panes.add(right, weight=2)
    ttk.Label(left, text='Versioned JSON action plan').pack(anchor='w')
    editor = tk.Text(left, wrap='none', undo=True, width=55, height=15, font='TkFixedFont')
    editor.pack(fill='both', expand=True, pady=5)
    editor.insert('1.0', json.dumps(DEMO, indent=2))
    ttk.Label(right, text='Live simulation status').pack(anchor='w')
    status = tk.StringVar(value='Ready')
    ttk.Label(right, textvariable=status, justify='left', wraplength=350).pack(anchor='w', pady=8)
    ttk.Label(right, text='Safe plan preview').pack(anchor='w')
    review_panel = ttk.Frame(right)
    review_panel.pack(fill='x', pady=(2, 8))
    review_output = tk.Text(review_panel, wrap='word', height=8, width=36, state='disabled')
    review_scroll = ttk.Scrollbar(review_panel, orient='vertical', command=review_output.yview)
    review_output.configure(yscrollcommand=review_scroll.set)
    review_scroll.pack(side='right', fill='y')
    review_output.pack(side='left', fill='both', expand=True)
    ttk.Label(right, text='Synthetic events (last 20)').pack(anchor='w')
    trace = tk.Listbox(right, height=10, font='TkFixedFont')
    trace.pack(fill='both', expand=True)
    notice = tk.StringVar(value='Preview a plan before running. Do not enter sensitive sequences.')
    ttk.Label(root, textvariable=notice, padding=10, wraplength=950).grid(row=3, sticky='ew')
    buttons = ttk.Frame(root, padding=12)
    buttons.grid(row=2, sticky='ew')

    def source() -> str:
        return editor.get('1.0', 'end-1c')

    def action(func: Any) -> None:
        try:
            func()
        except Exception as exc:
            # Do not echo arbitrary plan contents in dialogs or application logs.
            messagebox.showerror('Control Lab', f'Action rejected: {type(exc).__name__}')

    def show_review(message: str) -> None:
        review_output.configure(state='normal')
        review_output.delete('1.0', 'end')
        review_output.insert('1.0', message)
        review_output.configure(state='disabled')
        review_output.yview_moveto(0)

    show_review('Select Preview to review the current plan. No input is sent.')
    editor.edit_modified(False)

    def invalidate_review(_event: tk.Event) -> None:
        if editor.edit_modified():
            editor.edit_modified(False)
            show_review('Plan changed. Select Preview again.')

    editor.bind('<<Modified>>', invalidate_review)

    def preview() -> None:
        show_review('No review available for this plan.')
        report, summary = lab.review(source())
        show_review(summary)
        notice.set(f"Validated {report['step_count']} steps; estimated "
                   f"{report['estimated_seconds']}s. No input sent.")

    def open_file() -> None:
        filename = filedialog.askopenfilename(filetypes=[('JSON plan', '*.json')])
        if filename:
            steps = load_plan(Path(filename))
            document = serialize_plan(steps, lab.controller)
            editor.delete('1.0', 'end')
            editor.insert('1.0', document)
            notice.set('Plan loaded and validated. Not executed.')

    def save_file() -> None:
        filename = filedialog.asksaveasfilename(defaultextension='.json',
                                               filetypes=[('JSON plan', '*.json')])
        if filename:
            save_plan(Path(filename), parse_plan(source()), lab.controller)
            notice.set('Plan saved locally. Existing files are never overwritten.')

    def clear() -> None:
        if lab.busy:
            raise RuntimeError('Cannot clear an active simulation.')
        lab.backend.clear_trace()

    controls = [('Open', open_file), ('Save new', save_file), ('Preview', preview),
                ('Run simulation', lambda: lab.start(source())), ('STOP / LOCK', lab.stop),
                ('Resume', lab.resume), ('Clear trace', clear)]
    for label, func in controls:
        ttk.Button(buttons, text=label, command=lambda f=func: action(f)).pack(side='left', padx=2)
    root.bind('<Escape>', lambda _: action(lab.stop))

    def refresh() -> None:
        state = lab.controller.get_status()
        held = ', '.join(f"{k['key']} ({k['auto_release_in']}s)" for k in state['held_keys'])
        mouse = ', '.join(b['button'] for b in state['held_mouse_buttons'])
        counts = lab.backend.trace_summary()
        status.set(f"{'LOCKED' if state['paused'] else 'READY'} | "
                   f"{'RUNNING' if lab.busy else 'IDLE'}\n"
                   f"Keys: {held or 'none'}\nMouse: {mouse or 'none'}\n"
                   f"Events: {counts['total']} / dropped: {counts['dropped']}")
        trace.delete(0, 'end')
        for event in lab.backend.snapshot()[-20:]:
            trace.insert('end', ' '.join(map(str, event)))
        try:
            while True:
                ok, result = lab.results.get_nowait()
                notice.set(result if ok else f'Simulation stopped: {result}')
        except queue.Empty:
            pass
        root.after(100, refresh)

    def close() -> None:
        lab.close()
        root.destroy()

    root.protocol('WM_DELETE_WINDOW', close)
    refresh()
    root.mainloop()
