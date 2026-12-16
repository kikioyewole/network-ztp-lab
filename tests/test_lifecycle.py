import unittest

from lifecycle import (
    NEEDS_REASON, STAGES, STATES, TRANSITIONS, TransitionError,
    check_transition, first_stage, next_stage,
)


def listed_moves():
    return [(a, b) for a, targets in TRANSITIONS.items() for b in targets]


class TransitionTable(unittest.TestCase):
    def test_every_listed_move_is_accepted(self):
        for current, target in listed_moves():
            reason = "test" if (current, target) in NEEDS_REASON else None
            stage = "full_config" if (current, target) == ("provisioning", "validating") else None
            with self.subTest(move=(current, target)):
                check_transition(current, target, reason=reason, stage=stage)

    def test_every_unlisted_move_is_refused(self):
        for current in [None, *STATES]:
            for target in STATES:
                if target in TRANSITIONS[current]:
                    continue
                with self.subTest(move=(current, target)):
                    with self.assertRaises(TransitionError):
                        check_transition(current, target, reason="test", stage="full_config")

    def test_production_has_exactly_one_way_in(self):
        entrances = [c for c, t in listed_moves() if t == "production"]
        self.assertEqual(entrances, ["validating"])

    def test_deliberate_moves_need_a_reason(self):
        for current, target in NEEDS_REASON:
            with self.subTest(move=(current, target)):
                with self.assertRaises(TransitionError):
                    check_transition(current, target)
                check_transition(current, target, reason="planned work")

    def test_provisioning_ends_only_after_full_config(self):
        for stage in (None, "serial_check", "init_config", "os_check"):
            with self.subTest(stage=stage):
                with self.assertRaises(TransitionError):
                    check_transition("provisioning", "validating", stage=stage)
        check_transition("provisioning", "validating", stage="full_config")

    def test_unknown_names_are_refused(self):
        with self.assertRaises(TransitionError):
            check_transition("bogus", "ready")
        with self.assertRaises(TransitionError):
            check_transition("ready", "bogus")

    def test_stages_advance_in_order(self):
        stage = first_stage()
        seen = [stage]
        while stage != STAGES[-1]:
            stage = next_stage(stage)
            seen.append(stage)
        self.assertEqual(tuple(seen), STAGES)

    def test_stage_errors(self):
        with self.assertRaises(TransitionError):
            next_stage("full_config")
        with self.assertRaises(TransitionError):
            next_stage("bogus")


if __name__ == "__main__":
    unittest.main()
