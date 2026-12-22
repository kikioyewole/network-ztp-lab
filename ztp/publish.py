#!/usr/bin/env python3
"""Publish a validated golden config to the TFTP root. The only script that writes there."""
import os
import shutil
import sys
import time
from pathlib import Path

from check_sources import compare_device
from generate import render
from inject import inject
from inventory_source import load_device, selected_source
from lifecycle_hooks import begin_provisioning
from netbox_client import get_client
from state_machine import _current, _device
from validate import validate

ROOT = Path(__file__).resolve().parent.parent
TFTP = Path("/srv/tftp")
HISTORY = ROOT / "published"


def _state(name):
    """The device's lifecycle state, or None when it cannot be read."""
    try:
        return _current(_device(get_client(state=True), name))[0]
    except (Exception, SystemExit):
        return None


def publish(name):
    source = selected_source()
    device = load_device(name, source)

    if source == "netbox":
        # NetBox is primary; the YAML copy must agree with it.
        diffs = compare_device(name)
        if diffs:
            print("NOT PUBLISHED: NetBox and YAML disagree")
            for line in diffs:
                print(f"  {line}")
            return False
    else:
        print("WARNING: publishing from YAML without a NetBox comparison")

    src = ROOT / "output" / f"{device['hostname']}.cfg"
    if not src.exists():
        print(f"NOT PUBLISHED: {src} does not exist; run generate first")
        return False
    # Compare content, not file dates: this also catches a change made in NetBox.
    _, fresh = render(name, source)
    if src.read_text() != fresh:
        print("NOT PUBLISHED: output does not match the current inventory; "
              "run generate first")
        return False
    if not validate(name):
        print("NOT PUBLISHED: validation failed")
        return False

    if _state(name) == "maintenance":
        print("in-service publish: device is in maintenance, state not changed")
    elif not begin_provisioning(name):
        return False

    stamp = time.strftime("%Y%m%d-%H%M%S")
    hist = HISTORY / device["hostname"]
    hist.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, hist / f"{stamp}.cfg")

    dest = TFTP / f"{device['hostname']}.cfg"
    tmp = TFTP / f".{device['hostname']}.cfg.tmp"
    tmp.write_text(inject(src.read_text()))
    os.chmod(tmp, 0o644)
    os.replace(tmp, dest)
    print(f"PUBLISHED {dest}")
    return True


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python ztp/publish.py <device-name>")
    sys.exit(0 if publish(sys.argv[1]) else 1)
