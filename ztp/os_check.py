"""OSCheck: compare the IOS version the switch runs with the NetBox target.

The target lives in the target_ios custom field on the device type. Fail
closed: no target, no readable version, or a mismatch stops provisioning.
Only acts on a device in Provisioning at stage os_check.
"""
import re

from lifecycle import TransitionError
from netbox_client import get_client
from state_machine import (StateError, _current, _device, advance_stage,
                           change_state)

PATTERN = re.compile(r"Cisco IOS Software[^\n]*?Version\s+([^\s,]+),")
_REFUSED = (StateError, TransitionError, SystemExit)


def parse_version(show_version_text):
    match = PATTERN.search(show_version_text or "")
    return match.group(1) if match else None


def compare(expected, reported):
    """Return None when the versions agree, else a one-line reason."""
    if not expected:
        return "NetBox has no target IOS recorded for this device type"
    if not reported:
        return "could not read an IOS version from the switch"
    if expected.strip() != reported.strip():
        return (f"IOS mismatch: target is {expected}, switch runs {reported}; "
                "automatic upgrade is not built")
    return None


def expected_version(name):
    nb = get_client()
    device = nb.dcim.devices.get(name=name)
    if not device:
        return None
    dtype = nb.dcim.device_types.get(device.device_type.id)
    return (dtype.custom_fields or {}).get("target_ios")


def run(name, show_version_text, expected=None, nb=None):
    """True only when the versions agree and the stage advanced."""
    try:
        nb = nb or get_client(state=True)
        state, stage = _current(_device(nb, name))
        if (state, stage) != ("provisioning", "os_check"):
            print(f"OSCHECK REFUSED: {name} is {state}/{stage}, "
                  "expected provisioning/os_check")
            return False
        if expected is None:
            expected = expected_version(name)
        problem = compare(expected, parse_version(show_version_text))
        if problem:
            change_state(name, "failed", reason=problem, nb=nb)
            print(f"OSCHECK FAIL: {problem}")
            return False
        advance_stage(name, nb=nb)
    except _REFUSED as err:
        print(f"OSCHECK REFUSED: {err}")
        return False
    print(f"OSCHECK PASS: {name} runs the target IOS")
    return True
