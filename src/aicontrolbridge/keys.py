"""Allow-listed virtual-key names used by the Windows input backend."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class KeySpec:
    name: str
    virtual_key: int


_KEY_MAP: dict[str, int] = {}
for _letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
    _KEY_MAP[_letter] = ord(_letter)
for _digit in "0123456789":
    _KEY_MAP[_digit] = ord(_digit)
for _index in range(1, 25):
    _KEY_MAP[f"F{_index}"] = 0x70 + _index - 1

_KEY_MAP.update(
    {
        "BACKSPACE": 0x08,
        "TAB": 0x09,
        "ENTER": 0x0D,
        "SHIFT": 0x10,
        "CTRL": 0x11,
        "CONTROL": 0x11,
        "ALT": 0x12,
        "PAUSE": 0x13,
        "CAPSLOCK": 0x14,
        "ESC": 0x1B,
        "ESCAPE": 0x1B,
        "SPACE": 0x20,
        "PAGEUP": 0x21,
        "PAGEDOWN": 0x22,
        "END": 0x23,
        "HOME": 0x24,
        "LEFT": 0x25,
        "UP": 0x26,
        "RIGHT": 0x27,
        "DOWN": 0x28,
        "PRINTSCREEN": 0x2C,
        "INSERT": 0x2D,
        "DELETE": 0x2E,
        "WIN": 0x5B,
        "META": 0x5B,
        "NUMLOCK": 0x90,
        "SCROLLLOCK": 0x91,
        "LSHIFT": 0xA0,
        "RSHIFT": 0xA1,
        "LCTRL": 0xA2,
        "RCTRL": 0xA3,
        "LALT": 0xA4,
        "RALT": 0xA5,
        "LWIN": 0x5B,
        "RWIN": 0x5C,
        "PLUS": 0xBB,
        "COMMA": 0xBC,
        "MINUS": 0xBD,
        "PERIOD": 0xBE,
        "SLASH": 0xBF,
        "BACKTICK": 0xC0,
        "LBRACKET": 0xDB,
        "BACKSLASH": 0xDC,
        "RBRACKET": 0xDD,
        "QUOTE": 0xDE,
    }
)

_ALIASES = {
    "CONTROL": "CTRL",
    "ESCAPE": "ESC",
    "META": "WIN",
    "LWIN": "WIN",
    "RETURN": "ENTER",
    "ARROWUP": "UP",
    "ARROWDOWN": "DOWN",
    "ARROWLEFT": "LEFT",
    "ARROWRIGHT": "RIGHT",
    "PGUP": "PAGEUP",
    "PGDN": "PAGEDOWN",
    "CMD": "WIN",
    "WINDOWS": "WIN",
}


def normalize_key(value: str) -> KeySpec:
    """Validate and normalize a key name without accepting arbitrary scan codes."""
    if not isinstance(value, str):
        raise ValueError("Key name must be a string.")
    if len(value) > 32:
        raise ValueError("Key name is too long.")
    name = value.strip().upper()
    name = _ALIASES.get(name, name)
    try:
        return KeySpec(name=name, virtual_key=_KEY_MAP[name])
    except KeyError:
        raise ValueError("Unsupported key. See the supported key list in the README.") from None


def supported_keys() -> tuple[str, ...]:
    """Return the sorted list of supported key names."""
    return tuple(sorted(_KEY_MAP))
