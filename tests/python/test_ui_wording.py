"""What the interface says, checked on the words themselves.

The page script is run outside a browser (ui_harness.js) on small hand-made plans, and the
sentences it produces are read back. Three things are held to:

- an action below the threshold is said to avoid less than the threshold, never to have
  stopped helping: a gain of 0.3 of an order is small, not nothing;
- a verdict speaks only for the actions that were evaluated;
- nothing a person reads is an internal code, a raw identifier or a machine timestamp.
"""
import copy
import json
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(HERE, "..", "..", "ui", "index.html")

SHIPMENT = "deb80f67-1c2d-4e3f-9a4b-5c6d7e8f9a0b"
ORDER = "0a1b2c3d-1111-4222-8333-444455556666"


def decision(kind="expedite", group="decide_today", gain=9.79, decide_by="2026-12-13", helps_from="2026-12-11", gaps=(), shipment=SHIPMENT, supplier="Prairie Crunch Snacks"):
    row = {
        "type": kind, "group": group, "helpsFrom": helps_from if group != "no_longer_helps" else None,
        "decideBy": decide_by if group != "no_longer_helps" else None, "gapDays": list(gaps), "helpsToday": helps_from == "2026-12-11",
        "expectedLateAvoidedIfDecidedToday": gain, "expectedLateWithAction": 387.0, "lateValueAvoidedIfDecidedToday": gain * 400,
        "lateValueAvoidedPlacedOrders": gain * 100, "expectedLateValueWithAction": 150000.0, "expectedLateAvoidedOnShownDay": gain,
        "ordersHelpedTotal": 1, "ordersHurtTotal": 0,
        "ordersHelped": [{"orderId": ORDER, "customer": "Northwind Gifts", "due": "2026-12-15", "kits": [{"product": "Holiday Snack Box", "quantity": 4}], "lateProbabilityBefore": 0.8, "lateProbabilityAfter": 0.3}],
        "ordersHurt": [],
        "difficulty": {"label": "clear" if group != "no_longer_helps" else "none", "reasons": ["time_pressure", "cost_unknown"] if group == "decide_today" else [], "helpShare": 0.9, "hurtShare": 0.0, "breakEvenCost": 3900.0},
    }
    if kind in ("expedite", "combined"):
        row["shipment"] = {"shipmentId": shipment, "supplier": "SUP-003", "supplierName": supplier, "committedArrival": "2026-12-14",
                           "items": [{"item": "PART004", "name": "Sea Salt Crackers", "quantity": 1200}, {"item": "PART007", "name": "Cocoa Mix", "quantity": 300}],
                           "expediteDays": 2, "minLeadDays": 1, "supplierHistory": {"lateShare": 0.42, "sampleSize": 263, "basis": "own"}}
    if kind in ("reallocate", "combined"):
        row["orderPolicy"] = "smallest_first"
    if group == "decide_today":
        row.update(issueId="DC|%s|%s" % (kind, shipment), issueStatus="open")
    return row


def plan(decisions, threshold=1, demand="plan"):
    return {
        "id": 341, "seconds": 21.3, "seed": 20261211, "asOf": "2026-12-11", "horizon": "2026-12-25", "threshold": threshold, "currency": "USD",
        "params": {"iterations": 200}, "names": {"products": {"KIT-01": "Holiday Snack Box"}},
        "baseline": {"iterations": 200, "expectedLate": 396.8, "ordersInScope": 900, "alreadyLateAtSnapshot": 82, "p90Late": 410, "maxLate": 431,
                     "expectedLateValue": 160000.0, "placedOrdersInScope": 263, "expectedLatePlacedOrders": 146.2, "alreadyLatePlacedOrders": 82},
        "snapshot": {"demand": demand, "planOrders": 637 if demand == "plan" else 0, "placedOrders": 263, "inboundShipments": 41, "lots": 500, "hash": "3f9a1c0e77b2"},
        "decisions": decisions, "decisionsInEffect": [], "beforeDecisions": None,
        "inspections": [{"type": "inspect", "zoneId": "ZONE-DOCK", "zoneName": "Receiving dock", "zoneStatus": "inspect", "hoursAboveThreshold": 5, "peakHumidity": 99.0,
                         "itemId": "PART012", "itemName": "Dried Cranberries", "lots": 3, "units": 4200, "lotIds": ["a"], "firstPickDay": "2026-12-12",
                         "pickedInShare": 0.95, "group": "decide_today", "ordersSupplied": 31.2, "valueSupplied": 12850.0, "unitsPicked": 2900}],
        "notHelpedByAnyAction": [
            {"orderId": ORDER, "customer": "Northwind Gifts", "due": "2026-12-09", "kits": [{"product": "Holiday Snack Box", "quantity": 4}], "lateProbability": 1.0, "alreadyPastDue": True},
            {"orderId": "PLAN|KIT-01|2026-12-18|3", "due": "2026-12-18", "lateProbability": 0.7, "alreadyPastDue": False, "planned": True}],
        "openShipments": [{"shipmentId": SHIPMENT, "supplier": "SUP-003", "supplierName": "Prairie Crunch Snacks", "committed": "2026-12-14"}],
        "assumptions": ["Only materials limit shipping; labour and dock capacity are not modelled."], "warnings": [],
    }


EXPEDITE_TODAY = decision()
SHUT = [decision(group="no_longer_helps", gain=0.29), decision(group="no_longer_helps", gain=0.6, shipment="11111111-2222-4333-8444-555555555555", supplier="Harbor Mills"),
        decision("reallocate", group="no_longer_helps", gain=0.1), decision("combined", group="no_longer_helps", gain=0.4)]


def page(plan_, **more):
    """What the page says for a plan: {"texts": {id: text}, "details": [...], ...}."""
    request = dict({"plan": plan_}, **more)
    result = subprocess.run(["node", os.path.join(HERE, "ui_harness.js"), PAGE], input=json.dumps(request), capture_output=True, text=True)
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    return json.loads(result.stdout)


def everything(result):
    """Every sentence of a harness result in one string."""
    parts = list(result["texts"].values())
    for detail in result["details"]:
        parts += detail.values()
    for name in ("nextLot",):
        parts += (result.get(name) or {}).values()
    parts += [result.get("news") or ""] + (result.get("tour") or [])
    return "\n".join(parts)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class BelowTheThresholdIsNotZero(unittest.TestCase):
    """docs/EVIDENCE_CASE.md: after the last day the same action still avoids 0.29 late orders."""

    def test_the_headline_says_what_happens_after_the_last_day(self):
        said = page(plan([EXPEDITE_TODAY]))["texts"]
        self.assertIn("Sun 13 Dec", said["topline"])
        self.assertIn("less than one late order on average", said["topline"])
        self.assertNotIn("no longer helps", said["topline"])

    def test_the_wording_follows_the_threshold_of_the_plan(self):
        result = page(plan([EXPEDITE_TODAY] + SHUT, threshold=0.5), open=[0, 1], tour=True)
        text = everything(result)
        self.assertIn("less than 0.5 late orders on average", result["texts"]["topline"])
        self.assertNotIn("one late order", text)
        self.assertNotIn("a whole order", text)
        self.assertIn("at least 0.5 late orders on average", result["texts"]["assumptions"])

    def test_nothing_on_the_page_calls_a_small_gain_no_gain(self):
        late = decision(group="can_wait", gain=0.4, decide_by="2026-12-16", helps_from="2026-12-13", gaps=["2026-12-14"])
        news = {"id": 342, "arrivalOverrides": [{"shipmentId": SHIPMENT, "supplier": "SUP-003", "supplierName": "Prairie Crunch Snacks", "committed": "2026-12-14", "arrival": "2026-12-16"}],
                "change": {"expectedLate": {"before": 396.8, "after": 399.1, "change": 2.3}, "expectedLateValue": None,
                           "decisions": [dict(copy.deepcopy(EXPEDITE_TODAY), before={"group": "decide_today", "decideBy": "2026-12-13"}, after={"group": "no_longer_helps", "decideBy": None})]}}
        result = page(plan([EXPEDITE_TODAY, late] + SHUT), open=[0, 1, 2, 4, 5], tour=True, news=news)
        text = everything(result)
        for phrase in ("no longer help", "no longer save", "whole order", "does not help", "stops on", "it does not."):
            self.assertNotIn(phrase, text, phrase)
        self.assertIn("less than one late order", result["news"])
        with open(PAGE, encoding="utf-8") as f:
            source = f.read()
        for phrase in ("no longer helps\"", "no longer saves", "whole order"):
            self.assertNotIn(phrase, source, phrase)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class TheVerdictSpeaksForTheEvaluatedActionsOnly(unittest.TestCase):
    """The planner tries a shortlist with a minimum gain; it proves nothing about other actions."""

    def test_an_empty_calendar_names_what_was_evaluated_and_the_threshold(self):
        said = page(plan(SHUT))["texts"]
        self.assertEqual(said["headline"], "None of the 4 actions evaluated avoids at least one late order on average.")
        for name in ("Prairie Crunch Snacks", "Harbor Mills", "smallest waiting orders first", "both together"):
            self.assertIn(name, said["topline"], name)
        self.assertIn("not evaluated", said["topline"])
        self.assertIn("at least 0.5 late orders", page(plan(SHUT, threshold=0.5))["texts"]["headline"])

    def test_one_or_no_evaluated_action(self):
        self.assertEqual(page(plan(SHUT[2:3]))["texts"]["headline"], "The one action evaluated avoids less than one late order on average.")
        said = page(plan([]))["texts"]
        self.assertEqual(said["headline"], "No candidate action was found to evaluate.")
        self.assertNotIn("topline", said)

    def test_open_windows_are_not_a_claim_about_every_action(self):
        said = page(plan([decision(group="can_wait", decide_by="2026-12-18")] + SHUT[2:3]))["texts"]
        self.assertIn("Nothing to decide today", said["headline"])
        self.assertIn("Evaluated:", said["topline"])

    def test_the_customers_page_does_not_call_lateness_inevitable(self):
        result = page(plan([EXPEDITE_TODAY] + SHUT), tour=True)
        said = result["texts"]["nothelped"]
        self.assertIn("1 placed order is more likely than not to ship late", said)
        self.assertIn("none of the 5 evaluated actions", said)
        self.assertIn("already past its ship date", said)
        text = everything(result)
        for phrase in ("whatever is chosen", "will be late", "would save an order", "Nothing you can decide"):
            self.assertNotIn(phrase, text, phrase)
        with open(PAGE, encoding="utf-8") as f:
            source = f.read()
        for phrase in ("whatever is chosen", "will be late", "Nothing you can decide"):
            self.assertNotIn(phrase, source, phrase)

    def test_with_no_placed_order_beyond_the_actions_the_page_says_so_without_a_promise(self):
        only_planned = plan([EXPEDITE_TODAY])
        only_planned["notHelpedByAnyAction"] = only_planned["notHelpedByAnyAction"][1:]
        said = page(only_planned)["texts"]["nothelped"]
        self.assertIn("likely to ship on time or helped by an evaluated action", said)


if __name__ == "__main__":
    unittest.main()
