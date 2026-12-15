"""Build a device dictionary from NetBox, in the same shape the YAML files have."""
import ipaddress

from netbox_client import get_client


class InventoryError(SystemExit):
    pass


def load_device(name):
    nb = get_client()
    dev = nb.dcim.devices.get(name=name)
    if dev is None:
        raise InventoryError(f"{name}: not found in NetBox")

    missing = []
    ctx = dev.config_context or {}
    for key in ("domain_name", "tacacs_server", "gateway"):
        if not ctx.get(key):
            missing.append(f"config context '{key}'")

    mgmt, mac = {}, None
    if dev.primary_ip4 is None:
        missing.append("primary IPv4 address")
    else:
        ip_obj = nb.ipam.ip_addresses.get(dev.primary_ip4.id)
        iface = nb.dcim.interfaces.get(ip_obj.assigned_object_id) if ip_obj.assigned_object_id else None
        if iface is None or not iface.name.startswith("Vlan"):
            missing.append("primary IPv4 assigned to a VlanN interface")
        else:
            net = ipaddress.ip_interface(ip_obj.address)
            mgmt = {"vlan": int(iface.name[4:]), "ip": str(net.ip),
                    "netmask": str(net.netmask), "gateway": ctx.get("gateway")}
            if iface.primary_mac_address is None:
                missing.append(f"primary MAC on {iface.name}")
            else:
                mac = iface.primary_mac_address.mac_address.lower()

    interfaces = []
    for i in nb.dcim.interfaces.filter(device_id=dev.id):
        if i.type.value == "virtual":
            continue
        if i.mode is None or i.untagged_vlan is None:
            missing.append(f"interface {i.name}: mode and untagged VLAN")
            continue
        interfaces.append({"name": i.name, "description": i.description or "",
                           "mode": i.mode.value, "vlan": i.untagged_vlan.vid})

    if dev.device_type is None:
        missing.append("device type")
    if missing:
        raise InventoryError(f"{name}: incomplete in NetBox: " + "; ".join(missing))

    device = {
        "hostname": dev.name,
        "sku": dev.device_type.slug,
        "identity": {"dhcp_mac": mac},
        "management": mgmt,
        "interfaces": interfaces,
        "access": {"domain_name": ctx["domain_name"], "tacacs_server": ctx["tacacs_server"]},
    }
    if dev.serial:
        device["serial"] = dev.serial
    return device
