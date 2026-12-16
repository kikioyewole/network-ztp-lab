#!/usr/bin/env python3
"""Validate a generated golden config against its inventory. Read-only."""
import re
import sys
from pathlib import Path

import yaml

from inventory_source import load_device

ROOT = Path(__file__).resolve().parent.parent
SECRET = re.compile(
    r"^\s*(enable\s+(secret|password)|username\s+.*(secret|password)|snmp-server\s+community)",
    re.I,
)


def load_yaml(path):
    with open(path) as f:
        return yaml.safe_load(f)


def validate(name):
    device = load_device(name)
    cfg_path = ROOT / "output" / f"{device['hostname']}.cfg"
    if not cfg_path.exists():
        print(f"FAIL golden config exists: {cfg_path}")
        return False

    text = cfg_path.read_text()
    lines = [line.rstrip() for line in text.splitlines()]
    mgmt = device["management"]

    checks = [
        ("no unfilled template markers",
         not re.search(r"\{\{|\}\}|\{%|%\}|\bNone\b", text)),
        ("hostname matches inventory",
         f"hostname {device['hostname']}" in lines),
        ("management address present",
         f" ip address {mgmt['ip']} {mgmt['netmask']}" in lines),
        ("default gateway present",
         f"ip default-gateway {mgmt['gateway']}" in lines),
        ("every inventory interface present",
         all(f"interface {i['name']}" in lines for i in device["interfaces"])),
        ("no secrets in config",
         not any(SECRET.search(line) for line in lines)),
        ("tacacs key is the placeholder",
         "tacacs-server key @TACACS_KEY@" in lines),
        ("no real tacacs key",
         not any(l.startswith("tacacs-server key")
                 and l != "tacacs-server key @TACACS_KEY@" for l in lines)),
        ("archive with a rollback path present",
         "archive" in lines and
         lines[lines.index("archive") + 1:][:1] == [" path flash:rollback-"]),
        ("ends with end",
         bool(lines) and lines[-1] == "end"),
    ]

    failed = 0
    for label, ok in checks:
        print(("PASS" if ok else "FAIL"), label)
        failed += not ok
    return failed == 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python ztp/validate.py <device-name>")
    sys.exit(0 if validate(sys.argv[1]) else 1)
