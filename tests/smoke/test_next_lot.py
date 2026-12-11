"""C2 — next-expiring lot API.

Expected answers are recomputed here from productInventory.csv with plain Python,
independently of the service code, for every item in the contest inventory.
"""
import csv
import os
import unittest
from datetime import date, timedelta

from test_sco_api import api

DATA = os.path.join(os.path.dirname(__file__), "..", "..", "data", "contest")
AS_OF = date(2026, 12, 11)


def inventory():
    with open(os.path.join(DATA, "productInventory.csv"), newline="", encoding="utf-8-sig") as f:
        lots = list(csv.DictReader(f))
    for lot in lots:
        lot["expiry"] = date.fromisoformat(lot["ExpirationDate"][:10])
        lot["qty"] = float(lot["Quantity"])
    return lots


def shippable(lots, item, ship, min_days=21):
    good = [x for x in lots if x["ProductId"] == item and x["qty"] > 0 and x["expiry"] > ship + timedelta(days=min_days)]
    return sorted(good, key=lambda x: (x["expiry"], x["id"]))


class NextLot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lots = inventory()
        cls.items = sorted({x["ProductId"] for x in cls.lots})

    def test_health(self):
        status, body = api("health")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["asOf"], AS_OF.isoformat())

    def test_next_lot_of_every_stocked_item_matches_the_source_data(self):
        self.assertEqual(len(self.items), 16)
        for item in self.items:
            status, body = api(f"items/{item}/next-lot")
            self.assertEqual(status, 200, body)
            expected = shippable(self.lots, item, AS_OF)
            if not expected:
                self.assertIsNone(body["nextLot"], item)
                continue
            self.assertEqual(body["nextLot"]["lotId"], expected[0]["id"], item)
            self.assertEqual(body["nextLot"]["expirationDate"], expected[0]["expiry"].isoformat(), item)
            self.assertEqual(body["eligibleLots"], len(expected), item)
            self.assertEqual(body["eligibleQuantity"], sum(x["qty"] for x in expected), item)

    def test_lot_expiring_exactly_21_days_after_shipping_is_skipped(self):
        # PART004 has a lot expiring 2027-01-01, exactly 21 days after the snapshot date.
        boundary = [x for x in self.lots if x["ProductId"] == "PART004" and x["expiry"] == AS_OF + timedelta(days=21)]
        self.assertEqual(len(boundary), 1)
        status, body = api("items/PART004/next-lot")
        self.assertEqual(status, 200, body)
        self.assertNotEqual(body["nextLot"]["lotId"], boundary[0]["id"])
        skipped = {x["lotId"]: x for x in body["excluded"]}
        self.assertEqual(skipped[boundary[0]["id"]]["reason"], "expires_too_soon")
        self.assertEqual(skipped[boundary[0]["id"]]["daysRemaining"], 21)
        self.assertEqual(body["minShelfLifeDays"], 21)

    def test_min_days_parameter_moves_the_boundary(self):
        boundary = [x for x in self.lots if x["ProductId"] == "PART004" and x["expiry"] == AS_OF + timedelta(days=21)][0]
        status, body = api("items/PART004/next-lot?minDays=20")
        self.assertEqual(status, 200, body)
        self.assertEqual(body["nextLot"]["lotId"], boundary["id"])

    def test_expired_lots_are_reported_as_excluded(self):
        expired = [x for x in self.lots if x["expiry"] <= AS_OF]
        self.assertEqual(len(expired), 8)
        item = expired[0]["ProductId"]
        status, body = api(f"items/{item}/next-lot")
        self.assertEqual(status, 200, body)
        n = len([x for x in expired if x["ProductId"] == item])
        self.assertEqual(body["excludedSummary"]["expired"]["lots"], n)

    def test_ship_date_changes_the_answer(self):
        later = AS_OF + timedelta(days=30)
        for item in self.items:
            status, body = api(f"items/{item}/next-lot?shipDate={later.isoformat()}")
            self.assertEqual(status, 200, body)
            expected = shippable(self.lots, item, later)
            self.assertEqual(body["nextLot"] and body["nextLot"]["lotId"], expected[0]["id"] if expected else None, item)

    def test_quantity_spans_lots_and_reports_shortage(self):
        item = "PART004"
        expected = shippable(self.lots, item, AS_OF)
        total = sum(x["qty"] for x in expected)
        status, body = api(f"items/{item}/next-lot?quantity={int(total) + 50}")
        self.assertEqual(status, 200, body)
        self.assertEqual([p["lotId"] for p in body["pickPlan"]], [x["id"] for x in expected])
        self.assertEqual(body["unfilledQuantity"], 50)

    def test_item_without_stock_gets_an_empty_answer_not_an_error(self):
        status, body = api("items/PROD001/next-lot")
        if status == 404:
            self.skipTest("PROD001 is not a product id in this dataset")
        self.assertEqual(status, 200, body)
        self.assertIsNone(body["nextLot"])
        self.assertEqual(body["unfilledQuantity"], 1)

    def test_the_answer_names_the_item(self):
        with open(os.path.join(DATA, "products.csv"), newline="", encoding="utf-8-sig") as f:
            names = {r["ID"]: r["Name"] for r in csv.DictReader(f)}
        _, body = api("items/PART004/next-lot")
        self.assertEqual(body["itemName"], names["PART004"])

    def test_items_lists_everything_in_stock_with_its_name(self):
        with open(os.path.join(DATA, "products.csv"), newline="", encoding="utf-8-sig") as f:
            names = {r["ID"]: r["Name"] for r in csv.DictReader(f)}
        stocked = {}
        for lot in inventory():
            stocked[lot["ProductId"]] = stocked.get(lot["ProductId"], 0) + 1
        status, body = api("items")
        self.assertEqual(status, 200)
        self.assertEqual([i["itemId"] for i in body["items"]], sorted(stocked))
        for item in body["items"]:
            self.assertEqual((item["name"], item["lots"]), (names[item["itemId"]], stocked[item["itemId"]]), item["itemId"])

    def test_unknown_item_is_404(self):
        status, body = api("items/NO-SUCH-ITEM/next-lot")
        self.assertEqual(status, 404, body)
        self.assertEqual(body["error"]["code"], "unknown_item")

    def test_bad_parameters_are_400(self):
        for query, code in [
            ("shipDate=11.12.2026", "invalid_ship_date"),
            ("shipDate=2026-02-30", "invalid_ship_date"),
            ("quantity=0", "invalid_quantity"),
            ("quantity=abc", "invalid_quantity"),
            ("minDays=-1", "invalid_min_days"),
        ]:
            status, body = api(f"items/PART004/next-lot?{query}")
            self.assertEqual(status, 400, (query, body))
            self.assertEqual(body["error"]["code"], code, query)


if __name__ == "__main__":
    unittest.main()
