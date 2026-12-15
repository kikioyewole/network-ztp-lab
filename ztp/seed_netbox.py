"""Seed NetBox from the YAML inventory. Safe to re-run: creates only what is missing."""
import ipaddress
from pathlib import Path

import yaml

from netbox_client import get_client

ROOT = Path(__file__).resolve().parent.parent
SITE = {"name": "Home Lab", "slug": "home-lab"}
ROLES = {
    "devices": {"name": "ZTP target switch", "slug": "ztp-target-switch", "color": "2196f3"},
    "infra": {"name": "Infrastructure switch", "slug": "infrastructure-switch", "color": "9e9e9e"},
}
IFACE_TYPES = {"FastEthernet": "100base-tx", "GigabitEthernet": "1000base-t"}


def ensure(endpoint, label, lookup, create):
    """Return the object matching lookup, creating it from `create` if missing."""
    obj = endpoint.get(**lookup)
    if obj:
        print(f"exists   {label}")
        return obj
    obj = endpoint.create(create)
    print(f"created  {label}")
    return obj


def load_folder(folder):
    paths = sorted((ROOT / "inventory" / folder).glob("*.yaml"))
    return [yaml.safe_load(p.read_text()) for p in paths]


def load_sku(sku):
    return yaml.safe_load((ROOT / "inventory" / "skus" / f"{sku}.yaml").read_text())


def iface_type(name):
    for prefix, kind in IFACE_TYPES.items():
        if name.startswith(prefix):
            return kind
    raise SystemExit(f"no NetBox interface type known for {name}")


def build_context(ztp_devices):
    """One shared context for the ZTP role; every ZTP device must agree."""
    ctx = {}
    for d in ztp_devices:
        this = {**d["access"], "gateway": d["management"]["gateway"]}
        if ctx and this != ctx:
            raise SystemExit(f"{d['hostname']} disagrees with other ZTP devices on shared settings")
        ctx = this
    return ctx


def seed_device(nb, d, role, site, vlan1, cisco):
    sku = load_sku(d["sku"])
    platform = ensure(nb.dcim.platforms, f"platform {sku['platform']}",
                      {"slug": sku["platform"]},
                      {"name": sku["platform"], "slug": sku["platform"], "manufacturer": cisco.id})
    dtype = ensure(nb.dcim.device_types, f"device type {d['sku']}",
                   {"slug": d["sku"]},
                   {"manufacturer": cisco.id, "model": sku["model"], "slug": d["sku"]})
    data = {"name": d["hostname"], "device_type": dtype.id, "role": role.id,
            "site": site.id, "platform": platform.id, "status": "active"}
    if d.get("serial"):
        data["serial"] = d["serial"]
    device = ensure(nb.dcim.devices, f"device {d['hostname']}", {"name": d["hostname"]}, data)

    mgmt = d["management"]
    ifname = f"Vlan{mgmt['vlan']}"
    mgmt_if = ensure(nb.dcim.interfaces, f"{d['hostname']} {ifname}",
                     {"device_id": device.id, "name": ifname},
                     {"device": device.id, "name": ifname, "type": "virtual"})
    prefixlen = ipaddress.ip_network(f"0.0.0.0/{mgmt['netmask']}").prefixlen
    addr = f"{mgmt['ip']}/{prefixlen}"
    ip = ensure(nb.ipam.ip_addresses, f"{d['hostname']} ip {addr}", {"address": addr},
                {"address": addr, "status": "active",
                 "assigned_object_type": "dcim.interface", "assigned_object_id": mgmt_if.id})
    if device.primary_ip4 is None or device.primary_ip4.id != ip.id:
        device.primary_ip4 = ip.id
        device.save()
        print(f"updated  {d['hostname']} primary IPv4")

    mac_addr = d.get("identity", {}).get("dhcp_mac")
    if mac_addr:
        mac = ensure(nb.dcim.mac_addresses, f"{d['hostname']} mac {mac_addr}",
                     {"mac_address": mac_addr},
                     {"mac_address": mac_addr, "assigned_object_type": "dcim.interface",
                      "assigned_object_id": mgmt_if.id})
        if mgmt_if.primary_mac_address is None or mgmt_if.primary_mac_address.id != mac.id:
            mgmt_if.primary_mac_address = mac.id
            mgmt_if.save()
            print(f"updated  {d['hostname']} {ifname} primary MAC")

    for ifc in d.get("interfaces", []):
        if ifc.get("vlan") != 1:
            raise SystemExit(f"{ifc['name']}: only VLAN 1 is supported so far")
        ensure(nb.dcim.interfaces, f"{d['hostname']} {ifc['name']}",
               {"device_id": device.id, "name": ifc["name"]},
               {"device": device.id, "name": ifc["name"], "type": iface_type(ifc["name"]),
                "description": ifc.get("description", ""), "mode": ifc["mode"],
                "untagged_vlan": vlan1.id})


def seed():
    nb = get_client(write=True)
    ztp, infra = load_folder("devices"), load_folder("infra")

    site = ensure(nb.dcim.sites, "site home-lab", {"slug": SITE["slug"]},
                  {**SITE, "status": "active"})
    cisco = ensure(nb.dcim.manufacturers, "manufacturer cisco", {"slug": "cisco"},
                   {"name": "Cisco", "slug": "cisco"})
    roles = {key: ensure(nb.dcim.device_roles, f"role {r['slug']}", {"slug": r["slug"]}, r)
             for key, r in ROLES.items()}
    vlan1 = ensure(nb.ipam.vlans, "vlan 1", {"vid": 1, "site_id": site.id},
                   {"vid": 1, "name": "default", "site": site.id})

    for d in ztp + infra:
        net = ipaddress.ip_interface(f"{d['management']['ip']}/{d['management']['netmask']}").network
        ensure(nb.ipam.prefixes, f"prefix {net}", {"prefix": str(net)},
               {"prefix": str(net), "status": "active"})

    ctx = build_context(ztp)
    ensure(nb.extras.config_contexts, "config context ztp-lab-access",
           {"name": "ztp-lab-access"},
           {"name": "ztp-lab-access", "weight": 1000, "data": ctx,
            "sites": [site.id], "roles": [roles["devices"].id]})

    for d in ztp:
        seed_device(nb, d, roles["devices"], site, vlan1, cisco)
    for d in infra:
        seed_device(nb, d, roles["infra"], site, vlan1, cisco)
    print("seed complete")


if __name__ == "__main__":
    seed()
