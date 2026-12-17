import unittest
from extras import find_extras

RULES = {
    "ignore_lines": ["version 12.2", "no ip http server"],
    "ignore_patterns": [r"Current configuration : \d+ bytes"],
    "empty_sections": [r"interface FastEthernet0/\d+"],
}
GOLD = "hostname lab\ninterface FastEthernet0/1\n switchport mode access\n"


def run_with(extra):
    return GOLD + extra


class TestExtras(unittest.TestCase):
    def test_clean_when_identical(self):
        self.assertEqual(find_extras(GOLD, GOLD, RULES), [])

    def test_lldp_run_is_flagged(self):
        found = find_extras(GOLD, run_with("lldp run\n"), RULES)
        self.assertEqual(len(found), 1)
        self.assertIn("lldp run", found[0])

    def test_boilerplate_and_changing_byte_count_pass(self):
        extra = "version 12.2\nCurrent configuration : 1922 bytes\nno ip http server\n"
        self.assertEqual(find_extras(GOLD, run_with(extra), RULES), [])

    def test_enabled_http_server_is_flagged(self):
        found = find_extras(GOLD, run_with("ip http server\n"), RULES)
        self.assertEqual(len(found), 1)

    def test_empty_interface_ok_but_edited_interface_flagged(self):
        ok = run_with("interface FastEthernet0/2\n")
        self.assertEqual(find_extras(GOLD, ok, RULES), [])
        bad = run_with("interface FastEthernet0/2\n switchport access vlan 20\n")
        found = find_extras(GOLD, bad, RULES)
        self.assertEqual(len(found), 1)
        self.assertIn("vlan 20", found[0])

    def test_extra_line_under_golden_section_flagged(self):
        running = GOLD + " spanning-tree portfast\n"
        found = find_extras(GOLD, running, RULES)
        self.assertEqual(len(found), 1)
        self.assertIn("portfast", found[0])


if __name__ == "__main__":
    unittest.main()
