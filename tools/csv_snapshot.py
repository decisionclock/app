"""Builds a twin snapshot straight from the contest CSV files, without SCO.

Used by tests and benchmarks as an independent second route to the same snapshot that
DecisionClock.Twin.Snapshot builds from the SCO tables.

    python3 tools/csv_snapshot.py [data dir] > snapshot.json
"""
import csv
import json
import os
import sys
from collections import defaultdict

OPEN_STATES = ("OPEN", "PARTIALSHIP")


def rows(directory, name):
    with open(os.path.join(directory, name), newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def forecast_orders(directory, as_of, horizon, share=1.0, max_kits=5):
    """Demand the plan expects beyond the orders already placed, as synthetic orders.

    For each product and plan period: residual = forecast * share - units already ordered
    with a committed ship date in that period (any status). The residual is spread evenly
    over the period's days from the snapshot date on, in orders of at most `max_kits` kits.
    """
    from datetime import date, timedelta
    start_day, end_day = date.fromisoformat(as_of), date.fromisoformat(horizon)
    orders = {r["ID"]: r for r in rows(directory, "salesOrders.csv")}
    lines = rows(directory, "salesOrderLines.csv")
    # What a kit sells for: the price on most of its order lines (a tie goes to the lower one).
    sold = defaultdict(lambda: defaultdict(int))
    for l in lines:
        if float(l["Quantity"]) > 0 and l["Value"]:
            sold[l["ProductId"]][float(l["Value"]) / float(l["Quantity"])] += 1
    price = {product: min(counts, key=lambda p: (-counts[p], p)) for product, counts in sold.items()}
    result = []
    for plan in rows(directory, "demandPlan.csv"):
        first = date.fromisoformat(plan["StartDate"][:10])
        days = [first + timedelta(days=i) for i in range(int(plan["PeriodLength"]))]
        placed = sum(float(l["Quantity"]) for l in lines if l["ProductId"] == plan["Product"]
                     and first <= date.fromisoformat(orders[l["OrderId"]]["CommittedShipDate"][:10]) <= days[-1])
        residual = float(plan["Quantity"]) * share - placed
        open_days = [d for d in days if start_day <= d <= end_day]
        if residual <= 0 or not open_days:
            continue
        future = [d for d in days if d >= start_day]
        issued = 0
        for d in open_days:
            due_by_now = int(residual * (future.index(d) + 1) / len(future) + 1e-9)
            number = 0
            while issued < due_by_now:
                kits = min(max_kits, due_by_now - issued)
                issued += kits
                number += 1
                result.append({"id": "PLAN|%s|%s|%d" % (plan["Product"], d.isoformat(), number), "due": d.isoformat(),
                               "value": round(price.get(plan["Product"], 0.0) * kits, 2), "forecast": True, "lines": [{"product": plan["Product"], "quantity": kits}]})
    return result


def build(directory, as_of="2026-12-11", horizon="2026-12-25", policy=None, demand="firm", forecast_share=1.0):
    bom = defaultdict(dict)
    for r in rows(directory, "BOM.csv"):
        r = {k.strip().lower().replace(" ", ""): v for k, v in r.items()}
        bom[r["productid"]][r["itemid"]] = bom[r["productid"]].get(r["itemid"], 0) + float(r["quantity"])

    lots = [{"id": r["id"], "item": r["ProductId"], "quantity": float(r["Quantity"]), "expiry": r["ExpirationDate"][:10]}
            for r in rows(directory, "productInventory.csv")]

    lines = defaultdict(list)
    for r in rows(directory, "supplyShipmentLines.csv"):
        lines[r["ShipmentId"]].append({"item": r["ProductId"], "quantity": float(r["Quantity"])})
    inbound = [{"id": r["ID"], "supplier": r["SupplierId"], "committed": r["CommittedDeliveryDate"][:10],
                "eta": r["ETA"][:10] if r["ETA"] else None, "lines": lines[r["ID"]]}
               for r in rows(directory, "supplyShipments.csv") if not r["DeliveryDate"]]

    shipped = defaultdict(float)
    for r in rows(directory, "salesShipmentLines.csv"):
        shipped[r["OrderLineId"]] += float(r["Quantity"])
    order_lines = defaultdict(list)
    for r in rows(directory, "salesOrderLines.csv"):
        left = float(r["Quantity"]) - shipped[r["ID"]]
        if left > 0:
            order_lines[r["OrderId"]].append({"product": r["ProductId"], "quantity": left})
    orders = [{"id": r["ID"], "due": r["CommittedShipDate"][:10], "value": float(r["OrderValue"] or 0), "lines": order_lines[r["ID"]]}
              for r in rows(directory, "salesOrders.csv") if r["Status"].upper() in OPEN_STATES and order_lines[r["ID"]]]

    if demand == "plan":
        orders = orders + forecast_orders(directory, as_of, horizon, forecast_share)

    return {
        "demand": demand,
        "asOf": as_of, "horizon": horizon,
        "policy": policy or {"minShelfLifeDays": 21, "earlyShipDays": 1, "inboundShelfLifeDays": 60},
        "lots": lots, "inbound": inbound, "orders": orders, "bom": {k: dict(v) for k, v in bom.items()},
    }


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    directory = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "..", "data", "contest")
    json.dump(build(directory), sys.stdout)
