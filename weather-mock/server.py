"""Weather mock for Decision Clock: a tiny HTTP service with a fixed, synthetic hourly
series of outdoor relative humidity and temperature around the contest snapshot date.

It answers in the shape of the Open-Meteo forecast API, so the same SCO business
service can read a live feed by changing only its URL:

    GET /v1/forecast?latitude=..&longitude=..&hourly=relative_humidity_2m,temperature_2m
        [&start_date=YYYY-MM-DD&end_date=YYYY-MM-DD]

All data is SYNTHETIC and says so in the response ("source": "synthetic_mock").
Times are UTC. Standard library only.
"""
import json
import math
import os
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

AS_OF = os.environ.get("WEATHER_AS_OF", "2026-12-11")
DAYS_BEFORE = 3
DAYS_AFTER = 2

# (start, end, humidity %, temperature C) relative to the snapshot day at 00:00 UTC.
# 1. A cold foggy night two days earlier: very high outdoor RH, but cold air.
# 2. A warm, wet front that arrives on the snapshot day and lasts into the forecast.
EVENTS = [
    (timedelta(days=-2, hours=2), timedelta(days=-2, hours=10), 92.0, 1.0),
    (timedelta(hours=3), timedelta(days=1, hours=12), 90.0, 16.5),
]


def series(as_of=AS_OF):
    """Returns [(datetime, humidity, temperature)] for every hour of the window."""
    day0 = datetime.fromisoformat(as_of)
    rows = []
    for hour in range(-DAYS_BEFORE * 24, (DAYS_AFTER + 1) * 24):
        offset = timedelta(hours=hour)
        wave = math.sin((hour % 24 - 9) / 24 * 2 * math.pi)  # warmest mid-afternoon
        humidity, temperature = 66.0 - 5.0 * wave, 3.0 + 2.5 * wave
        for start, end, event_humidity, event_temperature in EVENTS:
            if start <= offset <= end:
                humidity, temperature = event_humidity + wave, event_temperature + 0.5 * wave
        rows.append((day0 + offset, round(humidity, 1), round(temperature, 1)))
    return rows


def forecast(query, as_of=AS_OF):
    """Builds the response body for /v1/forecast. Raises ValueError on bad parameters."""
    latitude = float(query.get("latitude", ["40.264070"])[0])
    longitude = float(query.get("longitude", ["-76.795410"])[0])
    rows = series(as_of)
    start = query.get("start_date", [None])[0]
    end = query.get("end_date", [None])[0]
    if start:
        rows = [r for r in rows if r[0] >= datetime.fromisoformat(start)]
    if end:
        rows = [r for r in rows if r[0] < datetime.fromisoformat(end) + timedelta(days=1)]
    return {
        "latitude": latitude,
        "longitude": longitude,
        "timezone": "GMT",
        "source": "synthetic_mock",
        "notice": "Synthetic data for a reproducible demo. Not real weather.",
        "hourly_units": {"time": "iso8601", "relative_humidity_2m": "%", "temperature_2m": "°C"},
        "hourly": {
            "time": [r[0].strftime("%Y-%m-%dT%H:%M") for r in rows],
            "relative_humidity_2m": [r[1] for r in rows],
            "temperature_2m": [r[2] for r in rows],
        },
    }


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/health":
            return self.reply(200, {"status": "ok", "source": "synthetic_mock", "asOf": AS_OF})
        if url.path == "/v1/forecast":
            try:
                return self.reply(200, forecast(parse_qs(url.query)))
            except ValueError as error:
                return self.reply(400, {"error": True, "reason": str(error)})
        return self.reply(404, {"error": True, "reason": "Not found"})

    def reply(self, status, body):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt, *args):
        print("%s %s" % (self.address_string(), fmt % args), flush=True)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    print("weather-mock: synthetic data around %s, port %d" % (AS_OF, port), flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
