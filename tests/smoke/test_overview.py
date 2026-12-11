"""/overview and /suppliers agree with the native SCO KPIs and with the source data."""
import json
import unittest

from test_sco_api import api, call


def kpi(name, expand=None):
    path = f"scbi/v1/kpi/values/{name}" + (f"?expandDimension={expand}" if expand else "")
    status, text = call(path)
    if status != 200:
        raise AssertionError(f"{path}: {status} {text}")
    return json.loads(text)["values"]


class Suppliers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        status, cls.body = api("suppliers")
        assert status == 200, cls.body

    def test_counts_match_the_native_kpi_for_every_supplier(self):
        native = {v["label"]: v["details"] for v in kpi("SupplierOnTimeDelivery", "supplier")}
        self.assertEqual(self.body["total"], 6)
        for s in self.body["items"]:
            self.assertEqual(s["onTime"], native[s["name"]]["rawValue"], s["name"])
            self.assertEqual(s["completedShipments"], native[s["name"]]["baseValue"], s["name"])
            self.assertEqual(s["onTime"] + s["late"], s["completedShipments"])
            self.assertAlmostEqual(s["onTimeRate"], 100 * s["onTime"] / s["completedShipments"], delta=0.05)

    def test_overdue_shipments_match_the_native_kpi_and_are_listed(self):
        native = {v["label"]: v["value"] for v in kpi("SupplierOverdueShipments", "supplier")}
        for s in self.body["items"]:
            self.assertEqual(s["overdueOpen"], native[s["name"]], s["name"])
            self.assertEqual(len(s["overdueShipments"]), s["overdueOpen"])
            days = [x["daysOverdue"] for x in s["overdueShipments"]]
            self.assertEqual(days, sorted(days, reverse=True))
            self.assertTrue(all(d >= 1 for d in days))

    def test_worst_supplier_comes_first(self):
        rates = [s["onTimeRate"] for s in self.body["items"]]
        self.assertEqual(rates, sorted(rates))

    def test_pagination(self):
        status, page = api("suppliers?pageSize=4&pageIndex=1")
        self.assertEqual(status, 200, page)
        self.assertEqual([s["supplierId"] for s in page["items"]], [s["supplierId"] for s in self.body["items"][4:]])
        self.assertEqual(page["total"], 6)
        status, empty = api("suppliers?pageSize=4&pageIndex=9")
        self.assertEqual((status, empty["items"]), (200, []))

    def test_bad_paging_is_400(self):
        for query, code in (("pageSize=0", "invalid_page_size"), ("pageSize=many", "invalid_page_size"), ("pageIndex=-1", "invalid_page_index")):
            status, body = api(f"suppliers?{query}")
            self.assertEqual(status, 400, query)
            self.assertEqual(body["error"]["code"], code)


class Overview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        status, cls.body = api("overview")
        assert status == 200, cls.body

    def test_snapshot_date(self):
        self.assertEqual(self.body["asOf"], "2026-12-11")

    def test_supplier_block_matches_the_native_kpis(self):
        details = kpi("SupplierOnTimeDelivery")[0]["details"]
        block = self.body["suppliers"]
        self.assertEqual((block["onTime"], block["completedShipments"]), (details["rawValue"], details["baseValue"]))
        self.assertEqual(block["overdueOpenShipments"], kpi("SupplierOverdueShipments")[0]["value"])
        self.assertEqual(block["lowestOnTime"]["name"], "North Pole Confections")

    def test_stock_block_matches_the_native_kpis(self):
        details = kpi("StockExpiringSoon")[0]["details"]
        block = self.body["stock"]
        self.assertEqual(block["expiringSoon"]["units"], details["rawValue"])
        self.assertEqual(block["units"], details["baseValue"])
        self.assertEqual(block["expired"]["units"], kpi("StockExpired")[0]["value"])
        self.assertEqual(block["expired"]["units"] + block["expiringSoon"]["units"] + block["shippable"]["units"], block["units"])
        self.assertEqual(block["lots"], 120)
        self.assertLessEqual(len(block["largestExpiringSoon"]), 5)

    def test_sales_order_block_matches_the_native_kpi(self):
        block = self.body["salesOrders"]
        self.assertEqual(block["late"], kpi("LateSalesOrders")[0]["value"])
        self.assertEqual(block["orders"], 3620)
        self.assertEqual(sum(s["orders"] for s in block["byState"].values()), block["orders"])
        self.assertEqual(block["byState"]["lateToShip"]["orders"] + block["byState"]["lateInTransit"]["orders"], block["late"])

    def test_humidity_block_matches_the_humidity_route(self):
        status, humidity = api("humidity")
        block = self.body["humidity"]
        self.assertEqual(block["outdoorHumidity"], humidity["latest"]["humidity"])
        self.assertEqual(block["feedStatus"], humidity["feed"]["status"])
        self.assertEqual(len(block["activeEpisodes"]), sum(kpi_value["value"] for kpi_value in kpi("WarehouseHumidityAlert")))

    def test_every_block_names_its_kpis_and_definition(self):
        status, text = call("scbi/v1/kpi/definitions")
        known = {d["name"] for d in json.loads(text)}
        for name in ("suppliers", "stock", "salesOrders", "humidity"):
            self.assertLessEqual(set(self.body[name]["kpis"]), known, name)
        for name in ("suppliers", "stock", "salesOrders"):
            self.assertTrue(self.body[name]["definition"])

    def test_open_issue_count_includes_the_humidity_issue(self):
        self.assertGreaterEqual(self.body["issues"]["open"], 1)


if __name__ == "__main__":
    unittest.main()
