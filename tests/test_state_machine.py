import json
import tempfile
import types
import unittest
from pathlib import Path

import requests

import state_machine
from lifecycle import TransitionError


class FakeDevice:
    def __init__(self, name, state=None, stage=None, fail=False):
        self.name = name
        self.custom_fields = {"lifecycle_state": state, "provisioning_stage": stage}
        self.updates = []
        self.fail = fail

    def update(self, data):
        if self.fail:
            raise requests.exceptions.ConnectionError("down")
        self.updates.append(data)
        self.custom_fields.update(data["custom_fields"])
        return True


class FakeDevices:
    def __init__(self, devices):
        self._devices = {d.name: d for d in devices}

    def get(self, name=None):
        return self._devices.get(name)

    def filter(self, **kwargs):
        return list(self._devices.values())


def fake_netbox(*devices):
    return types.SimpleNamespace(
        dcim=types.SimpleNamespace(devices=FakeDevices(devices)))


class StateMachine(unittest.TestCase):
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

    def test_legal_move_writes_and_is_audited(self):
        dev = FakeDevice("sw", "validating")
        state_machine.change_state("sw", "production", nb=fake_netbox(dev))
        self.assertEqual(dev.custom_fields["lifecycle_state"], "production")
        self.assertIsNone(dev.custom_fields["provisioning_stage"])
        lines = self.audit_lines()
        self.assertEqual(len(lines), 1)
        self.assertEqual((lines[0]["from"], lines[0]["to"]), ("validating", "production"))

    def test_refused_move_changes_nothing_and_logs_nothing(self):
        dev = FakeDevice("sw", "ready")
        with self.assertRaises(TransitionError):
            state_machine.change_state("sw", "production", nb=fake_netbox(dev))
        self.assertEqual(dev.updates, [])
        self.assertEqual(self.audit_lines(), [])

    def test_entering_provisioning_starts_at_first_stage(self):
        dev = FakeDevice("sw", "ready")
        state_machine.change_state("sw", "provisioning", nb=fake_netbox(dev))
        self.assertEqual(dev.custom_fields["provisioning_stage"], "serial_check")

    def test_stages_advance_in_order_and_provisioning_ends_after_full_config(self):
        dev = FakeDevice("sw", "ready")
        nb = fake_netbox(dev)
        state_machine.change_state("sw", "provisioning", nb=nb)
        with self.assertRaises(TransitionError):
            state_machine.change_state("sw", "validating", nb=nb)
        for expected in ("init_config", "os_check", "full_config"):
            state_machine.advance_stage("sw", nb=nb)
            self.assertEqual(dev.custom_fields["provisioning_stage"], expected)
        with self.assertRaises(TransitionError):
            state_machine.advance_stage("sw", nb=nb)
        state_machine.change_state("sw", "validating", nb=nb)
        self.assertEqual(dev.custom_fields["lifecycle_state"], "validating")
        self.assertIsNone(dev.custom_fields["provisioning_stage"])

    def test_stage_cannot_advance_outside_provisioning(self):
        dev = FakeDevice("sw", "production")
        with self.assertRaises(TransitionError):
            state_machine.advance_stage("sw", nb=fake_netbox(dev))
        self.assertEqual(dev.updates, [])

    def test_adopt_works_once_and_needs_a_reason(self):
        dev = FakeDevice("sw")
        nb = fake_netbox(dev)
        with self.assertRaises(TransitionError):
            state_machine.adopt("sw", "validating", "", nb=nb)
        with self.assertRaises(TransitionError):
            state_machine.adopt("sw", "provisioning", "why", nb=nb)
        state_machine.adopt("sw", "validating", "existing device", nb=nb)
        self.assertEqual(dev.custom_fields["lifecycle_state"], "validating")
        with self.assertRaises(TransitionError):
            state_machine.adopt("sw", "production", "again", nb=nb)
        self.assertEqual(len(dev.updates), 1)
        self.assertEqual(len(self.audit_lines()), 1)

    def test_deliberate_moves_need_a_reason(self):
        dev = FakeDevice("sw", "production")
        nb = fake_netbox(dev)
        with self.assertRaises(TransitionError):
            state_machine.change_state("sw", "maintenance", nb=nb)
        self.assertEqual(dev.updates, [])
        state_machine.change_state("sw", "maintenance", reason="power cycle",
                                   nb=nb, minutes=30)
        self.assertEqual(self.audit_lines()[0]["reason"], "power cycle")

    def test_unknown_device_is_an_error(self):
        with self.assertRaises(state_machine.StateError):
            state_machine.change_state("ghost", "ready", nb=fake_netbox())

    def test_failed_write_is_not_audited(self):
        dev = FakeDevice("sw", fail=True)
        with self.assertRaises(state_machine.StateError):
            state_machine.change_state("sw", "ready", nb=fake_netbox(dev))
        self.assertEqual(self.audit_lines(), [])

    def test_one_audit_line_per_change(self):
        dev = FakeDevice("sw", "ready")
        nb = fake_netbox(dev)
        state_machine.change_state("sw", "provisioning", nb=nb)
        with self.assertRaises(TransitionError):
            state_machine.change_state("sw", "production", nb=nb)
        state_machine.advance_stage("sw", nb=nb)
        self.assertEqual([line["event"] for line in self.audit_lines()],
                         ["state", "stage"])


if __name__ == "__main__":
    unittest.main()
