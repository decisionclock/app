"""Dew point and warehouse-equivalent humidity. Runs without IRIS."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "python"))
from decisionclock import humidity  # noqa: E402


class DewPoint(unittest.TestCase):
    def test_reference_values(self):
        # (air temperature C, RH %, dew point C) from standard psychrometric tables.
        for temp, rh, expected in [(20, 50, 9.3), (25, 60, 16.7), (30, 80, 26.2), (10, 90, 8.4), (0, 80, -3.0), (-5, 90, -6.4)]:
            self.assertAlmostEqual(humidity.dew_point(temp, rh), expected, delta=0.15, msg=(temp, rh))

    def test_saturated_air_has_dew_point_equal_to_its_temperature(self):
        for temp in (-10, 0, 15, 30):
            self.assertAlmostEqual(humidity.dew_point(temp, 100), temp, places=6)


class EquivalentHumidity(unittest.TestCase):
    def test_same_temperature_leaves_humidity_unchanged(self):
        self.assertAlmostEqual(humidity.equivalent_rh(12, 83, 12), 83, places=6)

    def test_cold_damp_air_is_dry_once_warmed(self):
        self.assertLess(humidity.equivalent_rh(2, 90, 18), 40)

    def test_dew_point_is_preserved_by_the_conversion(self):
        indoor = humidity.equivalent_rh(2, 90, 18)
        self.assertAlmostEqual(humidity.dew_point(18, indoor), humidity.dew_point(2, 90), places=6)

    def test_warm_air_cooled_below_its_dew_point_is_capped_at_100(self):
        self.assertEqual(humidity.equivalent_rh(25, 80, 10), 100.0)


class Assess(unittest.TestCase):
    def test_below_threshold_is_not_a_breach(self):
        result = humidity.assess(60, 5, 18)
        self.assertFalse(result["breach"])
        self.assertIsNone(result["priority"])

    def test_exactly_at_threshold_is_not_a_breach(self):
        self.assertFalse(humidity.assess(75, 5, 18, threshold=75)["breach"])

    def test_breach_is_decided_by_the_raw_outdoor_value(self):
        result = humidity.assess(90, 2, 18)
        self.assertTrue(result["breach"])
        self.assertLess(result["equivalentHumidity"], 75)

    def test_cold_damp_air_gives_low_priority(self):
        self.assertEqual(humidity.assess(90, 2, 18)["priority"], "low")

    def test_warm_damp_air_gives_high_priority(self):
        result = humidity.assess(88, 17, 18)
        self.assertEqual(result["priority"], "high")
        self.assertGreater(result["equivalentHumidity"], 75)

    def test_without_temperature_only_the_raw_metric_is_used(self):
        result = humidity.assess(90)
        self.assertTrue(result["breach"])
        self.assertEqual(result["priority"], "normal")
        self.assertIsNone(result["equivalentHumidity"])
        self.assertTrue(result["warnings"])

    def test_without_warehouse_temperature_dew_point_is_still_reported(self):
        result = humidity.assess(90, 2)
        self.assertIsNotNone(result["dewPoint"])
        self.assertIsNone(result["equivalentHumidity"])
        self.assertEqual(result["priority"], "normal")

    def test_invalid_readings_are_never_a_breach_and_never_ok(self):
        for bad in (None, -1, 0, 101, "wet", True):
            result = humidity.assess(bad, 5, 18)
            self.assertFalse(result["valid"], bad)
            self.assertFalse(result["breach"], bad)
            self.assertTrue(result["warnings"], bad)

    def test_json_entry_point(self):
        payload = json.dumps({"humidity": 90, "temperature": 2, "warehouseTemperature": 18, "threshold": 75})
        self.assertEqual(json.loads(humidity.assess_json(payload))["priority"], "low")


def feed(rows, source="synthetic_mock"):
    """rows: [(time, humidity, temperature)]"""
    return {"source": source, "hourly": {
        "time": [r[0] for r in rows],
        "relative_humidity_2m": [r[1] for r in rows],
        "temperature_2m": [r[2] for r in rows],
    }}


def hours(values, day="2026-12-11", temperature=16.0):
    return [("%sT%02d:00" % (day, hour), value, temperature) for hour, value in enumerate(values)]


class Feed(unittest.TestCase):
    NOW = "2026-12-11T03:00"

    def parse(self, rows, **kwargs):
        return humidity.parse_feed(feed(rows), "LOC-WARE-001", self.NOW, 18.0, 75.0, **kwargs)

    def test_hours_after_now_are_forecasts(self):
        kinds = [r["kind"] for r in self.parse(hours([60, 60, 60, 60, 60, 60]))]
        self.assertEqual(kinds, ["observed"] * 4 + ["forecast"] * 2)

    def test_uid_is_stable_and_fits_the_sco_key_length(self):
        first, again = self.parse(hours([60])), self.parse(hours([61]))
        self.assertEqual(first[0]["uid"], again[0]["uid"])
        self.assertLessEqual(len(first[0]["uid"]), 50)

    def test_invalid_humidity_is_kept_but_flagged_and_never_a_breach(self):
        reading = self.parse(hours([140]))[0]
        self.assertEqual(reading["dataQuality"], "invalid")
        self.assertIsNone(reading["humidity"])
        self.assertFalse(reading["breach"])

    def test_missing_temperature_column_still_gives_readings(self):
        body = feed(hours([90]))
        del body["hourly"]["temperature_2m"]
        reading = humidity.parse_feed(body, "LOC-WARE-001", self.NOW, 18.0)[0]
        self.assertTrue(reading["breach"])
        self.assertEqual(reading["priority"], "normal")

    def test_empty_feed_gives_no_readings(self):
        self.assertEqual(humidity.parse_feed({}, "LOC-WARE-001", self.NOW), [])


class Episodes(unittest.TestCase):
    def run_feed(self, values, now="2026-12-11T23:00", temperature=16.0):
        readings = humidity.parse_feed(feed(hours(values, temperature=temperature)), "LOC-WARE-001", now, 18.0, 75.0)
        return humidity.episodes(readings, "LOC-WARE-001")

    def test_no_breach_no_episode(self):
        self.assertEqual(self.run_feed([60, 70, 75]), [])

    def test_consecutive_breaches_are_one_episode(self):
        result = self.run_feed([60, 90, 91, 92])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["status"], "Active")
        self.assertEqual(result[0]["startedAt"], "2026-12-11T01:00")
        self.assertEqual(result[0]["readingCount"], 3)
        self.assertEqual(result[0]["peakHumidity"], 92)

    def test_episode_ends_when_humidity_drops(self):
        result = self.run_feed([90, 90, 60])
        self.assertEqual(result[0]["status"], "Ended")
        self.assertEqual(result[0]["endedAt"], "2026-12-11T02:00")

    def test_second_breach_after_recovery_is_a_new_episode(self):
        result = self.run_feed([90, 60, 90])
        self.assertEqual([e["status"] for e in result], ["Ended", "Active"])
        self.assertNotEqual(result[0]["uid"], result[1]["uid"])

    def test_invalid_reading_does_not_end_an_episode(self):
        result = self.run_feed([90, None, 140, 90])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["status"], "Active")
        self.assertEqual(result[0]["readingCount"], 2)

    def test_forecast_hours_do_not_open_episodes(self):
        self.assertEqual(self.run_feed([60, 60, 90, 90], now="2026-12-11T01:00"), [])

    def test_repeating_the_same_feed_gives_the_same_episode_ids(self):
        self.assertEqual(self.run_feed([90, 90]), self.run_feed([90, 90]))

    def test_priority_is_low_for_cold_air_and_high_for_warm_air(self):
        self.assertEqual(self.run_feed([92, 92], temperature=1.0)[0]["priority"], "low")
        self.assertEqual(self.run_feed([92, 92], temperature=16.5)[0]["priority"], "high")

    def test_episode_uid_fits_the_sco_key_length(self):
        self.assertLessEqual(len(self.run_feed([90])[0]["uid"]), 50)


class Summary(unittest.TestCase):
    def summary(self, values, now):
        readings = humidity.parse_feed(feed(hours(values)), "LOC-WARE-001", now, 18.0, 75.0)
        return humidity.summarize(readings, now, 75.0)

    def test_latest_observed_and_forecast_peak(self):
        result = self.summary([60, 70, 80, 95, 65], "2026-12-11T01:00")
        self.assertEqual(result["feedStatus"], "ok")
        self.assertEqual(result["latest"]["humidity"], 70)
        self.assertEqual(result["forecastPeak"]["humidity"], 95)
        self.assertEqual(result["forecastHoursAboveThreshold"], 2)

    def test_old_data_is_stale_not_ok(self):
        self.assertEqual(self.summary([60, 60], "2026-12-11T09:00")["feedStatus"], "stale")

    def test_no_data_is_unavailable(self):
        self.assertEqual(self.summary([], "2026-12-11T09:00")["feedStatus"], "unavailable")
        self.assertEqual(self.summary([None, 150], "2026-12-11T01:00")["feedStatus"], "unavailable")


if __name__ == "__main__":
    unittest.main()
