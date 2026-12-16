import tempfile
import unittest
from pathlib import Path
from unittest import mock

import generate

NAME = "lab-access-sw01"


class Split(unittest.TestCase):
    def setUp(self):
        self.device, self.init, self.rest = generate.render_parts(NAME, "yaml")
        _, self.full = generate.render(NAME, "yaml")

    def test_the_full_config_is_init_then_rest_then_end(self):
        self.assertEqual(self.full, self.init + self.rest + "end\n")

    def test_init_has_what_the_server_needs_and_no_access_ports(self):
        lines = self.init.splitlines()
        mgmt = self.device["management"]
        for needed in (f"hostname {self.device['hostname']}",
                       f" ip address {mgmt['ip']} {mgmt['netmask']}",
                       f"ip default-gateway {mgmt['gateway']}",
                       "ip ssh version 2", "archive", " path flash:rollback-",
                       "tacacs-server key @TACACS_KEY@", "line vty 0 4"):
            self.assertIn(needed, lines)
        for port in self.device["interfaces"]:
            self.assertNotIn(f"interface {port['name']}", lines)

    def test_rest_is_only_the_access_ports(self):
        lines = self.rest.splitlines()
        for port in self.device["interfaces"]:
            self.assertIn(f"interface {port['name']}", lines)
        for forbidden in ("archive", "aaa new-model", "ip ssh version 2"):
            self.assertNotIn(forbidden, lines)

    def test_generate_writes_the_full_and_the_init_files(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(generate, "OUTPUT", Path(tmp)):
            full = generate.generate(NAME, "yaml")
            init = Path(tmp) / f"{self.device['hostname']}.init.cfg"
            self.assertEqual(full.read_text(), self.full)
            self.assertEqual(init.read_text(), self.init + "end\n")


if __name__ == "__main__":
    unittest.main()
