import unittest

import deploy

SAMPLE = ("%Error deleting flash:rollback--Mar--2-08-14-01.574-0 "
          "(No such file or directory)Rollback Confirmed Change: Backing up current "
          "running config to flash:rollback--Mar--7-06-11-00-11")


class StaleRollbackMessage(unittest.TestCase):
    def test_the_harmless_message_is_not_a_refusal(self):
        checked = deploy.STALE_ROLLBACK.sub("", SAMPLE)
        self.assertFalse(any(m in checked for m in deploy.REFUSAL_MARKERS))

    def test_other_errors_still_count(self):
        out = SAMPLE + "\n%Error opening tftp://192.168.100.1/sw.cfg (Timed out)"
        checked = deploy.STALE_ROLLBACK.sub("", out)
        self.assertTrue(any(m in checked for m in deploy.REFUSAL_MARKERS))


if __name__ == "__main__":
    unittest.main()
