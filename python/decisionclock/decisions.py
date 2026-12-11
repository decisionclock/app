"""Decision Clock: for each action worth considering, the last day it still helps.

Other tools rank problems by size. This ranks decisions by how long they stay open:

  decide_today   the window closes within URGENT_DAYS days of the snapshot (today, tomorrow
                 or the day after), so it cannot be left for the next review;
  can_wait       the action still works if decided later, until `decideBy`;
  no_longer_helps  the action would have helped earlier, but no decision day from the
                 snapshot on reaches the threshold.

`decideBy` is the last day the action helps and `helpsFrom` the first, found by trying every
day. `helpsFrom` is normally the snapshot day; when it is later, deciding today is too early.

"Helps" means: decided on that day, the action lowers the expected number of late orders
by at least `threshold` compared with doing nothing, on the same scenarios.
Only the listed candidate actions are evaluated; "nothing helps" means none of these do.
"""
from .montecarlo import InForce, apply_action, evaluate, late_probability, policy_since, scenarios, summarize
from .twin import from_day, to_day

SCREEN_ITERATIONS = 40
URGENT_DAYS = 2
LISTED_ORDERS = 20
# An order counts as helped or hurt when its chance of being late moves by 10 points. The
# shares are fractions of the scenario count, so a move of exactly 10 points must not be
# lost to rounding (0.3 - 0.2 is slightly less than 0.1 in floating point).
NOTICEABLE = 0.1 - 1e-9
# An action whose gain shows up in fewer than four scenarios in five is a close call: with
# other luck it changes nothing, so the figures alone do not settle it.
CLEAR_SHARE = 0.8


def improvement(twin, scenario_list, baseline, action, base_policy=None):
    """Expected late orders avoided by the action, and its evaluation."""
    result = evaluate(twin, scenario_list, action, base_policy)
    n = len(scenario_list)
    return (sum(baseline["late"]) - sum(result["late"])) / n, result


def gains_by_day(twin, scenario_list, baseline, action, base_policy=None):
    """Expected late orders avoided by the action for every decision day, snapshot to horizon.

    Every day is evaluated: the gain is not assumed to fall as the decision is put off. A
    later, shorter expedite or a later change of priority can help where an earlier one does
    not, because stock that lands sooner is also taken sooner by other orders and expires
    sooner.

    For an expedite the day matters only through the arrival it produces, so each scenario
    is simulated once per distinct arrival, and not at all when the arrival does not move.
    """
    days = range(twin.as_of, twin.horizon + 1)
    if "orderPolicy" in action:  # the day the policy starts changes every run
        return [improvement(twin, scenario_list, baseline, dict(action, decideOn=day), base_policy)[0] for day in days]

    shipments = sorted(action.get("expedite") or ())
    policy, policy_from = (base_policy, policy_since(base_policy, twin)) if base_policy else ("due_date", None)

    def landing(arrivals):
        # What the simulator makes of the arrival days: the snapshot day at the earliest,
        # and all days past the horizon are the same "not received".
        return tuple(min(max(arrivals[sid], twin.as_of), twin.horizon + 1) for sid in shipments if sid in arrivals)

    avoided = [0] * len(days)
    for index, arrivals in enumerate(scenario_list):
        unchanged = baseline["late"][index]
        late_for = {landing(arrivals): unchanged}
        for offset, day in enumerate(days):
            moved = apply_action(twin, arrivals, dict(action, decideOn=day))
            key = landing(moved)
            if key not in late_for:
                late_for[key] = twin.run(moved, policy, policy_from)["late"]
            avoided[offset] += unchanged - late_for[key]
    return [total / len(scenario_list) for total in avoided]


def helpful_days(twin, gains, threshold):
    """The decision days on which the gain reaches the threshold. gains[0] is the snapshot day."""
    return [twin.as_of + offset for offset, gain in enumerate(gains) if gain >= threshold]


def decision_window(twin, scenario_list, baseline, action, threshold, base_policy=None):
    """(first, last) decision day on which the action reaches the threshold, or (None, None).
    The action need not reach it on every day in between: see helpful_days."""
    helpful = helpful_days(twin, gains_by_day(twin, scenario_list, baseline, action, base_policy), threshold)
    return (helpful[0], helpful[-1]) if helpful else (None, None)


def candidate_shipments(twin, scenario_list, baseline, expedite_days, min_lead, limit, base_policy=None, skip=()):
    """Open shipments whose expediting avoids the most late orders on its best decision day.
    Screened on a subset of the scenarios; only shipments carrying a component that blocked
    an order in the baseline are tried."""
    subset = scenario_list[:SCREEN_ITERATIONS]
    blocked = set()
    for arrivals in subset[:10]:
        for order in twin.run(arrivals, base_policy or "due_date", policy_since(base_policy, twin) if base_policy else None, detail=True)["orders"]:
            blocked.update(order["blockedBy"])
    base = {"late": baseline["late"][:len(subset)]}
    scored = []
    for sid, shipment in sorted(twin.inbound.items()):
        if sid in skip or not any(item in blocked for item, _ in shipment["lines"]):
            continue
        action = {"expedite": {sid: expedite_days}, "minLeadDays": min_lead}
        gains = gains_by_day(twin, subset, base, action, base_policy)
        if max(gains) > 0:
            scored.append((-max(gains), -gains[0], sid))
    scored.sort()
    return [sid for _, _, sid in scored[:limit]]


def accepted_terms(value):
    """(days, minimum lead days, decision day or None) of an accepted expedite. The terms are
    those the decision was taken with: {"days": n, "minLeadDays": m, "decideOn": "YYYY-MM-DD"}.
    A bare number means n days and a lead of 1; no day means the snapshot day."""
    if isinstance(value, dict):
        return int(value.get("days", 2)), int(value.get("minLeadDays", 1)), to_day(value["decideOn"]) if value.get("decideOn") else None
    return int(value), 1, None


def inspections(twin, scenario_list, base_policy, exposed, urgent_days):
    """Stock kept in a storage zone that has been humid, by zone and item, with the day
    the simulation first picks it and the orders that are shipped from it.

    exposed = [{"lotId", "itemId", "zoneId", "zoneName", "status", "hoursAboveThreshold",
    "peakHumidity"}]: the lots a humid zone puts in question. Humidity changes nothing in
    the simulation and nothing is written off: this only says by when a look is needed,
    which is the earliest day, over all scenarios, that any of the lots is picked.
    """
    on_hand = {lot_id: quantity for lots in twin.lots.values() for _, lot_id, quantity in lots}
    groups = {}
    for lot in exposed or []:
        if lot["lotId"] in on_hand:
            groups.setdefault((lot["zoneId"], lot["itemId"]), []).append(lot)
    if not groups:
        return []
    group_of = {lot["lotId"]: key for key, lots in groups.items() for lot in lots}
    value = {o["id"]: o["value"] for o in twin.orders}
    first = {key: None for key in groups}
    picked_in = {key: 0 for key in groups}
    orders = {key: 0 for key in groups}
    worth = {key: 0.0 for key in groups}
    units = {key: 0.0 for key in groups}
    for arrivals in scenario_list:
        seen = {}
        for pick in twin.run(arrivals, base_policy or "due_date", policy_since(base_policy, twin) if base_policy else None, detail=True)["picks"]:
            key = group_of.get(pick["lot"])
            if key is None:
                continue
            entry = seen.setdefault(key, {"day": pick["day"], "orders": set(), "units": 0.0})
            entry["day"] = min(entry["day"], pick["day"])
            entry["orders"].add(pick["order"])
            entry["units"] += pick["quantity"]
        for key, entry in seen.items():
            picked_in[key] += 1
            first[key] = entry["day"] if first[key] is None else min(first[key], entry["day"])
            orders[key] += len(entry["orders"])
            worth[key] += sum(value.get(o, 0.0) for o in entry["orders"])
            units[key] += entry["units"]
    n = len(scenario_list)
    rows = []
    for key, lots in groups.items():
        if first[key] is None:
            continue  # no order takes this stock within the horizon
        zone = lots[0]
        rows.append({
            "type": "inspect", "zoneId": key[0], "zoneName": zone.get("zoneName") or key[0], "zoneStatus": zone.get("status"),
            "hoursAboveThreshold": zone.get("hoursAboveThreshold"), "peakHumidity": zone.get("peakHumidity"),
            "itemId": key[1], "lots": len(lots), "units": sum(on_hand[lot["lotId"]] for lot in lots),
            "lotIds": sorted(lot["lotId"] for lot in lots),
            "firstPickDay": first[key], "pickedInShare": round(picked_in[key] / n, 2),
            "group": "decide_today" if to_day(first[key]) <= twin.as_of + urgent_days else "can_wait",
            "ordersSupplied": round(orders[key] / n, 2), "valueSupplied": round(worth[key] / n, 2), "unitsPicked": round(units[key] / n, 2),
        })
    rows.sort(key=lambda r: (r["firstPickDay"], -r["valueSupplied"], r["zoneId"], r["itemId"]))
    return rows


def counted(number, noun):
    """A number with its noun the way a person writes it: 1 day, 2 days."""
    return "%d %s" % (number, noun if number == 1 else noun + "s")


def assumption_lines(expedite_days, min_lead_days, inbound_shelf_life, urgent_days, max_shipments):
    """What the plan takes for granted, as sentences for the page."""
    return [
        "Supplier delays are drawn from each supplier's completed shipments before the snapshot; shipments are treated as independent.",
        "An expedite brings a shipment forward by %s and cannot land sooner than %s after the decision." % (counted(expedite_days, "day"), counted(min_lead_days, "day")),
        "Received components are assumed to have %s of shelf life." % counted(inbound_shelf_life, "day"),
        "Only materials limit shipping; labour and dock capacity are not modelled.",
        "A decision counts as urgent when its window closes within %s of the snapshot." % counted(urgent_days, "day"),
        "Not every possible action is evaluated: at most %s offered for expediting, chosen on the first %d scenarios "
        "among shipments that carry a component an order waited for in the first 10 of them, plus one change of priority. This is a shortlist, not a proven best choice."
        % (counted(max_shipments, "shipment") + (" is" if max_shipments == 1 else " are"), SCREEN_ITERATIONS),
    ]


GROUP_RANK = {"decide_today": 0, "can_wait": 1, "no_longer_helps": 2}


def difficulty(baseline_late, action_late, decision, as_of):
    """How much judgement the figures leave to the person deciding.

    baseline_late and action_late are the late counts of the same scenarios without and with
    the action. The label is "trade_off" when some order is made noticeably later, else
    "close_call" when the action helps in fewer than CLEAR_SHARE of the scenarios, else
    "clear"; "none" for an action that no longer helps. The other reasons do not change the
    label: "time_pressure" (today is the last day), "opens_later" (deciding today is too
    early) and "cost_unknown" (an expedite has a price the data does not hold; breakEvenCost
    is the value of the orders it keeps on time, the most it can cost and still pay).
    """
    n = len(baseline_late)
    help_share = sum(1 for before, after in zip(baseline_late, action_late) if after < before) / n
    hurt_share = sum(1 for before, after in zip(baseline_late, action_late) if after > before) / n
    result = {"label": "none", "reasons": [], "helpShare": round(help_share, 2), "hurtShare": round(hurt_share, 2), "breakEvenCost": None}
    if decision["group"] == "no_longer_helps":
        return result
    reasons = result["reasons"]
    if decision["ordersHurtTotal"]:
        reasons.append("trade_off")
    if help_share < CLEAR_SHARE:
        reasons.append("close_call")
    if decision["decideBy"] == as_of:
        reasons.append("time_pressure")
    if decision["helpsFrom"] and decision["helpsFrom"] > as_of:
        reasons.append("opens_later")
    if decision["type"] in ("expedite", "combined"):
        reasons.append("cost_unknown")
        result["breakEvenCost"] = decision["lateValueAvoidedIfDecidedToday"]
    result["label"] = "trade_off" if "trade_off" in reasons else "close_call" if "close_call" in reasons else "clear"
    return result


def ranking_key(decision):
    """Order of the rows: urgency first (the group, then the last day the action works),
    and within the same urgency the action that keeps more money on time, then more orders."""
    return (GROUP_RANK[decision["group"]], decision["decideBy"] or "",
            -decision["lateValueAvoidedIfDecidedToday"], -decision["expectedLateAvoidedIfDecidedToday"])


def plan(twin, model, iterations=200, seed=20261211, expedite_days=2, min_lead_days=1, threshold=1.0, max_shipments=3, urgent_days=URGENT_DAYS, accepted=None, exposed=None, arrival_overrides=None):
    """Baseline risk and the decision clock for a small set of candidate actions.

    accepted = {"expedite": {shipment id: {"days": n, "minLeadDays": m}}, "orderPolicy": name}:
    decisions already taken. They are part of the baseline, keep the terms they were taken
    with whatever the settings of this run, and are not offered again. Each takes effect on
    the day it was agreed for ("decideOn" in the terms of an expedite, "orderPolicyFrom" for
    the policy), never earlier than the snapshot day, which is also the default.

    arrival_overrides = {shipment id: day}: news from a supplier. The shipment arrives on
    that day in every scenario instead of on a day drawn from the supplier's history.
    For trial runs; ValueError for a shipment that is not open.
    """
    arrival_overrides = arrival_overrides or {}
    unknown = sorted(set(arrival_overrides) - set(twin.inbound))
    if unknown:
        raise ValueError("not an open shipment: %s" % ", ".join(unknown))
    accepted = accepted or {}
    in_force = {sid: accepted_terms(terms) for sid, terms in (accepted.get("expedite") or {}).items() if sid in twin.inbound}
    base_policy = accepted.get("orderPolicy") or None
    if base_policy:
        base_policy = InForce(base_policy, max(twin.as_of, to_day(accepted["orderPolicyFrom"])) if accepted.get("orderPolicyFrom") else twin.as_of)
    scenario_list = scenarios(twin, model, iterations, seed)
    if arrival_overrides:
        scenario_list = [dict(arrivals, **arrival_overrides) for arrivals in scenario_list]
    before = None
    if in_force or base_policy:
        before = evaluate(twin, scenario_list)
        for sid, (days, lead, decide_on) in sorted(in_force.items()):
            committed = {"expedite": {sid: days}, "decideOn": max(twin.as_of, decide_on or twin.as_of), "minLeadDays": lead}
            scenario_list = [apply_action(twin, arrivals, committed) for arrivals in scenario_list]
    baseline = evaluate(twin, scenario_list, None, base_policy)
    base_probability = late_probability(baseline)

    # Money: the value of the orders that ship late, averaged over the scenarios like the
    # counts. Planned demand carries the value the snapshot gave it; the part that is in
    # orders customers have already placed is reported separately.
    value = {o["id"]: o["value"] for o in twin.orders}
    placed_value = {o["id"]: o["value"] for o in twin.orders if not o["forecast"]}

    def late_value(evaluation, values=value):
        return sum(values.get(o, 0.0) for late in evaluation["lateOrders"] for o in late) / len(scenario_list)

    base_value, base_placed = late_value(baseline), late_value(baseline, placed_value)
    placed_facts = {
        "placedOrdersInScope": sum(1 for o in twin.orders if not o["forecast"] and o["due"] <= twin.horizon),
        "expectedLatePlacedOrders": round(sum(1 for late in baseline["lateOrders"] for o in late if o in placed_value) / len(scenario_list), 2),
        "alreadyLatePlacedOrders": sum(1 for o in twin.orders if not o["forecast"] and o["due"] < twin.as_of),
    }

    def shipment_facts(sid, days, lead):
        shipment = twin.inbound[sid]
        return {
            "shipmentId": sid, "supplier": shipment["supplier"], "committedArrival": from_day(shipment["committed"]),
            "items": [{"item": item, "quantity": quantity} for item, quantity in shipment["lines"]],
            "expediteDays": days, "minLeadDays": lead,
            "supplierHistory": model.describe(shipment["supplier"]),
        }

    in_effect = [{"type": "expedite", "shipment": shipment_facts(sid, days, lead), "decideOn": from_day(max(twin.as_of, decide_on or twin.as_of))}
                 for sid, (days, lead, decide_on) in sorted(in_force.items())]
    if base_policy:
        in_effect.append({"type": "reallocate", "orderPolicy": str(base_policy), "decideOn": from_day(base_policy.since)})

    actions = []
    for sid in candidate_shipments(twin, scenario_list, baseline, expedite_days, min_lead_days, max_shipments, base_policy, in_force):
        actions.append({"type": "expedite", "expedite": {sid: expedite_days}, "minLeadDays": min_lead_days})
    if not base_policy:
        actions.append({"type": "reallocate", "orderPolicy": "smallest_first"})
    if not base_policy and any(a["type"] == "expedite" for a in actions):
        best = actions[0]
        actions.append({"type": "combined", "expedite": dict(best["expedite"]), "minLeadDays": min_lead_days, "orderPolicy": "smallest_first"})

    decisions = []
    helped = set()  # every order an action that still works helps, not only the listed ones
    for action in actions:
        gain_today, result_today = improvement(twin, scenario_list, baseline, dict(action, decideOn=twin.as_of), base_policy)
        gains = gains_by_day(twin, scenario_list, baseline, action, base_policy)
        helpful = helpful_days(twin, gains, threshold)
        first_day, last_day = (helpful[0], helpful[-1]) if helpful else (None, None)
        # Which orders gain or lose is shown for a decision taken today, or, when the action
        # only starts to help later, on the first day it does.
        shown_day, result_shown = twin.as_of, result_today
        if first_day is not None and first_day > twin.as_of:
            shown_day = first_day
            result_shown = improvement(twin, scenario_list, baseline, dict(action, decideOn=first_day), base_policy)[1]
        if last_day is None:
            group = "no_longer_helps"
        elif last_day <= twin.as_of + urgent_days:
            group = "decide_today"
        else:
            group = "can_wait"
        probability = late_probability(result_shown)
        saved = sorted(((base_probability[o] - probability.get(o, 0.0), o) for o in base_probability), reverse=True)
        worse = sorted(((probability[o] - base_probability.get(o, 0.0), o) for o in probability), reverse=True)
        helped_orders = [o for gain, o in saved if gain >= NOTICEABLE]
        hurt_orders = [o for loss, o in worse if loss >= NOTICEABLE]
        if last_day is not None:
            helped.update(helped_orders)
        decision = {
            "type": action["type"],
            "group": group,
            "helpsFrom": from_day(first_day),
            "decideBy": from_day(last_day),
            # The window is not always unbroken: only these days reach the threshold, and the
            # days between the first and the last that do not are listed apart.
            "helpfulDays": [from_day(day) for day in helpful],
            "gapDays": [from_day(day) for day in range(first_day, last_day + 1) if day not in helpful] if helpful else [],
            "helpsToday": first_day == twin.as_of,
            "expectedLateAvoidedIfDecidedToday": round(gain_today, 2),
            "expectedLateWithAction": round(sum(result_today["late"]) / len(scenario_list), 2),
            "lateValueAvoidedIfDecidedToday": round(base_value - late_value(result_today), 2),
            "lateValueAvoidedPlacedOrders": round(base_placed - late_value(result_today, placed_value), 2),
            "expectedLateValueWithAction": round(late_value(result_today), 2),
            # The lists hold the LISTED_ORDERS most affected orders; the totals count them all.
            "ordersShownForDecisionOn": from_day(shown_day),
            "expectedLateAvoidedOnShownDay": round(gains[shown_day - twin.as_of], 2),
            "lateValueAvoidedOnShownDay": round(base_value - late_value(result_shown), 2),
            "ordersHelpedTotal": len(helped_orders),
            "ordersHurtTotal": len(hurt_orders),
            "ordersHelped": [{"orderId": o, "lateProbabilityBefore": round(base_probability[o], 2), "lateProbabilityAfter": round(probability.get(o, 0.0), 2)}
                             for o in helped_orders[:LISTED_ORDERS]],
            "ordersHurt": [{"orderId": o, "lateProbabilityBefore": round(base_probability.get(o, 0.0), 2), "lateProbabilityAfter": round(probability[o], 2)}
                           for o in hurt_orders[:LISTED_ORDERS]],
        }
        # Counted on the same day as the order lists above.
        decision["difficulty"] = difficulty(baseline["late"], result_shown["late"], decision, from_day(twin.as_of))
        if "expedite" in action:
            sid = next(iter(action["expedite"]))
            decision["shipment"] = shipment_facts(sid, expedite_days, min_lead_days)
        if "orderPolicy" in action:
            decision["orderPolicy"] = action["orderPolicy"]
        decisions.append(decision)

    decisions.sort(key=ranking_key)

    at_risk = sorted(((p, o) for o, p in base_probability.items()), reverse=True)
    due = {o["id"]: o["due"] for o in twin.orders}
    result = {
        "asOf": from_day(twin.as_of), "horizon": from_day(twin.horizon), "seed": seed,
        "threshold": threshold, "urgentDays": urgent_days,
        "baseline": dict(summarize(twin, baseline), expectedLateValue=round(base_value, 2), expectedLateValuePlacedOrders=round(base_placed, 2), **placed_facts),
        # Decisions already taken, and what the outlook was without them.
        "decisionsInEffect": in_effect,
        "beforeDecisions": {"expectedLate": round(sum(before["late"]) / len(scenario_list), 2)} if before else None,
        "decisions": decisions,
        # Stock in a humid storage zone and the day it is first picked: look at it before then.
        "inspections": inspections(twin, scenario_list, base_policy, exposed, urgent_days),
        # Orders likely to be late that none of the evaluated actions helps.
        "notHelpedByAnyAction": [{"orderId": o, "due": from_day(due[o]), "lateProbability": round(p, 2), "alreadyPastDue": due[o] < twin.as_of}
                                 for p, o in at_risk if p >= 0.5 and o not in helped],
        "assumptions": assumption_lines(expedite_days, min_lead_days, twin.inbound_shelf_life, urgent_days, max_shipments),
        "warnings": list(twin.warnings),
    }
    if arrival_overrides:
        result["arrivalOverrides"] = [{"shipmentId": sid, "supplier": twin.inbound[sid]["supplier"], "committed": from_day(twin.inbound[sid]["committed"]), "arrival": from_day(day)}
                                      for sid, day in sorted(arrival_overrides.items())]
    return result


def action_key(decision):
    """What a decision acts on, the same in two plans: its type and its shipment or policy."""
    return decision["type"], (decision.get("shipment") or {}).get("shipmentId"), decision.get("orderPolicy")


def compare(before, after):
    """What differs between two plans of the same snapshot, for example without and with news
    from a supplier: the expected late orders and their value, and every action whose group
    or last day changed, or that only one of the plans offers. Changes nothing."""
    def figure(name):
        old, new = before["baseline"].get(name), after["baseline"].get(name)
        return None if old is None or new is None else {"before": old, "after": new, "change": round(new - old, 2)}

    def facts(decision):
        return decision and {"group": decision["group"], "helpsFrom": decision["helpsFrom"], "decideBy": decision["decideBy"],
                             "expectedLateAvoidedIfDecidedToday": decision["expectedLateAvoidedIfDecidedToday"],
                             "lateValueAvoidedIfDecidedToday": decision["lateValueAvoidedIfDecidedToday"]}

    old = {action_key(d): d for d in before["decisions"]}
    new = {action_key(d): d for d in after["decisions"]}
    moved = []
    for key in list(new) + [k for k in old if k not in new]:
        was, now = old.get(key), new.get(key)
        if was and now and (was["group"], was["decideBy"]) == (now["group"], now["decideBy"]):
            continue
        shown = now or was
        entry = {"type": shown["type"], "before": facts(was), "after": facts(now)}
        for name in ("shipment", "orderPolicy"):
            if name in shown:
                entry[name] = shown[name]
        moved.append(entry)
    return {"expectedLate": figure("expectedLate"), "expectedLateValue": figure("expectedLateValue"),
            "decisions": moved, "unchanged": len(new) - sum(1 for d in moved if d["after"] and d["before"]) - sum(1 for d in moved if d["after"] and not d["before"])}
