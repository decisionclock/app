"""Probe: create a custom SCO object through the Data Model API and use its Data API.
Run from tests/smoke:  python3 ../../scripts/discovery/model_probe.py"""
import json
import sys

sys.path.insert(0, ".")
from test_sco_api import call

def attr(name, data_type, description, required=False, **extra):
    return {"name": name, "dataType": data_type, "description": description, "required": required, **extra}

body = {
    "objectName": "ProbeReading",
    "description": "Probe object for discovery",
    "attributes": [
        attr("locationId", "String", "location", maxLength=256),
        attr("observedAt", "DateTime", "time of observation"),
        attr("humidity", "Numeric", "relative humidity"),
        attr("source", "String", "data source", maxLength=128),
    ],
}
print("create", call("scmodel/v1/objects", "POST", body))
print("define", call("scmodel/v1/objects/ProbeReading"))
print("api   ", call("scmodel/v1/updatecustomapi", "POST", {}))
for path in ("probereadings", "ProbeReading", "probereading"):
    print("list  ", path, call(f"scdata/v1/{path}")[0])
row = {"uid": "PROBE-1", "locationId": "LOC-WARE-001", "observedAt": "2026-12-11T08:00:00Z", "humidity": 81.5, "source": "probe"}
for path in ("probereadings", "ProbeReading", "probereading"):
    s, t = call(f"scdata/v1/{path}", "POST", row)
    print("post  ", path, s, t[:300])
    if s in (200, 201):
        print("get   ", call(f"scdata/v1/{path}"))
        break
