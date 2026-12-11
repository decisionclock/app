"""Snapshot assembly from SCO rows: demand modes, residual plan demand, hash."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "python"))
from decisionclock import snapshot  # noqa: E402


def raw(**changes):
    rows = {
        "asOf": "2026-12-11",
        "lots": [{"id": "L1", "item": "C", "quantity": 10, "expiry": "2027-03-01 00:00:00"}, {"id": "L2", "item": "C", "quantity": 5, "expiry": None}],
        "inbound": [{"id": "S1", "supplier": "SUP", "committed": "2026-12-15 09:00:00", "eta": None}],
        "inboundLines": [{"shipment": "S1", "item": "B", "quantity": 8}],
        "orders": [{"id": "O1", "due": "2026-12-14 00:00:00", "value": 100}, {"id": "O2", "due": "2026-12-16", "value": 50}],
        "orderLines": [{"order": "O1", "product": "K", "quantity": 4, "shipped": 1}, {"order": "O2", "product": "K", "quantity": 2, "shipped": 2}],
        "bom": [{"product": "K", "item": "C", "quantity": 1}, {"product": "K", "item": "B", "quantity": 2}],
        "plan": [{"product": "K", "start": "2026-12-14", "days": 7, "quantity": 25}],
        "placed": [{"product": "K", "day": "2026-12-14", "quantity": 4}],
        "history": [{"supplier": "SUP", "delay": d} for d in [0] * 12],
    }
    rows.update(changes)
    return rows


class Build(unittest.TestCase):
    def test_firm_demand_keeps_only_what_is_still_to_ship(self):
        built = snapshot.build(raw(), "2026-12-25")
        self.assertEqual([(o["id"], o["lines"]) for o in built["orders"]], [("O1", [{"product": "K", "quantity": 3.0}])])
        self.assertEqual(built["bom"], {"K": {"C": 1.0, "B": 2.0}})
        self.assertEqual([lot["id"] for lot in built["lots"]], ["L1"])  # a lot without an expiry date cannot be judged
        self.assertEqual(built["inbound"][0]["lines"], [{"item": "B", "quantity": 8.0}])
        self.assertEqual(built["inbound"][0]["committed"], "2026-12-15")

    def test_plan_demand_adds_only_the_part_not_yet_ordered(self):
        built = snapshot.build(raw(), "2026-12-25", demand="plan")
        planned = [o for o in built["orders"] if o.get("forecast")]
        self.assertEqual(sum(o["lines"][0]["quantity"] for o in planned), 21)  # 25 planned - 4 placed
        self.assertTrue(all(o["id"].startswith("PLAN|K|") and "2026-12-14" <= o["due"] <= "2026-12-20" for o in planned))
        self.assertTrue(all(o["lines"][0]["quantity"] <= snapshot.MAX_PLAN_KITS for o in planned))

    def test_plan_share_scales_the_plan_before_subtracting_placed_orders(self):
        built = snapshot.build(raw(), "2026-12-25", demand="plan", forecast_share=0.4)
        self.assertEqual(sum(o["lines"][0]["quantity"] for o in built["orders"] if o.get("forecast")), 6)  # 10 - 4
        built = snapshot.build(raw(), "2026-12-25", demand="plan", forecast_share=0.1)
        self.assertEqual([o for o in built["orders"] if o.get("forecast")], [])

    def test_plan_days_before_the_snapshot_or_after_the_horizon_are_dropped(self):
        started = raw(plan=[{"product": "K", "start": "2026-12-08", "days": 7, "quantity": 14}], placed=[])
        planned = [o for o in snapshot.build(started, "2026-12-12", demand="plan")["orders"] if o.get("forecast")]
        self.assertEqual({o["due"] for o in planned}, {"2026-12-11", "2026-12-12"})
        self.assertEqual(sum(o["lines"][0]["quantity"] for o in planned), 7)  # 14 over the 4 remaining days, 2 of them in the horizon

    def test_planned_demand_is_valued_at_the_price_the_kit_has_on_placed_orders(self):
        prices = [{"product": "K", "price": 40, "currency": "USD", "lines": 7}, {"product": "K", "price": 35, "currency": "USD", "lines": 2}]
        planned = [o for o in snapshot.build(raw(prices=prices), "2026-12-25", demand="plan")["orders"] if o.get("forecast")]
        self.assertTrue(planned)
        for o in planned:
            self.assertEqual(o["value"], 40 * o["lines"][0]["quantity"])  # the price most lines were sold at

    def test_planned_demand_for_a_kit_never_sold_has_no_value(self):
        planned = [o for o in snapshot.build(raw(), "2026-12-25", demand="plan")["orders"] if o.get("forecast")]
        self.assertEqual({o["value"] for o in planned}, {0})

    def test_unknown_demand_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            snapshot.build(raw(), "2026-12-25", demand="wishes")


class Hash(unittest.TestCase):
    def test_row_order_does_not_change_the_hash_but_data_does(self):
        one = snapshot.build(raw(), "2026-12-25")
        reordered = raw()
        reordered["orders"].reverse()
        reordered["lots"].reverse()
        reordered["bom"].reverse()
        reordered["orderLines"] = [{"order": "O1", "product": "K", "quantity": 1, "shipped": 0}, {"order": "O1", "product": "K", "quantity": 3, "shipped": 1}]
        one = snapshot.build(dict(raw(), orderLines=list(reversed(reordered["orderLines"]))), "2026-12-25")
        self.assertEqual(snapshot.canonical_hash(one), snapshot.canonical_hash(snapshot.build(reordered, "2026-12-25")))
        self.assertNotEqual(snapshot.canonical_hash(one), snapshot.canonical_hash(snapshot.build(raw(), "2026-12-26")))


class Plan(unittest.TestCase):
    def test_supplier_news_is_compared_with_the_same_run_without_it(self):
        params = {"horizon": "2026-12-25", "iterations": 10, "arrivalOverrides": {"S1": "2026-12-20"}}
        result = json.loads(snapshot.plan_json(json.dumps({"raw": raw(), "params": params})))
        self.assertEqual(result["arrivalOverrides"], [{"shipmentId": "S1", "supplier": "SUP", "committed": "2026-12-15", "arrival": "2026-12-20", "supplierName": "SUP"}])
        plain = json.loads(snapshot.plan_json(json.dumps({"raw": raw(), "params": {"horizon": "2026-12-25", "iterations": 10}})))
        self.assertEqual(result["change"]["expectedLate"], {"before": plain["baseline"]["expectedLate"], "after": result["baseline"]["expectedLate"],
                                                           "change": round(result["baseline"]["expectedLate"] - plain["baseline"]["expectedLate"], 2)})
        self.assertNotIn("change", plain)

    def test_the_open_shipments_are_listed_for_the_news_form(self):
        result = json.loads(snapshot.plan_json(json.dumps({"raw": raw(names={"suppliers": [{"id": "SUP", "name": "Golden Oven"}]}), "params": {"horizon": "2026-12-25", "iterations": 10}})))
        self.assertEqual(result["openShipments"], [{"shipmentId": "S1", "supplier": "SUP", "supplierName": "Golden Oven", "committed": "2026-12-15"}])

    def test_plan_json_reports_the_snapshot_and_suppliers(self):
        result = json.loads(snapshot.plan_json(json.dumps({"raw": raw(), "params": {"horizon": "2026-12-25", "iterations": 10}})))
        self.assertEqual(result["snapshot"]["placedOrders"], 1)
        self.assertEqual(result["snapshot"]["demand"], "firm")
        self.assertEqual(len(result["snapshot"]["hash"]), 16)
        self.assertEqual(result["suppliers"]["SUP"]["sampleSize"], 12)
        self.assertEqual(result["baseline"]["iterations"], 10)

    def test_shipments_carry_the_names_people_know_them_by(self):
        result = {"decisions": [{"type": "expedite", "shipment": {"shipmentId": "S1", "supplier": "SUP", "items": [{"item": "C1", "quantity": 5}, {"item": "C9", "quantity": 1}]}},
                                {"type": "reallocate", "orderPolicy": "smallest_first"}],
                  "decisionsInEffect": [{"type": "expedite", "shipment": {"shipmentId": "S2", "supplier": "NOBODY", "items": []}}]}
        names = {"suppliers": [{"id": "SUP", "name": "Golden Oven Bakery"}], "products": [{"id": "C1", "name": "Butter Cookies"}, {"id": "KIT", "name": "Holiday Basket"}, {"id": "X", "name": None}]}
        snapshot.add_names(result, names)
        shipment = result["decisions"][0]["shipment"]
        self.assertEqual(shipment["supplierName"], "Golden Oven Bakery")
        self.assertEqual([i["name"] for i in shipment["items"]], ["Butter Cookies", "C9"])  # no name: the id stands in
        self.assertEqual(result["decisionsInEffect"][0]["shipment"]["supplierName"], "NOBODY")
        self.assertEqual(result["names"]["products"], {"C1": "Butter Cookies", "KIT": "Holiday Basket"})

    def test_order_rows_say_who_ordered_what_and_for_when(self):
        result = {"decisions": [{"type": "reallocate", "orderPolicy": "smallest_first",
                                 "ordersHelped": [{"orderId": "O1"}, {"orderId": "PLAN|KIT|2026-12-13|1"}], "ordersHurt": [{"orderId": "GONE"}]}],
                  "notHelpedByAnyAction": [{"orderId": "O1", "due": "2026-12-12"}]}
        names = {"customers": [{"id": "CUST1", "name": "Main Street Market"}], "products": [{"id": "KIT", "name": "Holiday Basket"}]}
        orders = [{"id": "O1", "customer": "CUST1", "due": "2026-12-12", "lines": [{"product": "KIT", "quantity": 2.0}, {"product": "OTHER", "quantity": 1.0}]},
                  {"id": "PLAN|KIT|2026-12-13|1", "due": "2026-12-13", "forecast": True, "lines": [{"product": "KIT", "quantity": 5}]}]
        snapshot.add_names(result, names, orders)
        placed, planned = result["decisions"][0]["ordersHelped"]
        self.assertEqual((placed["customer"], placed["due"]), ("Main Street Market", "2026-12-12"))
        self.assertEqual(placed["kits"], [{"product": "Holiday Basket", "quantity": 2}, {"product": "OTHER", "quantity": 1}])
        self.assertEqual((planned.get("customer"), planned["planned"], planned["due"]), (None, True, "2026-12-13"))
        self.assertEqual(planned["kits"], [{"product": "Holiday Basket", "quantity": 5}])
        self.assertEqual(result["decisions"][0]["ordersHurt"], [{"orderId": "GONE"}])  # unknown order: left as it is
        self.assertEqual(result["notHelpedByAnyAction"][0]["customer"], "Main Street Market")

    def test_stock_in_a_humid_zone_is_named_and_reaches_the_plan(self):
        exposed = [{"lotId": "L1", "itemId": "C", "zoneId": "Z1", "zoneName": "Dock", "status": "inspect", "hoursAboveThreshold": 4, "peakHumidity": 90}]
        names = {"products": [{"id": "C", "name": "Cocoa"}]}
        payload = {"raw": raw(names=names, inbound=[{"id": "S1", "supplier": "SUP", "committed": "2026-12-12 09:00:00", "eta": None}]),
                   "params": {"horizon": "2026-12-25", "iterations": 10}, "exposed": exposed}
        result = json.loads(snapshot.plan_json(json.dumps(payload)))
        (row,) = result["inspections"]
        self.assertEqual((row["itemName"], row["zoneName"], row["firstPickDay"]), ("Cocoa", "Dock", "2026-12-13"))  # O1 is due on the 14th and may ship a day early

    def test_a_plan_without_names_still_works(self):
        result = json.loads(snapshot.plan_json(json.dumps({"raw": raw(), "params": {"horizon": "2026-12-25", "iterations": 10}})))
        self.assertEqual(result["names"], {"products": {}})

    def test_the_plan_names_the_currency_and_how_planned_demand_is_valued(self):
        prices = [{"product": "K", "price": 40, "currency": "USD", "lines": 7}]
        result = json.loads(snapshot.plan_json(json.dumps({"raw": raw(prices=prices), "params": {"horizon": "2026-12-25", "iterations": 10, "demand": "plan"}})))
        self.assertEqual(result["currency"], "USD")
        self.assertTrue(any("valued at the price" in a for a in result["assumptions"]))
        self.assertEqual(result["unpricedProducts"], [])
        result = json.loads(snapshot.plan_json(json.dumps({"raw": raw(), "params": {"horizon": "2026-12-25", "iterations": 10, "demand": "plan"}})))
        self.assertEqual((result["currency"], result["unpricedProducts"]), (None, ["K"]))

    def test_plan_demand_is_named_in_the_assumptions(self):
        result = json.loads(snapshot.plan_json(json.dumps({"raw": raw(), "params": {"horizon": "2026-12-25", "iterations": 10, "demand": "plan"}})))
        self.assertIn("planned demand", result["assumptions"][0])
        self.assertGreater(result["snapshot"]["planOrders"], 0)


if __name__ == "__main__":
    unittest.main()
