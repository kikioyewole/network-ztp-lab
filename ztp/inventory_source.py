"""Load a device from the selected inventory source (yaml or netbox)."""
import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_device(name, source=None):
    source = source or os.environ.get("ZTP_INVENTORY", "yaml")
    if source == "yaml":
        path = ROOT / "inventory" / "devices" / f"{name}.yaml"
        return yaml.safe_load(path.read_text())
    if source == "netbox":
        from inventory_netbox import load_device as from_netbox
        return from_netbox(name)
    raise ValueError(f"unknown inventory source {source!r} (use yaml or netbox)")
