"""tools/validate_delays.py: a forecast is scored only on what was known on its day."""
import io
import os
import sys
import unittest
from datetime import date

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path[:0] = [os.path.join(ROOT, "python"), os.path.join(ROOT, "tools")]
import validate_delays as v  # noqa: E402
from decisionclock.montecarlo import DelayModel  # noqa: E402

D = lambda text: date.fromisoformat(text).toordinal()  # noqa: E731


def shipment(supplier, shipped, committed, delivered=None, eta=None, name="s"):
    return {"id": name, "supplier": supplier, "shipped": D(shipped), "committed": D(committed), "eta": D(eta) if eta else D(committed), "delivered": D(delivered) if delivered else None}


class WhatAForecastMayKnow(unittest.TestCase):
    def test_history_holds_only_deliveries_before_the_day(self):
        rows = [shipment("A", "2026-12-01", "2026-12-03", "2026-12-04"), shipment("A", "2026-12-01", "2026-12-03", "2026-12-05"),
                shipment("A", "2026-12-01", "2026-12-03", "2026-12-06"), shipment("B", "2026-12-01", "2026-12-03")]
        self.assertEqual(v.history(rows, D("2026-12-05")), {"A": [1]})
        self.assertEqual(v.history(rows, D("2026-12-06")), {"A": [1, 2]})

    def test_the_arrival_days_are_those_the_application_draws_from(self):
        model = DelayModel({"A": [-2, -1, 0, 0, 1, 1, 2, 3, 4, 5]})
        open_ = shipment("A", "2026-12-01", "2026-12-05")
        days = v.arrival_days(model, open_, D("2026-12-05"))
        self.assertEqual(days, [D("2026-12-06"), D("2026-12-06"), D("2026-12-07"), D("2026-12-08"), D("2026-12-09"), D("2026-12-10")])
        # Overdue by more than anything seen: the ETA, or tomorrow if that has passed too.
        self.assertEqual(v.arrival_days(model, shipment("A", "2026-11-01", "2026-11-20", eta="2026-11-21"), D("2026-12-05")), [D("2026-12-06")])
        self.assertEqual(v.arrival_days(model, shipment("A", "2026-11-01", "2026-11-20", eta="2026-12-09"), D("2026-12-05")), [D("2026-12-09")])

    def test_a_short_history_falls_back_to_all_suppliers_as_in_the_application(self):
        model = DelayModel({"A": [1] * 10, "B": [3]})
        self.assertEqual(set(v.arrival_days(model, shipment("B", "2026-12-01", "2026-12-05"), D("2026-12-05"))), {D("2026-12-06"), D("2026-12-08")})


class OneForecastDay(unittest.TestCase):
    def setUp(self):
        past = [shipment("A", "2026-11-20", "2026-11-25", "2026-11-%02d" % (25 + late), name="past%d" % i) for i, late in enumerate([0, 0, 1, 1, 1, 2, 2, 2, 2, 3])]
        self.rows = past + [
            shipment("A", "2026-12-01", "2026-12-03", "2026-12-04", name="next day"),
            shipment("A", "2026-12-02", "2026-12-04", "2026-12-12", name="after the data ends"),
            shipment("A", "2026-12-02", "2026-12-04", name="never"),
            shipment("A", "2026-12-03", "2026-12-06", "2026-12-07", name="shipped later"),
            shipment("A", "2026-12-01", "2026-12-02", "2026-12-02", name="delivered that day"),
        ]
        self.run_ = v.conditional(self.rows, D("2026-12-02"), D("2026-12-06"))

    def test_open_shipments_are_those_shipped_and_not_yet_delivered(self):
        self.assertEqual((self.run_["train"], self.run_["open"], self.run_["censored"]), (10, 3, 2))

    def test_only_horizons_with_a_known_outcome_are_scored(self):
        # 2 Dec + 1, + 2 and + 3 days are before 6 Dec; + 4 is not.
        self.assertEqual(len(self.run_["events"]["supplier"]), 3 * 3)
        self.assertEqual(len(v.conditional(self.rows, D("2026-12-02"), D("2026-12-04"))["events"]["supplier"]), 3 * 1)

    def test_a_shipment_without_a_delivery_counts_as_not_arrived_and_bounds_the_error(self):
        events, points = self.run_["events"]["committed"], self.run_["points"]["committed"]
        # "next day": committed 3 Dec, arrived 4 Dec. The promise says yes from day 1; it came on day 2.
        self.assertEqual(events[:3], [(1.0, False), (1.0, True), (1.0, True)])
        self.assertEqual(points[0], (1, True))
        # Committed 4 Dec, not delivered before 6 Dec: off by at least two days.
        self.assertEqual(points[1], (2, False))
        self.assertEqual(points[2], (2, False))
        self.assertEqual([happened for _, happened in events[3:]], [False] * 6)

    def test_scores(self):
        self.assertAlmostEqual(v.brier([(1.0, True), (0.0, True), (0.5, False)]), (0 + 1 + 0.25) / 3)
        table = v.calibration([(0.1, False), (0.1, True), (0.9, True), (1.0, True)])
        self.assertEqual([(low, n) for low, _, n, _, _ in table], [(0.0, 2), (0.8, 2)])
        self.assertAlmostEqual(table[0][4], 0.5)


class OneSplit(unittest.TestCase):
    def test_undelivered_shipments_past_their_date_are_late_and_the_rest_are_left_out(self):
        rows = [shipment("A", "2026-11-20", "2026-11-25", "2026-11-25", name="h%d" % i) for i in range(10)] + [
            shipment("A", "2026-12-02", "2026-12-04", "2026-12-06", name="late"),
            shipment("A", "2026-12-02", "2026-12-04", "2026-12-04", name="on time"),
            shipment("A", "2026-12-03", "2026-12-08", name="overdue and open"),
            shipment("A", "2026-12-09", "2026-12-14", name="not due yet")]
        a = v.unconditional(rows, D("2026-12-01"), D("2026-12-11"))
        self.assertEqual((a["train"], a["test"], a["unfinished"], a["unfinishedOverdue"]), (10, 2, 2, 1))
        self.assertAlmostEqual(a["maeCommitted"], 1.0)
        self.assertAlmostEqual(a["completed"]["observedLate"], 0.5)
        self.assertEqual(a["withOverdue"]["n"], 3)
        self.assertAlmostEqual(a["withOverdue"]["observedLate"], 2 / 3)
        # History says "never late": wrong for the two that were.
        self.assertAlmostEqual(a["withOverdue"]["brierSupplier"], 2 / 3)


@unittest.skipUnless(os.path.exists(os.path.join(v.DATA, "supplyShipments.csv")), "the contest data is not fetched")
class TheReport(unittest.TestCase):
    def test_the_committed_report_is_what_the_script_writes_today(self):
        out = io.StringIO()
        v.report(v.load(), out)
        with open(os.path.join(ROOT, "docs", "DELAY_VALIDATION.md"), encoding="utf-8") as f:
            self.assertEqual(out.getvalue(), f.read())


if __name__ == "__main__":
    unittest.main()
