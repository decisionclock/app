"""C1 — supplier on-time delivery KPI.

The expected numbers are recomputed here straight from the contest CSV files with plain
Python, independently of SCO, and compared with what the native KPI API returns.
"""
import csv
import json
import os
import unittest
from datetime import date

from test_sco_api import call

DATA = os.path.join(os.path.dirname(__file__), "..", "..", "data", "contest")
AS_OF = date(2026, 12, 11)


def rows(name):
    with open(os.path.join(DATA, name), newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def day(value):
    return date.fromisoformat(value[:10])


def expected_by_supplier():
    names = {r["ID"]: r["Name"] for r in rows("suppliers.csv")}
    result = {name: {"on_time": 0, "completed": 0, "overdue": 0} for name in names.values()}
    for r in rows("supplyShipments.csv"):
        bucket = result[names[r["SupplierId"]]]
        committed = day(r["CommittedDeliveryDate"])
        if r["DeliveryDate"]:
            bucket["completed"] += 1
            if day(r["DeliveryDate"]) <= committed:
                bucket["on_time"] += 1
        elif committed < AS_OF:
            bucket["overdue"] += 1
    return result


def kpi_values(name, expand=None):
    path = f"scbi/v1/kpi/values/{name}" + (f"?expandDimension={expand}" if expand else "")
    status, text = call(path)
    if status != 200:
        raise AssertionError(f"{path}: {status} {text}")
    return json.loads(text)["values"]


class SupplierOnTimeDelivery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.expected = expected_by_supplier()

    def test_both_kpis_are_registered_as_native_sco_kpis(self):
        status, text = call("scbi/v1/kpi/definitions")
        self.assertEqual(status, 200, text)
        names = {d["name"] for d in json.loads(text)}
        self.assertLessEqual({"SupplierOnTimeDelivery", "SupplierOverdueShipments"}, names)

    def test_on_time_counts_per_supplier_match_the_source_data(self):
        actual = {v["label"]: v["details"] for v in kpi_values("SupplierOnTimeDelivery", "supplier")}
        self.assertEqual(set(actual), set(self.expected))
        for supplier, e in self.expected.items():
            self.assertEqual(actual[supplier]["rawValue"], e["on_time"], supplier)
            self.assertEqual(actual[supplier]["baseValue"], e["completed"], supplier)

    def test_overall_on_time_rate_uses_completed_shipments_as_denominator(self):
        details = kpi_values("SupplierOnTimeDelivery")[0]["details"]
        self.assertEqual(details["rawValue"], sum(e["on_time"] for e in self.expected.values()))
        self.assertEqual(details["baseValue"], sum(e["completed"] for e in self.expected.values()))
        self.assertEqual(details["baseValue"], 1667)

    def test_overdue_open_shipments_per_supplier_match_the_source_data(self):
        actual = {v["label"]: v["value"] for v in kpi_values("SupplierOverdueShipments", "supplier")}
        expected = {s: e["overdue"] for s, e in self.expected.items() if e["overdue"]}
        self.assertEqual({s: v for s, v in actual.items() if v}, expected)
        self.assertEqual(sum(expected.values()), 22)

    def test_drill_down_listing_returns_the_overdue_shipments(self):
        status, text = call("scbi/v1/kpi/listings/SupplierOverdueShipments?pageSize=100")
        self.assertEqual(status, 200, text)
        listing = json.loads(text)
        self.assertEqual(len(listing), 22)
        for shipment in listing:
            self.assertNotIn("actualTimeOfArrival", shipment)
            self.assertLess(day(shipment["committedTimeOfArrival"]), AS_OF)


if __name__ == "__main__":
    unittest.main()
