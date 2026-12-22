import unittest
from unittest import mock

import deploy
from drill_recover_fail import DrillSwitch


class DoctoredLook(unittest.TestCase):
    def test_only_the_second_look_gets_the_extra_line(self):
        with mock.patch.object(deploy.Switch, "running", return_value="a\n"):
            switch = DrillSwitch("h", "p")
            first = switch.running()
            second = switch.running()
        self.assertNotIn("drill-unexpected", first)
        self.assertIn("drill-unexpected", second)


if __name__ == "__main__":
    unittest.main()
