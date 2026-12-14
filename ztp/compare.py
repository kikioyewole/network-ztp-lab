"""Compare a golden config with a running config (order-independent)."""
import sys


SECRET_PREFIXES = ("tacacs-server key",)


def normalise(line):
    """Hide the value of secret lines so only their presence is compared."""
    for prefix in SECRET_PREFIXES:
        if line.lstrip().startswith(prefix):
            return line[: line.index(prefix)] + prefix + " <secret>"
    return line


def parse(text):
    """Map each top-level line to the set of its indented child lines."""
    sections = {}
    parent = None
    for raw in text.splitlines():
        line = normalise(raw.rstrip())
        if not line.strip() or line.lstrip().startswith("!"):
            continue
        if line.startswith(" "):
            if parent is not None:
                sections[parent].add(line.strip())
        else:
            parent = line
            sections.setdefault(parent, set())
    return sections


def default_ok(line, running_kids):
    """True for golden lines IOS hides because they are the default."""
    if line == "no shutdown":
        return "shutdown" not in running_kids
    if line == "switchport access vlan 1":
        return not any(k.startswith("switchport access vlan ")
                       for k in running_kids)
    return False


def compare(golden_text, running_text):
    golden, running = parse(golden_text), parse(running_text)
    problems = []
    for parent, kids in golden.items():
        if parent not in running:
            problems.append(f"missing section: {parent}")
            continue
        for kid in sorted(kids):
            if kid in running[parent] or default_ok(kid, running[parent]):
                continue
            problems.append(f"missing under '{parent}': {kid}")
    return problems


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python ztp/compare.py <golden-file> <running-file>")
    issues = compare(open(sys.argv[1]).read(), open(sys.argv[2]).read())
    for issue in issues:
        print("DRIFT:", issue)
    print("MATCH" if not issues else f"{len(issues)} difference(s)")
    sys.exit(1 if issues else 0)
