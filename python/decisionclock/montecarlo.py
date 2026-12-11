"""Monte Carlo over supplier delays for the warehouse twin.

Delay model: for each supplier, the empirical list of (actual arrival day - committed
arrival day) of its completed shipments before the snapshot, early arrivals included.
A scenario draws one delay per open shipment. Every strategy is evaluated on the same
list of scenarios (common random numbers), so a difference between strategies comes from
the strategy, not from luck.

These are historical frequencies applied forward, with shipments treated as independent.
They describe the model, not a guaranteed forecast.
"""
import random

from .twin import ORDER_POLICIES, from_day

MIN_SAMPLE = 10


class DelayModel:
    """history = {supplier: [delay in days, ...]}"""

    def __init__(self, history):
        # Sorted, so that the result does not depend on the order the rows were read in.
        self.history = {supplier: sorted(delays) for supplier, delays in sorted(history.items()) if delays}
        self.pooled = sorted(d for delays in self.history.values() for d in delays)

    def delays_for(self, supplier):
        """(delays, basis): the supplier's own history, or the pooled one when it is too short."""
        own = self.history.get(supplier, [])
        if len(own) >= MIN_SAMPLE:
            return own, "supplier"
        if self.pooled:
            return self.pooled, "pooled"
        return [0], "none"

    def describe(self, supplier):
        delays, basis = self.delays_for(supplier)
        ordered = sorted(delays)
        return {
            "basis": basis,
            "sampleSize": len(delays) if basis != "none" else 0,
            "lateShare": round(sum(1 for d in delays if d > 0) / len(delays), 3),
            "meanDaysLate": round(sum(max(d, 0) for d in delays) / len(delays), 2),
            "p50DaysLate": max(ordered[len(ordered) // 2], 0),
            "p90DaysLate": max(ordered[min(len(ordered) - 1, int(len(ordered) * 0.9))], 0),
        }

    def possible_arrivals(self, shipment, as_of):
        """The arrival days an open shipment is drawn from, each equally likely. It has not
        arrived by the snapshot, so only delays that put the arrival after the snapshot day
        are possible. Empty when the shipment is overdue by more than anything in the history."""
        delays, _ = self.delays_for(shipment["supplier"])
        return [shipment["committed"] + d for d in delays if shipment["committed"] + d > as_of]

    def sample_arrival(self, rng, shipment, as_of):
        """Arrival day of an open shipment: one of possible_arrivals, or, when there is none,
        its ETA or the day after the snapshot, whichever is later."""
        possible = self.possible_arrivals(shipment, as_of)
        if possible:
            return rng.choice(possible)
        return max(shipment["eta"] or 0, as_of + 1)


def scenarios(twin, model, iterations, seed):
    """A list of {shipment id: arrival day}. Same arguments, same list."""
    rng = random.Random(seed)
    order = sorted(twin.inbound)
    return [{sid: model.sample_arrival(rng, twin.inbound[sid], twin.as_of) for sid in order} for _ in range(iterations)]


def apply_action(twin, arrivals, action):
    """Arrival days after an action; the input is not changed.

    action = {"expedite": {shipment id: days}, "decideOn": day, "minLeadDays": n}
    An expedite decided on day d cannot land before d + minLeadDays and never makes a
    shipment later than it would have been.
    """
    expedite = (action or {}).get("expedite")
    if not expedite:
        return arrivals
    decide_on = action.get("decideOn", twin.as_of)
    earliest = decide_on + int(action.get("minLeadDays", 1))
    changed = dict(arrivals)
    for sid, days in expedite.items():
        if sid in changed:
            changed[sid] = min(changed[sid], max(changed[sid] - int(days), earliest))
    return changed


class InForce(str):
    """The name of an order policy already decided on, with the day it starts."""

    def __new__(cls, name, since=None):
        policy = str.__new__(cls, name)
        policy.since = since
        return policy


def policy_since(base_policy, twin):
    """The day a policy already in force starts: its own day, or the snapshot day."""
    return getattr(base_policy, "since", None) or twin.as_of


def evaluate(twin, scenario_list, action=None, base_policy=None):
    """Runs every scenario under one action. Returns the late count and late order ids per scenario.

    base_policy is an order policy already in force from the snapshot day; an action that
    names no policy of its own runs under it.
    """
    action = action or {}
    policy = action.get("orderPolicy", "due_date")
    if policy not in ORDER_POLICIES:
        raise ValueError("Unknown order policy: %s" % policy)
    policy_from = action.get("decideOn") if policy != "due_date" else None
    if policy == "due_date" and base_policy:
        if base_policy not in ORDER_POLICIES:
            raise ValueError("Unknown order policy: %s" % base_policy)
        policy, policy_from = base_policy, policy_since(base_policy, twin)
    counts, late_sets = [], []
    for arrivals in scenario_list:
        result = twin.run(apply_action(twin, arrivals, action), policy, policy_from)
        counts.append(result["late"])
        late_sets.append(result["lateOrders"])
    return {"late": counts, "lateOrders": late_sets}


def quantile(values, q):
    """Nearest-rank quantile of a non-empty list."""
    ordered = sorted(values)
    rank = max(1, -(-len(ordered) * q // 1))  # ceil
    return ordered[int(rank) - 1]


def late_probability(evaluation):
    """{order id: share of scenarios in which it is late}"""
    n = len(evaluation["lateOrders"])
    counts = {}
    for late in evaluation["lateOrders"]:
        for order_id in late:
            counts[order_id] = counts.get(order_id, 0) + 1
    return {order_id: count / n for order_id, count in counts.items()}


def summarize(twin, evaluation):
    late = evaluation["late"]
    n = len(late)
    return {
        "iterations": n,
        "ordersInScope": twin.in_scope,
        "alreadyLateAtSnapshot": twin.already_late,
        "expectedLate": round(sum(late) / n, 2),
        "p50Late": quantile(late, 0.5),
        "p90Late": quantile(late, 0.9),
        "minLate": min(late),
        "maxLate": max(late),
        "expectedOnTimeRate": round(100 * (1 - sum(late) / n / twin.in_scope), 1) if twin.in_scope else None,
    }


def weighted_score(on_time_by_scenario, weights, orders, penalty, action_cost=0.0):
    """Expected on-time orders and expected cost of one strategy over weighted scenarios."""
    if len(on_time_by_scenario) != len(weights) or abs(sum(weights) - 1) > 1e-9:
        raise ValueError("One weight per scenario is needed and the weights must add up to 1.")
    expected_on_time = sum(w * v for w, v in zip(weights, on_time_by_scenario))
    return {"expectedOnTime": expected_on_time, "expectedCost": (orders - expected_on_time) * penalty + action_cost}


def choose(strategies, weights, orders, penalty, budget=None):
    """Lowest expected cost among strategies within budget; ties go to the cheaper action,
    then to the name. strategies = {name: {"onTime": [...], "cost": x}}; cost None = unknown,
    such a strategy is scored without its cost and flagged."""
    scored = []
    for name, strategy in strategies.items():
        cost = strategy.get("cost")
        if budget is not None and cost is not None and cost > budget:
            continue
        score = weighted_score(strategy["onTime"], weights, orders, penalty, cost or 0.0)
        scored.append((score["expectedCost"], cost or 0.0, name, score, cost is None))
    if not scored:
        return None
    scored.sort()
    best = scored[0]
    return {"name": best[2], "expectedOnTime": best[3]["expectedOnTime"], "expectedCost": best[0], "costUnknown": best[4],
            "ranking": [s[2] for s in scored]}
