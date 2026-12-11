"""Warehouse twin: the control fixture from the specification and the model invariants."""
import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "python"))
from decisionclock.twin import Twin, to_day  # noqa: E402


def fixture(**changes):
    """Kit K needs one C and one B. 10 C on hand expiring 2027-01-10, no B.
    10 B are inbound for 2026-12-19. One order for 10 kits is due 2026-12-20.
    With the 21-day rule the C lot may ship on 19 December but not on 20 December."""
    snapshot = {
        "asOf": "2026-12-11", "horizon": "2026-12-25",
        "policy": {"minShelfLifeDays": 21, "earlyShipDays": 1, "inboundShelfLifeDays": 60},
        "lots": [{"id": "LOT-C", "item": "C", "quantity": 10, "expiry": "2027-01-10"}],
        "inbound": [{"id": "SHIP-B", "supplier": "S1", "committed": "2026-12-19", "eta": "2026-12-19", "lines": [{"item": "B", "quantity": 10}]}],
        "orders": [{"id": "ORD-1", "due": "2026-12-20", "value": 500, "lines": [{"product": "K", "quantity": 10}]}],
        "bom": {"K": {"C": 1, "B": 1}},
    }
    snapshot.update(changes)
    return snapshot


def order(result, order_id="ORD-1"):
    return next(o for o in result["orders"] if o["id"] == order_id)


class ControlFixture(unittest.TestCase):
    def test_arrival_on_the_19th_ships_the_order_on_time_one_day_early(self):
        result = Twin(fixture()).run(detail=True)
        self.assertEqual((result["onTime"], result["late"]), (1, 0))
        self.assertEqual(order(result)["shippedOn"], "2026-12-19")

    def test_arrival_on_the_21st_ships_nothing_because_the_c_lot_is_no_longer_shippable(self):
        twin = Twin(fixture())
        result = twin.run({"SHIP-B": to_day("2026-12-21")}, detail=True)
        self.assertEqual((result["onTime"], result["late"], result["unshipped"]), (0, 1, 1))
        self.assertEqual(order(result)["blockedBy"], ["B", "C"])
        self.assertEqual(result["stock"]["C"]["consumed"], 0)
        self.assertEqual(result["stock"]["C"]["remaining"], 10)

    def test_without_early_shipping_the_same_order_cannot_be_met(self):
        snapshot = fixture(policy={"minShelfLifeDays": 21, "earlyShipDays": 0, "inboundShelfLifeDays": 60})
        self.assertEqual(Twin(snapshot).run()["late"], 1)

    def test_a_lot_past_the_cutoff_is_never_picked(self):
        result = Twin(fixture()).run({"SHIP-B": to_day("2026-12-20")}, detail=True)
        self.assertEqual(result["picks"], [])
        self.assertEqual(order(result)["blockedBy"], ["C"])


class Invariants(unittest.TestCase):
    def big(self):
        return fixture(
            lots=[
                {"id": "C1", "item": "C", "quantity": 4, "expiry": "2027-03-01"},
                {"id": "C2", "item": "C", "quantity": 6, "expiry": "2027-02-01"},
                {"id": "C0", "item": "C", "quantity": 50, "expiry": "2026-12-20"},
                {"id": "B1", "item": "B", "quantity": 3, "expiry": "2027-03-01"},
            ],
            orders=[
                {"id": "A", "due": "2026-12-12", "value": 1, "lines": [{"product": "K", "quantity": 2}]},
                {"id": "B", "due": "2026-12-13", "value": 1, "lines": [{"product": "K", "quantity": 5}]},
                {"id": "C", "due": "2026-12-22", "value": 1, "lines": [{"product": "K", "quantity": 4}]},
            ],
        )

    def test_stock_is_conserved_and_never_negative(self):
        result = Twin(self.big()).run(detail=True)
        for item, s in result["stock"].items():
            self.assertAlmostEqual(s["initial"] + s["received"], s["remaining"] + s["consumed"], msg=item)
            self.assertGreaterEqual(s["remaining"], 0)
        self.assertGreater(result["stock"]["B"]["received"], 0)

    def test_picks_follow_first_expired_first_out_among_shippable_lots(self):
        result = Twin(self.big()).run(detail=True)
        first = [p for p in result["picks"] if p["order"] == "A" and p["item"] == "C"]
        self.assertEqual([p["lot"] for p in first], ["C2"])  # C0 expires sooner but is past the cutoff

    def test_inbound_stock_is_not_used_before_it_arrives(self):
        result = Twin(self.big()).run(detail=True)
        self.assertEqual(order(result, "A")["shippedOn"], "2026-12-11")  # 3 B on hand cover 2 kits
        self.assertEqual(order(result, "B")["shippedOn"], "2026-12-19")  # needs the inbound B
        self.assertEqual(order(result, "B")["status"], "late")
        for pick in result["picks"]:
            if pick["lot"].startswith("IN:"):
                self.assertGreaterEqual(pick["day"], "2026-12-19")

    def test_orders_ship_whole_or_not_at_all(self):
        result = Twin(self.big()).run(detail=True)
        shipped = {p["order"] for p in result["picks"]}
        for o in result["orders"]:
            self.assertEqual(o["id"] in shipped, o["shippedOn"] is not None)
        self.assertEqual(order(result, "C")["status"], "unshipped")  # only 3 C left after A and B

    def test_same_input_gives_the_same_result_and_the_snapshot_is_untouched(self):
        snapshot = self.big()
        before = copy.deepcopy(snapshot)
        twin = Twin(snapshot)
        self.assertEqual(twin.run(detail=True), twin.run(detail=True))
        self.assertEqual(snapshot, before)

    def test_a_shipment_arriving_on_the_snapshot_day_is_received_that_day(self):
        today = fixture(asOf="2026-12-19")
        result = Twin(today).run({"SHIP-B": to_day("2026-12-19")}, detail=True)
        self.assertEqual(order(result)["shippedOn"], "2026-12-19")
        self.assertEqual(result["stock"]["B"]["received"], 10)

    def test_a_shipment_dated_before_the_snapshot_is_received_on_the_snapshot_day(self):
        result = Twin(fixture(asOf="2026-12-19")).run({"SHIP-B": to_day("2026-12-15")}, detail=True)
        self.assertEqual(result["stock"]["B"]["received"], 10)
        self.assertEqual(order(result)["shippedOn"], "2026-12-19")

    def test_a_shipment_is_received_once(self):
        result = Twin(fixture()).run(detail=True)
        self.assertEqual(result["stock"]["B"]["received"], 10)

    def test_shipments_arriving_after_the_horizon_are_not_received(self):
        result = Twin(fixture()).run({"SHIP-B": to_day("2026-12-30")}, detail=True)
        self.assertEqual(result["stock"].get("B", {}).get("received", 0), 0)


class Scope(unittest.TestCase):
    def test_orders_due_after_the_horizon_are_not_counted(self):
        snapshot = fixture(orders=[{"id": "FAR", "due": "2027-01-20", "value": 1, "lines": [{"product": "K", "quantity": 1}]}])
        result = Twin(snapshot).run(detail=True)
        self.assertEqual((result["ordersInScope"], result["late"]), (0, 0))
        self.assertEqual(order(result, "FAR")["status"], "out_of_horizon")

    def test_orders_without_a_bill_of_materials_are_left_out_with_a_warning(self):
        snapshot = fixture(orders=[{"id": "X", "due": "2026-12-15", "value": 1, "lines": [{"product": "UNKNOWN", "quantity": 1}]}])
        twin = Twin(snapshot)
        self.assertEqual(twin.run()["ordersInScope"], 0)
        self.assertTrue(twin.warnings)

    def test_an_order_already_past_due_can_still_ship_but_counts_as_late(self):
        snapshot = fixture(
            lots=[{"id": "C", "item": "C", "quantity": 5, "expiry": "2027-03-01"}, {"id": "B", "item": "B", "quantity": 5, "expiry": "2027-03-01"}],
            orders=[{"id": "OLD", "due": "2026-12-05", "value": 1, "lines": [{"product": "K", "quantity": 1}]}],
        )
        result = Twin(snapshot).run(detail=True)
        self.assertEqual(order(result, "OLD")["status"], "late")
        self.assertEqual(order(result, "OLD")["shippedOn"], "2026-12-11")

    def test_shared_component_goes_to_the_earliest_due_order_by_default(self):
        snapshot = fixture(
            lots=[{"id": "C", "item": "C", "quantity": 3, "expiry": "2027-03-01"}, {"id": "B", "item": "B", "quantity": 9, "expiry": "2027-03-01"}],
            inbound=[],
            bom={"K": {"C": 1, "B": 1}, "L": {"C": 1}},
            orders=[
                {"id": "BIG", "due": "2026-12-12", "value": 1, "lines": [{"product": "K", "quantity": 3}]},
                {"id": "S1", "due": "2026-12-12", "value": 1, "lines": [{"product": "L", "quantity": 1}]},
                {"id": "S2", "due": "2026-12-12", "value": 1, "lines": [{"product": "L", "quantity": 1}]},
            ],
        )
        twin = Twin(snapshot)
        self.assertEqual(twin.run()["lateOrders"], ["S1", "S2"])
        self.assertEqual(twin.run(order_policy="smallest_first")["lateOrders"], ["BIG"])

    def test_alternative_order_policy_applies_only_from_its_start_day(self):
        snapshot = fixture(
            lots=[{"id": "C", "item": "C", "quantity": 3, "expiry": "2027-03-01"}],
            inbound=[], bom={"L": {"C": 1}},
            orders=[
                {"id": "BIG", "due": "2026-12-11", "value": 1, "lines": [{"product": "L", "quantity": 3}]},
                {"id": "S1", "due": "2026-12-11", "value": 1, "lines": [{"product": "L", "quantity": 1}]},
            ],
        )
        twin = Twin(snapshot)
        self.assertEqual(twin.run(order_policy="smallest_first", policy_from=to_day("2026-12-12"))["lateOrders"], ["S1"])

    def test_unknown_order_policy_is_rejected(self):
        with self.assertRaises(ValueError):
            Twin(fixture()).run(order_policy="favourites")


if __name__ == "__main__":
    unittest.main()
