import io
import unittest
from contextlib import redirect_stdout
from unittest import mock

import state_machine
from test_state_machine import FakeDevice, fake_netbox


class Busy(unittest.TestCase):
    def test_lists_only_provisioning_and_maintenance_devices(self):
        devices = [
            FakeDevice("a", "provisioning", "os_check"),
            FakeDevice("b", "maintenance"),
            FakeDevice("c", "production"),
            FakeDevice("d", "unhealthy"),
            FakeDevice("e"),
        ]
        found = state_machine.busy(nb=fake_netbox(*devices))
        self.assertEqual(sorted(found), [("a", "provisioning", "os_check"),
                                         ("b", "maintenance", None)])

    def test_nothing_busy_gives_an_empty_list(self):
        found = state_machine.busy(nb=fake_netbox(FakeDevice("c", "production")))
        self.assertEqual(found, [])

    def run_cli(self, found):
        out = io.StringIO()
        with mock.patch.object(state_machine, "busy", return_value=found), \
                redirect_stdout(out):
            code = state_machine.main(["busy"])
        return code, out.getvalue()

    def test_cli_exits_1_and_names_what_is_busy(self):
        code, out = self.run_cli([("a", "provisioning", "os_check")])
        self.assertEqual(code, 1)
        self.assertIn("a: provisioning (os_check)", out)

    def test_cli_exits_0_when_safe(self):
        code, out = self.run_cli([])
        self.assertEqual(code, 0)
        self.assertIn("safe to reboot", out)


if __name__ == "__main__":
    unittest.main()
