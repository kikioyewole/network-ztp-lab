"""Lifecycle hooks for updating a device that is already in service."""
from lifecycle import TransitionError
from netbox_client import get_client
from state_machine import StateError, _current, _device, change_state

_REFUSED = (StateError, TransitionError, SystemExit)


def _in_maintenance(name, nb):
    try:
        nb = nb or get_client(state=True)
        state, _ = _current(_device(nb, name))
    except _REFUSED:
        return nb, False
    return nb, state == "maintenance"


def _move(name, target, reason, nb):
    try:
        change_state(name, target, reason=reason, nb=nb)
    except _REFUSED as err:
        print(f"lifecycle refused: {err}")
        return False
    return True


def fail_if_maintenance(name, reason, nb=None):
    nb, ok = _in_maintenance(name, nb)
    if not ok or not _move(name, "unhealthy", reason, nb):
        return False
    print(f"lifecycle: {name} moved to unhealthy ({reason})")
    return True


def finish_update(name, nb=None):
    nb, ok = _in_maintenance(name, nb)
    if not ok or not _move(name, "validating", None, nb):
        return False
    print(f"lifecycle: {name} is now validating")
    return True
