"""Humidity inside the warehouse, by storage zone, and the stock it puts in question.

Input comes from the synthetic zone humidity dataset (data/synthetic/zone-humidity): zone
sensors and an invented item-to-zone assignment. Outdoor weather says a wet front has
arrived; this says which room it actually reached and which lots to look at first.

A zone is
  inspect  after INSPECT_HOURS or more consecutive hours above the threshold in the last day;
  watch    after any hour above the threshold in the last day;
  ok       otherwise;
  no_data  when it has no reading in the last day.
Only lots that could still ship (expiring more than `min_days` after the snapshot) are
counted as exposed. The result is a list of what to check, never a write-off.
"""
import csv
import json
import os
from datetime import datetime, timedelta

INSPECT_HOURS = 3
WINDOW_HOURS = 24


def _time(value):
    return datetime.fromisoformat(str(value).replace(" ", "T").rstrip("Z")[:16])


def assess(zones, readings, item_zones, lots, now, threshold=75.0, min_days=21):
    now = _time(now)
    since = now - timedelta(hours=WINDOW_HOURS)
    by_zone = {}
    for r in readings:
        when = _time(r["observedAt"])
        if since < when <= now:
            by_zone.setdefault(r["zoneId"], []).append((when, float(r["humidity"]), float(r["temperature"])))
    items_in = {}
    for link in item_zones:
        items_in.setdefault(link["zoneId"], []).append(link["itemId"])
    cutoff = (now + timedelta(days=min_days)).date().isoformat()

    result = []
    for zone in zones:
        series = sorted(by_zone.get(zone["zoneId"], []))
        items = sorted(items_in.get(zone["zoneId"], []))
        entry = {"zoneId": zone["zoneId"], "name": zone["name"], "kind": zone["kind"], "items": items,
                 "status": "no_data", "humidity": None, "temperature": None, "observedAt": None,
                 "peakHumidity": None, "hoursAboveThreshold": 0, "longestRunHours": 0,
                 "exposedLots": 0, "exposedUnits": 0, "lotsToInspect": []}
        if series:
            longest = run = 0
            for _, humidity, _ in series:
                run = run + 1 if humidity > threshold else 0
                longest = max(longest, run)
            above = sum(1 for _, humidity, _ in series if humidity > threshold)
            entry.update(
                status="inspect" if longest >= INSPECT_HOURS else "watch" if above else "ok",
                humidity=series[-1][1], temperature=series[-1][2], observedAt=series[-1][0].strftime("%Y-%m-%dT%H:%M"),
                peakHumidity=max(h for _, h, _ in series), hoursAboveThreshold=above, longestRunHours=longest)
        if entry["status"] in ("inspect", "watch"):
            exposed = sorted((str(lot["expiry"])[:10], str(lot["id"]), lot["item"], float(lot["quantity"])) for lot in lots
                             if lot["item"] in items and lot.get("expiry") and str(lot["expiry"])[:10] > cutoff and float(lot["quantity"]) > 0)
            entry["exposedLots"] = len(exposed)
            entry["exposedUnits"] = sum(q for _, _, _, q in exposed)
            entry["lotsToInspect"] = [{"lotId": lot, "itemId": item, "quantity": q, "expirationDate": expiry} for expiry, lot, item, q in exposed]
        result.append(entry)
    order = {"inspect": 0, "watch": 1, "no_data": 2, "ok": 3}
    result.sort(key=lambda z: (order[z["status"]], z["zoneId"]))
    return result


def read_dataset(directory):
    """The dataset files as lists of dicts, plus its metadata."""
    def rows(name):
        with open(os.path.join(directory, name), newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))
    with open(os.path.join(directory, "dataset.json"), encoding="utf-8") as f:
        meta = json.load(f)
    return {"meta": meta, "zones": rows("zones.csv"), "readings": rows("readings.csv"), "itemZones": rows("item_zones.csv")}


def read_dataset_json(payload):
    return json.dumps(read_dataset(json.loads(payload)["directory"]))


def assess_json(payload):
    p = json.loads(payload)
    return json.dumps(assess(p["zones"], p["readings"], p["itemZones"], p["lots"], p["now"], float(p.get("threshold", 75)), int(p.get("minDays", 21))))
