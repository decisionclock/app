"""Generates the synthetic zone humidity dataset in data/synthetic/zone-humidity/.

The contest data has outdoor weather only. This adds what a warehouse would really have:
hourly humidity and temperature sensors in three storage zones, and which item is kept in
which zone. Everything here is invented and labelled synthetic; nothing replaces contest data.

How a zone's reading is produced, hour by hour:
  * the moisture in the zone's air (as a dew point) drifts toward the outdoor dew point,
    fast in the dock with its open doors, slowly in closed rooms;
  * the zone holds its own temperature, pulled slightly toward outdoors;
  * relative humidity follows from the two (Magnus formula), plus small sensor noise.
Outdoor weather is the same synthetic series the weather mock serves.

    python3 tools/generate_zone_humidity.py [--seed 20261211] [--out DIR]

The same seed always writes byte-identical files.
"""
import argparse
import csv
import importlib.util
import json
import os
import random
import sys
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "python"))
from decisionclock.humidity import dew_point, saturation_ratio  # noqa: E402

VERSION = "1.0"
SEED = 20261211
AS_OF = "2026-12-11"
LAST_HOUR = 8  # readings stop at the snapshot time, 08:00 UTC
LOCATION = "LOC-WARE-001"
SOURCE = "synthetic_zone_sensor"

# zoneId, name, kind, temperature setpoint C, air exchange with outdoors per hour, starting dew point C
ZONES = [
    ("ZONE-DOCK", "Receiving dock", "dock", 9.0, 0.45, -2.0),
    ("ZONE-AMBIENT", "Ambient racking", "ambient", 18.0, 0.10, 6.0),
    ("ZONE-COOL", "Cool room", "cool", 12.0, 0.03, 5.0),
]
ITEMS = ["PART%03d" % n for n in range(1, 17)]


def outdoor_series():
    spec = importlib.util.spec_from_file_location("weather_mock", os.path.join(ROOT, "weather-mock", "server.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    end = datetime.fromisoformat(AS_OF) + timedelta(hours=LAST_HOUR)
    return [row for row in module.series(AS_OF) if row[0] <= end]


def generate(seed=SEED):
    rng = random.Random(seed)
    outdoor = outdoor_series()
    zones = [{"zoneId": z[0], "locationId": LOCATION, "name": z[1], "kind": z[2], "temperatureSetpoint": z[3], "source": SOURCE} for z in ZONES]
    readings = []
    for zone_id, _, _, setpoint, exchange, dew in ZONES:
        for when, outdoor_rh, outdoor_temp in outdoor:
            dew += exchange * (dew_point(outdoor_temp, outdoor_rh) - dew) + rng.gauss(0, 0.1)
            temperature = setpoint + 0.25 * exchange * (outdoor_temp - setpoint) + rng.gauss(0, 0.15)
            humidity = min(99.0, 100.0 * saturation_ratio(dew) / saturation_ratio(temperature) + rng.gauss(0, 0.6))
            readings.append({"zoneId": zone_id, "observedAt": when.strftime("%Y-%m-%dT%H:%M"), "humidity": round(humidity, 1),
                             "temperature": round(temperature, 1), "source": SOURCE})
    # Which item is kept where: invented. Two items stay on the dock as cross-dock stock.
    shuffled = ITEMS[:]
    rng.shuffle(shuffled)
    item_zones = [{"itemId": item, "zoneId": "ZONE-DOCK" if i < 2 else "ZONE-COOL" if i < 6 else "ZONE-AMBIENT", "source": "synthetic_assignment"}
                  for i, item in enumerate(shuffled)]
    item_zones.sort(key=lambda r: r["itemId"])
    return zones, readings, item_zones


def write(directory, seed=SEED):
    zones, readings, item_zones = generate(seed)
    os.makedirs(directory, exist_ok=True)
    for name, rows in (("zones.csv", zones), ("readings.csv", readings), ("item_zones.csv", item_zones)):
        with open(os.path.join(directory, name), "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    meta = {
        "name": "Decision Clock synthetic zone humidity", "version": VERSION, "seed": seed, "synthetic": True, "license": "MIT",
        "generator": "tools/generate_zone_humidity.py", "locationId": LOCATION, "snapshot": AS_OF + "T%02d:00Z" % LAST_HOUR,
        "period": {"from": readings[0]["observedAt"] + "Z", "to": readings[-1]["observedAt"] + "Z", "step": "1 hour"},
        "files": {
            "zones.csv": {"rows": len(zones), "columns": {
                "zoneId": "zone id, unique", "locationId": "warehouse location id from the contest data", "name": "zone name",
                "kind": "dock, ambient or cool", "temperatureSetpoint": "degrees C the zone is held at", "source": "always synthetic_zone_sensor"}},
            "readings.csv": {"rows": len(readings), "columns": {
                "zoneId": "zone id from zones.csv", "observedAt": "hour in UTC, YYYY-MM-DDTHH:MM", "humidity": "relative humidity in the zone, percent",
                "temperature": "air temperature in the zone, degrees C", "source": "always synthetic_zone_sensor"}},
            "item_zones.csv": {"rows": len(item_zones), "columns": {
                "itemId": "component id from the contest data", "zoneId": "zone the item is kept in (invented)", "source": "always synthetic_assignment"}},
        },
    }
    with open(os.path.join(directory, "dataset.json"), "w", newline="\n", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
        f.write("\n")
    return zones, readings, item_zones


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--out", default=os.path.join(ROOT, "data", "synthetic", "zone-humidity"))
    args = parser.parse_args()
    _, rows, _ = write(args.out, args.seed)
    print("Wrote %d readings to %s (seed %d)" % (len(rows), os.path.normpath(args.out), args.seed))
