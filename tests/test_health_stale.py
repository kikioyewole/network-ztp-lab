import unittest
from unittest import mock

import health

STALE = "the published file does not match the golden config; run publish first"


class StalePublishedFile(unittest.TestCase):
    def run_drift(self, problems):
        with mock.patch.object(health.deploy, "load_golden",
                               return_value=("g", "1.1.1.1", "sw", problems)), \
             mock.patch.object(health.pc, "fetch_running", return_value="r"), \
             mock.patch.object(health.deploy, "differences", return_value=[]):
            return health.check_drift("sw", "1.1.1.1", "p")

    def test_stale_published_file_is_not_a_health_problem(self):
        self.assertEqual(self.run_drift([STALE]), [])

    def test_a_real_golden_problem_still_fails(self):
        out = self.run_drift(["golden config failed validation"])
        self.assertEqual(len(out), 1)


if __name__ == "__main__":
    unittest.main()
