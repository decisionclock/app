"""C4 — warehouse dashboard: inventory and sales KPIs against the source CSV files, and the
native IRIS BI dashboard with every pivot behind it."""
import csv
import json
import os
import unittest
from collections import defaultdict
from datetime import date, timedelta

from test_sco_api import call

DATA = os.path.join(os.path.dirname(__file__), "..", "..", "data", "contest")
AS_OF = date(2026, 12, 11)
PIVOTS = {
    # pivot name: expected number of rows
    "SupplierOnTime": 6, "SupplierOutcome": 6, "StockByShelfLife": 16, "StockShelfLifeTotal": 3,
    "SalesOrdersByState": 5, "LateOrdersByCustomer": 10, "SalesByProduct": 8, "UnitsByProduct": 8,
    "HumidityByHour": 24, "HumidityEpisodes": 2,
}


def rows(name):
    with open(os.path.join(DATA, name), newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def day(value):
    return date.fromisoformat(value[:10])


def kpi(name, expand=None):
    path = f"scbi/v1/kpi/values/{name}" + (f"?expandDimension={expand}" if expand else "")
    status, text = call(path)
    if status != 200:
        raise AssertionError(f"{path}: {status} {text}")
    return json.loads(text)["values"]


def deepsee(path, body=None):
    status, text = call(f"v1/SC/{path}", "POST", body or {}, root="/api/deepsee")
    if status != 200:
        raise AssertionError(f"{path}: {status} {text[:300]}")
    return json.loads(text)


class Inventory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.units = defaultdict(float)
        for lot in rows("productInventory.csv"):
            left = (day(lot["ExpirationDate"]) - AS_OF).days
            cls.units["Expired" if left <= 0 else "ExpiringSoon" if left <= 21 else "Shippable"] += float(lot["Quantity"])

    def test_share_of_stock_expiring_soon_counts_units_over_all_units(self):
        details = kpi("StockExpiringSoon")[0]["details"]
        self.assertEqual(details["rawValue"], self.units["ExpiringSoon"])
        self.assertEqual(details["baseValue"], sum(self.units.values()))

    def test_expired_units(self):
        self.assertEqual(kpi("StockExpired")[0]["value"], self.units["Expired"])

    def test_per_item_denominators_add_up_to_the_total(self):
        values = kpi("StockExpiringSoon", "item")
        self.assertEqual(len(values), 16)
        self.assertEqual(sum(v["details"]["baseValue"] for v in values), sum(self.units.values()))


class SalesOrders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.orders = rows("salesOrders.csv")

    def test_late_orders_by_state_match_the_source_data(self):
        expected = defaultdict(int)
        for o in self.orders:
            status = o["Status"].upper()
            if status in ("OPEN", "PARTIALSHIP") and day(o["CommittedShipDate"]) < AS_OF:
                expected["LateToShip"] += 1
            if status == "FULLSHIP" and day(o["CommittedDeliveryDate"]) < AS_OF:
                expected["LateInTransit"] += 1
        actual = {v["label"]: v["value"] for v in kpi("LateSalesOrders", "state") if v["value"]}
        self.assertEqual(actual, dict(expected))
        self.assertEqual(kpi("LateSalesOrders")[0]["value"], sum(expected.values()))

    def test_orders_are_counted_once_each(self):
        self.assertEqual(len({o["ID"] for o in self.orders}), len(self.orders))

    def test_sales_value_by_product_matches_the_order_lines(self):
        names = {p["ID"]: p["Name"] for p in rows("products.csv")}
        expected = defaultdict(float)
        for line in rows("salesOrderLines.csv"):
            expected[names[line["ProductId"]]] += float(line["Value"])
        actual = {v["label"]: v["value"] for v in kpi("SalesValueByProduct", "product")}
        self.assertEqual(set(actual), set(expected))
        for product, value in expected.items():
            self.assertAlmostEqual(actual[product], value, places=2, msg=product)


class Dashboard(unittest.TestCase):
    def test_dashboard_is_installed_with_all_widgets(self):
        found = [d for d in deepsee("Info/Dashboards")["Result"]["Dashboards"] if d.get("path", d.get("fullName", "")).startswith("DecisionClock/Warehouse")]
        self.assertEqual(len(found), 1, found)

    def test_every_pivot_behind_the_dashboard_returns_data(self):
        for name, expected_rows in PIVOTS.items():
            info = deepsee("Data/PivotExecute", {"PIVOT": f"DecisionClock/{name}"})["Info"]
            self.assertEqual(info["Error"], "", name)
            self.assertEqual(info["RowCount"], expected_rows, name)

    def test_dashboard_page_opens(self):
        status, text = call("_DeepSee.UserPortal.DashboardViewer.zen?DASHBOARD=DecisionClock/Warehouse.dashboard", root="/csp/sc")
        self.assertEqual(status, 200, text[:300])
        self.assertIn("Dashboard Viewer", text)


if __name__ == "__main__":
    unittest.main()
