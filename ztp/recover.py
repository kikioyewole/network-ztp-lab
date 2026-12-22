"""Controlled recovery: put an Unhealthy device back to its last-known-good config.

The replace is timer-protected like a deploy: it is confirmed only after a fresh
login proves the switch matches the last-known-good file, otherwise it reverts.
"""
import sys
from getpass import getpass

import deploy
import postcheck as pc
from audit_log import audit_config
from extras import _show
from inventory_source import load_device
from lifecycle import TransitionError
from netbox_client import get_client
from recovery_hooks import begin_recovery, fail_if_recovering, finish_recovery
from state_machine import StateError, _current, _device

LKG_URL = "flash:lkg.cfg"
MINUTES = deploy.MINUTES
_REFUSED = (StateError, TransitionError, SystemExit)


def recover(name, password, plan=False, nb=None, switch=None):
    try:
        nb = nb or get_client(state=True)
        state, _ = _current(_device(nb, name))
    except _REFUSED as err:
        print(f"NOT RECOVERED: {err}")
        return 1
    ready = state == "unhealthy"
    print(("PASS" if ready else "FAIL"), f"device is unhealthy (now {state})")
    if not plan and not ready:
        print("NOT RECOVERED: preconditions failed")
        return 1

    ip = load_device(name)["management"]["ip"]
    switch = switch or deploy.Switch(ip, password)
    try:
        lkg = switch.read_lkg()
        running_before = switch.running() if lkg.strip() else ""
        before = deploy.differences(lkg, running_before, name) if lkg.strip() else None
    except Exception as err:
        print(f"NOT RECOVERED: cannot reach the switch: {err}")
        return 1
    if before is None:
        print("NOT RECOVERED: no last-known-good file on the switch")
        return 1
    before = [_show(x) for x in before]
    print(f"differences from last-known-good: {len(before)}")
    for line in before:
        print("  ", line)
    if plan:
        print("PLAN ONLY: nothing was changed")
        return 0

    if not begin_recovery(name, nb=nb):
        print("NOT RECOVERED: lifecycle refused the move to recovering")
        return 1
    if not before:
        print("the switch already matches the last-known-good config; nothing to restore")
        finish_recovery(name, nb=nb)
        return 0

    try:
        out = switch.replace(LKG_URL, MINUTES)
    except Exception as err:  # the session may drop; verification decides
        out = ""
        print(f"replace session ended: {err}")
    checked = deploy.STALE_ROLLBACK.sub("", out)
    if any(marker in checked for marker in deploy.REFUSAL_MARKERS):
        fail_if_recovering(name, "configure replace of the last-known-good file was refused",
                           nb=nb)
        print("NOT RECOVERED: the switch refused the replace")
        return 1

    running_after = ""
    try:
        running_after = switch.running()
        after = [_show(x) for x in deploy.differences(lkg, running_after, name)]
    except Exception as err:
        after = [f"could not log in again: {err}"]
    audit_config(name, "recover", running_before, running_after, lkg, verified=not after)
    if after:
        reason = (f"recovery verification failed; the switch reverts within {MINUTES} "
                  "minutes: " + "; ".join(after[:3]))
        fail_if_recovering(name, reason, nb=nb)
        print(f"NOT CONFIRMED: {reason}")
        return 1

    try:
        out = switch.confirm()
        if "%" in out:
            raise RuntimeError(out.strip())
    except Exception as err:
        fail_if_recovering(name, f"confirm failed; the switch reverts: {err}", nb=nb)
        print(f"NOT CONFIRMED: {err}")
        return 1
    finish_recovery(name, nb=nb)
    print(f"RECOVERED and confirmed: {name}; run health.py --apply to return it to production")
    deploy.prune_after_confirm(switch)
    return 0


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    plan = "--plan" in args
    args = [a for a in args if a != "--plan"]
    if len(args) != 1:
        sys.exit("usage: python ztp/recover.py <device-name> [--plan]")
    password = getpass(f"TACACS password for {pc.USER}: ")
    return recover(args[0], password, plan=plan)


if __name__ == "__main__":
    sys.exit(main())
