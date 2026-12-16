import json
import tempfile
import unittest
from pathlib import Path

import state_machine
from lifecycle import (MAX_MAINTENANCE_MINUTES, STATES, TransitionError,
                       alerts_suppressed, check_maintenance_minutes)
from test_state_machine import FakeDevice, fake_netbox


class Maintenance(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(setattr, state_machine, "AUDIT_DIR", state_machine.AUDIT_DIR)
        self.addCleanup(setattr, state_machine, "AUDIT_LOG", state_machine.AUDIT_LOG)
        state_machine.AUDIT_DIR = Path(tmp.name) / "audit"
        state_machine.AUDIT_LOG = state_machine.AUDIT_DIR / "audit.jsonl"

    def audit_lines(self):
        path = state_machine.AUDIT_LOG
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text().splitlines()]

    def test_maintenance_needs_a_duration(self):
        dev = FakeDevice("sw", "production")
        with self.assertRaises(TransitionError):
            state_machine.change_state("sw", "maintenance", reason="power cycle",
                                       nb=fake_netbox(dev))
        self.assertEqual(dev.updates, [])

    def test_maintenance_sets_and_clears_the_deadline(self):
        dev = FakeDevice("sw", "production")
        nb = fake_netbox(dev)
        state_machine.change_state("sw", "maintenance", reason="power cycle",
                                   nb=nb, minutes=30)
        self.assertTrue(dev.custom_fields["maintenance_until"].endswith("Z"))
        state_machine.change_state("sw", "validating", nb=nb)
        self.assertIsNone(dev.custom_fields["maintenance_until"])
        lines = self.audit_lines()
        self.assertIsNotNone(lines[0]["until"])
        self.assertIsNone(lines[1]["until"])

    def test_sweep_moves_only_overdue_devices(self):
        late = FakeDevice("late", "maintenance")
        late.custom_fields["maintenance_until"] = "2000-01-01T00:00:00Z"
        fine = FakeDevice("fine", "maintenance")
        fine.custom_fields["maintenance_until"] = "2999-01-01T00:00:00Z"
        busy = FakeDevice("busy", "production")
        moved = state_machine.sweep_overdue(nb=fake_netbox(late, fine, busy))
        self.assertEqual(moved, ["late"])
        self.assertEqual(late.custom_fields["lifecycle_state"], "unhealthy")
        self.assertEqual(fine.custom_fields["lifecycle_state"], "maintenance")
        self.assertEqual(busy.custom_fields["lifecycle_state"], "production")

    def test_adopt_cannot_start_in_maintenance(self):
        dev = FakeDevice("sw")
        with self.assertRaises(TransitionError):
            state_machine.adopt("sw", "maintenance", "why", nb=fake_netbox(dev))
        self.assertEqual(dev.updates, [])

    def test_alerts_are_suppressed_only_in_maintenance(self):
        for state in STATES:
            with self.subTest(state=state):
                self.assertEqual(alerts_suppressed(state), state == "maintenance")

    def test_maintenance_minutes_limits(self):
        for bad in (0, -5, MAX_MAINTENANCE_MINUTES + 1, "30", None, True):
            with self.subTest(minutes=bad):
                with self.assertRaises(TransitionError):
                    check_maintenance_minutes(bad)
        check_maintenance_minutes(1)
        check_maintenance_minutes(MAX_MAINTENANCE_MINUTES)


if __name__ == "__main__":
    unittest.main()
