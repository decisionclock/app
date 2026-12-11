"""Monte Carlo, scoring and the Decision Clock, on the control fixtures of the specification."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "python"))
from decisionclock import decisions, montecarlo  # noqa: E402
from decisionclock.twin import Twin, to_day  # noqa: E402
from test_twin import fixture  # noqa: E402

ON_TIME = montecarlo.DelayModel({"S1": [0] * 20})  # the supplier always arrives on the committed day


def slipped(as_of="2026-12-11"):
    """The control fixture with the B shipment now committed for 21 December."""
    return fixture(asOf=as_of, inbound=[{"id": "SHIP-B", "supplier": "S1", "committed": "2026-12-21", "eta": "2026-12-21", "lines": [{"item": "B", "quantity": 10}]}])


def clock(as_of="2026-12-11", **kwargs):
    options = dict(iterations=5, seed=1, expedite_days=2, min_lead_days=1, threshold=1.0)
    options.update(kwargs)
    result = decisions.plan(Twin(slipped(as_of)), ON_TIME, **options)
    return next(d for d in result["decisions"] if d["type"] == "expedite"), result


class SupplierNews(unittest.TestCase):
    """A trial run with a new arrival day for a shipment, and what it changes."""

    OPTIONS = dict(iterations=5, seed=1, expedite_days=2, min_lead_days=1, threshold=1.0)

    def test_a_shipment_with_a_new_date_arrives_on_it_in_every_scenario(self):
        late = montecarlo.DelayModel({"S1": [0] * 5 + [6] * 5})
        result = decisions.plan(Twin(slipped()), late, arrival_overrides={"SHIP-B": to_day("2026-12-13")}, **self.OPTIONS)
        self.assertEqual(result["baseline"]["expectedLate"], 0)
        self.assertEqual(result["arrivalOverrides"], [{"shipmentId": "SHIP-B", "supplier": "S1", "committed": "2026-12-21", "arrival": "2026-12-13"}])

    def test_without_news_nothing_is_reported_and_nothing_changes(self):
        plain = decisions.plan(Twin(slipped()), ON_TIME, **self.OPTIONS)
        self.assertNotIn("arrivalOverrides", plain)
        self.assertEqual(plain, decisions.plan(Twin(slipped()), ON_TIME, arrival_overrides={}, **self.OPTIONS))

    def test_news_about_a_shipment_that_is_not_open_is_refused(self):
        with self.assertRaises(ValueError):
            decisions.plan(Twin(slipped()), ON_TIME, arrival_overrides={"SHIP-NOPE": to_day("2026-12-13")}, **self.OPTIONS)

    def test_the_comparison_names_what_moved(self):
        before = decisions.plan(Twin(slipped()), ON_TIME, **self.OPTIONS)
        after = decisions.plan(Twin(slipped()), ON_TIME, arrival_overrides={"SHIP-B": to_day("2026-12-13")}, **self.OPTIONS)
        change = decisions.compare(before, after)
        self.assertEqual(change["expectedLate"], {"before": 1, "after": 0, "change": -1})
        self.assertEqual(change["expectedLateValue"], {"before": 500, "after": 0, "change": -500})
        moved = next(d for d in change["decisions"] if d["type"] == "expedite")
        self.assertEqual(moved["shipment"]["shipmentId"], "SHIP-B")
        self.assertEqual((moved["before"]["group"], moved["before"]["decideBy"]), ("can_wait", "2026-12-18"))
        # The shipment is no longer worth asking about: the action is not offered at all.
        self.assertIsNone(moved["after"])
        self.assertEqual(change["unchanged"], 1)

    def test_an_action_a_later_date_makes_useless_is_reported_as_gone(self):
        before = decisions.plan(Twin(slipped()), ON_TIME, **self.OPTIONS)
        after = decisions.plan(Twin(slipped()), ON_TIME, arrival_overrides={"SHIP-B": to_day("2026-12-23")}, **self.OPTIONS)
        change = decisions.compare(before, after)
        self.assertEqual(change["expectedLate"]["change"], 0)
        # Two days sooner than the 23rd is still after the order is due.
        self.assertEqual([(d["type"], d["before"]["decideBy"], d["after"]) for d in change["decisions"]], [("expedite", "2026-12-18", None), ("combined", "2026-12-18", None)])

    def test_a_firm_date_can_be_better_news_than_the_promise_of_an_unreliable_supplier(self):
        # The supplier is six days late half the time. A firm early date removes the risk
        # altogether, and each later firm date is no better than the one before it.
        unreliable = montecarlo.DelayModel({"S1": [0] * 5 + [6] * 5})
        options = dict(self.OPTIONS, iterations=40)
        late_by_day = [decisions.plan(Twin(slipped()), unreliable, arrival_overrides={"SHIP-B": to_day("2026-12-%d" % d)}, **options)["baseline"]["expectedLate"] for d in range(12, 27)]
        self.assertEqual(late_by_day, sorted(late_by_day), "a later firm date never leaves fewer orders late than an earlier one")
        self.assertEqual((late_by_day[0], late_by_day[-1]), (0, 1))

    def test_nothing_moved_is_an_empty_list(self):
        before = decisions.plan(Twin(slipped()), ON_TIME, **self.OPTIONS)
        change = decisions.compare(before, before)
        self.assertEqual((change["decisions"], change["unchanged"], change["expectedLate"]["change"]), ([], len(before["decisions"]), 0))


class Money(unittest.TestCase):
    """The value of the orders that ship late, as an average over the scenarios."""

    def test_an_action_is_worth_the_value_of_the_orders_it_stops_being_late(self):
        decision, result = clock()  # the one order, worth 500, is late unless the shipment is brought forward
        self.assertEqual(result["baseline"]["expectedLateValue"], 500)
        self.assertEqual(result["baseline"]["expectedLateValuePlacedOrders"], 500)
        self.assertEqual(decision["lateValueAvoidedIfDecidedToday"], 500)
        self.assertEqual(decision["lateValueAvoidedPlacedOrders"], 500)
        self.assertEqual(decision["expectedLateValueWithAction"], 0)

    def test_planned_demand_counts_in_the_total_but_not_as_placed_orders(self):
        planned = slipped()
        planned["orders"][0]["forecast"] = True
        result = decisions.plan(Twin(planned), ON_TIME, iterations=5, seed=1)
        decision = next(d for d in result["decisions"] if d["type"] == "expedite")
        self.assertEqual((decision["lateValueAvoidedIfDecidedToday"], decision["lateValueAvoidedPlacedOrders"]), (500, 0))
        self.assertEqual((result["baseline"]["expectedLateValue"], result["baseline"]["expectedLateValuePlacedOrders"]), (500, 0))
        # The count is split the same way, so that a screen can say how much of it is forecast.
        self.assertEqual((result["baseline"]["placedOrdersInScope"], result["baseline"]["expectedLatePlacedOrders"]), (0, 0))

    def test_placed_orders_are_counted_apart_from_planned_demand(self):
        _, result = clock()
        self.assertEqual((result["baseline"]["placedOrdersInScope"], result["baseline"]["expectedLatePlacedOrders"], result["baseline"]["alreadyLatePlacedOrders"]), (1, 1, 0))

    def test_the_value_is_an_average_over_the_scenarios(self):
        # The supplier is on time in half of its history and three days late in the other half.
        model = montecarlo.DelayModel({"S1": [0] * 10 + [3] * 10})
        twin = Twin(fixture())
        result = decisions.plan(twin, model, iterations=40, seed=3)
        late = montecarlo.evaluate(twin, montecarlo.scenarios(twin, model, 40, 3))["late"]
        self.assertTrue(0 < sum(late) < 40)  # the fixture is late in some scenarios and not in others
        self.assertEqual(result["baseline"]["expectedLateValue"], round(500 * sum(late) / 40, 2))


class Inspections(unittest.TestCase):
    """Stock kept in a zone that has been humid, tied to the day it is first picked."""

    EXPOSED = [{"lotId": "LOT-C", "itemId": "C", "zoneId": "Z1", "zoneName": "Dock", "status": "inspect", "hoursAboveThreshold": 5, "peakHumidity": 91.0}]

    def test_a_lot_in_a_humid_zone_is_to_be_inspected_before_its_first_pick(self):
        # The control fixture: the C lot is picked for ORD-1 on 19 December, when the B shipment lands.
        result = decisions.plan(Twin(fixture()), ON_TIME, iterations=5, seed=1, exposed=self.EXPOSED)
        (row,) = result["inspections"]
        self.assertEqual((row["itemId"], row["zoneName"], row["lots"], row["units"]), ("C", "Dock", 1, 10))
        self.assertEqual((row["firstPickDay"], row["pickedInShare"]), ("2026-12-19", 1.0))
        self.assertEqual((row["ordersSupplied"], row["valueSupplied"], row["unitsPicked"]), (1, 500, 10))
        self.assertEqual(row["group"], "can_wait")

    def test_a_pick_within_the_urgent_days_makes_the_inspection_urgent(self):
        soon = fixture(inbound=[{"id": "SHIP-B", "supplier": "S1", "committed": "2026-12-12", "eta": "2026-12-12", "lines": [{"item": "B", "quantity": 10}]}],
                       orders=[{"id": "ORD-1", "due": "2026-12-13", "value": 500, "lines": [{"product": "K", "quantity": 10}]}])
        (row,) = decisions.plan(Twin(soon), ON_TIME, iterations=5, seed=1, exposed=self.EXPOSED)["inspections"]
        self.assertEqual((row["firstPickDay"], row["group"]), ("2026-12-12", "decide_today"))

    def test_stock_that_no_order_takes_is_not_listed(self):
        idle = fixture(orders=[])
        self.assertEqual(decisions.plan(Twin(idle), ON_TIME, iterations=5, seed=1, exposed=self.EXPOSED)["inspections"], [])

    def test_without_zone_data_there_are_no_inspections(self):
        self.assertEqual(decisions.plan(Twin(fixture()), ON_TIME, iterations=5, seed=1)["inspections"], [])

    def test_a_lot_the_twin_does_not_hold_is_ignored(self):
        unknown = [dict(self.EXPOSED[0], lotId="GONE")]
        self.assertEqual(decisions.plan(Twin(fixture()), ON_TIME, iterations=5, seed=1, exposed=unknown)["inspections"], [])


class Ranking(unittest.TestCase):
    """Urgency first: the group, then the last day. Within the same urgency, money."""

    @staticmethod
    def row(name, group, decide_by, money, orders):
        return {"name": name, "group": group, "decideBy": decide_by, "lateValueAvoidedIfDecidedToday": money, "expectedLateAvoidedIfDecidedToday": orders}

    def ranked(self, rows):
        return [d["name"] for d in sorted(rows, key=decisions.ranking_key)]

    def test_within_the_same_deadline_the_action_worth_more_money_comes_first(self):
        rows = [self.row("more orders", "decide_today", "2026-12-13", 900, 12), self.row("more money", "decide_today", "2026-12-13", 2400, 9)]
        self.assertEqual(self.ranked(rows), ["more money", "more orders"])

    def test_money_does_not_move_an_action_ahead_of_a_more_urgent_one(self):
        rows = [self.row("rich, can wait", "can_wait", "2026-12-22", 9000, 40), self.row("closes sooner", "can_wait", "2026-12-14", 1700, 7),
                self.row("today", "decide_today", "2026-12-13", 100, 1), self.row("too late", "no_longer_helps", None, 99999, 0.4)]
        self.assertEqual(self.ranked(rows), ["today", "closes sooner", "rich, can wait", "too late"])

    def test_equal_money_falls_back_to_orders(self):
        rows = [self.row("fewer", "can_wait", "2026-12-22", 0, 3), self.row("more", "can_wait", "2026-12-22", 0, 5)]
        self.assertEqual(self.ranked(rows), ["more", "fewer"])


class Difficulty(unittest.TestCase):
    """How much judgement the figures leave to the person deciding. Counted, not guessed."""

    def facts(self, **changes):
        decision = {"type": "expedite", "group": "can_wait", "helpsFrom": "2026-12-11", "decideBy": "2026-12-18",
                    "ordersHurtTotal": 0, "lateValueAvoidedIfDecidedToday": 500.0}
        decision.update(changes)
        return decision

    def test_an_action_that_helps_in_every_scenario_and_hurts_no_order_is_a_clear_call(self):
        decision, _ = clock()
        self.assertEqual(decision["difficulty"]["label"], "clear")
        self.assertEqual((decision["difficulty"]["helpShare"], decision["difficulty"]["hurtShare"]), (1.0, 0.0))

    def test_the_price_of_an_expedite_is_not_in_the_data_so_the_break_even_is_given(self):
        decision, _ = clock()
        self.assertIn("cost_unknown", decision["difficulty"]["reasons"])
        self.assertEqual(decision["difficulty"]["breakEvenCost"], 500)

    def test_a_change_of_priority_costs_nothing_to_ask_for(self):
        result = decisions.difficulty([1, 1], [0, 0], self.facts(type="reallocate"), "2026-12-11")
        self.assertNotIn("cost_unknown", result["reasons"])
        self.assertIsNone(result["breakEvenCost"])

    def test_on_the_last_day_there_is_no_time_to_find_out_more(self):
        decision, _ = clock("2026-12-18")
        self.assertIn("time_pressure", decision["difficulty"]["reasons"])
        self.assertNotIn("time_pressure", clock("2026-12-15")[0]["difficulty"]["reasons"])

    def test_an_action_that_only_starts_to_help_later_is_marked_too(self):
        result = decisions.difficulty([1, 1], [0, 0], self.facts(helpsFrom="2026-12-13"), "2026-12-11")
        self.assertIn("opens_later", result["reasons"])

    def test_helping_in_too_few_scenarios_is_a_close_call(self):
        # Four scenarios in five is the line: 3 of 5 is a close call, 4 of 5 is not.
        self.assertEqual(decisions.difficulty([1, 1, 1, 1, 1], [0, 0, 0, 1, 1], self.facts(), "2026-12-11")["label"], "close_call")
        self.assertEqual(decisions.difficulty([1, 1, 1, 1, 1], [0, 0, 0, 0, 1], self.facts(), "2026-12-11")["label"], "clear")

    def test_a_supplier_that_is_often_very_late_makes_the_expedite_a_close_call(self):
        # Three days late in half of its history: then two days sooner is still too late.
        model = montecarlo.DelayModel({"S1": [0] * 10 + [3] * 10})
        result = decisions.plan(Twin(slipped()), model, iterations=40, seed=3, threshold=0.1)
        decision = next(d for d in result["decisions"] if d["type"] == "expedite")
        self.assertTrue(0 < decision["difficulty"]["helpShare"] < 0.8)
        self.assertEqual(decision["difficulty"]["label"], "close_call")

    def test_an_order_made_later_makes_it_a_trade_off_even_when_the_gain_is_steady(self):
        result = decisions.difficulty([2, 2], [1, 1], self.facts(ordersHurtTotal=3), "2026-12-11")
        self.assertEqual(result["label"], "trade_off")
        self.assertIn("trade_off", result["reasons"])

    def test_scenarios_where_the_action_makes_things_worse_are_counted(self):
        result = decisions.difficulty([1, 1, 1, 1], [0, 0, 0, 2], self.facts(), "2026-12-11")
        self.assertEqual((result["helpShare"], result["hurtShare"]), (0.75, 0.25))

    def test_an_action_that_no_longer_helps_is_not_a_decision_to_weigh(self):
        result = decisions.plan(Twin(slipped("2026-12-19")), ON_TIME, iterations=5, seed=1)
        self.assertTrue(all(d["difficulty"]["label"] == "none" for d in result["decisions"]))


class DelayModel(unittest.TestCase):
    def test_same_seed_same_scenarios_and_different_seed_differs(self):
        model = montecarlo.DelayModel({"S1": [0, 1, 2, 3, 5, 0, 0, 1, 4, 2, 6]})
        twin = Twin(fixture())
        self.assertEqual(montecarlo.scenarios(twin, model, 20, 7), montecarlo.scenarios(twin, model, 20, 7))
        self.assertNotEqual(montecarlo.scenarios(twin, model, 20, 7), montecarlo.scenarios(twin, model, 20, 8))

    def test_arrivals_come_from_the_suppliers_own_history(self):
        model = montecarlo.DelayModel({"S1": [3] * 12, "S2": [9] * 12})
        arrivals = montecarlo.scenarios(Twin(fixture()), model, 5, 1)
        self.assertEqual({a["SHIP-B"] for a in arrivals}, {to_day("2026-12-22")})

    def test_short_history_falls_back_to_the_pooled_one_and_says_so(self):
        model = montecarlo.DelayModel({"S1": [1, 1], "S2": [4] * 30})
        self.assertEqual(model.describe("S1")["basis"], "pooled")
        self.assertEqual(model.describe("S2")["basis"], "supplier")
        self.assertEqual(model.describe("S2")["sampleSize"], 30)

    def test_no_history_at_all_means_on_time_with_zero_sample(self):
        model = montecarlo.DelayModel({})
        self.assertEqual(model.describe("S1")["sampleSize"], 0)
        self.assertEqual(model.describe("S1")["basis"], "none")

    def test_an_open_shipment_never_arrives_on_or_before_the_snapshot_day(self):
        overdue = fixture(inbound=[{"id": "SHIP-B", "supplier": "S1", "committed": "2026-12-08", "eta": "2026-12-09", "lines": [{"item": "B", "quantity": 10}]}])
        model = montecarlo.DelayModel({"S1": [0, 1, 2, 5] * 5})
        for arrivals in montecarlo.scenarios(Twin(overdue), model, 50, 3):
            self.assertEqual(arrivals["SHIP-B"], to_day("2026-12-13"))  # only the 5-day delay is still possible

    def test_shipment_overdue_beyond_all_history_arrives_the_next_day(self):
        overdue = fixture(inbound=[{"id": "SHIP-B", "supplier": "S1", "committed": "2026-12-01", "eta": "2026-12-02", "lines": [{"item": "B", "quantity": 10}]}])
        arrivals = montecarlo.scenarios(Twin(overdue), montecarlo.DelayModel({"S1": [0, 1, 2] * 5}), 3, 3)
        self.assertEqual({a["SHIP-B"] for a in arrivals}, {to_day("2026-12-12")})

    def test_describe_reports_late_share_and_quantiles(self):
        described = montecarlo.DelayModel({"S1": [-1, 0, 0, 0, 0, 0, 2, 2, 4, 8]}).describe("S1")
        self.assertEqual(described["lateShare"], 0.4)
        self.assertEqual(described["meanDaysLate"], 1.6)
        self.assertEqual(described["p90DaysLate"], 8)


class Evaluation(unittest.TestCase):
    def test_all_strategies_see_the_same_scenarios(self):
        twin = Twin(fixture())
        model = montecarlo.DelayModel({"S1": [0, 0, 0, 2, 2, 3, 0, 1, 0, 0]})
        scenario_list = montecarlo.scenarios(twin, model, 50, 11)
        before = [dict(a) for a in scenario_list]
        base = montecarlo.evaluate(twin, scenario_list)
        fast = montecarlo.evaluate(twin, scenario_list, {"expedite": {"SHIP-B": 3}, "decideOn": twin.as_of, "minLeadDays": 1})
        self.assertEqual(scenario_list, before)
        self.assertTrue(all(f <= b for f, b in zip(fast["late"], base["late"])))
        self.assertLess(sum(fast["late"]), sum(base["late"]))

    def test_zero_uncertainty_gives_a_single_outcome(self):
        twin = Twin(fixture())
        result = montecarlo.evaluate(twin, montecarlo.scenarios(twin, ON_TIME, 30, 5))
        self.assertEqual(set(result["late"]), {0})
        summary = montecarlo.summarize(twin, result)
        self.assertEqual((summary["expectedLate"], summary["p90Late"], summary["expectedOnTimeRate"]), (0, 0, 100.0))

    def test_expedite_never_lands_before_the_lead_time_nor_delays_a_shipment(self):
        twin = Twin(fixture())
        arrivals = {"SHIP-B": to_day("2026-12-21")}
        self.assertEqual(montecarlo.apply_action(twin, arrivals, {"expedite": {"SHIP-B": 5}, "decideOn": to_day("2026-12-18"), "minLeadDays": 1})["SHIP-B"], to_day("2026-12-19"))
        self.assertEqual(montecarlo.apply_action(twin, arrivals, {"expedite": {"SHIP-B": 5}, "decideOn": to_day("2026-12-24"), "minLeadDays": 1})["SHIP-B"], to_day("2026-12-21"))
        self.assertEqual(arrivals, {"SHIP-B": to_day("2026-12-21")})

    def test_quantiles_use_nearest_rank(self):
        values = list(range(1, 11))
        self.assertEqual(montecarlo.quantile(values, 0.5), 5)
        self.assertEqual(montecarlo.quantile(values, 0.9), 9)
        self.assertEqual(montecarlo.quantile([7], 0.9), 7)


class Scoring(unittest.TestCase):
    WEIGHTS = [0.5, 0.3, 0.2]
    STRATEGIES = {
        "baseline": {"onTime": [100, 70, 40], "cost": 0},
        "expedite": {"onTime": [100, 95, 70], "cost": 180},
        "reallocate": {"onTime": [95, 90, 85], "cost": 80},
        "combined": {"onTime": [95, 95, 95], "cost": 260},
    }

    def cost(self, name, strategies=None):
        s = (strategies or self.STRATEGIES)[name]
        return montecarlo.weighted_score(s["onTime"], self.WEIGHTS, 100, 20, s["cost"])

    def test_expected_on_time_orders(self):
        self.assertAlmostEqual(self.cost("baseline")["expectedOnTime"], 79)
        self.assertAlmostEqual(self.cost("expedite")["expectedOnTime"], 92.5)
        self.assertAlmostEqual(self.cost("reallocate")["expectedOnTime"], 91.5)
        self.assertAlmostEqual(self.cost("combined")["expectedOnTime"], 95)

    def test_expected_costs_and_choice(self):
        self.assertAlmostEqual(self.cost("baseline")["expectedCost"], 420)
        self.assertAlmostEqual(self.cost("expedite")["expectedCost"], 330)
        self.assertAlmostEqual(self.cost("reallocate")["expectedCost"], 250)
        self.assertAlmostEqual(self.cost("combined")["expectedCost"], 360)
        best = montecarlo.choose(self.STRATEGIES, self.WEIGHTS, 100, 20)
        self.assertEqual(best["name"], "reallocate")
        self.assertAlmostEqual(420 - best["expectedCost"], 170)

    def test_a_different_penalty_changes_the_choice(self):
        self.assertEqual(montecarlo.choose(self.STRATEGIES, self.WEIGHTS, 100, 100)["name"], "combined")
        self.assertEqual(montecarlo.choose(self.STRATEGIES, self.WEIGHTS, 100, 1)["name"], "baseline")

    def test_budget_excludes_a_candidate(self):
        self.assertEqual(montecarlo.choose(self.STRATEGIES, self.WEIGHTS, 100, 200)["name"], "combined")
        self.assertEqual(montecarlo.choose(self.STRATEGIES, self.WEIGHTS, 100, 200, budget=200)["name"], "expedite")

    def test_equal_expected_cost_goes_to_the_cheaper_action(self):
        # At a penalty of 100 expedite and reallocate both cost 930 in expectation.
        self.assertEqual(montecarlo.choose(self.STRATEGIES, self.WEIGHTS, 100, 100, budget=200)["name"], "reallocate")

    def test_tie_goes_to_the_cheaper_action(self):
        tied = {"a": {"onTime": [90, 90, 90], "cost": 100}, "b": {"onTime": [95, 95, 95], "cost": 200}}
        self.assertEqual(montecarlo.choose(tied, self.WEIGHTS, 100, 20)["name"], "a")

    def test_unknown_cost_is_flagged(self):
        best = montecarlo.choose({"x": {"onTime": [100, 100, 100], "cost": None}}, self.WEIGHTS, 100, 20)
        self.assertTrue(best["costUnknown"])

    def test_bad_weights_are_rejected(self):
        with self.assertRaises(ValueError):
            montecarlo.weighted_score([1, 2], [0.5, 0.4], 10, 1)


class DecisionClock(unittest.TestCase):
    def test_baseline_loses_the_order(self):
        _, result = clock()
        self.assertEqual(result["baseline"]["expectedLate"], 1)

    def test_decide_by_is_the_18th(self):
        decision, _ = clock()
        self.assertEqual(decision["decideBy"], "2026-12-18")
        self.assertEqual(decision["group"], "can_wait")
        self.assertEqual(decision["expectedLateAvoidedIfDecidedToday"], 1)
        self.assertEqual(decision["ordersHelped"][0]["orderId"], "ORD-1")
        self.assertEqual(decision["shipment"]["shipmentId"], "SHIP-B")

    def test_within_two_days_of_the_deadline_it_must_be_decided_today(self):
        for as_of in ("2026-12-16", "2026-12-17", "2026-12-18"):
            decision, _ = clock(as_of)
            self.assertEqual((decision["group"], decision["decideBy"]), ("decide_today", "2026-12-18"), as_of)

    def test_on_the_19th_no_evaluated_action_helps(self):
        result = decisions.plan(Twin(slipped("2026-12-19")), ON_TIME, iterations=5, seed=1)
        self.assertTrue(all(d["group"] == "no_longer_helps" for d in result["decisions"]))
        self.assertEqual([o["orderId"] for o in result["notHelpedByAnyAction"]], ["ORD-1"])

    def test_three_days_before_the_deadline_it_can_still_wait(self):
        decision, result = clock("2026-12-15")
        self.assertEqual((decision["group"], decision["decideBy"], result["urgentDays"]), ("can_wait", "2026-12-18", 2))

    def test_the_urgent_window_is_configurable(self):
        decision, _ = clock("2026-12-17", urgent_days=0)
        self.assertEqual(decision["group"], "can_wait")

    def test_longer_lead_time_moves_the_deadline_earlier(self):
        decision, _ = clock(min_lead_days=3)
        self.assertEqual(decision["decideBy"], "2026-12-16")

    def test_an_action_without_effect_is_not_recommended(self):
        # Arrival on the 20th is still too late for the C lot, so the expedite is not offered at all.
        result = decisions.plan(Twin(slipped()), ON_TIME, iterations=5, seed=1, expedite_days=1)
        self.assertEqual([d for d in result["decisions"] if d["type"] == "expedite"], [])
        self.assertTrue(all(d["group"] == "no_longer_helps" and d["decideBy"] is None for d in result["decisions"]))
        self.assertEqual([o["orderId"] for o in result["notHelpedByAnyAction"]], ["ORD-1"])

    def test_an_accepted_expedite_is_in_effect_and_no_longer_offered(self):
        options = dict(iterations=5, seed=1, expedite_days=2, min_lead_days=1, threshold=1.0)
        result = decisions.plan(Twin(slipped()), ON_TIME, accepted={"expedite": {"SHIP-B": 2}}, **options)
        self.assertEqual(result["baseline"]["expectedLate"], 0)
        self.assertEqual(result["beforeDecisions"]["expectedLate"], 1)
        self.assertEqual([(d["type"], d["shipment"]["shipmentId"]) for d in result["decisionsInEffect"]], [("expedite", "SHIP-B")])
        self.assertFalse([d for d in result["decisions"] if d.get("shipment", {}).get("shipmentId") == "SHIP-B"])

    def test_an_accepted_priority_change_is_in_effect_and_no_longer_offered(self):
        options = dict(iterations=5, seed=1, expedite_days=2, min_lead_days=1, threshold=1.0)
        result = decisions.plan(Twin(slipped()), ON_TIME, accepted={"orderPolicy": "smallest_first"}, **options)
        self.assertEqual([d["type"] for d in result["decisionsInEffect"]], ["reallocate"])
        self.assertEqual({d["type"] for d in result["decisions"]}, {"expedite"})
        expedite = result["decisions"][0]
        self.assertEqual((expedite["group"], expedite["decideBy"]), ("can_wait", "2026-12-18"))

    def test_an_accepted_expedite_takes_effect_on_the_day_it_was_agreed_for(self):
        options = dict(iterations=5, seed=1, expedite_days=2, min_lead_days=1, threshold=1.0)
        # Agreed for the 19th, a day after the window closed: it no longer saves the order.
        late = decisions.plan(Twin(slipped()), ON_TIME, accepted={"expedite": {"SHIP-B": {"days": 2, "minLeadDays": 1, "decideOn": "2026-12-19"}}}, **options)
        self.assertEqual(late["baseline"]["expectedLate"], 1)
        self.assertEqual(late["decisionsInEffect"][0]["decideOn"], "2026-12-19")
        # Agreed for the last day that works: it does.
        in_time = decisions.plan(Twin(slipped()), ON_TIME, accepted={"expedite": {"SHIP-B": {"days": 2, "minLeadDays": 1, "decideOn": "2026-12-18"}}}, **options)
        self.assertEqual(in_time["baseline"]["expectedLate"], 0)

    def test_an_accepted_decision_without_a_day_counts_from_the_snapshot_as_before(self):
        options = dict(iterations=5, seed=1, expedite_days=2, min_lead_days=1, threshold=1.0)
        result = decisions.plan(Twin(slipped()), ON_TIME, accepted={"expedite": {"SHIP-B": {"days": 2, "minLeadDays": 1}}}, **options)
        self.assertEqual(result["baseline"]["expectedLate"], 0)
        self.assertEqual(result["decisionsInEffect"][0]["decideOn"], "2026-12-11")

    def test_a_day_before_the_snapshot_counts_from_the_snapshot(self):
        options = dict(iterations=5, seed=1, expedite_days=2, min_lead_days=1, threshold=1.0)
        result = decisions.plan(Twin(slipped()), ON_TIME, accepted={"expedite": {"SHIP-B": {"days": 2, "minLeadDays": 1, "decideOn": "2026-12-01"}}}, **options)
        self.assertEqual(result["decisionsInEffect"][0]["decideOn"], "2026-12-11")

    def test_an_accepted_priority_change_starts_on_the_day_it_was_agreed_for(self):
        model = montecarlo.DelayModel({"S1": [0] * 10 + [3] * 10})
        twin = Twin(slipped())
        result = decisions.plan(twin, model, iterations=20, seed=3, accepted={"orderPolicy": "smallest_first", "orderPolicyFrom": "2026-12-15"})
        self.assertEqual([(d["type"], d["decideOn"]) for d in result["decisionsInEffect"]], [("reallocate", "2026-12-15")])
        scenario_list = montecarlo.scenarios(twin, model, 20, 3)
        expected = montecarlo.evaluate(twin, scenario_list, {"orderPolicy": "smallest_first", "decideOn": to_day("2026-12-15")})
        self.assertEqual(result["baseline"]["expectedLate"], round(sum(expected["late"]) / 20, 2))

    def test_nothing_accepted_changes_nothing(self):
        _, plain = clock()
        options = dict(iterations=5, seed=1, expedite_days=2, min_lead_days=1, threshold=1.0)
        same = decisions.plan(Twin(slipped()), ON_TIME, accepted={}, **options)
        self.assertEqual(plain, same)
        self.assertEqual((plain["decisionsInEffect"], plain["beforeDecisions"]), ([], None))

    def test_an_accepted_shipment_that_is_no_longer_open_is_ignored(self):
        options = dict(iterations=5, seed=1, expedite_days=2, min_lead_days=1, threshold=1.0)
        result = decisions.plan(Twin(slipped()), ON_TIME, accepted={"expedite": {"GONE": 2}}, **options)
        self.assertEqual(result["decisionsInEffect"], [])

    def test_accepted_terms_do_not_follow_the_settings_of_a_later_run(self):
        accepted = {"expedite": {"SHIP-B": {"days": 2, "minLeadDays": 1}}}
        result = decisions.plan(Twin(slipped("2026-12-17")), ON_TIME, iterations=5, seed=1, expedite_days=5, min_lead_days=4, accepted=accepted)
        self.assertEqual(result["baseline"]["expectedLate"], 0)  # still lands on the 19th, as agreed
        shipment = result["decisionsInEffect"][0]["shipment"]
        self.assertEqual((shipment["expediteDays"], shipment["minLeadDays"]), (2, 1))

    def test_an_accepted_expedite_keeps_its_own_lead_time(self):
        # Agreed on the 17th with four days' notice: the shipment cannot land before the 21st.
        accepted = {"expedite": {"SHIP-B": {"days": 2, "minLeadDays": 4}}}
        result = decisions.plan(Twin(slipped("2026-12-17")), ON_TIME, iterations=5, seed=1, min_lead_days=1, accepted=accepted)
        self.assertEqual(result["baseline"]["expectedLate"], 1)

    def test_every_helped_order_counts_even_when_only_twenty_are_listed(self):
        many = slipped()
        many["lots"] = [{"id": "LOT-C", "item": "C", "quantity": 25, "expiry": "2027-01-10"}]
        many["inbound"][0]["lines"] = [{"item": "B", "quantity": 25}]
        many["orders"] = [{"id": "ORD-%02d" % i, "due": "2026-12-20", "value": 50, "lines": [{"product": "K", "quantity": 1}]} for i in range(25)]
        result = decisions.plan(Twin(many), ON_TIME, iterations=5, seed=1)
        expedite = next(d for d in result["decisions"] if d["type"] == "expedite")
        self.assertEqual((len(expedite["ordersHelped"]), expedite["ordersHelpedTotal"]), (20, 25))
        self.assertEqual(result["notHelpedByAnyAction"], [])

    def test_a_move_of_exactly_ten_points_counts(self):
        # Late in 3 of 10 scenarios without the expedite and in 2 of 10 with it.
        model = montecarlo.DelayModel({"S1": [0] * 7 + [1] * 1 + [3] * 2})
        found = False
        for seed in range(40):
            result = decisions.plan(Twin(fixture()), model, iterations=10, seed=seed, threshold=0.05)
            for decision in result["decisions"]:
                for row in decision["ordersHelped"]:
                    moved = round(row["lateProbabilityBefore"] - row["lateProbabilityAfter"], 2)
                    self.assertGreaterEqual(moved, 0.1)
                    # The case that rounding used to lose: 0.3 - 0.2 < 0.1 in floating point.
                    found = found or (moved == 0.1 and row["lateProbabilityBefore"] - row["lateProbabilityAfter"] < 0.1)
        self.assertTrue(found)

    def test_with_no_lead_time_an_expedite_can_land_on_the_snapshot_day(self):
        decision, result = clock("2026-12-19", min_lead_days=0)
        self.assertEqual((decision["group"], decision["decideBy"], decision["expectedLateAvoidedIfDecidedToday"]), ("decide_today", "2026-12-19", 1))
        self.assertEqual(result["notHelpedByAnyAction"], [])

    def test_the_window_normally_opens_on_the_snapshot_day(self):
        decision, _ = clock()
        self.assertEqual((decision["helpsFrom"], decision["ordersShownForDecisionOn"]), ("2026-12-11", "2026-12-11"))

    def test_same_seed_gives_the_same_plan(self):
        self.assertEqual(clock()[1], clock()[1])

    def test_every_day_of_an_unbroken_window_is_listed(self):
        decision, _ = clock()
        self.assertEqual(decision["helpfulDays"], ["2026-12-%d" % day for day in range(11, 19)])
        self.assertEqual(decision["gapDays"], [])
        self.assertTrue(decision["helpsToday"])

    def test_a_day_inside_the_window_that_does_not_reach_the_threshold_is_a_gap(self):
        twin = Twin(slipped())
        days = decisions.helpful_days(twin, [2, 0.5, 2, 1, 0], 1.0)
        self.assertEqual(days, [twin.as_of, twin.as_of + 2, twin.as_of + 3])

    def test_the_gain_is_also_given_for_the_day_the_orders_are_shown_for(self):
        decision, _ = clock()
        self.assertEqual(decision["ordersShownForDecisionOn"], "2026-12-11")
        self.assertEqual((decision["expectedLateAvoidedOnShownDay"], decision["lateValueAvoidedOnShownDay"]), (1, 500))

    def test_an_action_that_no_longer_helps_has_no_helpful_day(self):
        result = decisions.plan(Twin(slipped("2026-12-19")), ON_TIME, iterations=5, seed=1)
        self.assertTrue(all(d["helpfulDays"] == [] and d["gapDays"] == [] and not d["helpsToday"] for d in result["decisions"]))

    def test_the_limits_of_the_search_are_stated(self):
        stated = " ".join(clock()[1]["assumptions"])
        self.assertIn("Not every possible action", stated)
        self.assertIn(str(decisions.SCREEN_ITERATIONS), stated)

    def test_assumptions_are_stated(self):
        self.assertTrue(clock()[1]["assumptions"])


if __name__ == "__main__":
    unittest.main()
