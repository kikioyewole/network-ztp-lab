"""Recovery-fails drill: the replace runs for real, but the check after it sees an
unexpected extra line, so recovery must not confirm and the device must end Failed.
Usage: python ztp/drill_recover_fail.py <device> [--plan]"""
import getpass
import sys

import deploy
import recover
from inventory_source import load_device


class DrillSwitch(deploy.Switch):
    def __init__(self, host, password):
        super().__init__(host, password)
        self._looks = 0

    def running(self):
        text = super().running()
        self._looks += 1
        if self._looks >= 2:  # the look after the replace
            text += "\nsnmp-server location drill-unexpected\n"
        return text


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    plan = "--plan" in args
    args = [a for a in args if a != "--plan"]
    if len(args) != 1:
        sys.exit("usage: python ztp/drill_recover_fail.py <device-name> [--plan]")
    name = args[0]
    if not plan:
        print("DRILL: recovery will apply the last-known-good file, then see a doctored")
        print("result and refuse to confirm. The device will end Failed and the switch")
        print("will revert itself in about 5 minutes.")
        if input("type FAIL to proceed: ").strip() != "FAIL":
            print("not run")
            return 1
    password = getpass.getpass("TACACS password: ")
    ip = load_device(name)["management"]["ip"]
    return recover.recover(name, password, plan=plan, switch=DrillSwitch(ip, password))


if __name__ == "__main__":
    sys.exit(main())
