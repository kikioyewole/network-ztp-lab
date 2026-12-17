"""Find what runs on a switch that the golden config does not have.

compare.py asks "is every golden line present?". This asks the reverse.
Known-benign extras come from the SKU file (drift: section); anything
else is reported.
"""
import re
from pathlib import Path

import yaml

from compare import parse
from inventory_source import load_device

ROOT = Path(__file__).resolve().parent.parent

SECRET = re.compile(r"secret|password|key|hash", re.I)


def _show(line):
    return "[masked line]" if SECRET.search(line) else line


def _allowed(line, rules):
    if line in rules.get("ignore_lines", []):
        return True
    return any(re.fullmatch(p, line) for p in rules.get("ignore_patterns", []))


def _empty_ok(line, rules):
    return any(re.fullmatch(p, line) for p in rules.get("empty_sections", []))


def find_extras(golden_text, running_text, rules):
    gold = parse(golden_text)
    run = parse(running_text)
    found = []
    for parent, kids in run.items():
        if parent in gold:
            for kid in sorted(kids - gold[parent]):
                if not _allowed(kid, rules):
                    found.append(f"EXTRA LINE under {_show(parent)!r}: {_show(kid)}")
        elif _empty_ok(parent, rules):
            for kid in sorted(kids):
                found.append(f"EXTRA LINE under {_show(parent)!r}: {_show(kid)}")
        elif _allowed(parent, rules):
            for kid in sorted(kids):
                if not _allowed(kid, rules):
                    found.append(f"EXTRA LINE under {_show(parent)!r}: {_show(kid)}")
        else:
            found.append(f"EXTRA SECTION: {_show(parent)}")
    return found


def drift_rules(name):
    """The drift: section of this device's SKU file (empty if there is none,
    which makes every extra count as drift: it fails loud, not quiet)."""
    sku = load_device(name)["sku"]
    data = yaml.safe_load((ROOT / "inventory" / "skus" / f"{sku}.yaml").read_text())
    return data.get("drift", {})
