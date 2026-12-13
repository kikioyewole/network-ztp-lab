"""Generate the per-device dnsmasq lines from the device inventory."""
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
TFTP_SERVER = "192.168.100.1"
NAME = re.compile(r"[a-z0-9-]+")
MAC = re.compile(r"[0-9a-f]{2}(:[0-9a-f]{2}){5}")


def build():
    lines = ["# Generated from inventory/devices/*.yaml - do not edit by hand."]
    seen_names, seen_macs = set(), set()
    for path in sorted((ROOT / "inventory" / "devices").glob("*.yaml")):
        device = yaml.safe_load(path.read_text())
        name = device["hostname"]
        mac = device["identity"]["dhcp_mac"].lower()
        if not NAME.fullmatch(name):
            raise SystemExit(f"{path.name}: unsafe hostname {name!r}")
        if not MAC.fullmatch(mac):
            raise SystemExit(f"{path.name}: bad MAC {mac!r}")
        if name in seen_names or mac in seen_macs:
            raise SystemExit(f"{path.name}: duplicate hostname or MAC")
        seen_names.add(name)
        seen_macs.add(mac)
        lines.append(f"dhcp-host={mac},set:{name}")
        lines.append(f"dhcp-boot=tag:{name},{name}.cfg,,{TFTP_SERVER}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    out = ROOT / "output" / "ztp-hosts.conf"
    out.write_text(build())
    print(f"wrote {out}")
