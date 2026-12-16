import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import preflight
import state_machine
from lifecycle import TransitionError

DEVICE = {"hostname": "sw"}
TEXT = "hostname sw\nend\n"


class Preflight(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "output").mkdir()
        (self.root / "output" / "sw.cfg").write_text(TEXT)
        for patch in (
            mock.patch.object(preflight, "ROOT", self.root),
            mock.patch.object(preflight, "render", return_value=(DEVICE, TEXT)),
            mock.patch.object(preflight, "validate", return_value=True),
            mock.patch.object(preflight, "compare_device", return_value=[]),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def run_quiet(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = preflight.main(list(argv))
        return code, out.getvalue()

    def test_all_checks_pass(self):
        code, out = self.run_quiet("sw")
        self.assertEqual(code, 0)
        self.assertIn("PASSED", out)
        self.assertNotIn("FAIL", out)

    def test_stale_output_fails(self):
        (self.root / "output" / "sw.cfg").write_text("old config\n")
        code, out = self.run_quiet("sw")
        self.assertEqual(code, 1)
        self.assertIn("FAIL output/ matches a fresh render", out)

    def test_missing_output_fails(self):
        (self.root / "output" / "sw.cfg").unlink()
        code, out = self.run_quiet("sw")
        self.assertEqual(code, 1)
        self.assertIn("is missing", out)

    def test_render_failure_does_not_stop_the_other_checks(self):
        with mock.patch.object(preflight, "render",
                               side_effect=SystemExit("NetBox unreachable")):
            code, out = self.run_quiet("sw")
        self.assertEqual(code, 1)
        self.assertIn("NetBox unreachable", out)
        preflight.validate.assert_called_once()

    def test_sources_disagree_fails(self):
        with mock.patch.object(preflight, "compare_device",
                               return_value=["ip differs"]):
            code, out = self.run_quiet("sw")
        self.assertEqual(code, 1)
        self.assertIn("ip differs", out)

    def test_set_ready_runs_only_after_a_full_pass(self):
        with mock.patch.object(state_machine, "change_state",
                               return_value=("ready", None)) as change:
            code, out = self.run_quiet("sw", "--set-ready")
        self.assertEqual(code, 0)
        change.assert_called_once_with("sw", "ready", reason="pre-flight passed")

    def test_set_ready_is_not_called_when_a_check_fails(self):
        with mock.patch.object(preflight, "compare_device", return_value=["x"]), \
                mock.patch.object(state_machine, "change_state") as change:
            code, out = self.run_quiet("sw", "--set-ready")
        self.assertEqual(code, 1)
        change.assert_not_called()
        self.assertIn("not marking Ready", out)

    def test_a_refused_move_is_reported(self):
        with mock.patch.object(state_machine, "change_state",
                               side_effect=TransitionError("no")):
            code, out = self.run_quiet("sw", "--set-ready")
        self.assertEqual(code, 1)
        self.assertIn("refused: no", out)


if __name__ == "__main__":
    unittest.main()
