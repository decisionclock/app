"""C3 — humidity alerts: weather feed -> SCO production -> custom objects -> KPI -> native issue.

The expected numbers are recomputed from the synthetic weather series itself (weather-mock)
with a few lines of plain Python, independently of the pipeline code.
"""
import json
import os
import sys
import unittest

from test_sco_api import api, call

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "weather-mock"))
import server  # noqa: E402

NOW = "2026-12-11T08:00"
THRESHOLD = 75


def kpi(name, expand):
    status, text = call(f"scbi/v1/kpi/values/{name}?expandDimension={expand}")
    if status != 200:
        raise AssertionError(f"{name}: {status} {text}")
    return {v["label"]: v["value"] for v in json.loads(text)["values"]}


def open_humidity_issues():
    status, text = call("scdata/v1/issues?pageSize=500")
    if status != 200:
        raise AssertionError(text)
    return [i for i in json.loads(text) if i.get("triggerObjectId") == "WarehouseHumidityAlert" and i["status"] != "closed"]


class HumidityAlerts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        hourly = server.forecast({}, "2026-12-11")["hourly"]
        cls.series = list(zip(hourly["time"], hourly["relative_humidity_2m"]))
        cls.observed = [(t, h) for t, h in cls.series if t <= NOW]
        cls.forecast = [(t, h) for t, h in cls.series if t > NOW]
        status, cls.state = api("humidity")
        assert status == 200, cls.state

    def test_readings_and_episodes_are_native_sco_objects(self):
        for path, expected in (("humidityreadings?pageSize=500", len(self.series)), ("humidityepisodes", 2)):
            status, text = call(f"scdata/v1/{path}")
            self.assertEqual(status, 200, text)
            self.assertEqual(len(json.loads(text)), expected, path)

    def test_pipeline_runs_inside_the_sco_production(self):
        self.assertEqual(self.state["feed"]["status"], "ok")
        self.assertEqual(self.state["feed"]["source"], "synthetic_mock")
        self.assertGreaterEqual(self.state["feed"]["successes"], 1)
        self.assertEqual(self.state["feed"]["consecutiveFailures"], 0)

    def test_feed_status_agrees_with_the_pipeline_statistics(self):
        status, state = api("humidity/refresh", "POST", {})
        self.assertEqual(status, 200, state)
        weather = next(p for p in api("pipelines")[1]["pipelines"] if p["pipeline"] == "weather")
        feed = state["feed"]
        self.assertEqual(feed["pollingState"], weather["state"])
        self.assertEqual(feed["consecutiveFailures"], weather["consecutiveFailures"])
        self.assertEqual(feed["expectedIntervalMinutes"], weather["expectedIntervalMinutes"])
        # Just polled with success: fresh readings and a live feed.
        self.assertEqual((feed["status"], feed["readingsStatus"], feed["pollingState"]), ("ok", "ok", "healthy"))
        self.assertLessEqual(feed["minutesSinceLastRun"], 1)

    def test_latest_reading_is_the_last_observed_hour(self):
        self.assertEqual(self.state["latest"]["observedAt"], NOW)
        self.assertEqual(self.state["latest"]["humidity"], dict(self.series)[NOW])

    def test_kpi_hours_above_threshold_match_the_feed(self):
        values = kpi("WarehouseHumidHours", "kind")
        self.assertEqual(values["observed"], sum(1 for _, h in self.observed if h > THRESHOLD))
        self.assertEqual(values["forecast"], sum(1 for _, h in self.forecast if h > THRESHOLD))
        self.assertEqual(self.state["forecastHoursAboveThreshold"], values["forecast"])

    def test_kpi_peak_humidity_matches_the_feed(self):
        values = kpi("WarehouseHumidityPeak", "kind")
        self.assertEqual(values["observed"], max(h for _, h in self.observed))
        self.assertEqual(values["forecast"], max(h for _, h in self.forecast))

    def test_one_active_episode_with_one_open_native_issue(self):
        self.assertEqual(sum(kpi("WarehouseHumidityAlert", "priority").values()), 1)
        active = [e for e in self.state["episodes"] if e["status"] == "Active"]
        self.assertEqual(len(active), 1)
        issues = open_humidity_issues()
        self.assertEqual(len(issues), 1)
        issue = issues[0]
        self.assertEqual(issue["uid"], active[0]["issueId"])
        self.assertEqual(issue["triggerType"], "KPI")
        self.assertEqual(issue["impactedObjectType"], "HumidityEpisode")
        self.assertEqual(issue["impactedObjectId"], active[0]["episodeId"])
        self.assertEqual(issue["issueCategory"], "Humidity")
        self.assertIn("LOC-WARE-001", issue["description"])

    def test_dew_point_separates_the_two_episodes(self):
        by_status = {e["status"]: e for e in self.state["episodes"]}
        cold, warm = by_status["Ended"], by_status["Active"]
        # Both were far above the outdoor threshold ...
        self.assertGreater(cold["peakHumidity"], 85)
        self.assertGreater(warm["peakHumidity"], 85)
        # ... but only the warm one would still be damp at warehouse temperature.
        self.assertEqual(cold["priority"], "low")
        self.assertLess(cold["peakEquivalentHumidity"], 40)
        self.assertEqual(warm["priority"], "high")
        self.assertGreater(warm["peakEquivalentHumidity"], THRESHOLD)
        self.assertEqual(warm["issueSeverity"], 1)

    def test_assumptions_are_labelled(self):
        self.assertEqual(self.state["warehouseTemperatureProvenance"], "user_assumption")
        self.assertEqual(self.state["thresholdProvenance"], "demo_assumption")

    def test_refresh_is_idempotent(self):
        before = (kpi("WarehouseHumidHours", "kind"), len(open_humidity_issues()))
        for _ in range(2):
            status, body = api("humidity/refresh", "POST", {})
            self.assertEqual(status, 200, body)
            self.assertTrue(body["refreshed"], body.get("refreshError"))
        self.assertEqual((kpi("WarehouseHumidHours", "kind"), len(open_humidity_issues())), before)
        self.assertEqual(len(body["episodes"]), 2)


if __name__ == "__main__":
    unittest.main()
