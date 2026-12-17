import unittest
from health import abbreviate, evaluate, parse_status

STATUS = """Port      Name               Status       Vlan       Duplex  Speed Type
Fa0/1                        connected    1          a-full  a-100 10/100BaseTX
Fa0/2                        notconnect   1            auto   auto 10/100BaseTX
Gi0/1     uplink             connected    1          a-full a-1000 10/100/1000BaseTX
"""
LIMITS = {"min_vlans": 1, "min_macs": 1, "min_flash_free_bytes": 1}


def facts(status):
    return {"cdp": "", "vlans": "", "macs": "", "errdisabled": "",
            "flash": "", "status": status}


def host_check(checks):
    return [c for c in checks if c[0].startswith("host-facing")]


class TestHostLinks(unittest.TestCase):
    def test_abbreviate(self):
        self.assertEqual(abbreviate("FastEthernet0/1"), "Fa0/1")
        self.assertEqual(abbreviate("GigabitEthernet0/2"), "Gi0/2")
        self.assertEqual(abbreviate("TenGigabitEthernet1/0/1"), "Te1/0/1")

    def test_parse_status(self):
        got = parse_status(STATUS)
        self.assertEqual(got["Fa0/1"], "connected")
        self.assertEqual(got["Fa0/2"], "notconnect")
        self.assertEqual(got["Gi0/1"], "connected")
        self.assertNotIn("Port", got)

    def test_connected_host_port_passes(self):
        limits = dict(LIMITS, host_links=["FastEthernet0/1"])
        (label, ok), = host_check(evaluate(facts(STATUS), [], limits))
        self.assertTrue(ok)

    def test_notconnect_host_port_fails(self):
        limits = dict(LIMITS, host_links=["FastEthernet0/2"])
        (label, ok), = host_check(evaluate(facts(STATUS), [], limits))
        self.assertFalse(ok)

    def test_no_host_links_adds_no_check(self):
        self.assertEqual(host_check(evaluate(facts(STATUS), [], LIMITS)), [])


if __name__ == "__main__":
    unittest.main()
