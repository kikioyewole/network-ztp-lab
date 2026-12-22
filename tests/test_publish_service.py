import pathlib
import tempfile
import unittest
from unittest import mock

import publish


def run_publish(state, begin_result=True):
    tmp = pathlib.Path(tempfile.mkdtemp())
    (tmp / "output").mkdir()
    (tmp / "tftp").mkdir()
    (tmp / "output" / "sw.cfg").write_text("cfg\n")
    begin = mock.Mock(return_value=begin_result)
    with mock.patch.multiple(
            publish, ROOT=tmp, TFTP=tmp / "tftp", HISTORY=tmp / "hist",
            selected_source=mock.Mock(return_value="yaml"),
            load_device=mock.Mock(return_value={"hostname": "sw"}),
            render=mock.Mock(return_value=(None, "cfg\n")),
            validate=mock.Mock(return_value=True),
            inject=lambda text: text,
            begin_provisioning=begin,
            _state=mock.Mock(return_value=state)):
        ok = publish.publish("sw")
    return ok, begin, tmp / "tftp" / "sw.cfg"


class InServicePublish(unittest.TestCase):
    def test_maintenance_publishes_without_changing_state(self):
        ok, begin, dest = run_publish("maintenance")
        self.assertTrue(ok)
        begin.assert_not_called()
        self.assertTrue(dest.exists())

    def test_ready_still_goes_through_begin_provisioning(self):
        ok, begin, dest = run_publish("ready")
        self.assertTrue(ok)
        begin.assert_called_once_with("sw")
        self.assertTrue(dest.exists())

    def test_other_states_are_refused_by_begin_provisioning(self):
        ok, begin, dest = run_publish("production", begin_result=False)
        self.assertFalse(ok)
        begin.assert_called_once_with("sw")
        self.assertFalse(dest.exists())


if __name__ == "__main__":
    unittest.main()
