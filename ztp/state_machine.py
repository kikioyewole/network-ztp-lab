"""Lifecycle state machine: the only code that writes the lifecycle fields.

Every change follows the same order: read the current state from NetBox, ask
lifecycle.py whether the move is legal, write NetBox with the state token,
then append a record to the audit log (server clock, UTC).
"""
import argparse
import getpass
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import pynetbox
import requests

from lifecycle import (STAGE_MINUTES, STATES, TransitionError,
                       check_maintenance_minutes, check_transition,
                       first_stage, next_stage)
from netbox_client import ROOT, get_client

STATE_FIELD = "lifecycle_state"
STAGE_FIELD = "provisioning_stage"
UNTIL_FIELD = "maintenance_until"
DEADLINE_FIELD = "stage_deadline"
AUDIT_DIR = ROOT / "audit"
AUDIT_LOG = AUDIT_DIR / "audit.jsonl"


class StateError(Exception):
    """The state could not be read or written."""


def _plain(value):
    # A select field comes back as a plain value or as {"value": ..., "label": ...}.
    if isinstance(value, dict):
        return value.get("value")
    return value


def _device(nb, name):
    device = nb.dcim.devices.get(name=name)
    if device is None:
        raise StateError(f"{name}: not visible to the state token "
                         "(wrong name, or not a ZTP target switch)")
    return device


def _current(device):
    fields = device.custom_fields or {}
    return _plain(fields.get(STATE_FIELD)), _plain(fields.get(STAGE_FIELD))


def _audit(record):
    record = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "actor": getpass.getuser(), **record}
    AUDIT_DIR.mkdir(mode=0o700, exist_ok=True)
    fd = os.open(AUDIT_LOG, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(fd, "a") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")


def _fmt(moment):
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ") if moment else None


def _in_minutes(minutes):
    return datetime.now(timezone.utc) + timedelta(minutes=minutes)


def _write(device, state, stage, until=None, deadline=None):
    try:
        device.update({"custom_fields": {
            STATE_FIELD: state, STAGE_FIELD: stage,
            UNTIL_FIELD: _fmt(until), DEADLINE_FIELD: _fmt(deadline)}})
    except pynetbox.RequestError as err:
        raise StateError(f"{device.name}: NetBox refused the change ({err.error})")
    except requests.exceptions.RequestException as err:
        raise StateError(f"{device.name}: NetBox unreachable "
                         f"({type(err).__name__}); nothing was changed")


def _stamp(device, field):
    value = _plain((device.custom_fields or {}).get(field))
    if not value:
        return None
    return datetime.fromisoformat(str(value).replace("Z", "+00:00"))


def _until(device):
    return _stamp(device, UNTIL_FIELD)


def show_state(name, nb=None):
    device = _device(nb or get_client(state=True), name)
    return _current(device)


def change_state(name, target, reason=None, nb=None, minutes=None):
    nb = nb or get_client(state=True)
    device = _device(nb, name)
    current, stage = _current(device)
    check_transition(current, target, reason=reason, stage=stage)
    until = None
    if target == "maintenance":
        check_maintenance_minutes(minutes)
        until = _in_minutes(minutes)
    new_stage = first_stage() if target == "provisioning" else None
    deadline = _in_minutes(STAGE_MINUTES) if target == "provisioning" else None
    _write(device, target, new_stage, until, deadline)
    _audit({"event": "state", "device": name, "from": current, "to": target,
            "stage_before": stage, "stage_after": new_stage, "reason": reason,
            "until": until.isoformat(timespec="seconds") if until else None,
            "deadline": deadline.isoformat(timespec="seconds") if deadline else None})
    return target, new_stage


def advance_stage(name, nb=None):
    nb = nb or get_client(state=True)
    device = _device(nb, name)
    current, stage = _current(device)
    if current != "provisioning":
        raise TransitionError(f"stages only advance during provisioning "
                              f"(state is {current})")
    new_stage = next_stage(stage)
    _write(device, current, new_stage, deadline=_in_minutes(STAGE_MINUTES))
    _audit({"event": "stage", "device": name, "state": current,
            "stage_before": stage, "stage_after": new_stage})
    return current, new_stage


def adopt(name, state, reason, nb=None):
    if state not in STATES or state in ("provisioning", "maintenance"):
        raise TransitionError(f"cannot adopt a device as {state}")
    if not reason:
        raise TransitionError("adopt needs a reason")
    nb = nb or get_client(state=True)
    device = _device(nb, name)
    current, _ = _current(device)
    if current is not None:
        raise TransitionError(f"already has a state ({current}); "
                              "adopt is only for devices with none")
    _write(device, state, None)
    _audit({"event": "adopt", "device": name, "from": None, "to": state,
            "reason": reason})
    return state, None


def sweep_stalled(nb=None, now=None):
    """Move Provisioning devices past their stage deadline (or with none) to Failed."""
    nb = nb or get_client(state=True)
    now = now or datetime.now(timezone.utc)
    moved = []
    for device in nb.dcim.devices.filter(cf_lifecycle_state="provisioning"):
        state, _ = _current(device)
        deadline = _stamp(device, DEADLINE_FIELD)
        if state == "provisioning" and (deadline is None or deadline < now):
            change_state(device.name, "failed", reason="provisioning stalled", nb=nb)
            moved.append(device.name)
    return moved


def busy(nb=None):
    """Devices a server reboot would interrupt: those in Provisioning or Maintenance."""
    nb = nb or get_client(state=True)
    found = []
    for wanted in ("provisioning", "maintenance"):
        for device in nb.dcim.devices.filter(cf_lifecycle_state=wanted):
            state, stage = _current(device)
            if state == wanted:
                found.append((device.name, state, stage))
    return found


def sweep_overdue(nb=None, now=None):
    """Move Maintenance devices past their deadline (or with none) to Unhealthy."""
    nb = nb or get_client(state=True)
    now = now or datetime.now(timezone.utc)
    moved = []
    for device in nb.dcim.devices.filter(cf_lifecycle_state="maintenance"):
        state, _ = _current(device)
        until = _until(device)
        if state == "maintenance" and (until is None or until < now):
            change_state(device.name, "unhealthy", reason="maintenance overdue", nb=nb)
            moved.append(device.name)
    return moved


def history(name, last=8):
    if not AUDIT_LOG.exists():
        return []
    rows = []
    for line in AUDIT_LOG.read_text().splitlines():
        record = json.loads(line)
        if record.get("device") == name:
            rows.append(record)
    return rows[-last:]


def main(argv=None):
    parser = argparse.ArgumentParser(description="ZTP lifecycle state machine")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("show", help="print a device's state and stage")
    p.add_argument("device")
    p = sub.add_parser("set", help="move a device to a new state")
    p.add_argument("device")
    p.add_argument("state")
    p.add_argument("--reason")
    p.add_argument("--minutes", type=int, help="expected duration, for maintenance")
    p = sub.add_parser("stage", help="advance a provisioning device one stage")
    p.add_argument("device")
    p = sub.add_parser("adopt", help="give an existing device its first state")
    p.add_argument("device")
    p.add_argument("state")
    p.add_argument("--reason", required=True)
    p = sub.add_parser("history", help="print a device's recent audit records")
    p.add_argument("device")
    p.add_argument("--last", type=int, default=8)
    sub.add_parser("sweep", help="move overdue Maintenance devices to Unhealthy")
    sub.add_parser("busy", help="list devices a server reboot would interrupt")
    args = parser.parse_args(argv)
    try:
        if args.cmd == "busy":
            found = busy()
            for name, state, stage in found:
                print(f"{name}: {state}" + (f" ({stage})" if stage else ""))
            if not found:
                print("nothing busy: safe to reboot")
            return 1 if found else 0
        if args.cmd == "sweep":
            overdue = sweep_overdue()
            stalled = sweep_stalled()
            print("moved to unhealthy: " + (", ".join(overdue) or "none"))
            print("moved to failed: " + (", ".join(stalled) or "none"))
            return 0
        if args.cmd == "history":
            for record in history(args.device, args.last):
                if record["event"] == "stage":
                    move = f"stage {record['stage_before']} -> {record['stage_after']}"
                else:
                    move = f"{record.get('from') or 'none'} -> {record['to']}"
                print(f"{record['time'][11:19]}Z  {record['event']:<6} {move}  {record.get('reason') or ''}")
            return 0
        if args.cmd == "show":
            state, stage = show_state(args.device)
        elif args.cmd == "set":
            state, stage = change_state(args.device, args.state, args.reason,
                                        minutes=args.minutes)
        elif args.cmd == "stage":
            state, stage = advance_stage(args.device)
        else:
            state, stage = adopt(args.device, args.state, args.reason)
    except TransitionError as err:
        print(f"refused: {err}")
        return 1
    except StateError as err:
        print(f"error: {err}")
        return 1
    print(f"{args.device}: state={state or 'none'} stage={stage or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
