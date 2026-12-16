import pytest

from aicontrolbridge.keys import normalize_key, supported_keys


def test_normalizes_aliases() -> None:
    assert normalize_key("return").name == "ENTER"
    assert normalize_key("arrowup").name == "UP"
    assert normalize_key("ctrl").virtual_key == normalize_key("control").virtual_key


def test_letters_and_function_keys_are_supported() -> None:
    assert normalize_key("w").virtual_key == ord("W")
    assert normalize_key("F12").virtual_key == 0x7B
    assert "SPACE" in supported_keys()


def test_rejects_unknown_keys() -> None:
    with pytest.raises(ValueError):
        normalize_key("RUN_PROGRAM")
