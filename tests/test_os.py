import io
import unittest
from contextlib import redirect_stdout

import os_check
from test_state_machine import FakeDevice, fake_netbox

SHOW = ("Cisco IOS Software, C2960 Software (C2960-LANBASEK9-M), "
        "Version 12.2(55)SE12, RELEASE SOFTWARE (fc1)\n")


def quiet(fn, *args, **kwargs):
    with redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


class OSCheck(unittest.TestCase):
    def test_the_version_is_read_from_show_version(self):
        self.assertEqual(os_check.parse_version(SHOW), "12.2(55)SE12")
        self.assertIsNone(os_check.parse_version("nothing useful here"))

    def test_compare_fails_closed(self):
        self.assertIsNone(os_check.compare("12.2(55)SE12", "12.2(55)SE12"))
        self.assertIn("no target", os_check.compare("", "12.2(55)SE12"))
        self.assertIn("could not read", os_check.compare("12.2(55)SE12", None))
        self.assertIn("mismatch", os_check.compare("12.2(55)SE12", "12.2(55)SE11"))

    def test_a_match_advances_to_full_config(self):
        dev = FakeDevice("sw", "provisioning", "os_check")
        ok = quiet(os_check.run, "sw", SHOW, expected="12.2(55)SE12",
                   nb=fake_netbox(dev))
        self.assertTrue(ok)
        self.assertEqual(dev.custom_fields["provisioning_stage"], "full_config")

    def test_a_mismatch_fails_the_device(self):
        dev = FakeDevice("sw", "provisioning", "os_check")
        ok = quiet(os_check.run, "sw", SHOW, expected="15.0(2)SE11",
                   nb=fake_netbox(dev))
        self.assertFalse(ok)
        self.assertEqual(dev.custom_fields["lifecycle_state"], "failed")

    def test_a_device_at_another_stage_is_left_alone(self):
        dev = FakeDevice("sw", "provisioning", "serial_check")
        ok = quiet(os_check.run, "sw", SHOW, expected="12.2(55)SE12",
                   nb=fake_netbox(dev))
        self.assertFalse(ok)
        self.assertEqual(dev.custom_fields["provisioning_stage"], "serial_check")


if __name__ == "__main__":
    unittest.main()
