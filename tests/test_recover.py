import io
import unittest
from contextlib import redirect_stdout
from unittest import mock

import recover


class FakeSwitch:
    def __init__(self, lkg, running, replace_out="Rollback Done", confirm_out="ok"):
        self.lkg = lkg
        self.sequence = list(running)
        self.replace_out = replace_out
        self.confirm_out = confirm_out
        self.calls = []

    def read_lkg(self):
        return self.lkg

    def running(self):
        return self.sequence.pop(0)

    def replace(self, url, minutes):
        self.calls.append(f"replace {url} {minutes}")
        return self.replace_out

    def confirm(self):
        self.calls.append("confirm")
        return self.confirm_out


def go(switch, state="unhealthy", plan=False, begin=True):
    calls = []
    hooks = {
        "begin_recovery": mock.Mock(return_value=begin),
        "fail_if_recovering": mock.Mock(),
        "finish_recovery": mock.Mock(),
    }
    with mock.patch.object(recover, "_device"), \
            mock.patch.object(recover, "_current", return_value=(state, None)), \
            mock.patch.object(recover, "load_device",
                              return_value={"management": {"ip": "1.2.3.4"}}), \
            mock.patch.object(recover.deploy, "differences",
                              side_effect=lambda g, r, n: [] if g == r else ["diff"]), \
            mock.patch.multiple(recover, **hooks), \
            redirect_stdout(io.StringIO()):
        code = recover.recover("sw", "pw", plan=plan, nb=object(), switch=switch)
    return code, hooks


class Recover(unittest.TestCase):
    def test_clean_recovery_confirms_and_moves_to_validating(self):
        sw = FakeSwitch("A", ["B", "A"])
        code, hooks = go(sw)
        self.assertEqual(code, 0)
        self.assertEqual(sw.calls, ["replace flash:lkg.cfg 5", "confirm"])
        hooks["finish_recovery"].assert_called_once()
        hooks["fail_if_recovering"].assert_not_called()

    def test_failed_verification_never_confirms(self):
        sw = FakeSwitch("A", ["B", "B"])
        code, hooks = go(sw)
        self.assertEqual(code, 1)
        self.assertNotIn("confirm", sw.calls)
        hooks["fail_if_recovering"].assert_called_once()

    def test_no_last_known_good_changes_nothing(self):
        sw = FakeSwitch("", ["B"])
        code, hooks = go(sw)
        self.assertEqual(code, 1)
        self.assertEqual(sw.calls, [])
        hooks["begin_recovery"].assert_not_called()

    def test_nothing_to_restore_skips_the_replace(self):
        sw = FakeSwitch("A", ["A"])
        code, hooks = go(sw)
        self.assertEqual(code, 0)
        self.assertEqual(sw.calls, [])
        hooks["finish_recovery"].assert_called_once()

    def test_a_refused_move_to_recovering_stops_everything(self):
        sw = FakeSwitch("A", ["B"])
        code, _ = go(sw, begin=False)
        self.assertEqual(code, 1)
        self.assertEqual(sw.calls, [])

    def test_a_refused_replace_fails_without_confirming(self):
        sw = FakeSwitch("A", ["B"], replace_out="%Error: Invalid input")
        code, hooks = go(sw)
        self.assertEqual(code, 1)
        self.assertNotIn("confirm", sw.calls)
        hooks["fail_if_recovering"].assert_called_once()

    def test_only_unhealthy_devices_are_recovered(self):
        sw = FakeSwitch("A", ["B"])
        code, hooks = go(sw, state="production")
        self.assertEqual(code, 1)
        self.assertEqual(sw.calls, [])
        hooks["begin_recovery"].assert_not_called()

    def test_plan_changes_nothing(self):
        sw = FakeSwitch("A", ["B"])
        code, hooks = go(sw, plan=True)
        self.assertEqual(code, 0)
        self.assertEqual(sw.calls, [])
        hooks["begin_recovery"].assert_not_called()


if __name__ == "__main__":
    unittest.main()
