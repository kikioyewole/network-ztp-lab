#!/usr/bin/env python3
"""Generate a golden config for one device. Writes to output/ only."""
import re
import sys
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined

from inventory_source import load_device

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "output"
SAFE_NAME = re.compile(r"[a-z0-9-]+")
END = "end\n"


def load_yaml(path):
    with open(path) as f:
        return yaml.safe_load(f)


def render_parts(name, source=None):
    """Return (device, init text, rest text) without writing anything."""
    if not SAFE_NAME.fullmatch(name):
        raise ValueError(f"unsafe device name: {name!r}")

    device = load_device(name, source)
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
    init, rest = (env.get_template(sku["templates"][part]).render(device=device, sku=sku)
                  for part in ("init", "rest"))
    return device, init, rest


def render(name, source=None):
    """Return (device, full config text) without writing anything."""
    device, init, rest = render_parts(name, source)
    return device, init + rest + END


def generate(name, source=None):
    device, init, rest = render_parts(name, source)
    text = init + rest + END
    OUTPUT.mkdir(exist_ok=True)
    out = OUTPUT / f"{device['hostname']}.cfg"
    out.write_text(text)
    (OUTPUT / f"{device['hostname']}.init.cfg").write_text(init + END)
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python ztp/generate.py <device-name>")
    print(generate(sys.argv[1]))
