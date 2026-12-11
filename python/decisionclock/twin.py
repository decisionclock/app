"""Warehouse twin: a day-by-day simulation of kit orders against component stock.

Pure Python, no IRIS. A snapshot (plain dict, see `Twin.__init__`) is read once and never
changed; every run starts from the same initial state, so strategies can be compared on
identical conditions.

What one simulated day does, always in this order:

1. receive the inbound shipments that arrive that day (each line becomes a new lot);
2. work out which lots may ship: a lot is usable on day t only if it expires more than
   `minShelfLifeDays` after t (the same rule as the next-lot API);
3. take the orders that are due (or may ship early), in a stable order;
4. ship an order only if every component of every kit on it is available, taking
   components first-expired-first-out; otherwise leave the order waiting;
5. record what shipped, what did not, and which component was missing.

The model is limited by materials only: no labour or dock capacity, because the data has
none. An order is on time only if it ships completely on or before its due date.
"""
from bisect import insort
from datetime import date, timedelta

ORDER_POLICIES = {
    # Default: earliest due date first, then order id.
    "due_date": lambda o: (o["due"], o["id"]),
    # Alternative: among waiting orders serve the smallest first, which ships more orders
    # when a component is short. Larger orders wait longer; the result lists who loses.
    "smallest_first": lambda o: (o["units"], o["due"], o["id"]),
}


def to_day(value):
    """'YYYY-MM-DD...' or date -> proleptic ordinal."""
    if isinstance(value, date):
        return value.toordinal()
    return date.fromisoformat(str(value)[:10]).toordinal()


def from_day(day):
    return None if day is None else date.fromordinal(day).isoformat()


class Twin:
    """Compiled, immutable form of a snapshot.

    snapshot = {
      "asOf": "YYYY-MM-DD", "horizon": "YYYY-MM-DD",
      "policy": {"minShelfLifeDays": 21, "earlyShipDays": 1, "inboundShelfLifeDays": 60},
      "lots":    [{"id", "item", "quantity", "expiry"}],
      "inbound": [{"id", "supplier", "committed", "eta", "lines": [{"item", "quantity"}]}],
      "orders":  [{"id", "due", "value", "forecast", "lines": [{"product", "quantity"}]}],
      "bom":     {product: {item: quantity per kit}},
    }
    """

    def __init__(self, snapshot):
        policy = snapshot.get("policy") or {}
        self.as_of = to_day(snapshot["asOf"])
        self.horizon = to_day(snapshot["horizon"])
        self.min_days = int(policy.get("minShelfLifeDays", 21))
        self.early = int(policy.get("earlyShipDays", 1))
        self.inbound_shelf_life = int(policy.get("inboundShelfLifeDays", 60))
        self.warnings = []

        self.lots = {}  # item -> sorted [(expiry day, lot id, quantity)]
        self.initial_units = {}
        for lot in snapshot.get("lots", []):
            quantity = float(lot["quantity"])
            if quantity <= 0 or not lot.get("expiry"):
                continue
            self.lots.setdefault(lot["item"], []).append((to_day(lot["expiry"]), str(lot["id"]), quantity))
            self.initial_units[lot["item"]] = self.initial_units.get(lot["item"], 0.0) + quantity
        for lots in self.lots.values():
            lots.sort()

        self.inbound = {}
        for shipment in snapshot.get("inbound", []):
            self.inbound[shipment["id"]] = {
                "id": shipment["id"],
                "supplier": shipment.get("supplier"),
                "committed": to_day(shipment["committed"]),
                "eta": to_day(shipment["eta"]) if shipment.get("eta") else None,
                "lines": [(line["item"], float(line["quantity"])) for line in shipment["lines"] if float(line["quantity"]) > 0],
            }

        bom = snapshot.get("bom") or {}
        self.orders = []
        skipped = 0
        for order in snapshot.get("orders", []):
            need, units, known = {}, 0.0, True
            for line in order["lines"]:
                recipe = bom.get(line["product"])
                if not recipe:
                    known = False
                    break
                units += float(line["quantity"])
                for item, per_kit in recipe.items():
                    need[item] = need.get(item, 0.0) + float(per_kit) * float(line["quantity"])
            if not known or not need:
                skipped += 1
                continue
            self.orders.append({
                "id": str(order["id"]), "due": to_day(order["due"]), "need": need,
                "units": units, "value": float(order.get("value") or 0),
                "forecast": bool(order.get("forecast")),  # planned demand, not a placed order
            })
        if skipped:
            self.warnings.append("%s left out: a product on %s has no bill of materials." % ("1 order was" if skipped == 1 else "%d orders were" % skipped, "it" if skipped == 1 else "them"))
        self.in_scope = sum(1 for o in self.orders if o["due"] <= self.horizon)
        self.already_late = sum(1 for o in self.orders if o["due"] < self.as_of)
        self._sorted = {name: sorted(self.orders, key=key) for name, key in ORDER_POLICIES.items()}

    def planned_arrivals(self):
        """Arrival day of every inbound shipment if suppliers deliver on the committed date.
        A shipment whose committed date has already passed arrives the day after the snapshot."""
        return {sid: max(s["committed"], self.as_of + 1) for sid, s in self.inbound.items()}

    def run(self, arrivals=None, order_policy="due_date", policy_from=None, detail=False):
        """Simulates from asOf to the horizon.

        arrivals      {shipment id: arrival day}; default planned_arrivals().
        order_policy  name from ORDER_POLICIES, used from day `policy_from` on
                      (default: from the start); before that the default policy applies.
        Returns counts, and with detail=True per-order outcomes and stock accounting.
        """
        if arrivals is None:
            arrivals = self.planned_arrivals()
        if order_policy not in ORDER_POLICIES:
            raise ValueError("Unknown order policy: %s" % order_policy)
        switch_day = self.as_of if policy_from is None else policy_from

        lots = {item: [list(lot) for lot in item_lots] for item, item_lots in self.lots.items()}
        by_day = {}
        for sid, day in arrivals.items():
            # A shipment given for the snapshot day or earlier is received on the snapshot day.
            if sid in self.inbound and day <= self.horizon:
                by_day.setdefault(max(day, self.as_of), []).append(sid)

        shipped_on = {}
        blocked_by = {}
        received = {}
        consumed = {}
        picks = [] if detail else None
        min_days, early = self.min_days, self.early

        current, waiting = None, []
        for today in range(self.as_of, self.horizon + 1):
            for sid in sorted(by_day.get(today, ())):
                for item, quantity in self.inbound[sid]["lines"]:
                    insort(lots.setdefault(item, []), [today + self.inbound_shelf_life, "IN:%s" % sid, quantity])
                    received[item] = received.get(item, 0.0) + quantity

            cutoff = today + min_days
            available = {item: sum(lot[2] for lot in item_lots if lot[0] > cutoff) for item, item_lots in lots.items()}

            active = order_policy if today >= switch_day else "due_date"
            if active != current:
                current = active
                waiting = [o for o in self._sorted[active] if o["id"] not in shipped_on]
            window = today + early
            still_waiting = []
            for position, order in enumerate(waiting):
                if order["due"] > window:
                    if current == "due_date":  # sorted by due date: nothing further is due yet
                        still_waiting.extend(waiting[position:])
                        break
                    still_waiting.append(order)
                    continue
                still_waiting.append(order)
                short = [item for item, quantity in order["need"].items() if available.get(item, 0.0) < quantity]
                if short:
                    # Remember what was missing on the first day the order should have shipped.
                    if order["id"] not in blocked_by and today >= order["due"]:
                        blocked_by[order["id"]] = sorted(short)
                    continue
                for item, quantity in order["need"].items():
                    available[item] -= quantity
                    consumed[item] = consumed.get(item, 0.0) + quantity
                    remaining = quantity
                    for lot in lots[item]:
                        if lot[0] <= cutoff or lot[2] <= 0:
                            continue
                        take = min(lot[2], remaining)
                        lot[2] -= take
                        remaining -= take
                        if detail:
                            picks.append({"order": order["id"], "item": item, "lot": lot[1], "quantity": take, "day": from_day(today), "lotExpiry": from_day(lot[0])})
                        if remaining <= 0:
                            break
                shipped_on[order["id"]] = today
                still_waiting.pop()
            waiting = still_waiting

        late, unshipped = [], []
        for order in self.orders:
            if order["due"] > self.horizon:
                continue
            day = shipped_on.get(order["id"])
            if day is None:
                unshipped.append(order["id"])
                late.append(order["id"])
            elif day > order["due"]:
                late.append(order["id"])
        result = {
            "ordersInScope": self.in_scope,
            "onTime": self.in_scope - len(late),
            "late": len(late),
            "unshipped": len(unshipped),
            # Orders whose due date had already passed at the snapshot: nothing can make them on time.
            "alreadyLate": self.already_late,
            "lateOrders": late,
        }
        if detail:
            result["orders"] = [{
                "id": o["id"], "due": from_day(o["due"]), "shippedOn": from_day(shipped_on.get(o["id"])),
                "status": ("out_of_horizon" if o["due"] > self.horizon and o["id"] not in shipped_on
                           else "unshipped" if o["id"] not in shipped_on
                           else "late" if shipped_on[o["id"]] > o["due"] else "on_time"),
                "blockedBy": blocked_by.get(o["id"], []),
            } for o in self.orders]
            result["picks"] = picks
            items = sorted(set(self.initial_units) | set(received) | set(consumed))
            cutoff = self.horizon + min_days
            result["stock"] = {item: {
                "initial": self.initial_units.get(item, 0.0),
                "received": received.get(item, 0.0),
                "consumed": consumed.get(item, 0.0),
                "remaining": sum(lot[2] for lot in lots.get(item, [])),
                "remainingNotShippable": sum(lot[2] for lot in lots.get(item, []) if lot[0] <= cutoff),
            } for item in items}
            result["warnings"] = list(self.warnings)
        return result
