import io
import unittest
from contextlib import redirect_stdout
from unittest import mock

import state_machine
from test_state_machine import FakeDevice, fake_netbox


class Stall(unittest.TestCase):
    def test_deadline_is_set_rearmed_and_cleared(self):
        dev = FakeDevice("sw", "ready")
        nb = fake_netbox(dev)
        state_machine.change_state("sw", "provisioning", nb=nb)
        first = dev.custom_fields["stage_deadline"]
        self.assertTrue(first.endswith("Z"))
        state_machine.advance_stage("sw", nb=nb)
        self.assertTrue(dev.custom_fields["stage_deadline"].endswith("Z"))
        for _ in range(2):
            state_machine.advance_stage("sw", nb=nb)
        state_machine.change_state("sw", "validating", nb=nb)
        self.assertIsNone(dev.custom_fields["stage_deadline"])

    def test_sweep_fails_only_stalled_provisioning_devices(self):
        stalled = FakeDevice("stalled", "provisioning", "os_check")
        stalled.custom_fields["stage_deadline"] = "2000-01-01T00:00:00Z"
        no_deadline = FakeDevice("nodeadline", "provisioning", "init_config")
        healthy = FakeDevice("healthy", "provisioning", "serial_check")
        healthy.custom_fields["stage_deadline"] = "2999-01-01T00:00:00Z"
        other = FakeDevice("other", "production")
        nb = fake_netbox(stalled, no_deadline, healthy, other)
        moved = state_machine.sweep_stalled(nb=nb)
        self.assertEqual(sorted(moved), ["nodeadline", "stalled"])
        self.assertEqual(stalled.custom_fields["lifecycle_state"], "failed")
        self.assertIsNone(stalled.custom_fields["provisioning_stage"])
        self.assertEqual(healthy.custom_fields["lifecycle_state"], "provisioning")
        self.assertEqual(other.custom_fields["lifecycle_state"], "production")

    def test_a_failed_device_can_be_reset_to_ready_with_a_reason(self):
        dev = FakeDevice("sw", "failed")
        nb = fake_netbox(dev)
        with self.assertRaises(Exception):
            state_machine.change_state("sw", "ready", nb=nb)
        state_machine.change_state("sw", "ready", reason="retry after reboot", nb=nb)
        self.assertEqual(dev.custom_fields["lifecycle_state"], "ready")

    def test_sweep_command_reports_both_kinds(self):
        out = io.StringIO()
        with mock.patch.object(state_machine, "sweep_overdue", return_value=["a"]), \
                mock.patch.object(state_machine, "sweep_stalled", return_value=[]), \
                redirect_stdout(out):
            code = state_machine.main(["sweep"])
        self.assertEqual(code, 0)
        self.assertIn("moved to unhealthy: a", out.getvalue())
        self.assertIn("moved to failed: none", out.getvalue())


if __name__ == "__main__":
    unittest.main()
