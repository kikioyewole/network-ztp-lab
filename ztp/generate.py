#!/usr/bin/env python3
"""Generate a golden config for one device. Writes to output/ only."""
import os
import re
import sys
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "output"
SAFE_NAME = re.compile(r"[a-z0-9-]+")


def load_yaml(path):
    with open(path) as f:
        return yaml.safe_load(f)


def generate(name, source=None):
    if not SAFE_NAME.fullmatch(name):
        raise ValueError(f"unsafe device name: {name!r}")

    source = source or os.environ.get("ZTP_INVENTORY", "yaml")
    if source == "yaml":
        device = load_yaml(ROOT / "inventory" / "devices" / f"{name}.yaml")
    elif source == "netbox":
        from inventory_netbox import load_device
        device = load_device(name)
    else:
        raise ValueError(f"unknown inventory source {source!r} (use yaml or netbox)")
    sku = load_yaml(ROOT / "inventory" / "skus" / f"{device['sku']}.yaml")

    if not SAFE_NAME.fullmatch(device["hostname"]):
        raise ValueError(f"unsafe hostname: {device['hostname']!r}")

    env = Environment(
        loader=FileSystemLoader(ROOT / "templates"),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    text = env.get_template(sku["template"]).render(device=device, sku=sku)

    OUTPUT.mkdir(exist_ok=True)
    out = OUTPUT / f"{device['hostname']}.cfg"
    out.write_text(text)
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python ztp/generate.py <device-name>")
    print(generate(sys.argv[1]))
