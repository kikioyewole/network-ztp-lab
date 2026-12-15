"""Load a device from the selected inventory source (yaml or netbox)."""
import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ("yaml", "netbox")


def selected_source(source=None):
    source = source or os.environ.get("ZTP_INVENTORY", "netbox")
    if source not in SOURCES:
        raise ValueError(f"unknown inventory source {source!r} (use yaml or netbox)")
    return source


def load_device(name, source=None):
    source = selected_source(source)
    if source == "yaml":
        path = ROOT / "inventory" / "devices" / f"{name}.yaml"
        return yaml.safe_load(path.read_text())
    from inventory_netbox import load_device as from_netbox
    return from_netbox(name)
