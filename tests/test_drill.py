import unittest

from drill_cut import cut_management


class CutManagement(unittest.TestCase):
    def test_adds_one_shutdown_under_vlan1(self):
        text = "hostname x\ninterface Vlan1\n ip address 1.1.1.1 255.255.255.0\n!\n"
        out = cut_management(text)
        self.assertIn(" shutdown\n!", out)
        self.assertEqual(out.count("shutdown"), 1)

    def test_refuses_when_vlan1_is_missing(self):
        with self.assertRaises(ValueError):
            cut_management("hostname x\n")

    def test_replaces_no_shutdown_with_shutdown(self):
        text = "interface Vlan1\n ip address 1.1.1.1 255.255.255.0\n no shutdown\n!\n"
        out = cut_management(text)
        self.assertNotIn("no shutdown", out)
        self.assertEqual(out.count("shutdown"), 1)
        self.assertIn(" shutdown\n!", out)


if __name__ == "__main__":
    unittest.main()
