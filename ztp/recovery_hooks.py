"""Lifecycle hooks for recovering an Unhealthy device."""
from lifecycle import TransitionError
from netbox_client import get_client
from state_machine import StateError, _current, _device, change_state

_REFUSED = (StateError, TransitionError, SystemExit)


def _move_if(name, required, target, reason, nb):
    try:
        nb = nb or get_client(state=True)
        state, _ = _current(_device(nb, name))
        if state != required:
            return False
        change_state(name, target, reason=reason, nb=nb)
    except _REFUSED as err:
        print(f"lifecycle refused: {err}")
        return False
    print(f"lifecycle: {name} is now {target}")
    return True


def begin_recovery(name, nb=None):
    return _move_if(name, "unhealthy", "recovering", None, nb)


def fail_if_recovering(name, reason, nb=None):
    return _move_if(name, "recovering", "failed", reason, nb)


def finish_recovery(name, nb=None):
    return _move_if(name, "recovering", "validating", None, nb)
