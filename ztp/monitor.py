"""Monitoring decision for a running device: flag, never fix."""
import json
import os
import sys
import time
from datetime import datetime, timezone
from getpass import getpass

import deploy
import health
import postcheck as pc
from lifecycle import TransitionError, alerts_suppressed
from netbox_client import get_client
from state_machine import StateError, _current, _device, change_state

MONITORED = "production"
MAX_LISTED = 3


def _summary(items):
    shown = "; ".join(items[:MAX_LISTED])
    more = len(items) - MAX_LISTED
    return shown + (f" (+{more} more)" if more > 0 else "")


def decide(state, drift, failed_checks, reachable=True):
    """Return (action, reason): skip, unknown, flag or ok."""
    if alerts_suppressed(state):
        return "skip", f"{state}: alerts suppressed"
    if state != MONITORED:
        return "skip", f"{state}: only {MONITORED} devices are monitored"
    if not reachable:
        return "unknown", "switch unreachable; state unchanged"
    parts = []
    if drift:
        parts.append("drift: " + _summary(drift))
    if failed_checks:
        parts.append("health: " + _summary(failed_checks))
    if parts:
        return "flag", "; ".join(parts)
    return "ok", "matches golden and passes health checks"


def monitor(state, assess, sleep, retry_seconds=30):
    """Run one monitoring pass. assess() returns (drift, failed) or None if the
    switch could not be reached. A bad first look is confirmed once after a pause."""
    if alerts_suppressed(state) or state != MONITORED:
        return decide(state, [], [])
    result = assess()
    if result is not None and (result[0] or result[1]):
        sleep(retry_seconds)
        result = assess()
    if result is None:
        return decide(state, [], [], reachable=False)
    return decide(state, result[0], result[1])


_REFUSED = (StateError, TransitionError, SystemExit)
EXIT = {"ok": 0, "skip": 0, "flag": 1, "unknown": 3}


def make_assess(name, password):
    """Build assess(): one look at the switch, (drift, failed) or None if unreachable."""
    golden, ip, _hostname, problems = deploy.load_golden(name)
    if problems:
        raise SystemExit("golden config failed validation: " + "; ".join(problems))
    _ip, peers, limits = health.load_expectations(name)

    def assess():
        try:
            running = pc.fetch_running(ip, password)
            facts = health.Collector(ip, password).collect()
        except Exception:
            return None
        drift = deploy.differences(golden, running, name)
        failed = [label for label, ok in health.evaluate(facts, peers, limits) if not ok]
        return drift, failed

    return assess


def log_run(name, action, reason):
    path = pc.ROOT / "audit" / "monitor.jsonl"
    path.parent.mkdir(mode=0o700, exist_ok=True)
    record = {"ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "device": name, "action": action, "reason": reason}
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(fd, "a") as f:
        f.write(json.dumps(record) + "\n")


def run(name, password, apply=False, nb=None, sleep=time.sleep):
    try:
        nb = nb or get_client(state=True)
        state, _ = _current(_device(nb, name))
    except _REFUSED as err:
        print(f"MONITOR NOT RUN: {err}")
        return 2
    built = []

    def assess():
        if not built:
            built.append(make_assess(name, password))
        return built[0]()

    action, reason = monitor(state, assess, sleep)
    print(f"{action.upper()}: {reason}")
    log_run(name, action, reason)
    if action == "flag" and apply:
        try:
            change_state(name, "unhealthy", reason=reason, nb=nb)
        except _REFUSED as err:
            print(f"NOT APPLIED: {err}")
            return 1
        print(f"lifecycle: {name} is now unhealthy")
    return EXIT[action]


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    apply = "--apply" in args
    args = [a for a in args if a != "--apply"]
    if len(args) != 1:
        sys.exit("usage: python ztp/monitor.py <device-name> [--apply]")
    password = getpass(f"TACACS password for {pc.USER}: ")
    return run(args[0], password, apply=apply)


if __name__ == "__main__":
    sys.exit(main())
