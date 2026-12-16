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
    result = subprocess.run(
        ["node", os.path.join(HERE, "ui_harness.js"), PAGE],
        input=json.dumps(request),
        capture_output=True,
        encoding="utf-8",
    )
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

    def test_the_line_under_the_verdict_opens_with_the_last_day_and_names_the_placed_orders(self):
        top = page(plan([EXPEDITE_TODAY]))["texts"]["topline"]
        self.assertTrue(top.startswith("Decide by Sun 13 Dec: about 10 fewer late orders"), top)
        # 9.79 orders at 400 each, 979 of it in orders customers have placed.
        self.assertIn("about $3,900 of orders kept on time, $979 of it in orders customers have placed", top)
        self.assertTrue(top.endswith("After that day it avoids less than one late order on average."), top)
        self.assertNotIn("Decided after", top)

    def test_without_planned_demand_the_line_does_not_split_the_money(self):
        top = page(plan([EXPEDITE_TODAY], demand="firm"))["texts"]["topline"]
        self.assertIn("(about $3,900 of orders kept on time)", top)
        self.assertNotIn("customers have placed", top)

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


OVERVIEW = {
    "asOf": "2026-12-11",
    "suppliers": {"onTimeRate": 61.4, "overdueOpenShipments": 7, "lowestOnTime": {"name": "Prairie Crunch Snacks", "onTimeRate": 58.0}},
    "stock": {"expired": {"shareOfUnits": 3.1, "units": 12000}, "expiringSoon": {"shareOfUnits": 2.2, "units": 8100}, "minShelfLifeDays": 21},
    "salesOrders": {"late": 96, "lateShareOfOpenOrders": 36.5, "lateValue": 184250.4, "currency": "USD"},
    "humidity": {"feedStatus": "ok", "outdoorHumidity": 89.7, "threshold": 75, "warehouseEquivalentHumidity": 30.2, "activeEpisodes": [{}]},
    "links": {"dashboard": "/csp/sc/_DeepSee.UserPortal.DashboardViewer.zen?DASHBOARD=DecisionClock/Warehouse.dashboard"},
}
ZONES = {"threshold": 75, "dataset": {"seed": 20261211}, "zones": [
    {"name": "Receiving dock", "status": "inspect", "humidity": 99.0, "temperature": 9.6, "hoursAboveThreshold": 5, "exposedLots": 8, "exposedUnits": 12506, "items": ["PART012", "PART015"]},
    {"name": "Ambient racking", "status": "ok", "humidity": 48.0, "temperature": 18.0, "hoursAboveThreshold": 0, "exposedLots": 0, "exposedUnits": 0, "items": ["PART004"]},
    {"name": "Mezzanine", "status": "sensor_fault", "humidity": None, "temperature": None, "hoursAboveThreshold": 0, "exposedLots": 0, "exposedUnits": 0, "items": []}]}
ITEMS = {"items": [{"itemId": "PART004", "name": "Sea Salt Crackers"}, {"itemId": "PART012", "name": "Dried Cranberries"}, {"itemId": "PART015", "name": "Roasted Almonds"}]}


def pipelines(**weather):
    row = {"pipeline": "weather", "runs": 14, "failedRuns": 1, "lastSuccess": "2026-12-11 19:02:11", "state": "healthy", "consecutiveFailures": 0,
           "lastError": None, "minutesSinceLastRun": 3, "expectedIntervalMinutes": 60}
    return {"pipelines": [dict(row, **weather)]}


NEXT_LOT = {
    "itemId": "PART004", "itemName": "Sea Salt Crackers", "policy": "A lot can ship only if it expires more than 21 days after the ship date.",
    "nextLot": {"lotId": "7c6c1fec-aaaa-4bbb-8ccc-ddddeeeeffff", "expirationDate": "2027-01-04", "availableQuantity": 40, "daysRemaining": 24},
    "requestedQuantity": 5, "unfilledQuantity": 0, "eligibleLots": 3, "eligibleQuantity": 400,
    "pickPlan": [{"lotId": "7c6c1fec-aaaa-4bbb-8ccc-ddddeeeeffff", "expirationDate": "2027-01-04", "daysRemaining": 24, "quantity": 5}],
    "excludedSummary": {"expired": {"lots": 2, "quantity": 30}, "expires_too_soon": {"lots": 1, "quantity": 12}, "unknown_expiry": {"lots": 1, "quantity": 4},
                        "no_stock": {"lots": 1, "quantity": 0}, "blocked": {"lots": 1, "quantity": 9}, "under_review": {"lots": 1, "quantity": 2}},
    "dataWarnings": ["No reservation data in inventory: availability is the on-hand quantity."],
}

# What no screen should show a person: an internal code, a raw identifier or a machine date.
RAW = {
    "a full record id": r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
    "a code with underscores": r"\b[a-z]+(_[a-z]+)+\b",
    "a machine date": r"\b20\d\d-\d\d-\d\d\b",
    "a missing value": r"\b(undefined|null|NaN)\b",
    "a status number of the server": r"ERROR #\d+",
    "a plural left open": r"\w\(s\)",
    "an item or supplier code": r"\b(PART|SUP|ZONE|LOC|KIT)-?\d*[A-Z]*-?\d+\b",
    "a currency code after a number": r"\d (USD|EUR)\b",
}


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class NothingRawOnTheScreens(unittest.TestCase):
    def assertReadable(self, text, where=""):
        import re
        for what, pattern in RAW.items():
            found = re.search(pattern, text)
            self.assertIsNone(found, "%s%s: %r in ...%s..." % (where and where + ": ", what, found and found.group(0), found and text[max(0, found.start() - 80):found.end() + 80]))

    def full(self, plan_, **more):
        request = dict(overview=OVERVIEW, zones=ZONES, items=ITEMS, pipelines=pipelines(), nextLot=NEXT_LOT, assistant={"available": True, "mock": True, "provider": "mock", "model": "fixed-rules"},
                       open=[0, 1, 2, {"inspect": 0}], tour=True)
        request.update(more)
        return page(plan_, **request)

    def test_every_screen_reads_as_words(self):
        late = decision(group="can_wait", gain=0.4, decide_by="2026-12-16", helps_from="2026-12-13", gaps=["2026-12-14"])
        waiting = decision("combined")
        waiting["issueStatus"] = "in_progress"
        the_plan = plan([EXPEDITE_TODAY, waiting, late] + SHUT)
        the_plan["assumptions"] = [__import__("sys").modules[__name__].planner_assumptions()]
        news = {"id": 342, "arrivalOverrides": [{"shipmentId": SHIPMENT, "supplier": "SUP-003", "supplierName": "Prairie Crunch Snacks", "committed": "2026-12-14", "arrival": "2026-12-16"}],
                "change": {"expectedLate": {"before": 396.8, "after": 399.1, "change": 2.3}, "expectedLateValue": {"before": 160000.0, "after": 161200.0, "change": 1200.0}, "decisions": []}}
        result = self.full(the_plan, news=news)
        for texts in [result["texts"], result["nextLot"]] + result["details"]:
            for name, text in texts.items():
                # The item picker lists each name with its code beside it: a person may type either.
                if name != "f-items":
                    self.assertReadable(text, name)
        self.assertReadable(result["news"], "news")
        self.assertReadable("\n".join(result["tour"]), "tour")

    def test_an_issue_state_is_a_word_not_a_code(self):
        waiting = decision()
        waiting["issueStatus"] = "in_progress"
        self.assertIn("SCO issue in progress", page(plan([waiting]))["texts"]["clock"])

    def test_the_shipment_note_names_things_and_keeps_a_short_reference(self):
        said = page(plan([EXPEDITE_TODAY]), open=[0])["details"][0]["d-ship"]
        self.assertIn("Shipment deb80f67 from Prairie Crunch Snacks carries 1,200 × Sea Salt Crackers and 300 × Cocoa Mix", said)

    def test_counts_of_one_are_singular_and_another_year_is_named(self):
        result = self.full(plan([EXPEDITE_TODAY]), open=[0])
        self.assertIn("1 order becomes noticeably less likely to be late", result["details"][0]["d-why"])
        self.assertIn("the lot that expires Mon 4 Jan 2027", result["nextLot"]["f-out"])
        self.assertIn("Decide by Sun 13 Dec,", result["texts"]["clock"])

    def test_storage_zones_list_items_by_name_and_states_in_words(self):
        said = self.full(plan([EXPEDITE_TODAY]))["texts"]["zones"]
        self.assertIn("12,506 units of Dried Cranberries, Roasted Almonds", said)
        self.assertIn("Sensor fault", said)

    def test_money_on_the_warehouse_page_is_written_as_money(self):
        said = self.full(plan([EXPEDITE_TODAY]))["texts"]["tiles"]
        self.assertIn("worth $184,250", said)

    def test_the_weather_feed_line_gives_a_time_a_person_reads_and_a_plain_reason(self):
        self.assertIn("last success 11 Dec, 19:02 UTC", self.full(plan([EXPEDITE_TODAY]))["texts"]["feed"])
        failing = self.full(plan([EXPEDITE_TODAY]), pipelines=pipelines(state="down", consecutiveFailures=3, lastError="ERROR #5001: Weather feed weather-mock answered HTTP 404"))["texts"]["feed"]
        self.assertIn("the last 3 polls failed (Weather feed weather-mock answered HTTP 404)", failing)
        quiet = dict(OVERVIEW, humidity=dict(OVERVIEW["humidity"], outdoorHumidity=None, feedStatus="stale"))
        self.assertIn("The weather feed has gone quiet", self.full(plan([EXPEDITE_TODAY]), overview=quiet)["texts"]["tiles"])
        for status, words in (("unavailable", "no readings yet"), ("down", "is down"), ("failing", "is failing"), ("something_new", "something new")):
            none = dict(OVERVIEW, humidity=dict(OVERVIEW["humidity"], outdoorHumidity=None, feedStatus=status))
            self.assertIn(words, self.full(plan([EXPEDITE_TODAY]), overview=none)["texts"]["tiles"], status)

    def test_lots_left_out_of_a_pick_are_described_in_words(self):
        said = self.full(plan([EXPEDITE_TODAY]))["nextLot"]["f-out"]
        for words in ("2 expired (30 units)", "1 too close to expiry (12 units)", "1 with no expiry date (4 units)", "1 with nothing on hand", "1 blocked (9 units)", "1 under review (2 units)"):
            self.assertIn(words, said, words)

    def test_the_stand_in_reader_is_named_without_its_code(self):
        said = self.full(plan([EXPEDITE_TODAY]))["texts"]["news-reader"]
        self.assertEqual(said, "Read by a stand-in with fixed rules, not by a real model.")
        real = self.full(plan([EXPEDITE_TODAY]), assistant={"available": True, "mock": False, "provider": "anthropic", "model": "claude-sonnet-5-5"})["texts"]["news-reader"]
        self.assertIn("Read by claude-sonnet-5-5 (Anthropic).", real)


def planner_assumptions():
    """One assumption sentence the real planner writes, with its plurals."""
    import sys
    sys.path.insert(0, os.path.join(HERE, "..", "..", "python"))
    from decisionclock import decisions
    return " ".join(decisions.assumption_lines(2, 1, 14, 2, 3))


class PlannerSentences(unittest.TestCase):
    def test_days_are_counted_in_words_a_person_writes(self):
        import sys
        sys.path.insert(0, os.path.join(HERE, "..", "..", "python"))
        from decisionclock import decisions
        two = " ".join(decisions.assumption_lines(2, 1, 14, 2, 3))
        self.assertIn("forward by 2 days and cannot land sooner than 1 day after the decision", two)
        self.assertIn("within 2 days of the snapshot", two)
        one = " ".join(decisions.assumption_lines(1, 2, 14, 1, 1))
        self.assertIn("forward by 1 day and cannot land sooner than 2 days after", one)
        self.assertIn("within 1 day of the snapshot", one)
        self.assertIn("at most 1 shipment is offered", one)
        self.assertNotIn("(s)", two + one)


if __name__ == "__main__":
    unittest.main()
