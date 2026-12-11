"""Pipeline run statistics (Community Idea DPI-I-772) through REST, SCO KPIs and the dashboard."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_sco_api import api, call  # noqa: E402


class Pipelines(unittest.TestCase):
    def test_weather_feed_runs_are_counted(self):
        status, body = api("pipelines")
        self.assertEqual(status, 200)
        weather = next(p for p in body["pipelines"] if p["pipeline"] == "weather")
        self.assertGreaterEqual(weather["runs"], 1)
        self.assertIsNotNone(weather["lastSuccess"])
        self.assertEqual(weather["runs"] - weather["failedRuns"], round(weather["runs"] * weather["successRate"] / 100))

    def test_a_poll_adds_a_run(self):
        _, before = api("pipelines")
        self.assertEqual(api("humidity/refresh", "POST", {})[0], 200)
        _, after = api("pipelines")
        runs = lambda body: next(p for p in body["pipelines"] if p["pipeline"] == "weather")["runs"]
        self.assertEqual(runs(after), runs(before) + 1)

    def test_a_feed_that_has_just_been_polled_is_not_stale(self):
        self.assertEqual(api("humidity/refresh", "POST", {})[0], 200)
        weather = next(p for p in api("pipelines")[1]["pipelines"] if p["pipeline"] == "weather")
        self.assertFalse(weather["stale"])
        self.assertNotEqual(weather["state"], "stale")
        self.assertLessEqual(weather["minutesSinceLastRun"], 1)
        self.assertEqual(weather["expectedIntervalMinutes"], 60)

    def test_native_sco_kpis_and_data_api_expose_the_runs(self):
        for name in ("PipelineFailedRuns", "PipelineSuccessRate"):
            status, text = call("scbi/v1/kpi/values/%s?expandDimension=pipeline" % name)
            self.assertEqual(status, 200, name)
            self.assertIn("weather", text, name)
        status, text = call("scdata/v1/pipelineruns?pageSize=5")
        self.assertEqual(status, 200)
        self.assertIn('"pipeline"', text)

    def test_dashboard_pivot_runs(self):
        status, text = call("Data/PivotExecute", "POST", {"PIVOT": "DecisionClock/PipelineRuns"}, root="/api/deepsee/v1/SC")
        self.assertEqual(status, 200)
        self.assertIn("weather", text)


if __name__ == "__main__":
    unittest.main()
