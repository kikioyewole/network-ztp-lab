"""Health check: is this device fit for production?

Compares what the switch reports with what inventory says should be true:
neighbors against the cabling recorded in NetBox, and VLANs, learned MACs,
err-disabled ports and free flash against the limits in the SKU file.
Report only by default; --apply moves a Validating device to Production
(all checks pass) or Unhealthy (any check fails). If the switch cannot be
reached the result is unknown and the state is left alone.
"""
import re
import sys
from getpass import getpass

import yaml
from netmiko import ConnectHandler

import deploy
import postcheck as pc
from inventory_source import load_device
from lifecycle import TransitionError
from netbox_client import get_client
from state_machine import StateError, _current, _device, change_state

ROOT = pc.ROOT
_REFUSED = (StateError, TransitionError, SystemExit)
RESERVED_VLANS = {"1002", "1003", "1004", "1005"}
COMMANDS = {"cdp": "show cdp neighbors",
            "vlans": "show vlan brief",
            "macs": "show mac address-table count",
            "errdisabled": "show interfaces status err-disabled",
            "flash": "dir flash:",
            "status": "show interfaces status"}


def parse_cdp(text):
    """Return the sorted neighbor names from 'show cdp neighbors'."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith("Device ID")), None)
    if start is None:
        return []
    names, pending = [], None
    for line in lines[start + 1:]:
        if not line.strip():
            continue
        if not line.startswith(" "):
            parts = line.split()
            if len(parts) == 1:  # a long device id wrapped onto the next line
                pending = parts[0]
                continue
            names.append(parts[0].split(".")[0])
        elif pending:
            names.append(pending.split(".")[0])
            pending = None
    return sorted(names)


def parse_vlans(text):
    found = re.findall(r"(?m)^(\d+)\s+\S+\s+active\b", text)
    return len([v for v in found if v not in RESERVED_VLANS])


def parse_macs(text):
    match = re.search(r"Total Mac Addresses\s*:\s*(\d+)", text)
    return int(match.group(1)) if match else None


def parse_errdisabled(text):
    return [line for line in text.splitlines() if line.strip()]


def parse_flash_free(text):
    match = re.search(r"\((\d+) bytes free\)", text)
    return int(match.group(1)) if match else None


_ABBREV = (("TenGigabitEthernet", "Te"), ("GigabitEthernet", "Gi"),
           ("FastEthernet", "Fa"), ("Ethernet", "Et"))
_STATUS = re.compile(r"^(\S+)\s+(?:.*?\s)?(connected|notconnect|disabled|err-disabled"
                     r"|inactive|monitoring|suspended)\s+\S+")


def abbreviate(name):
    """NetBox says FastEthernet0/1; the switch prints Fa0/1."""
    for long, short in _ABBREV:
        if name.startswith(long):
            return short + name[len(long):]
    return name


def parse_status(text):
    """show interfaces status -> {"Fa0/1": "connected", ...}"""
    found = {}
    for line in text.splitlines():
        m = _STATUS.match(line)
        if m:
            found[m.group(1)] = m.group(2)
    return found


def evaluate(facts, expected_peers, limits):
    """Return a list of (label, ok)."""
    seen = parse_cdp(facts["cdp"])
    vlans = parse_vlans(facts["vlans"])
    macs = parse_macs(facts["macs"])
    stuck = parse_errdisabled(facts["errdisabled"])
    free = parse_flash_free(facts["flash"])
    checks = [
        (f"neighbors match NetBox cabling (expected {sorted(expected_peers)}, saw {seen})",
         seen == sorted(expected_peers)),
        (f"at least {limits['min_vlans']} active VLAN(s) (found {vlans})",
         vlans >= limits["min_vlans"]),
        (f"at least {limits['min_macs']} learned MAC(s) (found {macs})",
         macs is not None and macs >= limits["min_macs"]),
        (f"no err-disabled ports (found {len(stuck)} line(s))", not stuck),
        (f"at least {limits['min_flash_free_bytes']} bytes of flash free (found {free})",
         free is not None and free >= limits["min_flash_free_bytes"]),
    ]
    links = limits.get("host_links", [])
    if links:
        status = parse_status(facts.get("status", ""))
        down = [l for l in links if status.get(abbreviate(l)) != "connected"]
        checks.append((f"host-facing ports connected (expected {sorted(links)}, "
                       f"not connected: {down})", not down))
    return checks


class Collector:
    def __init__(self, host, password):
        self.host, self.password = host, password

    def collect(self):
        pc.allow_legacy_kex()
        with ConnectHandler(device_type="cisco_ios", host=self.host,
                            username=pc.USER, password=self.password) as conn:
            return {key: conn.send_command(cmd) for key, cmd in COMMANDS.items()}


def load_expectations(name):
    device = load_device(name)
    sku = yaml.safe_load((ROOT / "inventory" / "skus" / f"{device['sku']}.yaml").read_text())
    nb = get_client()
    peers, host_links = [], []
    for iface in nb.dcim.interfaces.filter(device=name, cabled=True):
        for peer in iface.link_peers:
            if getattr(peer.device, "platform", None):
                peers.append(peer.device.name)
            else:
                host_links.append(iface.name)
    limits = dict(sku["health"], host_links=sorted(set(host_links)))
    return device["management"]["ip"], sorted(peers), limits


def save_last_known_good(ip, password):
    """Copy the running config to flash:lkg.cfg; raises if that cannot be verified."""
    deploy.Switch(ip, password).save_lkg()


def check_drift(name, ip, password):
    """Differences between golden and the running config, both directions."""
    golden, _ip, _host, problems = deploy.load_golden(name)
    # a stale published file is a deploy precondition, not a fact about the switch
    problems = [p for p in problems if not p.startswith("the published file")]
    if problems:
        return [f"golden failed validation: {p}" for p in problems]
    return deploy.differences(golden, pc.fetch_running(ip, password), name)


def run(name, password, apply=False, nb=None, collector=None, expectations=None,
        drift=None, lkg=None):
    try:
        nb = nb or get_client(state=True)
        state, _ = _current(_device(nb, name))
    except _REFUSED as err:
        print(f"HEALTH NOT CHECKED: {err}")
        return 1
    ip, peers, limits = expectations or load_expectations(name)
    collector = collector or Collector(ip, password)
    try:
        facts = collector.collect()
    except Exception as err:  # unreachable is unknown, not unhealthy
        print(f"HEALTH UNKNOWN: cannot reach the switch: {err}")
        return 1

    results = evaluate(facts, peers, limits)
    try:
        issues = (drift or check_drift)(name, ip, password)
    except Exception as err:  # cannot read the config: unknown, not unhealthy
        print(f"HEALTH UNKNOWN: cannot read the running config: {err}")
        return 1
    summary = "clean" if not issues else f"{len(issues)} difference(s), first: {issues[0]}"
    results.append((f"running config matches golden, both directions ({summary})",
                    not issues))
    for label, ok in results:
        print(("PASS" if ok else "FAIL"), label)
    failed = [label for label, ok in results if not ok]
    print("HEALTHY" if not failed else "UNHEALTHY")
    if not apply:
        return 1 if failed else 0
    if state != "validating":
        print(f"NOT APPLIED: {name} is {state}, not validating")
        return 1
    try:
        if failed:
            change_state(name, "unhealthy", reason=f"health check failed: {failed[0]}", nb=nb)
        else:
            change_state(name, "production", nb=nb)
    except _REFUSED as err:
        print(f"NOT APPLIED: {err}")
        return 1
    print(f"lifecycle: {name} is now {'unhealthy' if failed else 'production'}")
    if not failed:
        try:
            (lkg or save_last_known_good)(ip, password)
            print("last-known-good saved to flash:lkg.cfg")
        except Exception as err:
            print(f"WARNING: last-known-good not saved: {err}")
    return 1 if failed else 0


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    apply = "--apply" in args
    args = [a for a in args if a != "--apply"]
    if len(args) != 1:
        sys.exit("usage: python ztp/health.py <device-name> [--apply]")
    password = getpass(f"TACACS password for {pc.USER}: ")
    return run(args[0], password, apply=apply)


if __name__ == "__main__":
    sys.exit(main())
