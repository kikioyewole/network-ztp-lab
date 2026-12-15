"""Generate the per-device dnsmasq lines from the device inventory."""
import os
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
TFTP_SERVER = "192.168.100.1"
NAME = re.compile(r"[a-z0-9-]+")
MAC = re.compile(r"[0-9a-f]{2}(:[0-9a-f]{2}){5}")
ZTP_ROLE = "ztp-target-switch"


def yaml_devices():
    for path in sorted((ROOT / "inventory" / "devices").glob("*.yaml")):
        yield path.name, yaml.safe_load(path.read_text())


def netbox_devices():
    from inventory_netbox import load_device
    from netbox_client import get_client

    nb = get_client()
    for name in sorted(d.name for d in nb.dcim.devices.filter(role=ZTP_ROLE)):
        yield f"netbox:{name}", load_device(name)


def build(source=None):
    from inventory_source import selected_source
    source = selected_source(source)
    if source == "yaml":
        devices = yaml_devices()
    elif source == "netbox":
        devices = netbox_devices()
    else:
        raise ValueError(f"unknown inventory source {source!r} (use yaml or netbox)")

    lines = ["# Generated from the device inventory - do not edit by hand."]
    seen_names, seen_macs = set(), set()
    for label, device in devices:
        name = device["hostname"]
        mac = device["identity"]["dhcp_mac"].lower()
        if not NAME.fullmatch(name):
            raise SystemExit(f"{label}: unsafe hostname {name!r}")
        if not MAC.fullmatch(mac):
            raise SystemExit(f"{label}: bad MAC {mac!r}")
        if name in seen_names or mac in seen_macs:
            raise SystemExit(f"{label}: duplicate hostname or MAC")
        seen_names.add(name)
        seen_macs.add(mac)
        lines.append(f"dhcp-host={mac},set:{name}")
        lines.append(f"dhcp-boot=tag:{name},{name}.cfg,,{TFTP_SERVER}")
    if not seen_names:
        raise SystemExit(f"no ZTP devices found in the {source} inventory; refusing to write an empty mapping")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    out = ROOT / "output" / "ztp-hosts.conf"
    out.write_text(build())
    print(f"wrote {out}")
