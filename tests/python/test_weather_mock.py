"""The synthetic weather feed is deterministic and contains the two demo events."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "weather-mock"))
import server  # noqa: E402


class WeatherMock(unittest.TestCase):
    def setUp(self):
        self.body = server.forecast({}, "2026-12-11")
        hourly = self.body["hourly"]
        self.rows = dict(zip(hourly["time"], zip(hourly["relative_humidity_2m"], hourly["temperature_2m"])))

    def test_is_labelled_synthetic(self):
        self.assertEqual(self.body["source"], "synthetic_mock")

    def test_covers_three_days_back_and_two_days_ahead_hourly(self):
        times = self.body["hourly"]["time"]
        self.assertEqual(times[0], "2026-12-08T00:00")
        self.assertEqual(times[-1], "2026-12-13T23:00")
        self.assertEqual(len(times), 6 * 24)

    def test_same_request_gives_same_answer(self):
        self.assertEqual(self.body, server.forecast({}, "2026-12-11"))

    def test_values_are_physically_plausible(self):
        for humidity, temperature in self.rows.values():
            self.assertTrue(0 < humidity <= 100)
            self.assertTrue(-30 < temperature < 40)

    def test_cold_fog_event_two_days_before(self):
        humidity, temperature = self.rows["2026-12-09T05:00"]
        self.assertGreater(humidity, 85)
        self.assertLess(temperature, 3)

    def test_warm_front_is_active_on_the_snapshot_morning(self):
        humidity, temperature = self.rows["2026-12-11T08:00"]
        self.assertGreater(humidity, 85)
        self.assertGreater(temperature, 15)

    def test_quiet_hours_are_below_the_default_threshold(self):
        self.assertLess(self.rows["2026-12-10T12:00"][0], 75)
        self.assertLess(self.rows["2026-12-13T12:00"][0], 75)

    def test_date_range_filter(self):
        body = server.forecast({"start_date": ["2026-12-11"], "end_date": ["2026-12-11"]}, "2026-12-11")
        self.assertEqual(len(body["hourly"]["time"]), 24)

    def test_bad_coordinates_raise(self):
        with self.assertRaises(ValueError):
            server.forecast({"latitude": ["north"]})


if __name__ == "__main__":
    unittest.main()
