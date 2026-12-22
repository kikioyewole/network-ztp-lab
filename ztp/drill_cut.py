"""Management-path drill: deploy a config that shuts Vlan1, so the server loses the
switch. The deploy cannot verify, never confirms, and the switch must revert itself.
Usage: python ztp/drill_cut.py <device> [--plan]"""
import getpass
import sys

import deploy
from deploy import Switch, TFTP, inject, load_golden


def cut_management(text):
    """Return the config with 'shutdown' added under interface Vlan1."""
    lines = text.split("\n")
    hits = [i for i, line in enumerate(lines) if line.strip() == "interface Vlan1"]
    if len(hits) != 1:
        raise ValueError("expected exactly one 'interface Vlan1' line")
    start = hits[0]
    end = start + 1
    while end < len(lines) and lines[end].startswith(" "):
        end += 1
    block = [l for l in lines[start + 1:end] if l.strip() != "no shutdown"]
    lines[start + 1:end] = block + [" shutdown"]
    return "\n".join(lines)


class DrillSwitch(Switch):
    def __init__(self, ip, password, golden, hostname):
        super().__init__(ip, password)
        self._golden = golden
        self._hostname = hostname

    def replace(self, url, minutes):
        path = TFTP / f"{self._hostname}.cfg"
        original = path.read_text()
        path.write_text(inject(cut_management(self._golden)))
        try:
            return super().replace(url, minutes)
        finally:
            path.write_text(original)  # the published file is always put back


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    plan = "--plan" in args
    args = [a for a in args if a != "--plan"]
    if len(args) != 1:
        sys.exit("usage: python ztp/drill_cut.py <device-name> [--plan]")
    name = args[0]
    if not plan:
        print("DRILL: this shuts Vlan1 on the switch; SSH will be lost and the switch")
        print("should revert by itself within 5 minutes. Keep the console cable in.")
        if input("type CUT to proceed: ").strip() != "CUT":
            print("not run")
            return 1
    password = getpass.getpass("TACACS password: ")
    golden, ip, hostname, _ = load_golden(name)
    return deploy.deploy(name, password, plan=plan,
                         switch=DrillSwitch(ip, password, golden, hostname))


if __name__ == "__main__":
    sys.exit(main())
