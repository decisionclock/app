"""Builds the twin snapshot from rows read out of SCO, and runs the decision plan on it.

ObjectScript (DecisionClock.Twin.Source) reads the SCO tables and passes the rows as JSON;
everything else happens here, so it can be tested without IRIS.

Demand modes
------------
firm  only sales orders already placed and not fully shipped (default);
plan  those plus the part of the demand plan not yet covered by placed orders. For each
      product and plan period: residual = plan quantity * share - units already ordered for
      that period. The residual is spread evenly over the period's remaining days as
      synthetic orders of at most MAX_PLAN_KITS kits, with ids starting "PLAN|".
      This is planned demand, not customer orders, and is labelled as such.
"""
import hashlib
import json
from datetime import date, timedelta

from . import decisions
from .montecarlo import DelayModel
from .twin import Twin, to_day

MAX_PLAN_KITS = 5
DEFAULT_POLICY = {"minShelfLifeDays": 21, "earlyShipDays": 1, "inboundShelfLifeDays": 60}


def _day(value):
    return date.fromisoformat(str(value)[:10])


def kit_prices(raw):
    """{product: price of one kit}, from the lines of the sales orders.

    raw["prices"] = [{"product", "price", "lines"}]: every price a product was sold at and
    on how many order lines. The price on the most lines wins; a tie goes to the lower one.
    """
    best = {}
    for row in raw.get("prices", []):
        if row.get("price") is None:
            continue
        key = (-float(row.get("lines") or 0), float(row["price"]))
        if row["product"] not in best or key < best[row["product"]]:
            best[row["product"]] = key
    return {product: key[1] for product, key in best.items()}


def plan_orders(raw, as_of, horizon, share):
    first_day, last_day = _day(as_of), _day(horizon)
    prices = kit_prices(raw)
    placed = {}
    for row in raw.get("placed", []):
        placed[(row["product"], str(row["day"])[:10])] = placed.get((row["product"], str(row["day"])[:10]), 0.0) + float(row["quantity"])
    orders = []
    for row in raw.get("plan", []):
        start = _day(row["start"])
        days = [start + timedelta(days=i) for i in range(int(row["days"]))]
        already = sum(placed.get((row["product"], d.isoformat()), 0.0) for d in days)
        residual = float(row["quantity"]) * share - already
        future = [d for d in days if d >= first_day]
        open_days = [d for d in future if d <= last_day]
        if residual <= 0 or not open_days:
            continue
        issued = 0
        for d in open_days:
            # Whole kits due by this day, so that rounding never loses a kit over the period.
            due_by_now = int(residual * (future.index(d) + 1) / len(future) + 1e-9)
            number = 0
            while issued < due_by_now:
                kits = min(MAX_PLAN_KITS, due_by_now - issued)
                issued += kits
                number += 1
                orders.append({"id": "PLAN|%s|%s|%d" % (row["product"], d.isoformat(), number), "due": d.isoformat(),
                               # Not ordered yet, so valued at what the kit sells for on placed orders.
                               "value": round(prices.get(row["product"], 0.0) * kits, 2),
                               "forecast": True, "lines": [{"product": row["product"], "quantity": kits}]})
    return orders


def build(raw, horizon, policy=None, demand="firm", forecast_share=1.0):
    if demand not in ("firm", "plan"):
        raise ValueError("demand must be 'firm' or 'plan'")
    as_of = str(raw["asOf"])[:10]
    lots = [{"id": r["id"], "item": r["item"], "quantity": float(r["quantity"]), "expiry": str(r["expiry"])[:10]}
            for r in raw.get("lots", []) if r.get("expiry")]

    lines = {}
    for r in raw.get("inboundLines", []):
        lines.setdefault(r["shipment"], []).append({"item": r["item"], "quantity": float(r["quantity"])})
    inbound = [{"id": r["id"], "supplier": r["supplier"], "committed": str(r["committed"])[:10],
                "eta": str(r["eta"])[:10] if r.get("eta") else None, "lines": lines.get(r["id"], [])}
               for r in raw.get("inbound", []) if r.get("committed")]

    order_lines = {}
    for r in raw.get("orderLines", []):
        left = float(r["quantity"]) - float(r.get("shipped") or 0)
        if left > 0:
            order_lines.setdefault(r["order"], []).append({"product": r["product"], "quantity": left})
    orders = [{"id": r["id"], "due": str(r["due"])[:10], "value": float(r.get("value") or 0), "lines": order_lines[r["id"]]}
              for r in raw.get("orders", []) if r.get("due") and r["id"] in order_lines]
    if demand == "plan":
        orders += plan_orders(raw, as_of, horizon, forecast_share)

    bom = {}
    for r in raw.get("bom", []):
        recipe = bom.setdefault(r["product"], {})
        recipe[r["item"]] = recipe.get(r["item"], 0.0) + float(r["quantity"])

    return {"demand": demand, "asOf": as_of, "horizon": horizon, "policy": dict(policy or DEFAULT_POLICY),
            "lots": lots, "inbound": inbound, "orders": orders, "bom": bom}


def canonical_hash(snapshot):
    """Stable fingerprint of a snapshot: same data and settings, same hash."""
    ordered = dict(snapshot)
    for key in ("lots", "inbound", "orders"):
        rows = []
        for row in snapshot[key]:
            row = dict(row)
            if "lines" in row:
                row["lines"] = sorted(row["lines"], key=lambda line: json.dumps(line, sort_keys=True))
            rows.append(row)
        ordered[key] = sorted(rows, key=lambda r: str(r["id"]))
    return hashlib.sha256(json.dumps(ordered, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]


def add_names(result, names, orders=()):
    """Adds what people know things by to a plan: the supplier and items of every shipment,
    the products, and for every listed order who ordered it, for when, and which kits, so
    that screens can say "Golden Oven Bakery" and not only "SUP-0002".

    names  = {"suppliers": [...], "products": [...], "customers": [...]}, rows {"id", "name"}
             as read from SCO;
    orders = the orders of the snapshot, each optionally with "customer" (an id).
    Where there is no name the id stands in. None of this takes part in the calculation or
    in the snapshot hash.
    """
    names = names or {}
    customers = {r["id"]: r["name"] for r in names.get("customers", []) if r.get("name")}
    known = {o["id"]: o for o in orders}
    suppliers = {r["id"]: r["name"] for r in names.get("suppliers", []) if r.get("name")}
    products = {r["id"]: r["name"] for r in names.get("products", []) if r.get("name")}
    for decision in result.get("decisions", []) + result.get("decisionsInEffect", []):
        shipment = decision.get("shipment")
        if not shipment:
            continue
        shipment["supplierName"] = suppliers.get(shipment["supplier"], shipment["supplier"])
        for item in shipment["items"]:
            item["name"] = products.get(item["item"], item["item"])
    rows = list(result.get("notHelpedByAnyAction", []))
    for decision in result.get("decisions", []):
        rows += decision.get("ordersHelped", []) + decision.get("ordersHurt", [])
    for row in rows:
        order = known.get(row["orderId"])
        if not order:
            continue
        row["due"] = order["due"]
        row["kits"] = [{"product": products.get(line["product"], line["product"]), "quantity": int(line["quantity"]) if float(line["quantity"]).is_integer() else line["quantity"]}
                       for line in order["lines"]]
        if order.get("forecast"):
            row["planned"] = True
        elif order.get("customer"):
            row["customer"] = customers.get(order["customer"], order["customer"])
    for row in result.get("inspections", []):
        row["itemName"] = products.get(row["itemId"], row["itemId"])
    result["names"] = {"products": products}
    return result


def delay_history(raw):
    history = {}
    for r in raw.get("history", []):
        history.setdefault(r["supplier"], []).append(int(r["delay"]))
    return history


def snapshot_json(payload):
    request = json.loads(payload)
    p = request.get("params", {})
    return json.dumps(build(request["raw"], p["horizon"], p.get("policy"), p.get("demand", "firm"), float(p.get("forecastShare", 1.0))))


def plan_json(payload):
    """JSON in, JSON out: {raw, params} -> the decision plan with snapshot facts."""
    request = json.loads(payload)
    p = request.get("params", {})
    snapshot = build(request["raw"], p["horizon"], p.get("policy"), p.get("demand", "firm"), float(p.get("forecastShare", 1.0)))
    twin = Twin(snapshot)
    model = DelayModel(delay_history(request["raw"]))
    options = dict(
        iterations=int(p.get("iterations", 200)), seed=int(p.get("seed", 20261211)),
        expedite_days=int(p.get("expediteDays", 2)), min_lead_days=int(p.get("minLeadDays", 1)),
        threshold=float(p.get("threshold", 1.0)),
        accepted=p.get("accepted"),
        exposed=request.get("exposed"),
    )
    # News from a supplier: {shipment id: "YYYY-MM-DD"}. The plan is the one with the news.
    news = {sid: to_day(str(day)[:10]) for sid, day in (p.get("arrivalOverrides") or {}).items()}
    result = decisions.plan(twin, model, arrival_overrides=news, **options)
    planned = sum(1 for o in snapshot["orders"] if o.get("forecast"))
    result["snapshot"] = {
        "hash": canonical_hash(snapshot), "demand": snapshot["demand"], "policy": snapshot["policy"],
        "lots": len(snapshot["lots"]), "inboundShipments": len(snapshot["inbound"]),
        "placedOrders": len(snapshot["orders"]) - planned, "planOrders": planned,
        "forecastShare": float(p.get("forecastShare", 1.0)) if snapshot["demand"] == "plan" else None,
    }
    result["suppliers"] = {supplier: model.describe(supplier) for supplier in sorted(model.history)}
    ordered_by = {r["id"]: r.get("customer") for r in request["raw"].get("orders", [])}
    named_orders = [dict(o, customer=ordered_by.get(o["id"])) for o in snapshot["orders"]]
    add_names(result, request["raw"].get("names"), named_orders)
    supplier_names = {r["id"]: r["name"] for r in (request["raw"].get("names") or {}).get("suppliers", []) if r.get("name")}
    # Every shipment still on its way, for the form that takes news about one.
    result["openShipments"] = [{"shipmentId": s["id"], "supplier": s["supplier"], "supplierName": supplier_names.get(s["supplier"], s["supplier"]), "committed": s["committed"]}
                               for s in sorted(snapshot["inbound"], key=lambda s: (s["committed"], s["id"]))]
    if news:
        for row in result["arrivalOverrides"]:
            row["supplierName"] = supplier_names.get(row["supplier"], row["supplier"])
        # The same run without the news, on the same scenarios: only the news differs.
        plain = add_names(decisions.plan(twin, model, **options), request["raw"].get("names"), named_orders)
        result["change"] = decisions.compare(plain, result)
    currencies = sorted({r["currency"] for r in request["raw"].get("prices", []) if r.get("currency")})
    result["currency"] = currencies[0] if len(currencies) == 1 else None
    priced = kit_prices(request["raw"])
    result["unpricedProducts"] = sorted({line["product"] for o in snapshot["orders"] if o.get("forecast") for line in o["lines"]} - set(priced))
    if snapshot["demand"] == "plan":
        result["assumptions"].insert(1, "Money: a placed order counts with its order value; planned demand is valued at the price the kit has on placed orders."
                                     + (" No price is known for: %s; that demand counts as 0." % ", ".join(result["unpricedProducts"]) if result["unpricedProducts"] else ""))
        result["assumptions"].insert(0, "Demand includes the part of the demand plan not yet covered by placed orders (ids starting PLAN|). It is planned demand, not customer orders.")
    return json.dumps(result)
