#!/usr/bin/env python3
"""Shared audit writer: append-only JSON lines, owner-only files, size-based rotation.
Usage: python ztp/audit_log.py [N]   (show the last N config records and the audit files)"""
import getpass
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUDIT_DIR = ROOT / "audit"
MAX_BYTES = 1_000_000
KEEP = 5
SKIP_PREFIXES = ("!", "Building configuration", "Current configuration", "Using ")


def append(path, record, max_bytes=MAX_BYTES, keep=KEEP):
    """Append one JSON line; rotate to path.1 .. path.<keep> when the file is full."""
    path = Path(path)
    path.parent.mkdir(mode=0o700, exist_ok=True)
    if path.exists() and path.stat().st_size >= max_bytes:
        for i in range(keep - 1, 0, -1):
            older = path.with_name(f"{path.name}.{i}")
            if older.exists():
                os.replace(older, path.with_name(f"{path.name}.{i + 1}"))
        os.replace(path, path.with_name(f"{path.name}.1"))
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(fd, "a") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")


def config_hash(text):
    """SHA-256 of a config with blank, comment and header lines removed."""
    lines = []
    for line in text.splitlines():
        line = line.rstrip()
        if line and not line.startswith(SKIP_PREFIXES):
            lines.append(line)
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def record_config(path, name, action, before_text, after_text, reference_text, verified):
    """Write one config record: hashes only, never config text."""
    record = {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "actor": getpass.getuser(), "event": "config", "device": name,
        "action": action,
        "before_sha256": config_hash(before_text),
        "after_sha256": config_hash(after_text) if after_text else None,
        "reference_sha256": config_hash(reference_text),
        "verified": bool(verified),
    }
    append(path, record)
    return record


def audit_config(name, action, before_text, after_text, reference_text, verified):
    """Record config fingerprints. Never blocks the caller; silent under unit tests."""
    if "unittest" in sys.argv[0]:
        return None
    try:
        return record_config(AUDIT_DIR / "config.jsonl", name, action,
                             before_text, after_text, reference_text, verified)
    except Exception as err:
        print(f"WARNING: could not write the config audit record: {err}")
        return None


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    count = int(args[0]) if args else 10
    path = AUDIT_DIR / "config.jsonl"
    rows = path.read_text().splitlines()[-count:] if path.exists() else []
    for line in rows:
        r = json.loads(line)
        after = (r["after_sha256"] or "none")[:12]
        print(f'{r["time"]}  {r["device"]}  {r["action"]:8}  '
              f'{r["before_sha256"][:12]} -> {after}  '
              f'ref {r["reference_sha256"][:12]}  verified={r["verified"]}')
    if not rows:
        print("no config records yet")
    print("audit files:")
    for f in sorted(AUDIT_DIR.glob("*")) if AUDIT_DIR.exists() else []:
        print(f"  {f.name:24} {f.stat().st_size:>9} bytes  mode {oct(f.stat().st_mode & 0o777)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
