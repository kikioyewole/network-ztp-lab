import unittest
from unittest import mock

import deploy


class Differences(unittest.TestCase):
    def test_combines_missing_lines_and_unexpected_extras(self):
        with mock.patch.object(deploy, "compare", return_value=["missing: x"]), \
                mock.patch.object(deploy, "find_extras",
                                  return_value=["EXTRA SECTION: lldp run"]), \
                mock.patch.object(deploy, "drift_rules", return_value={}):
            self.assertEqual(deploy.differences("g", "r", "sw"),
                             ["missing: x", "EXTRA SECTION: lldp run"])

    def test_extras_alone_count_as_differences(self):
        with mock.patch.object(deploy, "compare", return_value=[]), \
                mock.patch.object(deploy, "find_extras",
                                  return_value=["EXTRA SECTION: lldp run"]), \
                mock.patch.object(deploy, "drift_rules", return_value={}):
            self.assertEqual(len(deploy.differences("g", "r", "sw")), 1)


if __name__ == "__main__":
    unittest.main()
