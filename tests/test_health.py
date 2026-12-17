import io
import unittest
from contextlib import redirect_stdout

import health
from test_state_machine import FakeDevice, fake_netbox

VLANS = """
VLAN Name                             Status    Ports
---- -------------------------------- --------- -------------------------------
1    default                          active    Fa0/1, Fa0/2, Gi0/1, Gi0/2
1002 fddi-default                     act/unsup
1003 token-ring-default               act/unsup
1004 fddinet-default                  act/unsup
1005 trnet-default                    act/unsup
"""
MACS = "Mac Entries for Vlan 1:\nDynamic Address Count  : 1\nTotal Mac Addresses    : 1\n"
CDP_HEADER = ("Capability Codes: R - Router\n\n"
              "Device ID        Local Intrfce     Holdtme    Capability  Platform  Port ID\n")
CDP_ONE = CDP_HEADER + "lab-infra-sw01.lab  Gig 0/1   150   S I   WS-C2960  Gig 0/24\n"
CDP_WRAPPED = CDP_HEADER + "a-very-long-device-name.example.local\n                 Gig 0/2   150   S I   WS-C2960  Gig 0/1\n"
FLASH = "32514048 bytes total (14991360 bytes free)\n"
LIMITS = {"min_vlans": 1, "min_macs": 1, "min_flash_free_bytes": 5000000}


def facts(**over):
    base = {"cdp": CDP_HEADER, "vlans": VLANS, "macs": MACS,
            "errdisabled": "", "flash": FLASH}
    base.update(over)
    return base


class FakeCollector:
    def __init__(self, data=None, error=None):
        self.data, self.error = data, error

    def collect(self):
        if self.error:
            raise self.error
        return self.data


def run(dev, collector, apply=False, peers=(), drift=None):
    with redirect_stdout(io.StringIO()):
        return health.run("sw", "pw", apply=apply, nb=fake_netbox(dev),
                          drift=drift or (lambda *args: []), lkg=lambda *args: None,
                          collector=collector, expectations=("1.2.3.4", list(peers), LIMITS))


class Parsers(unittest.TestCase):
    def test_parsers_read_real_switch_output(self):
        self.assertEqual(health.parse_vlans(VLANS), 1)
        self.assertEqual(health.parse_macs(MACS), 1)
        self.assertEqual(health.parse_flash_free(FLASH), 14991360)
        self.assertEqual(health.parse_cdp(CDP_HEADER), [])
        self.assertEqual(health.parse_cdp(CDP_ONE), ["lab-infra-sw01"])
        self.assertEqual(health.parse_cdp(CDP_WRAPPED), ["a-very-long-device-name"])


class Evaluate(unittest.TestCase):
    def ok(self, results):
        return [ok for _, ok in results]

    def test_a_healthy_switch_with_no_recorded_cable_passes(self):
        self.assertTrue(all(self.ok(health.evaluate(facts(), [], LIMITS))))

    def test_a_missing_recorded_neighbor_fails(self):
        results = health.evaluate(facts(), ["lab-infra-sw01"], LIMITS)
        self.assertFalse(results[0][1])

    def test_the_recorded_neighbor_present_passes(self):
        results = health.evaluate(facts(cdp=CDP_ONE), ["lab-infra-sw01"], LIMITS)
        self.assertTrue(results[0][1])

    def test_an_err_disabled_port_fails(self):
        bad = "Port  Name  Status  Reason\nFa0/3  err-disabled  bpduguard\n"
        results = health.evaluate(facts(errdisabled=bad), [], LIMITS)
        self.assertFalse(results[3][1])


class Apply(unittest.TestCase):
    def test_a_healthy_validating_device_becomes_production(self):
        dev = FakeDevice("sw", "validating")
        self.assertEqual(run(dev, FakeCollector(facts()), apply=True), 0)
        self.assertEqual(dev.custom_fields["lifecycle_state"], "production")

    def test_an_unhealthy_validating_device_becomes_unhealthy(self):
        dev = FakeDevice("sw", "validating")
        code = run(dev, FakeCollector(facts()), apply=True, peers=["lab-infra-sw01"])
        self.assertEqual(code, 1)
        self.assertEqual(dev.custom_fields["lifecycle_state"], "unhealthy")

    def test_a_device_that_is_not_validating_is_not_moved(self):
        dev = FakeDevice("sw", "production")
        self.assertEqual(run(dev, FakeCollector(facts()), apply=True), 1)
        self.assertEqual(dev.custom_fields["lifecycle_state"], "production")

    def test_an_unreachable_switch_leaves_the_state_alone(self):
        dev = FakeDevice("sw", "validating")
        code = run(dev, FakeCollector(error=OSError("timeout")), apply=True)
        self.assertEqual(code, 1)
        self.assertEqual(dev.custom_fields["lifecycle_state"], "validating")


if __name__ == "__main__":
    unittest.main()
