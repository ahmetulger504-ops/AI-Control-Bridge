import pytest

from aicontrolbridge import InputController
from aicontrolbridge.controller import MAX_PERSISTENT_LEASES
from tests.fakes import FakeBackend


def test_persistent_lease_limit_is_shared_and_cleanup_admits_replacement():
    with InputController(FakeBackend()) as owner:
        leases = [owner.acquire_keys(["F24"]) for _ in range(MAX_PERSISTENT_LEASES)]
        with pytest.raises(RuntimeError, match="Too many persistent"):
            owner.acquire_mouse()
        assert owner.get_status()["managed_leases"] == MAX_PERSISTENT_LEASES
        owner.release_lease(leases[0]["lease_id"])
        assert owner.acquire_mouse()["ok"]
        owner.emergency_stop()
        assert owner.get_status()["managed_leases"] == 0


def test_validation_bounds_raw_chords_and_does_not_echo_malformed_fields():
    with InputController(FakeBackend()) as owner:
        with pytest.raises(ValueError, match="at most 8"):
            owner.acquire_keys(["F24"] * 9)
        with pytest.raises(ValueError) as unknown_key:
            owner.key_down("not-a-real-key")
        assert "not-a-real-key" not in str(unknown_key.value)
        with pytest.raises(ValueError) as unknown_action:
            owner.preview_sequence([{"action": "not-an-action"}])
        assert "not-an-action" not in str(unknown_action.value)
        with pytest.raises(ValueError) as unexpected_fields:
            owner.preview_sequence([{"action": "wait", "private-field": "any"}])
        assert "private-field" not in str(unexpected_fields.value)
