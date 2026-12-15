"""Check that the primary (NetBox) and secondary (YAML) inventories agree.

Loads every ZTP device from both sources, compares the records field by field
and exits non-zero on any difference, or on a device present in only one.
"""
import sys
from pathlib import Path

from inventory_source import load_device
from netbox_client import get_client

ROOT = Path(__file__).resolve().parent.parent


def yaml_names():
    return sorted(p.stem for p in (ROOT / "inventory" / "devices").glob("*.yaml"))


def netbox_names():
    nb = get_client()
    return sorted(d.name for d in nb.dcim.devices.filter(role="ztp-target-switch"))


def normalise(device):
    device = dict(device)
    # Interface order differs between sources and carries no meaning.
    device["interfaces"] = sorted(device.get("interfaces", []),
                                  key=lambda i: i["name"])
    return device


def flatten(value, prefix=""):
    if isinstance(value, dict):
        for key in sorted(value):
            yield from flatten(value[key], f"{prefix}{key}.")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from flatten(item, f"{prefix}{index}.")
    else:
        yield prefix.rstrip("."), value


def compare_device(name):
    """Return the differences between a device's NetBox and YAML records."""
    try:
        yaml_record = load_device(name, "yaml")
    except FileNotFoundError:
        return [f"{name}: no YAML record to compare against"]
    a = dict(flatten(normalise(load_device(name, "netbox"))))
    b = dict(flatten(normalise(yaml_record)))
    return [f"{name}: {key}: netbox={a.get(key, '<missing>')!r} "
            f"yaml={b.get(key, '<missing>')!r}"
            for key in sorted(set(a) | set(b)) if a.get(key) != b.get(key)]


def main():
    in_netbox, in_yaml = netbox_names(), yaml_names()
    problems = 0
    for name in sorted(set(in_netbox) | set(in_yaml)):
        if name not in in_netbox:
            print(f"MISMATCH {name}: only in YAML")
            problems += 1
            continue
        if name not in in_yaml:
            print(f"MISMATCH {name}: only in NetBox")
            problems += 1
            continue
        diffs = compare_device(name)
        for line in diffs:
            print(f"MISMATCH {line}")
        problems += len(diffs)
    if problems:
        print(f"{problems} difference(s) between NetBox and YAML")
        return 1
    print(f"sources match: {len(set(in_netbox) | set(in_yaml))} device(s) compared")
    return 0


if __name__ == "__main__":
    sys.exit(main())
