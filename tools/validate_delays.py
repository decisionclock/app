"""Temporal validation of the supplier delay forecast on the contest shipments.

The decision clock draws the arrival of every open shipment from its supplier's past delays
(python/decisionclock/montecarlo.py, DelayModel). This script asks how good that forecast
is, using only what was known on the day of the forecast:

    python3 tools/validate_delays.py > docs/DELAY_VALIDATION.md

Everything is computed from data/contest/supplyShipments.csv with fixed cutoffs; nothing is
random and nothing is read from SCO, so anyone with the data can repeat it.

What it is not: a validation of the warehouse twin or of the late-order forecasts. Those
need the state of the warehouse on a past day and what then happened to the orders; the
contest data holds one snapshot. See "Limits" in the output.
"""
import csv
import os
import sys
from datetime import date, timedelta

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "python"))
from decisionclock.montecarlo import DelayModel  # noqa: E402

DATA = os.path.join(ROOT, "data", "contest")
# Outcomes are known for the days before the snapshot; the snapshot day itself is incomplete.
SNAPSHOT = "2026-12-11"
# Part A: one split, the same as the first diagnostic of 11 December.
SPLIT = "2026-12-01"
# Part B: forecasts made on these days, three days apart, each from what was known that day.
CUTOFFS = ("2026-11-27", "2026-11-30", "2026-12-03", "2026-12-06")
HORIZONS = (1, 2, 3, 4)
BINS = ((0.0, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.0))


def day(text):
    return date.fromisoformat(text[:10]).toordinal() if text else None


def load(directory=DATA):
    """Shipments as {"id", "supplier", "shipped", "committed", "eta", "delivered"}, days as ordinals."""
    with open(os.path.join(directory, "supplyShipments.csv"), newline="", encoding="utf-8-sig") as f:
        return [{"id": r["ID"], "supplier": r["SupplierId"], "shipped": day(r["ShipDate"]), "committed": day(r["CommittedDeliveryDate"]),
                 "eta": day(r["ETA"]), "delivered": day(r["DeliveryDate"])} for r in csv.DictReader(f)]


def history(rows, before):
    """{supplier: [delay in days]} of the shipments delivered before the day `before`: all
    that a forecast made that day may know. The same rule as the application's history."""
    known = {}
    for r in rows:
        if r["delivered"] is not None and r["delivered"] < before:
            known.setdefault(r["supplier"], []).append(r["delivered"] - r["committed"])
    return known


def median(values):
    """The middle value the way DelayModel.describe takes it."""
    ordered = sorted(values)
    return ordered[len(ordered) // 2]


def mean(values):
    values = list(values)
    return sum(values) / len(values) if values else float("nan")


def brier(pairs):
    """Mean squared difference between a probability and what happened (0 or 1). Lower is better."""
    return mean((p - int(happened)) ** 2 for p, happened in pairs)


def late_share(delays):
    return sum(1 for d in delays if d > 0) / len(delays)


def unconditional(rows, split, end):
    """Part A. The delay distribution of each supplier learnt from deliveries before `split`,
    tested on shipments shipped on or after it. Shipments not delivered before `end` have no
    delay yet: those already past their committed day are known to be late and are counted
    in the late-or-not scores; the rest are left out and counted."""
    known = history(rows, split)
    model = DelayModel(known)
    pooled = model.pooled
    later = [r for r in rows if r["shipped"] >= split]
    done = [r for r in later if r["delivered"] is not None and r["delivered"] < end]
    unfinished = [r for r in later if r not in done]
    # A delivery on the last known day or later, or none at all, after a committed day that has passed: late for certain.
    overdue = [r for r in unfinished if r["committed"] < end]
    actual = [r["delivered"] - r["committed"] for r in done]

    def scores(group, lateness):
        own = [(late_share(model.delays_for(r["supplier"])[0]), late) for r, late in zip(group, lateness)]
        return {
            "n": len(group), "observedLate": mean(int(late) for late in lateness), "predictedLate": mean(p for p, _ in own),
            "brierSupplier": brier(own), "brierPooled": brier((late_share(pooled), late) for late in lateness),
            "brierNever": brier((0.0, late) for late in lateness),
        }

    return {
        "train": sum(len(v) for v in known.values()), "test": len(done), "unfinished": len(unfinished), "unfinishedOverdue": len(overdue),
        "maeSupplierMedian": mean(abs(d - median(model.delays_for(r["supplier"])[0])) for r, d in zip(done, actual)),
        "maePooledMedian": mean(abs(d - median(pooled)) for d in actual),
        "maeCommitted": mean(abs(d) for d in actual),
        "completed": scores(done, [d > 0 for d in actual]),
        "withOverdue": scores(done + overdue, [d > 0 for d in actual] + [True] * len(overdue)),
    }


def arrival_days(model, shipment, cutoff, basis="supplier"):
    """The arrival days the application would draw from for a shipment still open on `cutoff`,
    each equally likely: DelayModel.possible_arrivals, and its fallback (the ETA or the next
    day) when the shipment is overdue by more than anything in the history."""
    if basis == "pooled":
        model = DelayModel({"all": model.pooled})
        shipment = dict(shipment, supplier="all")
    possible = model.possible_arrivals(shipment, cutoff)
    return possible or [max(shipment["eta"] or 0, cutoff + 1)]


def conditional(rows, cutoff, end, horizons=HORIZONS):
    """Part B, one forecast day. Known that day: deliveries before it. Forecast: every
    shipment shipped by that day and not delivered by its end.

    Two scores, both free of the bias of looking only at finished shipments:
    - "arrived within h days of the forecast" is known for every shipment, delivered or
      not, as long as cutoff + h is before `end`;
    - the error of the point forecast (the median arrival day) is exact for delivered
      shipments and a lower bound for the others.
    """
    model = DelayModel(history(rows, cutoff))
    open_ = [r for r in rows if r["shipped"] <= cutoff and (r["delivered"] is None or r["delivered"] > cutoff)]
    events = {name: [] for name in ("supplier", "pooled", "committed", "eta")}
    points = {name: [] for name in ("supplier", "pooled", "committed", "eta")}
    censored = 0
    for r in open_:
        days = {"supplier": arrival_days(model, r, cutoff), "pooled": arrival_days(model, r, cutoff, "pooled"),
                # The plain baselines: the supplier keeps its promise, or its own ETA; a day already past means "tomorrow".
                "committed": [max(r["committed"], cutoff + 1)], "eta": [max(r["eta"] or r["committed"], cutoff + 1)]}
        delivered = r["delivered"] if r["delivered"] is not None and r["delivered"] < end else None
        censored += delivered is None
        for name, possible in days.items():
            for h in horizons:
                if cutoff + h < end:
                    events[name].append((sum(1 for d in possible if d <= cutoff + h) / len(possible), delivered is not None and delivered <= cutoff + h))
            guess = median(possible)
            # Not delivered before `end`: it arrives on `end` at the earliest.
            points[name].append((abs(delivered - guess), True) if delivered is not None else (max(end - guess, 0), False))
    return {"cutoff": cutoff, "train": sum(len(v) for v in model.history.values()), "open": len(open_), "censored": censored, "events": events, "points": points}


def calibration(pairs):
    """[(low, high, n, mean predicted, observed share)] by probability bin; empty bins left out."""
    table = []
    for low, high in BINS:
        inside = [(p, happened) for p, happened in pairs if low <= p < high or (high == 1.0 and p == 1.0)]
        if inside:
            table.append((low, high, len(inside), mean(p for p, _ in inside), mean(int(h) for _, h in inside)))
    return table


def iso(ordinal):
    return date.fromordinal(ordinal).isoformat()


def report(rows, out=sys.stdout):
    say = lambda text="": print(text, file=out)  # noqa: E731
    end, split = day(SNAPSHOT), day(SPLIT)
    a = unconditional(rows, split, end)
    runs = [conditional(rows, day(c), end) for c in CUTOFFS]
    names = {"supplier": "Supplier history, given it has not arrived (the application)", "pooled": "All suppliers together, given it has not arrived",
             "committed": "The committed date is kept (a yes-or-no forecast)", "eta": "The supplier's ETA is kept (a yes-or-no forecast)"}

    say("# How good is the supplier delay forecast?")
    say()
    say("Generated by `python3 tools/validate_delays.py > docs/DELAY_VALIDATION.md` from `data/contest/supplyShipments.csv` "
        "(%d shipments, shipped %s to %s). Nothing here is random; the same data gives the same file." % (len(rows), iso(min(r["shipped"] for r in rows)), iso(max(r["shipped"] for r in rows))))
    say()
    def versus(mine, other):
        return "better than" if mine < other - 5e-5 else "worse than" if mine > other + 5e-5 else "the same as"

    def pooled_events(name):
        return [pair for run in runs for pair in run["events"][name]]

    def exact(name):
        return mean(error for run in runs for error, known in run["points"][name] if known)

    score = {name: brier(pooled_events(name)) for name in names}
    say("**In short.**")
    say()
    say("- **The forecast the application makes** (the arrival of a shipment that has not come yet, drawn from past delays) scored %s taking the committed date as certain and %s taking the supplier's ETA: "
        "Brier %.4f against %.4f and %.4f; the expected arrival day was off by %.2f days against %.2f and %.2f."
        % (versus(score["supplier"], score["committed"]), versus(score["supplier"], score["eta"]), score["supplier"], score["committed"], score["eta"], exact("supplier"), exact("committed"), exact("eta")))
    say("- **A supplier's own history** scored %s the history of all suppliers taken together (%.4f against %.4f). On this data, telling suppliers apart adds nothing that the scores show."
        % (versus(score["supplier"], score["pooled"]), score["supplier"], score["pooled"]) if score["supplier"] >= score["pooled"] - 5e-5 else
        "- **A supplier's own history** scored better than the history of all suppliers taken together (%.4f against %.4f)." % (score["supplier"], score["pooled"]))
    say("- **Lateness is understated.** Taken as it stands, before anything is known about the shipment's journey, the supplier's history gives it a %.0f%% chance of being late on average; %.0f%% of the delivered ones were, "
        "and %.0f%% once the undelivered ones already past their date are counted. The supplier's median delay predicts the delay %s simply assuming the committed date (%.3f against %.3f days)."
        % (100 * a["completed"]["predictedLate"], 100 * a["completed"]["observedLate"], 100 * a["withOverdue"]["observedLate"], versus(a["maeSupplierMedian"], a["maeCommitted"]), a["maeSupplierMedian"], a["maeCommitted"]))
    say("- **What this does not cover.** The late-order figures of the decision clock are not validated against outcomes: the data has none after the snapshot. "
        "Read the clock as \"what the plan looks like if suppliers behave as they did in these three weeks\", not as a tested forecast.")
    say()
    say("## A. The delay distribution, one split")
    say()
    say("Learnt from the %d shipments delivered before %s; tested on the %d shipments shipped on or after that day and delivered before %s."
        % (a["train"], SPLIT, a["test"], SNAPSHOT))
    say()
    say("| Predicting the delay of a shipment by | Mean absolute error, days |")
    say("|---|---|")
    say("| the median delay of its supplier | %.3f |" % a["maeSupplierMedian"])
    say("| the median delay of all suppliers | %.3f |" % a["maePooledMedian"])
    say("| zero: the committed date is kept | %.3f |" % a["maeCommitted"])
    say()
    for title, key in (("Delivered shipments only (%d)" % a["completed"]["n"], "completed"),
                       ("With the %d not yet delivered whose committed day had already passed, which are late for certain (%d)" % (a["unfinishedOverdue"], a["withOverdue"]["n"]), "withOverdue")):
        s = a[key]
        say("**%s.** Late in fact: %.2f%%. Late according to the supplier's history, on average: %.2f%%." % (title, 100 * s["observedLate"], 100 * s["predictedLate"]))
        say()
        say("| Probability of being late taken from | Brier score (lower is better) |")
        say("|---|---|")
        say("| the supplier's own history | %.4f |" % s["brierSupplier"])
        say("| all suppliers together | %.4f |" % s["brierPooled"])
        say("| nobody is ever late | %.4f |" % s["brierNever"])
        say()
    say("%d shipments of the test period were not delivered before %s. %d of them were past their committed day, so they are known to be late and are added in the second table; "
        "the other %d have no outcome yet and are left out. Looking only at delivered shipments understates lateness: the slow ones are the ones still on their way."
        % (a["unfinished"], SNAPSHOT, a["unfinishedOverdue"], a["unfinished"] - a["unfinishedOverdue"]))
    say()
    say("## B. The forecast the application makes, on four past days")
    say()
    say("On each day the model is built from the deliveries before it, exactly as the application builds it from the deliveries before the snapshot, and forecasts every shipment "
        "shipped by that day and not delivered by its end. A shipment open on two of the days is forecast twice, from two states of knowledge.")
    say()
    say("| Forecast day | Deliveries known | Open shipments | Of them not delivered before %s |" % SNAPSHOT)
    say("|---|---|---|---|")
    for run in runs:
        say("| %s | %d | %d | %d |" % (iso(run["cutoff"]), run["train"], run["open"], run["censored"]))
    say()
    say("**Will it have arrived within 1 to %d days?** This is known for every shipment, delivered or not, so nothing is left out (%d forecasts)."
        % (max(HORIZONS), len(runs[0]["events"]["supplier"]) and sum(len(run["events"]["supplier"]) for run in runs)))
    say()
    say("| Arrival day taken from | Brier score (lower is better) |")
    say("|---|---|")
    for name in ("supplier", "pooled", "committed", "eta"):
        say("| %s | %.4f |" % (names[name], brier([pair for run in runs for pair in run["events"][name]])))
    say()
    say("Calibration of the application's forecast: when it gives a probability in the range on the left, how often the shipment did arrive.")
    say()
    say("| Predicted probability | Forecasts | Mean predicted | Arrived in fact |")
    say("|---|---|---|---|")
    for low, high, n, predicted, observed in calibration([pair for run in runs for pair in run["events"]["supplier"]]):
        say("| %d%% to %d%% | %d | %.1f%% | %.1f%% |" % (round(100 * low), round(100 * high), n, 100 * predicted, 100 * observed))
    say()
    table = calibration(pooled_events("supplier"))
    if len(table) > 1:
        say("In the lowest range it said %.0f%% and %.0f%% arrived; in the highest it said %.0f%% and %.0f%% arrived. A forecast that is too sure at both ends is %s."
            % (100 * table[0][3], 100 * table[0][4], 100 * table[-1][3], 100 * table[-1][4],
               "what these figures show" if table[0][4] > table[0][3] and table[-1][4] < table[-1][3] else "not what these figures show"))
        say()
    say("**How far off is the expected arrival day?** The point forecast is the median of the possible arrival days. For a shipment not delivered before %s "
        "the error is at least the distance to that day, so the second column is a lower bound." % SNAPSHOT)
    say()
    say("| Arrival day taken from | Mean absolute error, delivered shipments, days | At least, all shipments, days |")
    say("|---|---|---|")
    for name in ("supplier", "pooled", "committed", "eta"):
        every = [error for run in runs for error, _ in run["points"][name]]
        delivered = [error for run in runs for error, exact in run["points"][name] if exact]
        say("| %s | %.3f (%d) | %.3f (%d) |" % (names[name], mean(delivered), len(delivered), mean(every), len(every)))
    say()
    say("## Limits")
    say()
    say("- **Three weeks of contest data.** The shipments span %s to %s. These are the data of a contest, not the record of a real supplier base, and one period cannot show whether a supplier's habits last."
        % (iso(min(r["shipped"] for r in rows)), iso(max(r["shipped"] for r in rows))))
    say("- **Delays only.** This checks the arrival forecast for one shipment at a time. Shipments are drawn independently in the application; whether suppliers are late together is not tested.")
    say("- **Not the late-order forecast.** How many orders ship late depends on the warehouse twin as well: stock, bills of materials, the order of picking. Testing it needs the stock and the open orders "
        "on a past day and what happened to those orders afterwards. The contest data holds the stock of one day, the snapshot, and no outcome after it, so the late-order probabilities are not validated against outcomes. "
        "Passing tests and a repeatable example show that the calculation is consistent, not that it is accurate.")
    say("- **Planned demand is not an outcome.** Orders taken from the demand plan are assumptions about orders nobody has placed. Their lateness can never be checked against what happened; only placed orders can, once outcomes exist.")
    say("- **The effect of an expedite is assumed.** That a supplier asked today delivers two days sooner is a rule of the model, not something the data shows.")


if __name__ == "__main__":
    report(load())
