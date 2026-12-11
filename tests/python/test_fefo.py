"""FEFO lot selection rules. Runs without IRIS:  python3 -m unittest discover -s tests/python"""
import json
import os
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "python"))
from decisionclock import fefo  # noqa: E402

SHIP = date(2026, 12, 11)


def lot(uid, days, quantity=10, **extra):
    """A lot that expires `days` days after the ship date (None = no expiry date)."""
    expiry = None if days is None else (SHIP + timedelta(days=days)).isoformat() + " 11:05:00"
    return {"uid": uid, "siteLocationId": "LOC-WARE-001", "quantity": quantity, "quantityUom": "Each", "expirationDate": expiry, **extra}


class ShelfLifeBoundary(unittest.TestCase):
    def test_twenty_days_left_is_too_soon(self):
        result = fefo.plan([lot("A", 20)], SHIP)
        self.assertIsNone(result["nextLot"])
        self.assertEqual(result["excluded"][0]["reason"], "expires_too_soon")

    def test_exactly_twenty_one_days_left_is_still_too_soon(self):
        result = fefo.plan([lot("A", 21)], SHIP)
        self.assertIsNone(result["nextLot"])
        self.assertEqual(result["excluded"][0]["reason"], "expires_too_soon")
        self.assertEqual(result["excluded"][0]["daysRemaining"], 21)

    def test_twenty_two_days_left_can_ship(self):
        result = fefo.plan([lot("A", 22)], SHIP)
        self.assertEqual(result["nextLot"]["lotId"], "A")
        self.assertEqual(result["nextLot"]["daysRemaining"], 22)

    def test_the_window_is_a_parameter(self):
        self.assertEqual(fefo.plan([lot("A", 21)], SHIP, min_days=20)["nextLot"]["lotId"], "A")

    def test_the_hour_of_expiry_does_not_matter_only_the_day(self):
        early = {**lot("A", 22), "expirationDate": (SHIP + timedelta(days=22)).isoformat() + " 00:00:01"}
        self.assertEqual(fefo.plan([early], SHIP)["nextLot"]["lotId"], "A")

    def test_eligibility_is_judged_on_the_ship_date_not_today(self):
        later = SHIP + timedelta(days=5)
        self.assertIsNotNone(fefo.plan([lot("A", 25)], SHIP)["nextLot"])
        self.assertIsNone(fefo.plan([lot("A", 25)], later)["nextLot"])


class Exclusions(unittest.TestCase):
    def reason(self, a_lot):
        return fefo.plan([a_lot], SHIP)["excluded"][0]["reason"]

    def test_expired_lot(self):
        self.assertEqual(self.reason(lot("A", -3)), "expired")

    def test_lot_expiring_on_the_ship_date_counts_as_expired(self):
        self.assertEqual(self.reason(lot("A", 0)), "expired")

    def test_lot_without_expiry_date_is_not_shipped(self):
        self.assertEqual(self.reason(lot("A", None)), "unknown_expiry")

    def test_empty_lot(self):
        self.assertEqual(self.reason(lot("A", 60, quantity=0)), "no_stock")

    def test_fully_reserved_lot(self):
        self.assertEqual(self.reason(lot("A", 60, quantity=10, quantityReserved=10)), "no_stock")

    def test_blocked_lot_in_any_letter_case(self):
        self.assertEqual(self.reason(lot("A", 60, status="Hold")), "blocked")
        self.assertEqual(self.reason(lot("A", 60, status="BLOCKED")), "blocked")

    def test_summary_counts_lots_and_quantity_per_reason(self):
        result = fefo.plan([lot("A", -1, 5), lot("B", -2, 7), lot("C", 10, 3), lot("D", 40, 9)], SHIP)
        self.assertEqual(result["excludedSummary"], {"expired": {"lots": 2, "quantity": 12}, "expires_too_soon": {"lots": 1, "quantity": 3}})

    def test_long_exclusion_lists_are_capped_and_flagged(self):
        result = fefo.plan([lot("L%03d" % i, 5) for i in range(30)], SHIP)
        self.assertEqual(len(result["excluded"]), fefo.MAX_EXCLUDED_LISTED)
        self.assertTrue(result["excludedListTruncated"])
        self.assertEqual(result["excludedSummary"]["expires_too_soon"]["lots"], 30)


class Ordering(unittest.TestCase):
    def test_earliest_expiry_among_shippable_lots_wins(self):
        result = fefo.plan([lot("LATE", 90), lot("SOON", 30), lot("TOO-SOON", 10)], SHIP)
        self.assertEqual(result["nextLot"]["lotId"], "SOON")

    def test_same_expiry_day_is_broken_by_lot_id(self):
        result = fefo.plan([lot("B", 30), lot("A", 30)], SHIP)
        self.assertEqual(result["nextLot"]["lotId"], "A")

    def test_next_lot_does_not_depend_on_requested_quantity(self):
        lots = [lot("SMALL", 30, 2), lot("BIG", 60, 500)]
        self.assertEqual(fefo.plan(lots, SHIP, quantity=100)["nextLot"]["lotId"], "SMALL")


class PickPlan(unittest.TestCase):
    def test_one_lot_covers_the_request(self):
        result = fefo.plan([lot("A", 30, 10)], SHIP, quantity=4)
        self.assertEqual([(p["lotId"], p["quantity"]) for p in result["pickPlan"]], [("A", 4)])
        self.assertEqual(result["unfilledQuantity"], 0)

    def test_request_spans_lots_in_expiry_order(self):
        result = fefo.plan([lot("C", 90, 10), lot("A", 30, 3), lot("B", 60, 4)], SHIP, quantity=9)
        self.assertEqual([(p["lotId"], p["quantity"]) for p in result["pickPlan"]], [("A", 3), ("B", 4), ("C", 2)])
        self.assertEqual(result["unfilledQuantity"], 0)

    def test_shortage_is_reported_not_hidden(self):
        result = fefo.plan([lot("A", 30, 3), lot("X", 5, 100)], SHIP, quantity=10)
        self.assertEqual([(p["lotId"], p["quantity"]) for p in result["pickPlan"]], [("A", 3)])
        self.assertEqual(result["unfilledQuantity"], 7)
        self.assertEqual(result["eligibleQuantity"], 3)

    def test_reserved_quantity_is_not_available(self):
        result = fefo.plan([lot("A", 30, 10, quantityReserved=6)], SHIP, quantity=10)
        self.assertEqual(result["pickPlan"][0]["quantity"], 4)
        self.assertEqual(result["unfilledQuantity"], 6)

    def test_no_lots_at_all(self):
        result = fefo.plan([], SHIP, quantity=5)
        self.assertIsNone(result["nextLot"])
        self.assertEqual(result["pickPlan"], [])
        self.assertEqual(result["unfilledQuantity"], 5)


class Warnings(unittest.TestCase):
    def test_missing_reservation_data_is_disclosed(self):
        self.assertTrue(any("on-hand" in w for w in fefo.plan([lot("A", 30)], SHIP)["dataWarnings"]))

    def test_no_warning_when_reservations_are_present(self):
        self.assertEqual(fefo.plan([lot("A", 30, quantityReserved=0)], SHIP)["dataWarnings"], [])

    def test_mixed_units_are_flagged(self):
        lots = [lot("A", 30, quantityReserved=0), {**lot("B", 40, quantityReserved=0), "quantityUom": "Case"}]
        self.assertTrue(any("units of measure" in w for w in fefo.plan(lots, SHIP)["dataWarnings"]))


class JsonEntryPoint(unittest.TestCase):
    def test_round_trip(self):
        payload = json.dumps({"lots": [lot("A", 30, 10)], "shipDate": SHIP.isoformat(), "quantity": 2, "minDays": 21})
        result = json.loads(fefo.plan_json(payload))
        self.assertEqual(result["nextLot"]["lotId"], "A")
        self.assertEqual(result["pickPlan"][0]["quantity"], 2)


if __name__ == "__main__":
    unittest.main()
