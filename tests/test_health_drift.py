import unittest
from unittest import mock

import health


class CheckDrift(unittest.TestCase):
    def test_returns_the_differences(self):
        with mock.patch.object(health.deploy, "load_golden",
                               return_value=("g", "1.2.3.4", "sw", [])), \
                mock.patch.object(health.pc, "fetch_running", return_value="r"), \
                mock.patch.object(health.deploy, "differences",
                                  return_value=["EXTRA SECTION: lldp run"]):
            self.assertEqual(health.check_drift("sw", "1.2.3.4", "pw"),
                             ["EXTRA SECTION: lldp run"])

    def test_invalid_golden_is_reported_not_compared(self):
        with mock.patch.object(health.deploy, "load_golden",
                               return_value=("g", "1.2.3.4", "sw", ["bad"])), \
                mock.patch.object(health.pc, "fetch_running") as fetch:
            self.assertEqual(health.check_drift("sw", "ip", "pw"),
                             ["golden failed validation: bad"])
            fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
