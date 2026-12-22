"""FullConfig stage: apply the golden config with a rollback timer.

Runs only for a device in Provisioning at stage full_config. Order: check
preconditions, show the differences, make sure archive is on, configure
replace with a timer, log in again and compare, and only then confirm.
Anything short of a clean comparison means no confirm: the switch reverts
itself when the timer runs out. Use --plan to see all of this without
changing anything.
"""
import sys
from getpass import getpass

from netmiko import ConnectHandler

import postcheck as pc
from compare import compare
from extras import drift_rules, find_extras
from update_hooks import fail_if_maintenance, finish_update
from generate import generate, render
import re
from audit_log import audit_config
from inject import inject
from lifecycle import TransitionError
from lifecycle_hooks import fail_if_provisioning, finish_provisioning
from netbox_client import get_client
from publish import TFTP
from state_machine import StateError, _current, _device
from validate import validate

SERVER = "192.168.100.1"
MINUTES = 5
REFUSAL_MARKERS = ("%Error", "already activated", "%Turn config archive on",
                   "Invalid input", "Unable to", "Can't open")
_REFUSED = (StateError, TransitionError, SystemExit)
# IOS tries to delete a rollback file that pruning already removed; the replace is fine
STALE_ROLLBACK = re.compile(r"%Error deleting flash:rollback-\S* \(No such file or directory\)")


def rollback_names(listing):
    """Rollback file names in a 'dir flash:' listing, matched on the exact prefix."""
    names = []
    for line in listing.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[0].isdigit():
            name = parts[-1]
            if name.startswith("rollback-") and all(c.isalnum() or c in "._-" for c in name):
                names.append(name)
    return names


def prune_after_confirm(switch):
    """Delete stale rollback files once a change is confirmed; never blocks the deploy."""
    try:
        deleted, left = switch.prune_rollbacks()
    except Exception as err:
        print(f"WARNING: could not prune rollback files: {err}")
        return
    print(f"pruned {len(deleted)} rollback file(s)"
          + (f"; {len(left)} could not be removed" if left else ""))


class Switch:
    """Every call opens a fresh login, so each step proves the path works."""

    def __init__(self, host, password):
        self.host, self.password = host, password

    def _connect(self):
        pc.allow_legacy_kex()
        return ConnectHandler(device_type="cisco_ios", host=self.host,
                              username=pc.USER, password=self.password)

    def running(self):
        return pc.fetch_running(self.host, self.password)

    def archive_enabled(self):
        with self._connect() as conn:
            return "not enabled" not in conn.send_command("show archive")

    def enable_archive(self):
        with self._connect() as conn:
            conn.send_config_set(["archive", "path flash:rollback-"])

    def replace(self, url, minutes):
        with self._connect() as conn:
            return conn.send_command_timing(
                f"configure replace {url} force time {minutes}",
                read_timeout=180, last_read=8)

    def confirm(self):
        with self._connect() as conn:
            out = conn.send_command_timing("configure confirm",
                                           read_timeout=30, last_read=3)
            conn.send_command_timing("write memory", read_timeout=60, last_read=3)
            return out

    def save_lkg(self):
        """Copy the running config to flash:lkg.cfg and check that the file exists."""
        with self._connect() as conn:
            out = conn.send_command_timing("copy running-config flash:lkg.cfg",
                                           read_timeout=60, last_read=3)
            for _ in range(3):  # bounded: answer the filename and overwrite prompts
                if not out.rstrip().endswith(("?", "[confirm]")):
                    break
                out = conn.send_command_timing("", read_timeout=60, last_read=3)
            listing = conn.send_command("dir flash:lkg.cfg")
        if "lkg.cfg" not in listing or "No such file" in listing or "%Error" in listing:
            raise RuntimeError("flash:lkg.cfg was not written")

    def list_rollbacks(self):
        """Names of the rollback files in flash."""
        with self._connect() as conn:
            return rollback_names(conn.send_command("dir flash:", read_timeout=60))

    def prune_rollbacks(self):
        """Delete the rollback files by exact name; return (deleted, left)."""
        with self._connect() as conn:
            names = rollback_names(conn.send_command("dir flash:", read_timeout=60))
            for name in names:
                out = conn.send_command_timing(f"delete /force flash:{name}",
                                               read_timeout=30, last_read=2)
                if out.rstrip().endswith(("?", "[confirm]")):
                    conn.send_command_timing("", read_timeout=30, last_read=2)
            left = rollback_names(conn.send_command("dir flash:", read_timeout=60))
        return [n for n in names if n not in left], left

    def read_lkg(self):
        """The last-known-good file as text (empty if the switch has none)."""
        with self._connect() as conn:
            out = conn.send_command("more flash:lkg.cfg", read_timeout=60)
        return "" if "%Error" in out or "No such file" in out else out


def load_golden(name):
    """Return (golden text, management ip, hostname, problems)."""
    problems = []
    out = generate(name)
    golden = out.read_text()
    if not validate(name):
        problems.append("golden config failed validation")
    device, _ = render(name)
    published = TFTP / f"{device['hostname']}.cfg"
    if not published.exists() or published.read_text() != inject(golden):
        problems.append("the published file does not match the golden config; "
                        "run publish first")
    return golden, device["management"]["ip"], device["hostname"], problems


def differences(golden, running, name):
    """Missing lines (compare) plus unexpected extras (extras)."""
    return compare(golden, running) + find_extras(golden, running, drift_rules(name))


def deploy(name, password, plan=False, nb=None, switch=None):
    try:
        nb = nb or get_client(state=True)
        state, stage = _current(_device(nb, name))
    except _REFUSED as err:
        print(f"NOT DEPLOYED: {err}")
        return 1

    golden, ip, hostname, problems = load_golden(name)
    update = state == "maintenance"
    ready = update or (state, stage) == ("provisioning", "full_config")
    fail = fail_if_maintenance if update else fail_if_provisioning
    finish = finish_update if update else finish_provisioning
    print(("PASS" if ready else "FAIL"),
          f"device is provisioning at full_config, or in maintenance (now {state}/{stage})")
    for problem in problems:
        print("FAIL", problem)
    if not plan and (not ready or problems):
        print("NOT DEPLOYED: preconditions failed")
        return 1

    switch = switch or Switch(ip, password)
    try:
        running_before = switch.running()
        before = differences(golden, running_before, name)
        archive_on = switch.archive_enabled()
    except Exception as err:  # login or command trouble: nothing was changed
        print(f"NOT DEPLOYED: cannot reach the switch: {err}")
        return 1
    print(f"differences to apply: {len(before)}")
    for line in before:
        print("  ", line)
    print("archive on the switch:",
          "enabled" if archive_on else "not enabled (it would be enabled first)")
    if plan:
        print("PLAN ONLY: nothing was changed")
        return 0
    if not before:
        print("nothing to deploy: the switch already matches")
        finish(name, nb=nb)
        return 0

    try:
        if not archive_on:
            switch.enable_archive()
            if not switch.archive_enabled():
                raise RuntimeError("archive did not turn on")
    except Exception as err:
        fail(name, f"deploy could not prepare the switch: {err}", nb=nb)
        print(f"NOT DEPLOYED: {err}")
        return 1

    try:
        out = switch.replace(f"tftp://{SERVER}/{hostname}.cfg", MINUTES)
    except Exception as err:  # the session may drop; verification decides
        out = ""
        print(f"replace session ended: {err}")
    checked = STALE_ROLLBACK.sub("", out)
    hits = [marker for marker in REFUSAL_MARKERS if marker in checked]
    if hits:
        shown = [("[masked line]" if any(w in line.lower() for w in
                                         ("secret", "password", "key", "hash", "token"))
                  else line)
                 for line in out.splitlines() if any(m in line for m in hits)]
        fail(name, "configure replace was refused by the switch: " + ", ".join(hits),
             nb=nb)
        print("NOT DEPLOYED: the switch refused the replace")
        for line in shown[:5]:
            print("  ", line)
        return 1

    running_after = ""
    try:
        running_after = switch.running()
        after = differences(golden, running_after, name)
    except Exception as err:
        after = [f"could not log in again: {err}"]
    audit_config(name, "deploy", running_before, running_after, golden, verified=not after)
    if after:
        reason = (f"deploy verification failed; the switch reverts within "
                  f"{MINUTES} minutes: " + "; ".join(after[:3]))
        fail(name, reason, nb=nb)
        print(f"NOT CONFIRMED: {reason}")
        return 1

    try:
        out = switch.confirm()
        if "%" in out:
            raise RuntimeError(out.strip())
    except Exception as err:
        fail(name, f"confirm failed; the switch reverts: {err}", nb=nb)
        print(f"NOT CONFIRMED: {err}")
        return 1
    finish(name, nb=nb)
    print(f"DEPLOYED and confirmed: {name}")
    prune_after_confirm(switch)
    return 0


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    plan = "--plan" in args
    args = [a for a in args if a != "--plan"]
    if len(args) != 1:
        sys.exit("usage: python ztp/deploy.py <device-name> [--plan]")
    password = getpass(f"TACACS password for {pc.USER}: ")
    return deploy(args[0], password, plan=plan)


if __name__ == "__main__":
    sys.exit(main())
