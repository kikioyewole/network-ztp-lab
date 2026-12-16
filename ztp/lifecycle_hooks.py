"""Lifecycle hooks for the provisioning scripts.

The scripts never write lifecycle fields themselves; they call these helpers,
which go through the state machine. Entry fails closed: if the move cannot be
recorded, the caller must stop.
"""
from lifecycle import TransitionError
from netbox_client import get_client
from state_machine import StateError, _current, _device, change_state

_REFUSED = (StateError, TransitionError, SystemExit)


def begin_provisioning(name, nb=None):
    """Move Ready -> Provisioning. True only if the move was recorded."""
    try:
        change_state(name, "provisioning", nb=nb)
    except _REFUSED as err:
        print(f"NOT PUBLISHED: lifecycle refused: {err}")
        return False
    print(f"lifecycle: {name} is now provisioning")
    return True


def fail_if_provisioning(name, reason, nb=None):
    """Move a Provisioning device to Failed; do nothing for any other state."""
    try:
        nb = nb or get_client(state=True)
        state, _ = _current(_device(nb, name))
        if state != "provisioning":
            return False
        change_state(name, "failed", reason=reason, nb=nb)
    except _REFUSED as err:
        print(f"WARNING: could not record the failure: {err}")
        return False
    print(f"lifecycle: {name} moved to failed ({reason})")
    return True
