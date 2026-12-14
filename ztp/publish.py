#!/usr/bin/env python3
"""Publish a validated golden config to the TFTP root. The only script that writes there."""
import os
import shutil
import sys
import time
from pathlib import Path

import yaml

from inject import inject
from validate import validate

ROOT = Path(__file__).resolve().parent.parent
TFTP = Path("/srv/tftp")
HISTORY = ROOT / "published"


def load_yaml(path):
    with open(path) as f:
        return yaml.safe_load(f)


def publish(name):
    dev_path = ROOT / "inventory" / "devices" / f"{name}.yaml"
    device = load_yaml(dev_path)
    sku_path = ROOT / "inventory" / "skus" / f"{device['sku']}.yaml"
    sku = load_yaml(sku_path)
    sources = [dev_path, sku_path, ROOT / "templates" / sku["template"]]

    src = ROOT / "output" / f"{device['hostname']}.cfg"
    if not src.exists():
        print(f"NOT PUBLISHED: {src} does not exist; run generate first")
        return False
    if src.stat().st_mtime < max(p.stat().st_mtime for p in sources):
        print("NOT PUBLISHED: output is older than its inputs; run generate first")
        return False
    if not validate(name):
        print("NOT PUBLISHED: validation failed")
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
