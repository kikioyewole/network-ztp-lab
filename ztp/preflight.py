"""Pre-flight gate: is this device ready to be provisioned?

Runs four checks and prints PASS or FAIL for each, even when an earlier one
fails, so everything wrong shows at once. Report-only by default; with
--set-ready it asks the state machine to mark a passing device Ready (the
state machine still refuses an illegal move).
"""
import argparse
import sys

from check_sources import compare_device
from generate import render
from netbox_client import ROOT
from validate import validate


def run(name):
    found = {}
    results = []

    def step(label, check):
        try:
            ok, detail = check()
        except (Exception, SystemExit) as err:
            ok, detail = False, str(err) or type(err).__name__
        suffix = f": {detail}" if detail and not ok else ""
        print(("PASS" if ok else "FAIL"), label + suffix)
        results.append(ok)

    def renders():
        found["device"], found["text"] = render(name)
        return True, ""

    def output_is_fresh():
        if "text" not in found:
            return False, "no fresh render to compare with"
        path = ROOT / "output" / f"{found['device']['hostname']}.cfg"
        if not path.exists():
            return False, f"{path.name} is missing; run generate"
        return path.read_text() == found["text"], "output/ is stale; run generate"

    def validation_passes():
        return validate(name), "see the FAIL lines above"

    def sources_agree():
        differences = compare_device(name)
        return not differences, "; ".join(differences[:3])

    step("config renders from the inventory", renders)
    step("output/ matches a fresh render", output_is_fresh)
    step("validation checks pass", validation_passes)
    step("NetBox and YAML agree", sources_agree)
    return all(results)


def main(argv=None):
    parser = argparse.ArgumentParser(description="ZTP pre-flight gate")
    parser.add_argument("device")
    parser.add_argument("--set-ready", action="store_true",
                        help="mark the device Ready if every check passes")
    args = parser.parse_args(argv)

    passed = run(args.device)
    print(f"pre-flight for {args.device}: {'PASSED' if passed else 'FAILED'}")
    if not args.set_ready:
        return 0 if passed else 1
    if not passed:
        print("not marking Ready")
        return 1

    from lifecycle import TransitionError
    from state_machine import StateError, change_state
    try:
        state, stage = change_state(args.device, "ready", reason="pre-flight passed")
    except (TransitionError, StateError) as err:
        print(f"refused: {err}")
        return 1
    print(f"{args.device}: state={state} stage={stage or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
