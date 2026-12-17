"""The nightly reset of the public demo: forget what visitors recorded, then simulate again.

deploy/reset_demo.py talks to the DecisionClock API; here the API is a script of answers.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "deploy"))
import reset_demo  # noqa: E402

BUSY = (409, {"error": {"code": "simulation_busy", "message": "A simulation is already running."}})
DONE = (201, {"id": 7, "seconds": 12.5, "baseline": {"expectedLate": 85.4, "ordersInScope": 263}})


class Api:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []

    def __call__(self, path, body):
        self.calls.append((path, body))
        return self.answers.pop(0)


def run(api, **more):
    pauses, lines = [], []
    reset_demo.reset(api, wait=pauses.append, log=lines.append, **more)
    return pauses, lines


class ResetDemo(unittest.TestCase):
    def test_forgets_every_decision_then_simulates_both_demand_modes(self):
        api = Api((200, {"reset": 2}), DONE, DONE)
        pauses, lines = run(api)
        self.assertEqual(api.calls, [("decisions/reset", {}), ("simulations", {"demand": "plan"}), ("simulations", {"demand": "firm"})])
        self.assertEqual(pauses, [])
        self.assertIn("2 decisions forgotten", lines[0])

    def test_simulates_even_when_nothing_was_recorded(self):
        # An earlier night may have forgotten the decisions and then failed to simulate.
        api = Api((200, {"reset": 0}), DONE, DONE)
        run(api)
        self.assertEqual(len(api.calls), 3)

    def test_waits_for_a_visitor_whose_simulation_is_running(self):
        api = Api((200, {"reset": 1}), BUSY, BUSY, DONE, BUSY, DONE)
        pauses, _ = run(api, pause=30)
        self.assertEqual(pauses, [30, 30, 30])
        self.assertEqual([body for path, body in api.calls if path == "simulations"],
                         [{"demand": "plan"}] * 3 + [{"demand": "firm"}] * 2)

    def test_gives_up_when_the_planner_stays_busy(self):
        api = Api((200, {"reset": 1}), BUSY, BUSY, BUSY)
        with self.assertRaises(reset_demo.Failed) as raised:
            run(api, attempts=3)
        self.assertIn("still busy", str(raised.exception))

    def test_a_failed_reset_stops_before_any_simulation(self):
        api = Api((500, {"error": {"code": "internal_error", "message": "boom"}}))
        with self.assertRaises(reset_demo.Failed) as raised:
            run(api)
        self.assertIn("boom", str(raised.exception))
        self.assertEqual(len(api.calls), 1)

    def test_another_refusal_is_a_failure_not_a_reason_to_wait(self):
        api = Api((200, {"reset": 1}), (409, {"error": {"code": "not_in_result", "message": "no"}}))
        with self.assertRaises(reset_demo.Failed):
            run(api)
        self.assertEqual(len(api.calls), 2)


if __name__ == "__main__":
    unittest.main()
