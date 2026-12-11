"""First-expired-first-out lot selection.

Pure functions with no IRIS dependency: the REST layer reads the lots from SCO
inventory and passes them in, so the same rules can be unit-tested anywhere and
reused by the simulation.

Shelf-life policy
-----------------
A lot may ship on ``ship_date`` only if it still has MORE than ``min_days`` days
of shelf life left on that day::

    expiration_date > ship_date + min_days

The contest brief says to skip lots "expiring too soon to ship (i.e. within the
next 3 weeks)". A lot that expires exactly 21 days after the ship date is inside
that window, so it is skipped. ``min_days`` is a parameter; the default lives in
DecisionClock.Config.
"""
import json
from datetime import date

BLOCKING_STATUSES = {"blocked", "hold", "on hold", "quarantine", "quarantined", "damaged", "rejected"}
MAX_EXCLUDED_LISTED = 20


def parse_day(value):
    """'YYYY-MM-DD' or 'YYYY-MM-DD hh:mm:ss' -> date, or None when empty or malformed."""
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _tidy(number):
    """Whole quantities are returned as integers so JSON shows 10, not 10.0."""
    return int(number) if float(number).is_integer() else number


def classify(lot, ship_date, min_days):
    """Returns (reason, days_remaining, available). reason is None for a shippable lot."""
    expiry = parse_day(lot.get("expirationDate"))
    days = None if expiry is None else (expiry - ship_date).days
    quantity = _number(lot.get("quantity")) or 0.0
    reserved = _number(lot.get("quantityReserved")) or 0.0
    available = quantity - reserved

    if str(lot.get("status") or "").strip().lower() in BLOCKING_STATUSES:
        return "blocked", days, available
    if expiry is None:
        return "unknown_expiry", days, available
    if days <= 0:
        return "expired", days, available
    if days <= min_days:
        return "expires_too_soon", days, available
    if available <= 0:
        return "no_stock", days, available
    return None, days, available


def plan(lots, ship_date, quantity=1, min_days=21):
    """Chooses lots for ``quantity`` units shipping on ``ship_date``.

    ``next_lot`` is the shippable lot that expires first, whatever its size.
    ``pick_plan`` walks the shippable lots in expiry order until the requested
    quantity is covered; ``unfilled_quantity`` is what could not be covered.
    Ties on the expiry date are broken by lot id, so the answer is stable.
    """
    eligible, excluded, warnings = [], [], []
    summary = {}

    for lot in lots:
        reason, days, available = classify(lot, ship_date, min_days)
        view = {
            "lotId": lot.get("uid"),
            "locationId": lot.get("siteLocationId"),
            "expirationDate": (lot.get("expirationDate") or None) and str(lot["expirationDate"])[:10],
            "daysRemaining": days,
            "availableQuantity": _tidy(available),
            "uom": lot.get("quantityUom") or None,
        }
        if reason is None:
            eligible.append(view)
        else:
            view["reason"] = reason
            excluded.append(view)
            bucket = summary.setdefault(reason, {"lots": 0, "quantity": 0})
            bucket["lots"] += 1
            bucket["quantity"] = _tidy(bucket["quantity"] + max(available, 0))

    eligible.sort(key=lambda v: (v["expirationDate"], str(v["lotId"])))
    excluded.sort(key=lambda v: (v["expirationDate"] or "9999-12-31", str(v["lotId"])))

    uoms = {v["uom"] for v in eligible if v["uom"]}
    if len(uoms) > 1:
        warnings.append("Lots of this item use different units of measure (%s); quantities are not converted." % ", ".join(sorted(uoms)))
    if lots and all(_number(lot.get("quantityReserved")) is None for lot in lots):
        warnings.append("No reservation data in inventory: availability is the on-hand quantity.")

    remaining = float(quantity)
    pick_plan = []
    for view in eligible:
        if remaining <= 0:
            break
        take = min(remaining, float(view["availableQuantity"]))
        pick_plan.append({
            "lotId": view["lotId"],
            "quantity": _tidy(take),
            "expirationDate": view["expirationDate"],
            "daysRemaining": view["daysRemaining"],
            "uom": view["uom"],
        })
        remaining -= take

    return {
        "nextLot": eligible[0] if eligible else None,
        "eligibleLots": len(eligible),
        "eligibleQuantity": _tidy(sum(float(v["availableQuantity"]) for v in eligible)),
        "requestedQuantity": _tidy(float(quantity)),
        "pickPlan": pick_plan,
        "unfilledQuantity": _tidy(max(remaining, 0.0)),
        "excludedSummary": summary,
        "excluded": excluded[:MAX_EXCLUDED_LISTED],
        "excludedListTruncated": len(excluded) > MAX_EXCLUDED_LISTED,
        "dataWarnings": warnings,
    }


def plan_json(payload):
    """JSON in, JSON out: the entry point called from ObjectScript."""
    request = json.loads(payload)
    result = plan(
        request["lots"],
        date.fromisoformat(request["shipDate"]),
        request.get("quantity", 1),
        request.get("minDays", 21),
    )
    return json.dumps(result)
