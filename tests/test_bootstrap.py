import io
import unittest
from contextlib import redirect_stdout
from unittest import mock

import bootstrap
import lifecycle_hooks
import os_check
import serial_check
from test_state_machine import FakeDevice, fake_netbox

SHOW = ("Cisco IOS Software, C2960 Software (C2960-LANBASEK9-M), "
        "Version 12.2(55)SE12, RELEASE SOFTWARE (fc1)\n"
        "System serial number            : FOC1237Z3FX\n")


class FakeConsole:
    def __init__(self):
        self.saved = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def enable(self):
        pass

    def send_command(self, cmd, **kwargs):
        return SHOW if cmd == "show version" else "SSH Enabled"

    def send_command_timing(self, cmd, **kwargs):
        self.saved = True
        return "[OK]"


def run_bootstrap(dev, serial="FOC1237Z3FX", version="12.2(55)SE12"):
    console, nb = FakeConsole(), fake_netbox(dev)
    with mock.patch.object(bootstrap, "ConnectHandler", return_value=console), \
            mock.patch.object(serial_check, "get_client", return_value=nb), \
            mock.patch.object(os_check, "get_client", return_value=nb), \
            mock.patch.object(lifecycle_hooks, "get_client", return_value=nb), \
            mock.patch.object(serial_check, "expected_serial", return_value=serial), \
            mock.patch.object(os_check, "expected_version", return_value=version), \
            redirect_stdout(io.StringIO()):
        code = bootstrap.bootstrap("sw")
    return code, console


class Bootstrap(unittest.TestCase):
    def test_a_matching_device_moves_on_to_full_config(self):
        dev = FakeDevice("sw", "provisioning", "serial_check")
        code, console = run_bootstrap(dev)
        self.assertEqual(code, 0)
        self.assertTrue(console.saved)
        self.assertEqual(dev.custom_fields["provisioning_stage"], "full_config")

    def test_a_serial_mismatch_changes_nothing_on_the_switch(self):
        dev = FakeDevice("sw", "provisioning", "serial_check")
        code, console = run_bootstrap(dev, serial="FOCOTHER")
        self.assertEqual(code, 1)
        self.assertFalse(console.saved)
        self.assertEqual(dev.custom_fields["lifecycle_state"], "failed")

    def test_a_device_that_is_not_provisioning_is_refused(self):
        dev = FakeDevice("sw", "production")
        code, console = run_bootstrap(dev)
        self.assertEqual(code, 1)
        self.assertFalse(console.saved)
        self.assertEqual(dev.custom_fields["lifecycle_state"], "production")

    def test_an_ios_mismatch_fails_the_device_at_os_check(self):
        dev = FakeDevice("sw", "provisioning", "serial_check")
        code, console = run_bootstrap(dev, version="15.0(2)SE11")
        self.assertEqual(code, 1)
        self.assertEqual(dev.custom_fields["lifecycle_state"], "failed")


if __name__ == "__main__":
    unittest.main()
