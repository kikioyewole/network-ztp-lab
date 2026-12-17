import unittest
from provision import provision


def make(calls, label, code=0, boom=False):
    def step():
        calls.append(label)
        if boom:
            raise RuntimeError("serial port busy")
        return code
    return (label, step)


class TestProvision(unittest.TestCase):
    def test_all_steps_run_in_order(self):
        calls = []
        steps = [make(calls, "a"), make(calls, "b"), make(calls, "c")]
        self.assertEqual(provision("dev", steps=steps), 0)
        self.assertEqual(calls, ["a", "b", "c"])

    def test_stops_at_first_failure(self):
        calls = []
        steps = [make(calls, "a"), make(calls, "b", code=1), make(calls, "c")]
        self.assertEqual(provision("dev", steps=steps), 1)
        self.assertEqual(calls, ["a", "b"])

    def test_crash_is_caught_and_stops(self):
        calls = []
        steps = [make(calls, "a", boom=True), make(calls, "b")]
        self.assertEqual(provision("dev", steps=steps), 1)
        self.assertEqual(calls, ["a"])


if __name__ == "__main__":
    unittest.main()
