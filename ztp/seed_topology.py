"""Seed the physical topology: the lab server, its interfaces and cables.

Create-only and re-runnable, like seed_netbox.py. Cables whose far end is not
known yet are listed in PENDING and reported, not created.
"""
from netbox_client import get_client

SITE = "home-lab"
SERVER = {"name": "home-server", "role": "lab-server", "manufacturer": "Dell",
          "model": "PowerEdge R610", "interfaces": ["eno1", "eno2"]}
CABLES = [
    ("home-server", "eno2", "lab-access-sw01", "FastEthernet0/1"),
    ("home-server", "eno1", "lab-infra-sw01", "FastEthernet0/2"),
]
# Switch ports that a cable uses but the device inventory does not list.
EXTRA_INTERFACES = [
    ("lab-infra-sw01", "FastEthernet0/2", "100base-tx"),
]
PENDING = []


def slug(text):
    return text.lower().replace(" ", "-")


def ensure(label, find, create):
    obj = find()
    if obj:
        print(f"exists   {label}")
        return obj
    obj = create()
    print(f"created  {label}")
    return obj


def connect(nb, a_dev, a_name, b_dev, b_name):
    a = nb.dcim.interfaces.get(device=a_dev, name=a_name)
    b = nb.dcim.interfaces.get(device=b_dev, name=b_name)
    label = f"cable {a_dev}:{a_name} <-> {b_dev}:{b_name}"
    if a is None or b is None:
        raise SystemExit(f"{label}: an interface is missing in NetBox")
    if a.cable and b.cable and a.cable.id == b.cable.id:
        print(f"exists   {label}")
    elif a.cable or b.cable:
        raise SystemExit(f"{label}: an end is already cabled elsewhere")
    else:
        nb.dcim.cables.create(
            a_terminations=[{"object_type": "dcim.interface", "object_id": a.id}],
            b_terminations=[{"object_type": "dcim.interface", "object_id": b.id}],
        )
        print(f"created  {label}")


def main():
    nb = get_client(write=True)
    site = nb.dcim.sites.get(slug=SITE)
    if site is None:
        raise SystemExit(f"site {SITE} is missing; run seed_netbox.py first")
    s = SERVER
    mfr = ensure(f"manufacturer {s['manufacturer']}",
                 lambda: nb.dcim.manufacturers.get(slug=slug(s["manufacturer"])),
                 lambda: nb.dcim.manufacturers.create(
                     name=s["manufacturer"], slug=slug(s["manufacturer"])))
    dtype = ensure(f"device type {s['model']}",
                   lambda: nb.dcim.device_types.get(slug=slug(s["model"])),
                   lambda: nb.dcim.device_types.create(
                       manufacturer=mfr.id, model=s["model"],
                       slug=slug(s["model"]), u_height=1))
    role = ensure(f"role {s['role']}",
                  lambda: nb.dcim.device_roles.get(slug=s["role"]),
                  lambda: nb.dcim.device_roles.create(
                      name=s["role"], slug=s["role"], color="9e9e9e"))
    dev = ensure(f"device {s['name']}",
                 lambda: nb.dcim.devices.get(name=s["name"]),
                 lambda: nb.dcim.devices.create(
                     name=s["name"], role=role.id, device_type=dtype.id,
                     site=site.id, status="active"))
    for ifname in s["interfaces"]:
        ensure(f"interface {s['name']}:{ifname}",
               lambda: nb.dcim.interfaces.get(device_id=dev.id, name=ifname),
               lambda: nb.dcim.interfaces.create(
                   device=dev.id, name=ifname, type="1000base-t"))
    for dev_name, ifname, iftype in EXTRA_INTERFACES:
        other = nb.dcim.devices.get(name=dev_name)
        if other is None:
            raise SystemExit(f"device {dev_name} is missing; run seed_netbox.py first")
        ensure(f"interface {dev_name}:{ifname}",
               lambda: nb.dcim.interfaces.get(device_id=other.id, name=ifname),
               lambda: nb.dcim.interfaces.create(
                   device=other.id, name=ifname, type=iftype))
    for cable in CABLES:
        connect(nb, *cable)
    for note in PENDING:
        print(f"pending  {note}")
    print("topology seed complete")


if __name__ == "__main__":
    main()
