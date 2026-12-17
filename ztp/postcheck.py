"""Post-deployment validation: golden config vs the switch's running config (over SSH)."""
import re
import sys
from getpass import getpass
from pathlib import Path

import paramiko
from netmiko import ConnectHandler

from compare import compare
from extras import drift_rules, find_extras
from generate import generate
from lifecycle_hooks import fail_if_provisioning, finish_provisioning
from validate import validate

ROOT = Path(__file__).resolve().parent.parent
USER = "kikioyewole"
LEGACY_KEX = "diffie-hellman-group1-sha1"


def allow_legacy_kex():
    """IOS 12.2 on the 2960 offers only this old key exchange. Paramiko
    supports it but does not offer it by default. Lab switch only."""
    kex = paramiko.Transport._preferred_kex
    if LEGACY_KEX not in kex:
        paramiko.Transport._preferred_kex = tuple(kex) + (LEGACY_KEX,)


def redact(text):
    """Never write the real TACACS key to disk."""
    return re.sub(r"(?m)^(tacacs-server key ).*$", r"\1<redacted>", text)


def fetch_running(host, password):
    allow_legacy_kex()
    with ConnectHandler(device_type="cisco_ios", host=host,
                        username=USER, password=password) as conn:
        return conn.send_command("show running-config")


def postcheck(device, host):
    generate(device)
    if not validate(device):
        print("golden config failed validation; not comparing")
        return 2
    golden = (ROOT / "output" / f"{device}.cfg").read_text()
    running = fetch_running(host, getpass(f"TACACS password for {USER}: "))
    (ROOT / "output" / f"{device}.running.cfg").write_text(redact(running) + "\n")
    issues = compare(golden, running)
    issues += find_extras(golden, running, drift_rules(device))
    for issue in issues:
        print("DRIFT:", issue)
    print("MATCH" if not issues else f"{len(issues)} difference(s)")
    if issues:
        fail_if_provisioning(device, "postcheck found drift")
    else:
        finish_provisioning(device)
    return 1 if issues else 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python ztp/postcheck.py <device-name> <switch-ip>")
    sys.exit(postcheck(sys.argv[1], sys.argv[2]))
