"""Discovery probe: create a KPI and an Issue through SCO's REST API, read them back, delete them.

Leaves the instance as it found it. Run:  python3 scripts/discovery/kpi_probe.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tests", "smoke"))
from test_sco_api import call  # noqa: E402

NAME = "ProbeSupplierOnTime"


def show(label, result):
    status, text = result
    print(f"{label}: {status} {text[:900]}")
    return status, text


kpi = {
    "name": NAME,
    "label": "Probe: supplier on-time delivery",
    "description": "Discovery probe",
    "type": "DeepSee",
    "baseObject": "SupplyShipment",
    "status": "Active",
    "watchingThreshold": 80,
    "warningThreshold": 60,
    "issueKpi": False,
    "defaultIssueSeverity": 3,
    "deepseeKpiSpec": {
        "namespace": "SC",
        "cube": "SupplyShipmentCube",
        "kpiMeasure": "%COUNT",
        "valueType": "percentage",
        "kpiConditions": ["[actualVsCommittedDelivery].[H1].[status].&[OnTime]"],
        "baseConditions": ["[actualTimeOfArrival].[H1].[value].&[Delivered]"],
        "kpiDimensions": [{"name": "supplier", "label": "Supplier", "cubeDimension": "[supplier].[H1].[name]"}],
    },
}

show("existing definitions", call("scbi/v1/kpi/definitions"))
call(f"scbi/v1/kpi/definitions/{NAME}", "DELETE")
show("create", call("scbi/v1/kpi/definitions", "POST", kpi))
show("read back", call(f"scbi/v1/kpi/definitions/{NAME}"))
show("value", call(f"scbi/v1/kpi/values/{NAME}"))
show("value by supplier", call(f"scbi/v1/kpi/values/{NAME}?expandDimension=supplier"))
show("listing", call(f"scbi/v1/kpi/listings/{NAME}?pageSize=2"))
show("delete", call(f"scbi/v1/kpi/definitions/{NAME}", "DELETE"))

issue = {
    "uid": "PROBE-ISSUE-1",
    "description": "Discovery probe issue",
    "impactedObjectType": "Location",
    "impactedObjectId": "LOC-WARE-001",
    "triggerType": "API",
    "status": "open",
    "severity": 3,
}
show("issue create", call("scdata/v1/issues", "POST", issue))
show("issue list", call("scdata/v1/issues?uid=PROBE-ISSUE-1"))
show("issue close", call("scbi/v1/closeissue/PROBE-ISSUE-1", "POST", {"comment": "probe"}))
show("issue after close", call("scdata/v1/issues?uid=PROBE-ISSUE-1"))
show("issue delete", call("scdata/v1/issues/PROBE-ISSUE-1", "DELETE"))
