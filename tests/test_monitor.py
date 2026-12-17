import unittest
from monitor import decide


class Decide(unittest.TestCase):
    def test_maintenance_is_suppressed(self):
        self.assertEqual(decide("maintenance", ["x"], [])[0], "skip")

    def test_non_production_states_are_skipped(self):
        for state in ("provisioning", "validating", "unhealthy", "ready"):
            self.assertEqual(decide(state, ["x"], ["y"])[0], "skip")

    def test_unreachable_is_unknown_not_drift(self):
        self.assertEqual(decide("production", [], [], reachable=False)[0], "unknown")

    def test_drift_is_flagged(self):
        action, reason = decide("production", ["EXTRA SECTION: lldp run"], [])
        self.assertEqual(action, "flag")
        self.assertIn("lldp run", reason)

    def test_failed_health_is_flagged(self):
        action, reason = decide("production", [], ["no err-disabled ports"])
        self.assertEqual(action, "flag")
        self.assertTrue(reason.startswith("health:"))

    def test_both_are_reported_together(self):
        _, reason = decide("production", ["d"], ["h"])
        self.assertIn("drift: d", reason)
        self.assertIn("health: h", reason)

    def test_long_lists_are_truncated(self):
        _, reason = decide("production", ["a", "b", "c", "d", "e"], [])
        self.assertIn("(+2 more)", reason)

    def test_clean_is_ok(self):
        self.assertEqual(decide("production", [], [])[0], "ok")


if __name__ == "__main__":
    unittest.main()
