"""How stable are the Decision Clock's recommendations on the contest data?

Runs the planner straight from the contest CSV files (no SCO needed) over several seeds and
numbers of simulated futures, and around one base point with a different share of planned
demand and a different shelf life for inbound lots. Writes every run to a JSON file and
prints a Markdown report: for each action, its group, its last day and its gain in every
run, and which of them moved.

    python3 tools/stability.py --json stability.json > report.md
    python3 tools/stability.py --quick        # a small grid, about a minute

The seeds are listed below and were not chosen for their results: 20261211 is the default
of the application, the others are the first small numbers.
"""
import argparse
import csv
import json
import os
import sys
import time
from collections import defaultdict
from datetime import date

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path[:0] = [os.path.join(ROOT, "python"), os.path.dirname(os.path.abspath(__file__))]
import csv_snapshot  # noqa: E402
from decisionclock import decisions, montecarlo  # noqa: E402
from decisionclock.twin import Twin  # noqa: E402

DATA = os.path.join(ROOT, "data", "contest")
AS_OF = "2026-12-11"
SEEDS = [20261211, 1, 2, 3, 4]
ITERATIONS = [100, 200, 1000]
BASE = {"demand": "plan", "seed": 20261211, "iterations": 200, "forecastShare": 1.0, "inboundShelfLifeDays": 60}


def delay_model():
    history = defaultdict(list)
    with open(os.path.join(DATA, "supplyShipments.csv"), newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["DeliveryDate"] and r["DeliveryDate"][:10] < AS_OF:
                history[r["SupplierId"]].append((date.fromisoformat(r["DeliveryDate"][:10]) - date.fromisoformat(r["CommittedDeliveryDate"][:10])).days)
    return montecarlo.DelayModel(history)


def run(model, demand, seed, iterations, forecast_share=1.0, shelf_life=60):
    started = time.time()
    policy = {"minShelfLifeDays": 21, "earlyShipDays": 1, "inboundShelfLifeDays": shelf_life}
    twin = Twin(csv_snapshot.build(DATA, demand=demand, forecast_share=forecast_share, policy=policy))
    plan = decisions.plan(twin, model, iterations=iterations, seed=seed)
    return {
        "params": {"demand": demand, "seed": seed, "iterations": iterations, "forecastShare": forecast_share, "inboundShelfLifeDays": shelf_life},
        "seconds": round(time.time() - started, 1),
        "expectedLate": plan["baseline"]["expectedLate"], "expectedLatePlacedOrders": plan["baseline"].get("expectedLatePlacedOrders"),
        "expectedLateValue": plan["baseline"].get("expectedLateValue"),
        "actions": [{"action": action_name(d), "type": d["type"], "group": d["group"], "helpsFrom": d["helpsFrom"], "decideBy": d["decideBy"],
                     "gain": d["expectedLateAvoidedIfDecidedToday"], "value": d["lateValueAvoidedIfDecidedToday"],
                     "label": d["difficulty"]["label"], "helpShare": d["difficulty"]["helpShare"], "gapDays": d["gapDays"],
                     "ordersHurt": d["ordersHurtTotal"]} for d in plan["decisions"]],
    }


def action_name(decision):
    if decision["type"] == "reallocate":
        return "reallocate " + decision["orderPolicy"]
    return "%s %s" % (decision["type"], decision["shipment"]["shipmentId"][:8])


def grid(quick):
    seeds, iterations = (SEEDS[:3], ITERATIONS[:2]) if quick else (SEEDS, ITERATIONS)
    runs = [("seeds and futures, planned demand", dict(BASE, seed=s, iterations=n)) for n in iterations for s in seeds]
    runs += [("placed orders only", dict(BASE, demand="firm", seed=s, iterations=n)) for n in iterations[:2] for s in seeds[:3]]
    runs += [("share of planned demand", dict(BASE, forecastShare=share)) for share in (0.5, 0.75)]
    runs += [("shelf life of inbound lots, days", dict(BASE, inboundShelfLifeDays=days)) for days in (30, 90)]
    return runs


def spread(values):
    return "%s" % values[0] if len(set(values)) == 1 else "%s to %s" % (min(values), max(values))


def report(results):
    out = []
    for title in dict.fromkeys(r["set"] for r in results):
        rows = [r for r in results if r["set"] == title]
        out.append("### %s\n" % title.capitalize())
        out.append("| Futures | Seed | Planned share | Shelf life | Late orders | Action | Group | Last day | Gain today | Value | Call | Helps in |")
        out.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
        for r in rows:
            p = r["params"]
            for i, a in enumerate(r["actions"] or [None]):
                head = [p["iterations"], p["seed"], p["forecastShare"] if p["demand"] == "plan" else "none", p["inboundShelfLifeDays"], r["expectedLate"]] if i == 0 else [""] * 5
                tail = [a["action"], a["group"], a["decideBy"] or "", a["gain"], round(a["value"]), a["label"], "%d%%" % round(a["helpShare"] * 100)] if a else ["none offered"] + [""] * 6
                out.append("| " + " | ".join(str(x) for x in head + tail) + " |")
        out.append("")
        actions = sorted({a["action"] for r in rows for a in r["actions"]})
        out.append("| Action | Offered in | Groups | Last day | Gain today | Call |")
        out.append("|---|---|---|---|---|---|")
        for name in actions:
            seen = [a for r in rows for a in r["actions"] if a["action"] == name]
            days = sorted({a["decideBy"] or "none" for a in seen})
            out.append("| %s | %d of %d runs | %s | %s | %s | %s |" % (
                name, len(seen), len(rows), ", ".join(sorted({a["group"] for a in seen})), days[0] if len(days) == 1 else "%s to %s" % (days[0], days[-1]),
                spread([a["gain"] for a in seen]), ", ".join(sorted({a["label"] for a in seen}))))
        out.append("")
    return "\n".join(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--quick", action="store_true", help="a small grid")
    parser.add_argument("--json", help="also write every run to this file")
    args = parser.parse_args()
    model, results = delay_model(), []
    for title, p in grid(args.quick):
        result = run(model, p["demand"], p["seed"], p["iterations"], p["forecastShare"], p["inboundShelfLifeDays"])
        result["set"] = title
        results.append(result)
        print("%s: %s in %ss" % (title, p, result["seconds"]), file=sys.stderr, flush=True)
        if args.json:
            with open(args.json, "w", encoding="utf-8", newline="\n") as f:
                json.dump({"asOf": AS_OF, "runs": results}, f, indent=1)
    print(report(results))
