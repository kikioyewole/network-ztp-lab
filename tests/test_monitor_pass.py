import unittest
from monitor import monitor


class Pass(unittest.TestCase):
    def run_pass(self, state, results):
        looks, naps = [], []
        queue = list(results)

        def assess():
            looks.append(1)
            return queue.pop(0)

        action, _ = monitor(state, assess, naps.append)
        return action, len(looks), naps

    def test_clean_is_looked_at_once(self):
        action, looks, naps = self.run_pass("production", [([], [])])
        self.assertEqual((action, looks, naps), ("ok", 1, []))

    def test_a_transient_problem_is_not_flagged(self):
        action, looks, naps = self.run_pass("production", [(["x"], []), ([], [])])
        self.assertEqual((action, looks, naps), ("ok", 2, [30]))

    def test_a_confirmed_problem_is_flagged(self):
        action, looks, _ = self.run_pass("production", [(["x"], []), (["x"], [])])
        self.assertEqual((action, looks), ("flag", 2))

    def test_unreachable_is_unknown(self):
        action, looks, _ = self.run_pass("production", [None])
        self.assertEqual((action, looks), ("unknown", 1))

    def test_non_production_is_never_looked_at(self):
        action, looks, _ = self.run_pass("maintenance", [])
        self.assertEqual((action, looks), ("skip", 0))


if __name__ == "__main__":
    unittest.main()
