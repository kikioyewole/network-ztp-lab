import io
import unittest
from contextlib import redirect_stdout
from unittest import mock

import deploy
from test_state_machine import FakeDevice, fake_netbox


class FakeSwitch:
    def __init__(self, running, archive=True, replace_out="Rollback Done"):
        self.sequence = list(running)
        self.archive = archive
        self.replace_out = replace_out
        self.calls = []

    def running(self):
        self.calls.append("running")
        return self.sequence.pop(0)

    def archive_enabled(self):
        return self.archive

    def enable_archive(self):
        self.calls.append("enable_archive")
        self.archive = True

    def replace(self, url, minutes):
        self.calls.append(f"replace {minutes}")
        return self.replace_out

    def confirm(self):
        self.calls.append("confirm")
        return "ok"


def run(dev, switch, plan=False, problems=()):
    nb = fake_netbox(dev)
    golden = ("golden", "1.2.3.4", "sw", list(problems))
    with mock.patch.object(deploy, "load_golden", return_value=golden), \
            mock.patch.object(deploy, "drift_rules", return_value={}), \
            mock.patch.object(deploy, "find_extras", return_value=[]), \
            mock.patch.object(deploy, "compare",
                              side_effect=lambda g, r: [x for x in r.splitlines() if x]), \
            redirect_stdout(io.StringIO()):
        return deploy.deploy("sw", "pw", plan=plan, nb=nb, switch=switch)


def fresh(state="provisioning", stage="full_config"):
    return FakeDevice("sw", state, stage)


class Deploy(unittest.TestCase):
    def test_plan_changes_nothing(self):
        dev, sw = fresh(), FakeSwitch(["drift"])
        self.assertEqual(run(dev, sw, plan=True), 0)
        self.assertEqual(sw.calls, ["running"])
        self.assertEqual(dev.custom_fields["lifecycle_state"], "provisioning")

    def test_wrong_state_is_refused_before_the_switch_is_touched(self):
        dev, sw = fresh("ready", None), FakeSwitch(["drift"])
        self.assertEqual(run(dev, sw), 1)
        self.assertEqual(sw.calls, [])

    def test_a_published_file_that_does_not_match_is_refused(self):
        dev, sw = fresh(), FakeSwitch(["drift"])
        self.assertEqual(run(dev, sw, problems=["run publish first"]), 1)
        self.assertEqual(sw.calls, [])

    def test_a_clean_verification_confirms_and_moves_to_validating(self):
        dev, sw = fresh(), FakeSwitch(["drift", ""])
        self.assertEqual(run(dev, sw), 0)
        self.assertEqual(sw.calls, ["running", "replace 5", "running", "confirm"])
        self.assertEqual(dev.custom_fields["lifecycle_state"], "validating")

    def test_a_failed_verification_never_confirms(self):
        dev, sw = fresh(), FakeSwitch(["drift", "still drift"])
        self.assertEqual(run(dev, sw), 1)
        self.assertNotIn("confirm", sw.calls)
        self.assertEqual(dev.custom_fields["lifecycle_state"], "failed")

    def test_nothing_to_deploy_skips_the_replace(self):
        dev, sw = fresh(), FakeSwitch([""])
        self.assertEqual(run(dev, sw), 0)
        self.assertNotIn("replace 5", sw.calls)
        self.assertEqual(dev.custom_fields["lifecycle_state"], "validating")

    def test_a_refused_replace_fails_the_device_without_confirming(self):
        dev = fresh()
        sw = FakeSwitch(["drift"], replace_out="%Rollback Confirmed Change is already activated")
        self.assertEqual(run(dev, sw), 1)
        self.assertNotIn("confirm", sw.calls)
        self.assertEqual(dev.custom_fields["lifecycle_state"], "failed")

    def test_archive_is_enabled_before_the_replace(self):
        dev, sw = fresh(), FakeSwitch(["drift", ""], archive=False)
        self.assertEqual(run(dev, sw), 0)
        self.assertLess(sw.calls.index("enable_archive"), sw.calls.index("replace 5"))


if __name__ == "__main__":
    unittest.main()
