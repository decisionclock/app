"""The Decision Clock checked against a full search written here, not taken from the planner.

Every decision day from the snapshot to the horizon is simulated with `Twin.run` directly;
the last day on which the action still reaches the threshold must be the planner's answer.
The cases are generated from a fixed seed, so a failure can be reproduced by its number.
"""
import os
import random
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "python"))
from decisionclock import decisions, montecarlo  # noqa: E402
from decisionclock.twin import Twin, from_day  # noqa: E402

AS_OF = date(2026, 12, 11)
CASES = 400
THRESHOLD = 0.5


def iso(offset):
    return (AS_OF + timedelta(days=offset)).isoformat()


def generated(number):
    """A small warehouse: three components, three kits, a few lots, shipments and orders."""
    rng = random.Random(number)
    bom = {"K1": {"A": 1, "B": 1}, "K2": {"B": 1, "C": 1}, "K3": {"A": 2}}
    lots = [{"id": "LOT-%d" % i, "item": rng.choice("ABC"), "quantity": rng.randint(1, 8), "expiry": iso(rng.randint(20, 50))}
            for i in range(rng.randint(0, 4))]
    inbound = [{"id": "SHIP-%d" % i, "supplier": "S%d" % rng.randint(1, 2), "committed": iso(rng.randint(-1, 12)), "eta": None,
                "lines": [{"item": rng.choice("ABC"), "quantity": rng.randint(2, 10)}]}
               for i in range(rng.randint(1, 4))]
    orders = [{"id": "ORD-%d" % i, "due": iso(rng.randint(-1, 14)), "value": 100,
               "lines": [{"product": rng.choice(sorted(bom)), "quantity": rng.randint(1, 5)}]}
              for i in range(rng.randint(2, 8))]
    snapshot = {
        "asOf": iso(0), "horizon": iso(14),
        "policy": {"minShelfLifeDays": 21, "earlyShipDays": rng.randint(0, 2), "inboundShelfLifeDays": rng.choice([24, 28, 35, 60])},
        "lots": lots, "inbound": inbound, "orders": orders, "bom": bom,
    }
    model = montecarlo.DelayModel({"S1": [rng.randint(0, 4) for _ in range(12)], "S2": [rng.randint(0, 6) for _ in range(12)]})
    return snapshot, model, rng.randint(1, 3), rng.randint(0, 3)


def total_late(twin, scenario_list, moved=None, policy="due_date", policy_from=None):
    total = 0
    for arrivals in scenario_list:
        arrivals = dict(arrivals)
        arrivals.update({sid: move(arrivals[sid]) for sid, move in (moved or {}).items()})
        total += twin.run(arrivals, policy, policy_from)["late"]
    return total  # whole orders over all scenarios: compared without rounding


def helpful_days(twin, scenario_list, shipment=None, days=0, lead=0, policy=None, threshold=THRESHOLD):
    """Every decision day on which the action avoids at least `threshold` late orders."""
    nothing = total_late(twin, scenario_list)
    helpful = []
    for day in range(twin.as_of, twin.horizon + 1):
        moved = {shipment: lambda a, day=day: min(a, max(a - days, day + lead))} if shipment else None
        late = total_late(twin, scenario_list, moved, policy or "due_date", day if policy else None)
        if nothing - late >= threshold * len(scenario_list):
            helpful.append(day)
    return helpful


def last_helpful_day(twin, scenario_list, shipment=None, days=0, lead=0, policy=None, threshold=THRESHOLD):
    """(first, last) of those days, or (None, None)."""
    helpful = helpful_days(twin, scenario_list, shipment, days, lead, policy, threshold)
    return (helpful[0], helpful[-1]) if helpful else (None, None)


class AgainstFullSearch(unittest.TestCase):
    def test_last_decision_day_equals_the_full_search(self):
        checked = 0
        for number in range(CASES):
            snapshot, model, days, lead = generated(number)
            twin = Twin(snapshot)
            scenario_list = montecarlo.scenarios(twin, model, 6, number)
            baseline = montecarlo.evaluate(twin, scenario_list)
            actions = [({"expedite": {sid: days}, "minLeadDays": lead}, dict(shipment=sid, days=days, lead=lead)) for sid in sorted(twin.inbound)]
            actions.append(({"orderPolicy": "smallest_first"}, dict(policy="smallest_first")))
            sid = sorted(twin.inbound)[0]
            actions.append(({"expedite": {sid: days}, "minLeadDays": lead, "orderPolicy": "smallest_first"}, dict(shipment=sid, days=days, lead=lead, policy="smallest_first")))
            for action, search in actions:
                first, last = last_helpful_day(twin, scenario_list, **search)
                window = decisions.decision_window(twin, scenario_list, baseline, action, THRESHOLD)
                self.assertEqual((from_day(window[0]), from_day(window[1])), (from_day(first), from_day(last)), "case %d, %r" % (number, action))
                checked += first is not None
        self.assertGreater(checked, 50)  # the generator does produce actions that help

    def test_every_shipment_that_helps_on_some_day_is_offered(self):
        offered_late = 0
        for number in range(CASES):
            snapshot, model, days, lead = generated(number)
            twin = Twin(snapshot)
            scenario_list = montecarlo.scenarios(twin, model, 6, number)
            helps = {sid for sid in twin.inbound if last_helpful_day(twin, scenario_list, sid, days, lead)[1] is not None}
            plan = decisions.plan(twin, model, iterations=6, seed=number, expedite_days=days, min_lead_days=lead, threshold=THRESHOLD, max_shipments=10)
            offered = {d["shipment"]["shipmentId"]: d for d in plan["decisions"] if d["type"] == "expedite"}
            self.assertLessEqual(helps, set(offered), "case %d" % number)
            for sid in helps:
                first, last = last_helpful_day(twin, scenario_list, sid, days, lead)
                self.assertEqual((offered[sid]["helpsFrom"], offered[sid]["decideBy"]), (from_day(first), from_day(last)), "case %d %s" % (number, sid))
                self.assertNotEqual(offered[sid]["group"], "no_longer_helps")
                offered_late += first > twin.as_of
                # Every day the row is drawn as open is a day the full search found helpful.
                helpful = helpful_days(twin, scenario_list, sid, days, lead)
                self.assertEqual(offered[sid]["helpfulDays"], [from_day(day) for day in helpful], "case %d %s" % (number, sid))
                self.assertEqual(offered[sid]["gapDays"], [from_day(day) for day in range(first, last + 1) if day not in helpful], "case %d %s" % (number, sid))
                self.assertEqual(offered[sid]["helpsToday"], first == twin.as_of, "case %d %s" % (number, sid))
        self.assertGreater(offered_late, 0)  # including actions that only start to help later


if __name__ == "__main__":
    unittest.main()
