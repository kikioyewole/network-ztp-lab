import io
import unittest
from contextlib import redirect_stdout
from unittest import mock

import lifecycle_hooks
import state_machine
from test_state_machine import FakeDevice, fake_netbox


def quiet(fn, *args, **kwargs):
    out = io.StringIO()
    with redirect_stdout(out):
        result = fn(*args, **kwargs)
    return result, out.getvalue()


class Hooks(unittest.TestCase):
    def test_a_ready_device_enters_provisioning(self):
        dev = FakeDevice("sw", "ready")
        ok, _ = quiet(lifecycle_hooks.begin_provisioning, "sw", nb=fake_netbox(dev))
        self.assertTrue(ok)
        self.assertEqual(dev.custom_fields["lifecycle_state"], "provisioning")
        self.assertEqual(dev.custom_fields["provisioning_stage"], "serial_check")

    def test_a_device_that_is_not_ready_is_refused_and_unchanged(self):
        dev = FakeDevice("sw", "production")
        ok, out = quiet(lifecycle_hooks.begin_provisioning, "sw", nb=fake_netbox(dev))
        self.assertFalse(ok)
        self.assertIn("NOT PUBLISHED", out)
        self.assertEqual(dev.custom_fields["lifecycle_state"], "production")

    def test_netbox_down_refuses_entry(self):
        with mock.patch.object(state_machine, "get_client",
                               side_effect=SystemExit("NetBox unreachable")):
            ok, out = quiet(lifecycle_hooks.begin_provisioning, "sw")
        self.assertFalse(ok)
        self.assertIn("NOT PUBLISHED", out)

    def test_drift_fails_a_provisioning_device(self):
        dev = FakeDevice("sw", "provisioning", "full_config")
        ok, _ = quiet(lifecycle_hooks.fail_if_provisioning, "sw",
                      "postcheck found drift", nb=fake_netbox(dev))
        self.assertTrue(ok)
        self.assertEqual(dev.custom_fields["lifecycle_state"], "failed")

    def test_drift_leaves_any_other_state_alone(self):
        dev = FakeDevice("sw", "production")
        ok, _ = quiet(lifecycle_hooks.fail_if_provisioning, "sw",
                      "postcheck found drift", nb=fake_netbox(dev))
        self.assertFalse(ok)
        self.assertEqual(dev.custom_fields["lifecycle_state"], "production")


if __name__ == "__main__":
    unittest.main()
