"""Redacted, purely static review of an already validated saved plan."""

from __future__ import annotations

from typing import Any

from aicontrolbridge.keys import normalize_key

_PLAN_ACTION_LABELS = {
    "key_down": "Press a key",
    "key_up": "Release a key",
    "mouse_down": "Press a mouse button",
    "mouse_up": "Release a mouse button",
    "tap_key": "Tap a key",
    "hold_keys": "Hold keys",
    "hotkey": "Press a keyboard shortcut",
    "scroll_mouse": "Scroll",
    "move_mouse": "Move the pointer",
    "move_mouse_relative": "Move the pointer by an offset",
    "click_mouse": "Click a mouse button",
    "drag_mouse": "Drag the pointer",
    "wait": "Wait",
}


def _hold_warnings(steps: list[dict[str, Any]]) -> list[str]:
    """Review explicit press/release pairs within this plan; do not inspect live input."""
    held: dict[tuple[str, str], int] = {}
    warnings: list[tuple[int, str]] = []
    for index, step in enumerate(steps, start=1):
        action = step["action"]
        if action in {"key_down", "key_up"}:
            kind = "key"
            token = (kind, normalize_key(step["key"]).name)
        elif action in {"mouse_down", "mouse_up"}:
            kind = "mouse button"
            token = (kind, step.get("button", "left").strip().lower())
        else:
            continue

        if action.endswith("_down"):
            if token in held:
                warnings.append((index, f"repeats a {kind} press before a release."))
            else:
                held[token] = index
        elif held.pop(token, None) is None:
            warnings.append((index, f"releases a {kind} not previously pressed in this plan."))

    for (kind, _), index in held.items():
        warnings.append((index, f"presses a {kind} with no explicit release before cleanup."))
    return [f"Step {index}: {message}" for index, message in sorted(warnings)]


def format_plan_review(report: dict[str, Any], steps: list[dict[str, Any]]) -> str:
    """Render only validated actions, counts, timings and advisory warnings."""
    lines = [
        "Plan preview (simulation only; no keyboard or mouse input sent)",
        f"Steps: {report['step_count']} | Estimated duration: {report['estimated_seconds']:g} s",
    ]
    if report["paused"]:
        lines.append("Input is locked; validation does not unlock it.")
    for index, step in enumerate(report["steps"], start=1):
        label = _PLAN_ACTION_LABELS.get(step["action"], "Validated action")
        details = []
        if "key_count" in step:
            count = step["key_count"]
            details.append(f"{count} key" if count == 1 else f"{count} keys")
        if "duration" in step:
            details.append(f"{step['duration']:g} s")
        suffix = f" ({', '.join(details)})" if details else ""
        lines.append(f"{index}. {label}{suffix}")
    warnings = _hold_warnings(steps)
    if warnings:
        lines.append("Review warnings (explicit press/release pairs only):")
        lines.extend(warnings)
        lines.append("Cleanup and the hold timeout still apply.")
    lines.append("Key names, screen coordinates, and file paths are not displayed.")
    lines.append("Validation is not authorization. Real desktop state may differ.")
    return "\n".join(lines)
