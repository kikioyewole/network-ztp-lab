import contextlib
import io
import unittest

import deploy

LISTING = """Directory of flash:/

    2  -rwx     9827106  Feb 23 2022 01:44:51 +00:00  c2960-lanbasek9-mz.122-55.SE12.bin
  624  -rwx        3754  Apr 27 1993 05:02:01 +00:00  config.text.renamed
  625  -rwx        1922   Mar 2 1993 09:36:07 +00:00  rollback--Mar--2-09-36-05-1
  627  -rwx        3604   Mar 2 1993 08:14:02 +00:00  rollback--Mar--2-08-14-01.574-0
  629  -rwx        1913   Mar 7 1993 05:03:29 +00:00  lkg.cfg
  626  -rwx        5475   Mar 2 1993 09:42:39 +00:00  private-config.text
"""
ROLLBACKS = ["rollback--Mar--2-09-36-05-1", "rollback--Mar--2-08-14-01.574-0"]


class FakeConn:
    def __init__(self, names):
        self.names, self.deleted = list(names), []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def send_command(self, cmd, **kw):
        rows = [f"  {i}  -rwx  1922  Mar 2 1993 09:36:07 +00:00  {n}"
                for i, n in enumerate(self.names, start=600)]
        keep = ["  1  -rwx  1913  Mar 7 1993 05:03:29 +00:00  lkg.cfg",
                "  2  -rwx  3754  Apr 27 1993 05:02:01 +00:00  config.text"]
        return "Directory of flash:/\n\n" + "\n".join(rows + keep)

    def send_command_timing(self, cmd, **kw):
        if cmd.startswith("delete /force flash:"):
            name = cmd.split(":", 1)[1]
            self.deleted.append(name)
            if name in self.names:
                self.names.remove(name)
        return ""


class RollbackNames(unittest.TestCase):
    def test_only_rollback_files_match(self):
        self.assertEqual(deploy.rollback_names(LISTING), ROLLBACKS)


class Prune(unittest.TestCase):
    def test_deletes_only_rollback_files_by_exact_name(self):
        conn = FakeConn(ROLLBACKS)
        switch = deploy.Switch("h", "p")
        switch._connect = lambda: conn
        deleted, left = switch.prune_rollbacks()
        self.assertEqual(sorted(deleted), sorted(ROLLBACKS))
        self.assertEqual(left, [])
        self.assertEqual(sorted(conn.deleted), sorted(ROLLBACKS))

    def test_a_failed_prune_only_warns(self):
        class Broken:
            def prune_rollbacks(self):
                raise RuntimeError("no login")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            deploy.prune_after_confirm(Broken())
        self.assertIn("WARNING", out.getvalue())

    def test_reports_files_that_could_not_be_removed(self):
        class Stuck:
            def prune_rollbacks(self):
                return ["a"], ["b"]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            deploy.prune_after_confirm(Stuck())
        self.assertIn("1 could not be removed", out.getvalue())


if __name__ == "__main__":
    unittest.main()
