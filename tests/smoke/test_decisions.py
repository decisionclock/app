"""Decision plan through the REST API, checked against a run from the CSV files.

Two kinds of check: the REST route and the CSV route must agree (same planner, different
data path), and the planner's windows on the contest data must equal a full search over
every decision day that calls the simulator directly (tests/python/test_clock_bruteforce.py).
"""
import csv
import os
import sys
import threading
import time
import unittest
from collections import defaultdict
from datetime import date
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path[:0] = [HERE, os.path.join(ROOT, "python"), os.path.join(ROOT, "tools"), os.path.join(ROOT, "tests", "python")]
import csv_snapshot  # noqa: E402
from decisionclock import decisions, montecarlo  # noqa: E402
from decisionclock.twin import Twin  # noqa: E402
from test_sco_api import api  # noqa: E402
from test_clock_bruteforce import helpful_days, last_helpful_day  # noqa: E402

DATA = os.path.join(ROOT, "data", "contest")
AS_OF = "2026-12-11"


def contest(demand):
    """The twin and the delay model built from the contest CSV files."""
    history = defaultdict(list)
    with open(os.path.join(DATA, "supplyShipments.csv"), newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["DeliveryDate"] and r["DeliveryDate"][:10] < AS_OF:
                history[r["SupplierId"]].append((date.fromisoformat(r["DeliveryDate"][:10]) - date.fromisoformat(r["CommittedDeliveryDate"][:10])).days)
    return Twin(csv_snapshot.build(DATA, demand=demand)), montecarlo.DelayModel(history)


def expected(demand, iterations, seed):
    twin, model = contest(demand)
    return decisions.plan(twin, model, iterations=iterations, seed=seed)


class Simulations(unittest.TestCase):
    def test_firm_demand_matches_the_csv_route(self):
        status, body = api("simulations", "POST", {"iterations": 50, "seed": 7, "pin": False})
        self.assertEqual(status, 201)
        want = expected("firm", 50, 7)
        self.assertEqual(body["baseline"], want["baseline"])
        self.assertEqual([(d["type"], d["group"], d["decideBy"], d["expectedLateAvoidedIfDecidedToday"]) for d in body["decisions"]],
                         [(d["type"], d["group"], d["decideBy"], d["expectedLateAvoidedIfDecidedToday"]) for d in want["decisions"]])
        self.assertEqual(body["snapshot"]["placedOrders"], 504)
        self.assertEqual(body["snapshot"]["planOrders"], 0)
        self.assertEqual(body["asOf"], AS_OF)

    def test_a_second_simulation_at_the_same_time_is_refused_as_busy(self):
        answers = []
        threads = [threading.Thread(target=lambda: answers.append(api("simulations", "POST", {"iterations": 100, "seed": 7, "pin": False}))) for _ in range(2)]
        for thread in threads:
            thread.start()
            time.sleep(0.5)
        for thread in threads:
            thread.join()
        self.assertEqual(sorted(status for status, _ in answers), [201, 409])
        refusal = next(body for status, body in answers if status == 409)
        self.assertEqual(refusal["error"]["code"], "simulation_busy")
        # Stored results stay readable, and the planner is free again afterwards.
        self.assertEqual(api("decisions?demand=firm")[0], 200)
        self.assertEqual(api("simulations", "POST", {"iterations": 20, "seed": 7, "pin": False})[0], 201)

    def test_plan_demand_matches_the_csv_route(self):
        status, body = api("simulations", "POST", {"iterations": 20, "seed": 7, "demand": "plan", "pin": False})
        self.assertEqual(status, 201)
        want = expected("plan", 20, 7)
        self.assertEqual(body["baseline"], want["baseline"])
        self.assertEqual([(d["type"], d["decideBy"]) for d in body["decisions"]], [(d["type"], d["decideBy"]) for d in want["decisions"]])
        self.assertGreater(body["snapshot"]["planOrders"], 0)
        self.assertIn("planned demand", body["assumptions"][0])

    def test_money_on_the_contest_data_equals_a_sum_over_the_csv_prices(self):
        # Independent of the planner: order values straight from the CSV files, late orders
        # straight from the simulator.
        with open(os.path.join(DATA, "salesOrders.csv"), newline="", encoding="utf-8-sig") as f:
            value = {r["ID"]: float(r["OrderValue"]) for r in csv.DictReader(f)}
        with open(os.path.join(DATA, "salesOrderLines.csv"), newline="", encoding="utf-8-sig") as f:
            price = {r["ProductId"]: float(r["Value"]) / float(r["Quantity"]) for r in csv.DictReader(f)}
        twin, model = contest("plan")
        kits = {o["id"]: o["units"] for o in twin.orders}

        def worth(order_id):
            return price[order_id.split("|")[1]] * kits[order_id] if order_id.startswith("PLAN|") else value[order_id]

        def late_value(action=None):
            sets = montecarlo.evaluate(twin, montecarlo.scenarios(twin, model, 40, 20261211), action)["lateOrders"]
            return sum(worth(o) for late in sets for o in late) / len(sets)

        status, body = api("simulations", "POST", {"iterations": 40, "demand": "plan", "pin": False})
        self.assertEqual(status, 201)
        self.assertEqual(body["currency"], "USD")
        self.assertAlmostEqual(body["baseline"]["expectedLateValue"], late_value(), places=1)
        self.assertGreater(body["baseline"]["expectedLateValue"], body["baseline"]["expectedLateValuePlacedOrders"])
        # Placed orders counted apart from planned demand, straight from the simulator.
        sets = montecarlo.evaluate(twin, montecarlo.scenarios(twin, model, 40, 20261211))["lateOrders"]
        self.assertAlmostEqual(body["baseline"]["expectedLatePlacedOrders"], sum(1 for late in sets for o in late if not o.startswith("PLAN|")) / len(sets), places=1)
        self.assertEqual(body["baseline"]["placedOrdersInScope"], sum(1 for o in twin.orders if not o["id"].startswith("PLAN|") and o["due"] <= twin.horizon))
        self.assertEqual(body["baseline"]["placedOrdersInScope"] + body["snapshot"]["planOrders"], body["baseline"]["ordersInScope"])
        for d in body["decisions"]:
            action = {"decideOn": twin.as_of}
            if "shipment" in d:
                action.update(expedite={d["shipment"]["shipmentId"]: d["shipment"]["expediteDays"]}, minLeadDays=d["shipment"]["minLeadDays"])
            if "orderPolicy" in d:
                action["orderPolicy"] = d["orderPolicy"]
            self.assertAlmostEqual(d["expectedLateValueWithAction"], late_value(action), places=1, msg=d["type"])
            self.assertAlmostEqual(d["lateValueAvoidedIfDecidedToday"], late_value() - late_value(action), places=1, msg=d["type"])

    def test_stock_in_a_humid_zone_is_tied_to_its_first_pick(self):
        # The zones come from the zone API, the first pick straight from the simulator.
        _, zones = api("humidity/zones")
        exposed = {(z["zoneId"], lot["itemId"]): [l["lotId"] for l in z["lotsToInspect"] if l["itemId"] == lot["itemId"]]
                   for z in zones["zones"] for lot in z["lotsToInspect"]}
        self.assertTrue(exposed)
        status, body = api("simulations", "POST", {"iterations": 20, "demand": "plan", "pin": False})
        self.assertEqual(status, 201)
        twin, model = contest("plan")
        runs = [twin.run(arrivals, detail=True)["picks"] for arrivals in montecarlo.scenarios(twin, model, 20, 20261211)]
        rows = {(r["zoneId"], r["itemId"]): r for r in body["inspections"]}
        for key, lots in exposed.items():
            days = [pick["day"] for picks in runs for pick in picks if pick["lot"] in lots]
            if not days:
                self.assertNotIn(key, rows)
                continue
            self.assertEqual(rows[key]["firstPickDay"], min(days), key)
            self.assertEqual(rows[key]["lots"], len(lots))
            self.assertNotEqual(rows[key]["itemName"], "")
        self.assertEqual(sorted(rows), sorted(k for k, lots in exposed.items() if any(p["lot"] in lots for picks in runs for p in picks)))

    def test_windows_on_the_contest_data_equal_a_full_search_over_every_day(self):
        for demand in ("plan", "firm"):
            _, body = api("simulations", "POST", {"iterations": 20, "seed": 7, "demand": demand, "pin": False})
            twin, model = contest(demand)
            scenario_list = montecarlo.scenarios(twin, model, 20, 7)
            self.assertTrue(body["decisions"], demand)
            for decision in body["decisions"]:
                search = {"threshold": body["threshold"]}
                if "shipment" in decision:
                    search.update(shipment=decision["shipment"]["shipmentId"], days=decision["shipment"]["expediteDays"], lead=decision["shipment"]["minLeadDays"])
                if "orderPolicy" in decision:
                    search["policy"] = decision["orderPolicy"]
                first, last = last_helpful_day(twin, scenario_list, **search)
                self.assertEqual((decision["helpsFrom"], decision["decideBy"]), (first and date.fromordinal(first).isoformat(), last and date.fromordinal(last).isoformat()), (demand, decision["type"]))
                # Every day drawn as open is a day the full search found helpful; the rest of the window is a gap.
                helpful = helpful_days(twin, scenario_list, **search)
                self.assertEqual(decision["helpfulDays"], [date.fromordinal(day).isoformat() for day in helpful], (demand, decision["type"]))
                self.assertEqual(decision["gapDays"], [date.fromordinal(day).isoformat() for day in range(first or 0, (last or -1) + 1) if day not in helpful], (demand, decision["type"]))
                self.assertEqual(decision["helpsToday"], first == twin.as_of, (demand, decision["type"]))
                self.assertIn(decision["difficulty"]["label"], ("clear", "close_call", "trade_off", "none"))

    def test_no_order_an_open_action_helps_is_listed_as_not_helped(self):
        _, body = api("simulations", "POST", {"iterations": 20, "seed": 7, "demand": "plan", "pin": False})
        twin, model = contest("plan")
        scenario_list = montecarlo.scenarios(twin, model, 20, 7)

        def late_share(moved=None, policy="due_date", policy_from=None):
            counts = defaultdict(int)
            for arrivals in scenario_list:
                arrivals = dict(arrivals, **{sid: move(arrivals[sid]) for sid, move in (moved or {}).items()})
                for order_id in twin.run(arrivals, policy, policy_from)["lateOrders"]:
                    counts[order_id] += 1
            return {order_id: count / len(scenario_list) for order_id, count in counts.items()}

        before = late_share()
        helped = set()
        for decision in body["decisions"]:
            if decision["group"] == "no_longer_helps":
                continue
            self.assertEqual(decision["ordersShownForDecisionOn"], AS_OF)
            moved = None
            if "shipment" in decision:
                days, lead = decision["shipment"]["expediteDays"], decision["shipment"]["minLeadDays"]
                moved = {decision["shipment"]["shipmentId"]: lambda a: min(a, max(a - days, twin.as_of + lead))}
            after = late_share(moved, decision.get("orderPolicy", "due_date"), twin.as_of if "orderPolicy" in decision else None)
            gained = {o for o in before if before[o] - after.get(o, 0.0) >= 0.1 - 1e-9}
            self.assertEqual(decision["ordersHelpedTotal"], len(gained), decision["type"])
            self.assertGreater(decision["ordersHelpedTotal"], len(decision["ordersHelped"]) - 1)
            helped |= gained
        self.assertGreater(len(helped), 20)  # more than one action lists
        listed = {o["orderId"] for o in body["notHelpedByAnyAction"]}
        self.assertFalse(listed & helped)
        self.assertEqual(listed, {o for o, share in before.items() if share >= 0.5} - helped)

    def test_same_seed_same_result_and_hash(self):
        _, one = api("simulations", "POST", {"iterations": 20, "seed": 3, "pin": False})
        _, two = api("simulations", "POST", {"iterations": 20, "seed": 3, "pin": False})
        self.assertNotEqual(one["id"], two["id"])
        self.assertEqual(one["snapshot"]["hash"], two["snapshot"]["hash"])
        self.assertEqual((one["baseline"], one["decisions"]), (two["baseline"], two["decisions"]))

    def test_result_can_be_read_back(self):
        _, created = api("simulations", "POST", {"iterations": 10, "pin": False})
        status, body = api("results/%s" % created["id"])
        self.assertEqual(status, 200)
        self.assertEqual(body["baseline"], created["baseline"])
        self.assertEqual(body["params"]["iterations"], 10)
        self.assertEqual(api("results/999999")[0], 404)

    def test_decisions_returns_the_latest_pinned_plan_and_ignores_trial_runs(self):
        _, pinned = api("simulations", "POST", {})
        _, trial = api("simulations", "POST", {"iterations": 10, "pin": False})
        status, body = api("decisions")
        self.assertEqual(status, 200)
        self.assertEqual(body["id"], pinned["id"])
        self.assertNotIn("issues", trial)
        self.assertEqual(api("decisions?demand=wishes")[0], 400)

    def test_bad_input_is_rejected(self):
        for body, code in (({"iterations": 5}, "invalid_iterations"), ({"horizon": "soon"}, "invalid_horizon"),
                           ({"demand": "wishes"}, "invalid_demand"), ({"minLeadDays": -1}, "invalid_minleaddays"), ({"pin": "no"}, "invalid_pin")):
            status, answer = api("simulations", "POST", body)
            self.assertEqual((status, answer["error"]["code"]), (400, code), body)

    def test_every_decide_today_row_has_a_native_issue(self):
        _, body = api("decisions?demand=plan")
        self.assertGreaterEqual(body["baseline"]["iterations"], 100)
        for decision in body["decisions"]:
            if decision["group"] == "decide_today":
                self.assertIn(decision.get("issueStatus"), ("open", "closed"), decision["type"])


class SupplierNews(unittest.TestCase):
    """A trial run with a new arrival day for one shipment: POST /simulations with arrivalOverrides."""

    def news(self):
        """The first expedite candidate of the plan, said to arrive three days after its promise."""
        twin, model = contest("plan")
        plain = decisions.plan(twin, model, iterations=20, seed=7)
        sid = next(d["shipment"]["shipmentId"] for d in plain["decisions"] if d["type"] == "expedite")
        return twin, model, plain, sid, twin.inbound[sid]["committed"] + 3

    def test_the_trial_run_equals_the_csv_route_with_the_same_news(self):
        twin, model, plain, sid, late = self.news()
        status, body = api("simulations", "POST", {"iterations": 20, "seed": 7, "demand": "plan", "pin": False, "arrivalOverrides": {sid: date.fromordinal(late).isoformat()}})
        self.assertEqual(status, 201, body)
        want = decisions.plan(twin, model, iterations=20, seed=7, arrival_overrides={sid: late})
        self.assertEqual(body["baseline"], want["baseline"])
        self.assertEqual([(d["type"], d["group"], d["decideBy"]) for d in body["decisions"]], [(d["type"], d["group"], d["decideBy"]) for d in want["decisions"]])
        self.assertEqual([(row["shipmentId"], row["arrival"]) for row in body["arrivalOverrides"]], [(sid, date.fromordinal(late).isoformat())])
        # The change is against the same run without the news.
        change = decisions.compare(plain, want)
        self.assertEqual(body["change"]["expectedLate"], change["expectedLate"])
        self.assertEqual([(d["type"], d["before"] and d["before"]["decideBy"], d["after"] and d["after"]["decideBy"]) for d in body["change"]["decisions"]],
                         [(d["type"], d["before"] and d["before"]["decideBy"], d["after"] and d["after"]["decideBy"]) for d in change["decisions"]])
        # Not asserted: that a date after the promised one leaves more orders late. The plan
        # already allows for the supplier's usual delays, so a firm date can be better news.

    def test_news_changes_neither_the_plan_people_decide_on_nor_the_sco_issues(self):
        _, _, _, sid, late = self.news()
        _, before = api("decisions?demand=plan")
        api("simulations", "POST", {"iterations": 20, "seed": 7, "demand": "plan", "pin": False, "arrivalOverrides": {sid: date.fromordinal(late).isoformat()}})
        _, after = api("decisions?demand=plan")
        self.assertEqual(after["id"], before["id"])
        self.assertNotIn("arrivalOverrides", after)
        self.assertEqual([(d.get("issueId"), d.get("issueStatus")) for d in after["decisions"]], [(d.get("issueId"), d.get("issueStatus")) for d in before["decisions"]])

    def test_news_is_refused_outside_a_trial_run_and_for_a_shipment_that_is_not_open(self):
        _, _, _, sid, late = self.news()
        status, body = api("simulations", "POST", {"demand": "plan", "arrivalOverrides": {sid: date.fromordinal(late).isoformat()}})
        self.assertEqual((status, body["error"]["code"]), (400, "news_needs_trial_run"))
        status, body = api("simulations", "POST", {"pin": False, "arrivalOverrides": {"NO-SUCH-SHIPMENT": "2026-12-20"}})
        self.assertEqual((status, body["error"]["code"]), (400, "unknown_shipment"))
        status, body = api("simulations", "POST", {"pin": False, "arrivalOverrides": {sid: "2026-11-01"}})
        self.assertEqual((status, body["error"]["code"]), (400, "invalid_arrival"))

    def test_every_open_shipment_is_listed_for_the_form(self):
        # A fresh run: a plan stored by an earlier version of the code has no such list.
        _, body = api("simulations", "POST", {"iterations": 10, "demand": "plan", "pin": False})
        twin, _ = contest("plan")
        self.assertEqual(sorted(s["shipmentId"] for s in body["openShipments"]), sorted(twin.inbound))


class Assistant(unittest.TestCase):
    """The optional model. Off by default; with a provider set in .env these still hold."""

    def test_the_settings_say_whether_a_model_is_set_up_and_never_show_a_key(self):
        status, body = api("assistant")
        self.assertEqual(status, 200)
        self.assertEqual(sorted(body), ["available", "mock", "model", "provider", "reason"])
        self.assertIsInstance(body["available"], bool)

    def test_a_message_is_read_or_the_form_stays_manual(self):
        _, settings = api("assistant")
        status, body = api("news", "POST", {"letter": "Season's greetings! Our office is closed on 25 December."})
        self.assertEqual(status, 200)
        self.assertEqual(body["available"], settings["available"])
        # No open shipment is named, so with or without a model nothing is found.
        self.assertEqual((body["found"], body["fields"]), (False, None))

    def test_a_request_to_a_supplier_is_drafted_from_the_plan_people_decide_on(self):
        _, plan = api("simulations", "POST", {"iterations": 20, "seed": 7, "demand": "plan", "pin": False})
        offer = next(d for d in plan["decisions"] if d["type"] == "expedite" and d["group"] != "no_longer_helps")
        shipment = offer["shipment"]
        status, draft = api("drafts", "POST", {"resultId": plan["id"], "kind": "supplier_expedite", "target": shipment["shipmentId"]})
        self.assertEqual(status, 200, draft)
        self.assertIn(draft["source"], ("template", "model"))
        self.assertIn(shipment["shipmentId"], draft["text"])
        # The date asked for is the promised one brought forward by the terms of the offer, in words.
        promised, decide_by = date.fromisoformat(shipment["committedArrival"]), date.fromisoformat(offer["decideBy"])
        wanted = max(promised.toordinal() - shipment["expediteDays"], date.fromisoformat(offer["ordersShownForDecisionOn"]).toordinal() + shipment["minLeadDays"])
        reply_by = min(decide_by, date.fromordinal(wanted - shipment["minLeadDays"]))
        self.assertEqual(draft["facts"]["replyBy"], "%d %s %d" % (reply_by.day, reply_by.strftime("%B"), reply_by.year))
        for day in (promised, date.fromordinal(wanted), reply_by):
            self.assertIn("%d %s %d" % (day.day, day.strftime("%B"), day.year), draft["text"])
        self.assertEqual(draft["facts"]["supplier"], shipment["supplierName"])

    def test_a_notice_to_a_customer_names_the_order_and_promises_no_date(self):
        _, plan = api("simulations", "POST", {"iterations": 20, "seed": 7, "pin": False})
        late = next((o for o in plan["notHelpedByAnyAction"] if not o.get("planned")), None)
        if late is None:
            self.skipTest("no placed order is beyond help in this run")
        status, draft = api("drafts", "POST", {"resultId": plan["id"], "kind": "customer_delay", "target": late["orderId"]})
        self.assertEqual(status, 200, draft)
        self.assertIn(late["orderId"], draft["text"])
        self.assertEqual(draft["facts"]["customer"], late["customer"])
        if draft["source"] == "template":
            self.assertIn("We do not have a firm new date yet", draft["text"])

    def test_a_draft_needs_a_result_a_kind_and_something_to_write_about(self):
        self.assertEqual(api("drafts", "POST", {"resultId": 1, "kind": "love_letter", "target": "x"})[1]["error"]["code"], "invalid_kind")
        self.assertEqual(api("drafts", "POST", {"resultId": 1, "kind": "customer_delay"})[1]["error"]["code"], "missing_target")
        status, body = api("drafts", "POST", {"resultId": 999999999, "kind": "customer_delay", "target": "x"})
        self.assertEqual((status, body["error"]["code"]), (404, "unknown_result"))
        _, plan = api("decisions?demand=plan")
        status, body = api("drafts", "POST", {"resultId": plan["id"], "kind": "supplier_expedite", "target": "NO-SUCH-SHIPMENT"})
        self.assertEqual((status, body["error"]["code"]), (404, "nothing_to_draft"))

    def test_a_missing_or_overlong_message_is_refused(self):
        self.assertEqual(api("news", "POST", {})[1]["error"]["code"], "missing_letter")
        self.assertEqual(api("news", "POST", {"letter": "x" * 4001})[1]["error"]["code"], "letter_too_long")


class ResolveIssue(unittest.TestCase):
    def test_unknown_issue_and_missing_note(self):
        self.assertEqual(api("issues/%s/resolve" % quote("DC|expedite|NOPE", safe=""), "POST", {"note": "done"})[0], 404)
        status, body = api("issues/%s/resolve" % quote("DC|expedite|NOPE", safe=""), "POST", {})
        self.assertEqual((status, body["error"]["code"]), (400, "missing_note"))
        status, body = api("issues/%s/resolve" % quote("DC|expedite|NOPE", safe=""), "POST", {"note": "done", "choice": "maybe"})
        self.assertEqual((status, body["error"]["code"]), (400, "invalid_choice"))

    def test_a_decision_is_not_recorded_against_a_simulation_that_does_not_offer_it(self):
        _, body = api("decisions?demand=plan")
        waiting = [d for d in body["decisions"] if d.get("issueStatus") == "open"]
        if not waiting:
            self.skipTest("no open decision on this stack")
        path = "issues/%s/resolve" % quote(waiting[0]["issueId"], safe="")
        status, error = api(path, "POST", {"note": "done", "choice": "accepted", "resultId": 999999999})
        self.assertEqual((status, error["error"]["code"]), (409, "not_in_result"))
        # Nothing was closed or recorded.
        _, after = api("decisions?demand=plan")
        same = next(d for d in after["decisions"] if d.get("issueId") == waiting[0]["issueId"])
        self.assertEqual((same["issueStatus"], same.get("issueChoice")), ("open", None))

    def test_a_run_reports_decisions_in_effect(self):
        status, body = api("decisions?demand=plan")
        self.assertEqual(status, 200)
        self.assertIsInstance(body["decisionsInEffect"], list)
        self.assertIn("accepted", body["params"])


class Ui(unittest.TestCase):
    def test_a_scoped_reset_of_nothing_leaves_the_recorded_decisions_as_they_are(self):
        # Never the unscoped reset in a smoke test: this stack may hold decisions a person
        # recorded, and it would forget them all. Forgetting itself is covered on test
        # records by tests/objectscript/DecisionIssuesTest.cls.
        def recorded():
            plan = api("decisions?demand=plan")[1]
            rows = [(d.get("issueId"), d.get("issueStatus"), d.get("issueChoice")) for d in plan["decisions"]]
            return rows, [(d.get("issueId"), d.get("note"), d.get("decidedAt")) for d in plan["decisionsInEffect"]]

        before = recorded()
        status, body = api("decisions/reset", "POST", {"issueId": "DC|expedite|NO-SUCH-SHIPMENT"})
        self.assertEqual((status, body), (200, {"reset": 0}))
        # An id that names no single decision is refused, not read as "every decision".
        for bad in ("", None, 7, ["DC|expedite|NO-SUCH-SHIPMENT"]):
            status, body = api("decisions/reset", "POST", {"issueId": bad})
            self.assertEqual((status, body["error"]["code"]), (400, "invalid_issue_id"), bad)
        self.assertEqual(recorded(), before)

    def test_interface_page_is_served(self):
        from test_sco_api import call
        status, text = call("ui", root="/decisionclock/api")
        self.assertEqual(status, 200)
        self.assertIn("<title>Decision Clock</title>", text)
        self.assertIn("Closes within 2 days", text)
        self.assertIn("Don't show again", text)  # the first-run tour


if __name__ == "__main__":
    unittest.main()
