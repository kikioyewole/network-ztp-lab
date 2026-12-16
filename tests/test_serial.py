import io
import unittest
from contextlib import redirect_stdout

import serial_check
from test_state_machine import FakeDevice, fake_netbox

SHOW = "Model number : WS-C2960-24TC-L\nSystem serial number            : FOC1237Z3FX\n"


def quiet(fn, *args, **kwargs):
    with redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


class SerialCheck(unittest.TestCase):
    def test_the_serial_is_read_from_show_version(self):
        self.assertEqual(serial_check.parse_serial(SHOW), "FOC1237Z3FX")
        self.assertIsNone(serial_check.parse_serial("nothing useful here"))

    def test_compare_fails_closed(self):
        self.assertIsNone(serial_check.compare("foc1237z3fx", "FOC1237Z3FX"))
        self.assertIn("no serial", serial_check.compare("", "FOC1237Z3FX"))
        self.assertIn("could not read", serial_check.compare("FOC1237Z3FX", None))
        self.assertIn("mismatch", serial_check.compare("FOC1237Z3FX", "FOCAAAA"))

    def test_a_match_advances_to_init_config(self):
        dev = FakeDevice("sw", "provisioning", "serial_check")
        ok = quiet(serial_check.run, "sw", SHOW, expected="FOC1237Z3FX",
                   nb=fake_netbox(dev))
        self.assertTrue(ok)
        self.assertEqual(dev.custom_fields["provisioning_stage"], "init_config")

    def test_a_mismatch_fails_the_device(self):
        dev = FakeDevice("sw", "provisioning", "serial_check")
        ok = quiet(serial_check.run, "sw", SHOW, expected="FOCOTHER",
                   nb=fake_netbox(dev))
        self.assertFalse(ok)
        self.assertEqual(dev.custom_fields["lifecycle_state"], "failed")

    def test_a_device_at_another_stage_is_left_alone(self):
        dev = FakeDevice("sw", "provisioning", "os_check")
        ok = quiet(serial_check.run, "sw", SHOW, expected="FOC1237Z3FX",
                   nb=fake_netbox(dev))
        self.assertFalse(ok)
        self.assertEqual(dev.custom_fields["provisioning_stage"], "os_check")


if __name__ == "__main__":
    unittest.main()
