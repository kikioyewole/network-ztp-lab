"""SerialCheck: compare the serial the switch reports with the NetBox record.

Fail closed: no serial on either side, or a mismatch, stops provisioning.
Only acts on a device in Provisioning at stage serial_check.
"""
import re

from lifecycle import TransitionError
from netbox_client import get_client
from state_machine import (StateError, _current, _device, advance_stage,
                           change_state)

PATTERN = re.compile(r"System serial number\s*:\s*(\S+)")
_REFUSED = (StateError, TransitionError, SystemExit)


def parse_serial(show_version_text):
    match = PATTERN.search(show_version_text or "")
    return match.group(1).upper() if match else None


def compare(expected, reported):
    """Return None when the serials agree, else a one-line reason."""
    if not expected:
        return "NetBox has no serial recorded for this device"
    if not reported:
        return "could not read a serial number from the switch"
    if expected.strip().upper() != reported.strip().upper():
        return f"serial mismatch: NetBox has {expected}, switch reports {reported}"
    return None


def expected_serial(name):
    device = get_client().dcim.devices.get(name=name)
    return device.serial if device else None


def run(name, show_version_text, expected=None, nb=None):
    """True only when the serials agree and the stage advanced."""
    try:
        nb = nb or get_client(state=True)
        state, stage = _current(_device(nb, name))
        if (state, stage) != ("provisioning", "serial_check"):
            print(f"SERIALCHECK REFUSED: {name} is {state}/{stage}, "
                  "expected provisioning/serial_check")
            return False
        if expected is None:
            expected = expected_serial(name)
        problem = compare(expected, parse_serial(show_version_text))
        if problem:
            change_state(name, "failed", reason=problem, nb=nb)
            print(f"SERIALCHECK FAIL: {problem}")
            return False
        advance_stage(name, nb=nb)
    except _REFUSED as err:
        print(f"SERIALCHECK REFUSED: {err}")
        return False
    print(f"SERIALCHECK PASS: {name} serial matches NetBox")
    return True
