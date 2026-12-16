import io
import unittest
from contextlib import redirect_stdout

import lifecycle_hooks
from test_state_machine import FakeDevice, fake_netbox


def quiet(fn, *args, **kwargs):
    with redirect_stdout(io.StringIO()):
        return fn(*args, **kwargs)


class Finish(unittest.TestCase):
    def test_a_matching_device_at_full_config_becomes_validating(self):
        dev = FakeDevice("sw", "provisioning", "full_config")
        ok = quiet(lifecycle_hooks.finish_provisioning, "sw", nb=fake_netbox(dev))
        self.assertTrue(ok)
        self.assertEqual(dev.custom_fields["lifecycle_state"], "validating")
        self.assertIsNone(dev.custom_fields["provisioning_stage"])

    def test_any_other_state_or_stage_is_left_alone(self):
        early = FakeDevice("early", "provisioning", "os_check")
        prod = FakeDevice("prod", "production")
        nb = fake_netbox(early, prod)
        self.assertFalse(quiet(lifecycle_hooks.finish_provisioning, "early", nb=nb))
        self.assertFalse(quiet(lifecycle_hooks.finish_provisioning, "prod", nb=nb))
        self.assertEqual(early.custom_fields["provisioning_stage"], "os_check")
        self.assertEqual(prod.custom_fields["lifecycle_state"], "production")


if __name__ == "__main__":
    unittest.main()
