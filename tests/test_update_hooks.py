import io
import unittest
from contextlib import redirect_stdout
from unittest import mock

import update_hooks
from state_machine import StateError


class Hooks(unittest.TestCase):
    def call(self, hook, state, *args, error=None):
        with mock.patch.object(update_hooks, "_device"), \
                mock.patch.object(update_hooks, "_current", return_value=(state, None)), \
                mock.patch.object(update_hooks, "change_state", side_effect=error) as change, \
                redirect_stdout(io.StringIO()):
            result = hook("sw", *args, nb=object())
        return result, change

    def test_failure_in_maintenance_goes_unhealthy_with_the_reason(self):
        result, change = self.call(update_hooks.fail_if_maintenance, "maintenance", "boom")
        self.assertTrue(result)
        change.assert_called_once()
        self.assertEqual(change.call_args.args, ("sw", "unhealthy"))
        self.assertEqual(change.call_args.kwargs["reason"], "boom")

    def test_failure_outside_maintenance_changes_nothing(self):
        result, change = self.call(update_hooks.fail_if_maintenance, "production", "boom")
        self.assertFalse(result)
        change.assert_not_called()

    def test_success_in_maintenance_goes_to_validating(self):
        result, change = self.call(update_hooks.finish_update, "maintenance")
        self.assertTrue(result)
        self.assertEqual(change.call_args.args, ("sw", "validating"))

    def test_success_outside_maintenance_changes_nothing(self):
        result, change = self.call(update_hooks.finish_update, "provisioning")
        self.assertFalse(result)
        change.assert_not_called()

    def test_a_refused_move_is_reported_not_raised(self):
        result, _ = self.call(update_hooks.finish_update, "maintenance",
                              error=StateError("no"))
        self.assertFalse(result)


if __name__ == "__main__":
    unittest.main()
