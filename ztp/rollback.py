"""Roll a device's TFTP config back to an earlier published copy."""
import os
import re
import shutil
import sys
from pathlib import Path

from inject import inject

HISTORY = Path.home() / "ztp-lab" / "published"
TFTP = Path("/srv/tftp")


def copies(device):
    return sorted((HISTORY / device).glob("*.cfg"))


def rollback(device, stamp):
    src = HISTORY / device / f"{stamp}.cfg"
    if not src.is_file():
        print(f"no such copy: {src}")
        return 1
    tmp = TFTP / f".{device}.cfg.tmp"
    tmp.write_text(inject(src.read_text()))
    tmp.chmod(0o644)
    os.replace(tmp, TFTP / f"{device}.cfg")
    print(f"restored {stamp} to {TFTP / (device + '.cfg')}")
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if not 1 <= len(args) <= 2 or not re.fullmatch(r"[a-z0-9-]+", args[0]):
        sys.exit("usage: python ztp/rollback.py <device> [timestamp]")
    if len(args) == 1:
        for path in copies(args[0]):
            print(path.stem)
        sys.exit(0)
    if not re.fullmatch(r"[0-9-]+", args[1]):
        sys.exit("timestamp must look like 20261209-003228")
    sys.exit(rollback(args[0], args[1]))
