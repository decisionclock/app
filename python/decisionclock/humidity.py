"""Humidity maths for the warehouse humidity alert.

The contest metric is the outdoor relative humidity (RH) from a weather feed. Outdoor
RH alone says little about a heated warehouse: cold air at 90 % RH holds very little
water, and once it is warmed to storage temperature its RH is low. So next to the raw
metric we report the dew point and the RH the same air would have at the warehouse
temperature. That second number is an estimate built on an assumed indoor temperature,
never a measurement, and it only sets the priority of an alert - the alert itself is
raised from the raw outdoor value.

Magnus formula over water, Alduchov & Eskridge (1996) coefficients, valid -40..50 C.
"""
import json
import math

MAGNUS_A = 17.625
MAGNUS_B = 243.04  # degrees C


def _valid_rh(rh):
    return isinstance(rh, (int, float)) and not isinstance(rh, bool) and 0 < rh <= 100


def _valid_temp(t):
    return isinstance(t, (int, float)) and not isinstance(t, bool) and -40 <= t <= 50


def saturation_ratio(temp_c):
    """Proportional to saturation vapour pressure at temp_c (the constant factor cancels out)."""
    return math.exp(MAGNUS_A * temp_c / (MAGNUS_B + temp_c))


def dew_point(temp_c, rh):
    """Dew point in degrees C of air at temp_c with relative humidity rh (percent)."""
    gamma = math.log(rh / 100.0) + MAGNUS_A * temp_c / (MAGNUS_B + temp_c)
    return MAGNUS_B * gamma / (MAGNUS_A - gamma)


def equivalent_rh(outdoor_temp_c, outdoor_rh, indoor_temp_c):
    """RH (percent, capped at 100) of the outdoor air once it is at indoor_temp_c."""
    value = outdoor_rh * saturation_ratio(outdoor_temp_c) / saturation_ratio(indoor_temp_c)
    return min(value, 100.0)


def assess(rh, temp_c=None, warehouse_temp_c=None, threshold=75.0):
    """Judges one reading.

    breach    - the raw outdoor RH is above the threshold (the mandatory metric).
    priority  - "high" when the air would still be above the threshold at warehouse
                temperature, "low" when it would not, "normal" when that cannot be
                estimated (no temperature) and the raw metric is all we have.
    """
    result = {
        "humidity": rh,
        "threshold": threshold,
        "valid": _valid_rh(rh),
        "breach": False,
        "dewPoint": None,
        "equivalentHumidity": None,
        "warehouseTemperature": warehouse_temp_c,
        "priority": None,
        "warnings": [],
    }
    if not result["valid"]:
        result["warnings"].append("Humidity reading is missing or outside 0-100 %; it is not treated as low humidity.")
        return result

    result["breach"] = rh > threshold

    if not _valid_temp(temp_c):
        result["warnings"].append("No outdoor temperature: dew point and warehouse-equivalent humidity are not available.")
    else:
        result["dewPoint"] = round(dew_point(temp_c, rh), 1)
        if _valid_temp(warehouse_temp_c):
            result["equivalentHumidity"] = round(equivalent_rh(temp_c, rh, warehouse_temp_c), 1)
        else:
            result["warnings"].append("No warehouse temperature configured: warehouse-equivalent humidity is not available.")

    if result["breach"]:
        if result["equivalentHumidity"] is None:
            result["priority"] = "normal"
        else:
            result["priority"] = "high" if result["equivalentHumidity"] > threshold else "low"
    return result


def assess_json(payload):
    """JSON in, JSON out: the entry point called from ObjectScript."""
    request = json.loads(payload)
    return json.dumps(assess(
        request.get("humidity"),
        request.get("temperature"),
        request.get("warehouseTemperature"),
        request.get("threshold", 75.0),
    ))


# ---------------------------------------------------------------------------
# Weather feed -> readings -> episodes
# ---------------------------------------------------------------------------

PRIORITY_RANK = {None: 0, "low": 1, "normal": 2, "high": 3}
STALE_AFTER_HOURS = 3


def parse_feed(feed, location_id, now, warehouse_temp_c=None, threshold=75.0):
    """Turns an Open-Meteo style hourly response into reading records.

    `now` is "YYYY-MM-DDTHH:MM" (UTC); later hours are forecasts. Each record gets a
    stable uid built from location, source and hour, so a repeated poll overwrites
    instead of duplicating.
    """
    hourly = feed.get("hourly") or {}
    times = hourly.get("time") or []
    humidities = hourly.get("relative_humidity_2m") or []
    temperatures = hourly.get("temperature_2m") or []
    source = feed.get("source") or "open-meteo"
    readings = []
    for index, time in enumerate(times):
        humidity = humidities[index] if index < len(humidities) else None
        temperature = temperatures[index] if index < len(temperatures) else None
        judged = assess(humidity, temperature, warehouse_temp_c, threshold)
        stamp = str(time)[:16]
        readings.append({
            "uid": "%s|%s|%s" % (location_id, source[:10], stamp.replace("-", "").replace(":", "")),
            "locationId": location_id,
            "source": source,
            "observedAt": stamp,
            "kind": "observed" if stamp <= now[:16] else "forecast",
            "humidity": humidity if judged["valid"] else None,
            "temperature": temperature if _valid_temp(temperature) else None,
            "dewPoint": judged["dewPoint"],
            "equivalentHumidity": judged["equivalentHumidity"],
            "breach": judged["breach"],
            "priority": judged["priority"],
            "dataQuality": "ok" if judged["valid"] else "invalid",
        })
    return readings


def episodes(readings, location_id):
    """Groups consecutive above-threshold OBSERVED readings into episodes.

    An episode ends at the first valid reading at or below the threshold. An invalid
    or missing reading neither ends nor starts an episode: a broken feed is not
    evidence of dry air. The episode still running at the last observed reading is
    "Active"; its priority is the highest seen so far.
    """
    result, current = [], None
    observed = sorted((r for r in readings if r["kind"] == "observed"), key=lambda r: r["observedAt"])
    for reading in observed:
        if reading["dataQuality"] != "ok":
            continue
        if reading["breach"]:
            if current is None:
                current = {
                    "uid": "HUM|%s|%s" % (location_id, reading["observedAt"].replace("-", "").replace(":", "")),
                    "locationId": location_id,
                    "source": reading["source"],
                    "startedAt": reading["observedAt"],
                    "endedAt": None,
                    "status": "Active",
                    "readingCount": 0,
                    "peakHumidity": reading["humidity"],
                    "peakEquivalentHumidity": reading["equivalentHumidity"],
                    "priority": reading["priority"],
                }
                result.append(current)
            current["lastSeenAt"] = reading["observedAt"]
            current["readingCount"] += 1
            current["peakHumidity"] = max(current["peakHumidity"], reading["humidity"])
            if reading["equivalentHumidity"] is not None:
                current["peakEquivalentHumidity"] = max(current["peakEquivalentHumidity"] or 0, reading["equivalentHumidity"])
            if PRIORITY_RANK[reading["priority"]] > PRIORITY_RANK[current["priority"]]:
                current["priority"] = reading["priority"]
        elif current is not None:
            current["endedAt"] = reading["observedAt"]
            current["status"] = "Ended"
            current = None
    return result


def summarize(readings, now, threshold=75.0):
    """Current state for the API and the dashboard."""
    observed = sorted((r for r in readings if r["kind"] == "observed" and r["dataQuality"] == "ok"), key=lambda r: r["observedAt"])
    upcoming = [r for r in readings if r["kind"] == "forecast" and r["dataQuality"] == "ok"]
    latest = observed[-1] if observed else None
    status = "unavailable"
    if latest:
        from datetime import datetime
        age = (datetime.fromisoformat(now[:16]) - datetime.fromisoformat(latest["observedAt"])).total_seconds() / 3600
        status = "stale" if age > STALE_AFTER_HOURS else "ok"
    peak = max(upcoming, key=lambda r: r["humidity"]) if upcoming else None
    return {
        "feedStatus": status,
        "threshold": threshold,
        "latest": latest,
        "forecastPeak": peak,
        "forecastHoursAboveThreshold": sum(1 for r in upcoming if r["breach"]),
    }


def process_json(payload):
    """JSON in, JSON out. Input: {feed, locationId, now, warehouseTemperature, threshold}."""
    request = json.loads(payload)
    threshold = request.get("threshold", 75.0)
    readings = parse_feed(request["feed"], request["locationId"], request["now"], request.get("warehouseTemperature"), threshold)
    return json.dumps({
        "readings": readings,
        "episodes": episodes(readings, request["locationId"]),
        "summary": summarize(readings, request["now"], threshold),
    })


def state_json(payload):
    """JSON in, JSON out. Input: {readings (as stored), now, threshold}. Output: summarize()."""
    request = json.loads(payload)
    readings = request["readings"]
    for reading in readings:
        reading["observedAt"] = str(reading["observedAt"]).replace(" ", "T")[:16]
        reading["breach"] = bool(reading.get("breach"))
    return json.dumps(summarize(readings, request["now"], request.get("threshold", 75.0)))
