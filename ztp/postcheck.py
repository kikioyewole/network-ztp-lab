"""Post-deployment validation: golden config vs the switch's running config."""
import sys
from pathlib import Path

from netmiko import ConnectHandler

from compare import compare
from generate import generate
from validate import validate

ROOT = Path(__file__).resolve().parent.parent
SERIAL = {"device_type": "cisco_ios_serial",
          "serial_settings": {"port": "/dev/ttyS0", "baudrate": 9600}}


def fetch_running():
    with ConnectHandler(**SERIAL) as conn:
        conn.enable()
        return conn.send_command("show running-config")


def postcheck(device):
    generate(device)
    if not validate(device):
        print("golden config failed validation; not comparing")
        return 2
    golden = (ROOT / "output" / f"{device}.cfg").read_text()
    running = fetch_running()
    (ROOT / "output" / f"{device}.running.cfg").write_text(running + "\n")
    issues = compare(golden, running)
    for issue in issues:
        print("DRIFT:", issue)
    print("MATCH" if not issues else f"{len(issues)} difference(s)")
    return 1 if issues else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python ztp/postcheck.py <device-name>")
    sys.exit(postcheck(sys.argv[1]))
