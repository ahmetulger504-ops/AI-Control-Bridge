"""Explicit, local JSON action plans. No physical keyboard recording or code execution."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from aicontrolbridge.controller import InputController

MAX_PLAN_BYTES = 32_768
SCHEMA_VERSION = 1


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON fields are not permitted.")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError(f"Non-finite JSON constant: {value}.")


def parse_plan(source: str) -> list[dict[str, Any]]:
    if len(source.encode('utf-8')) > MAX_PLAN_BYTES:
        raise ValueError("Plan exceeds 32 KiB.")
    try:
        data = json.loads(source, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("Invalid JSON plan.") from exc
    if not isinstance(data, dict) or set(data) != {"schema_version", "steps"}:
        raise ValueError("Plan requires exactly schema_version and steps.")
    if type(data['schema_version']) is not int or data['schema_version'] != SCHEMA_VERSION:
        raise ValueError("Unsupported plan schema version.")
    steps = data['steps']
    if not isinstance(steps, list) or not 1 <= len(steps) <= 25:
        raise ValueError("A plan must have 1–25 steps.")
    for step in steps:
        if not isinstance(step, dict):
            raise ValueError("Every step must be an object.")
        if step.get('action') == 'type_text' or 'text' in step:
            raise ValueError("Saved plans cannot contain text entry or text fields.")
    return steps


def load_plan(path: Path) -> list[dict[str, Any]]:
    with path.open('rb') as file:
        raw = file.read(MAX_PLAN_BYTES + 1)
    if len(raw) > MAX_PLAN_BYTES:
        raise ValueError("Plan exceeds 32 KiB.")
    return parse_plan(raw.decode('utf-8'))


def serialize_plan(steps: list[dict[str, Any]], controller: InputController) -> str:
    source = json.dumps({'schema_version': SCHEMA_VERSION, 'steps': steps},
                        ensure_ascii=False, allow_nan=False, indent=2) + '\n'
    parsed = parse_plan(source)
    controller.preview_sequence(parsed)
    return source


def save_plan(path: Path, steps: list[dict[str, Any]], controller: InputController) -> None:
    source = serialize_plan(steps, controller)
    # Exclusive creation: do not overwrite an existing user file.
    with path.open('x', encoding='utf-8', newline='\n') as file:
        file.write(source)
