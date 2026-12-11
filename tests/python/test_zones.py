"""Zone humidity: the assessment rules and the synthetic dataset itself."""
import csv
import filecmp
import os
import sys
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path[:0] = [os.path.join(ROOT, "python"), os.path.join(ROOT, "tools")]
import generate_zone_humidity  # noqa: E402
from decisionclock import zones  # noqa: E402

DATASET = os.path.join(ROOT, "data", "synthetic", "zone-humidity")
NOW = "2026-12-11T08:00"
ZONE = [{"zoneId": "Z", "name": "Dock", "kind": "dock"}]
LINKS = [{"itemId": "A", "zoneId": "Z"}]
LOTS = [
    {"id": "L1", "item": "A", "quantity": 10, "expiry": "2027-03-01"},
    {"id": "L2", "item": "A", "quantity": 5, "expiry": "2026-12-20"},   # cannot ship anyway
    {"id": "L3", "item": "B", "quantity": 7, "expiry": "2027-03-01"},   # kept elsewhere
    {"id": "L0", "item": "A", "quantity": 4, "expiry": "2027-02-01"},
]


def readings(values, last_hour=8):
    """Hourly readings ending at 08:00 on the snapshot day."""
    start = last_hour - len(values) + 1
    return [{"zoneId": "Z", "observedAt": "2026-12-%02dT%02d:00" % (11 if h >= 0 else 10, h % 24), "humidity": v, "temperature": 9}
            for h, v in zip(range(start, last_hour + 1), values)]


def one(values, **kwargs):
    return zones.assess(ZONE, readings(values), LINKS, LOTS, NOW, **kwargs)[0]


class Rules(unittest.TestCase):
    def test_three_consecutive_humid_hours_mean_inspect(self):
        zone = one([60, 80, 81, 82])
        self.assertEqual((zone["status"], zone["longestRunHours"], zone["hoursAboveThreshold"]), ("inspect", 3, 3))
        self.assertEqual(zone["humidity"], 82)

    def test_shorter_or_broken_runs_mean_watch(self):
        self.assertEqual(one([80, 81, 60, 82])["status"], "watch")
        self.assertEqual(one([60, 60, 60, 76])["status"], "watch")

    def test_exactly_the_threshold_is_not_above_it(self):
        self.assertEqual(one([75, 75, 75, 75])["status"], "ok")

    def test_quiet_zone_exposes_nothing(self):
        zone = one([50, 55, 52])
        self.assertEqual((zone["status"], zone["exposedUnits"], zone["lotsToInspect"]), ("ok", 0, []))

    def test_exposed_stock_is_only_shippable_lots_of_items_kept_in_the_zone(self):
        zone = one([80, 81, 82])
        self.assertEqual([lot["lotId"] for lot in zone["lotsToInspect"]], ["L0", "L1"])  # first to expire first
        self.assertEqual((zone["exposedLots"], zone["exposedUnits"]), (2, 14))

    def test_readings_older_than_a_day_or_after_now_are_ignored(self):
        old = [{"zoneId": "Z", "observedAt": "2026-12-09T05:00", "humidity": 99, "temperature": 9}] * 5
        late = [{"zoneId": "Z", "observedAt": "2026-12-11T09:00", "humidity": 99, "temperature": 9}]
        zone = zones.assess(ZONE, old + late + readings([50]), LINKS, LOTS, NOW)[0]
        self.assertEqual(zone["status"], "ok")

    def test_zone_without_recent_readings_is_no_data(self):
        zone = zones.assess(ZONE, [], LINKS, LOTS, NOW)[0]
        self.assertEqual((zone["status"], zone["humidity"]), ("no_data", None))

    def test_threshold_is_configurable(self):
        self.assertEqual(one([70, 71, 72], threshold=65)["status"], "inspect")

    def test_worst_zone_comes_first(self):
        two = ZONE + [{"zoneId": "A", "name": "Ambient", "kind": "ambient"}]
        result = zones.assess(two, readings([80, 81, 82]), LINKS, LOTS, NOW)
        self.assertEqual([z["zoneId"] for z in result], ["Z", "A"])


class Dataset(unittest.TestCase):
    def test_committed_files_match_the_generator_with_the_documented_seed(self):
        with tempfile.TemporaryDirectory() as fresh:
            generate_zone_humidity.write(fresh)
            for name in ("zones.csv", "readings.csv", "item_zones.csv", "dataset.json"):
                self.assertTrue(filecmp.cmp(os.path.join(fresh, name), os.path.join(DATASET, name), shallow=False), name)

    def test_another_seed_gives_other_readings(self):
        self.assertNotEqual(generate_zone_humidity.generate(1)[1], generate_zone_humidity.generate(2)[1])

    def test_shape_and_ranges(self):
        data = zones.read_dataset(DATASET)
        self.assertEqual(len(data["zones"]), 3)
        self.assertEqual(len(data["readings"]), 3 * 81)  # 3 days and 9 hours, hourly
        self.assertEqual(len(data["itemZones"]), 16)
        self.assertTrue(data["meta"]["synthetic"])
        for r in data["readings"]:
            self.assertTrue(0 < float(r["humidity"]) <= 99 and -5 < float(r["temperature"]) < 30)
            self.assertEqual(r["source"], "synthetic_zone_sensor")
        self.assertEqual(max(r["observedAt"] for r in data["readings"]), NOW)
        self.assertEqual({r["zoneId"] for r in data["itemZones"]} | {r["zoneId"] for r in data["readings"]}, {z["zoneId"] for z in data["zones"]})

    def test_every_documented_column_exists(self):
        data = zones.read_dataset(DATASET)
        for name, spec in data["meta"]["files"].items():
            with open(os.path.join(DATASET, name), newline="") as f:
                self.assertEqual(next(csv.reader(f)), list(spec["columns"]), name)

    def test_the_story_only_the_dock_is_humid_on_the_snapshot_morning(self):
        data = zones.read_dataset(DATASET)
        result = {z["zoneId"]: z for z in zones.assess(data["zones"], data["readings"], data["itemZones"], [], NOW)}
        self.assertEqual(result["ZONE-DOCK"]["status"], "inspect")
        self.assertEqual(result["ZONE-AMBIENT"]["status"], "ok")
        self.assertEqual(result["ZONE-COOL"]["status"], "ok")


if __name__ == "__main__":
    unittest.main()
