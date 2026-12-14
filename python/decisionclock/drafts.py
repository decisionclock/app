"""Drafts of the messages a decision leads to. A person reads, edits and sends them: nothing
here sends anything.

Every draft is first written from a template, using only facts of a stored simulation
result. With the optional model set up, the model may reword it; its text is used only if
it says nothing the facts do not (no other number, date or identifier) and leaves none of
the template's out. Otherwise the template stands, and the answer says so.

Two kinds:
    supplier_expedite  asks the supplier of one shipment to deliver it sooner;
    customer_delay     tells the customer of one order that it is likely to ship late.
"""
import json
from datetime import date, timedelta

from . import llm

KINDS = ("supplier_expedite", "customer_delay")
MAX_TONE = 200
MAX_DRAFT = 2000

REWORD_SYSTEM = """You polish a short business message for a warehouse team. The user message is a JSON object with "draft" (the message to polish), "facts" (everything that is known) and optionally "tone" (how the sender would like it to sound).

Rewrite the draft so that it reads well. Keep every date, quantity, name and identifier exactly as written in the draft. Add no fact, number, date, promise or reason that is not in the draft. Keep it about as short as the draft. Answer with the message text only: no preface, no explanation, no subject line."""


def written(day):
    """An ISO date the way a letter writes it: 15 December 2026."""
    d = date.fromisoformat(day)
    return "%d %s %d" % (d.day, d.strftime("%B"), d.year)


def quantity(value):
    return str(int(value)) if float(value).is_integer() else str(value)


def supplier_expedite(result, shipment_id):
    """(subject, text, facts) of a request to deliver one shipment sooner, or None when the
    result offers no expedite of that shipment."""
    decision = next((d for d in result.get("decisions", []) if d.get("shipment") and d["shipment"]["shipmentId"] == shipment_id and d["type"] in ("expedite", "combined")), None)
    if decision is None or decision["group"] == "no_longer_helps":
        return None
    shipment = decision["shipment"]
    decided_on = date.fromisoformat(decision.get("ordersShownForDecisionOn") or result["asOf"])
    promised = date.fromisoformat(shipment["committedArrival"])
    lead = timedelta(days=shipment["minLeadDays"])
    wanted = max(promised - timedelta(days=shipment["expediteDays"]), decided_on + lead)
    # A later decision can still help, but may require a different delivery date.
    reply_by = min(date.fromisoformat(decision["decideBy"]), wanted - lead)
    items = ", ".join("%s x %s" % (quantity(i["quantity"]), i.get("name") or i["item"]) for i in shipment["items"])
    supplier = shipment.get("supplierName") or shipment["supplier"]
    facts = {"supplier": supplier, "shipmentId": shipment_id, "items": [{"name": i.get("name") or i["item"], "quantity": i["quantity"]} for i in shipment["items"]],
             "promisedArrival": written(shipment["committedArrival"]), "requestedArrival": written(wanted.isoformat()), "replyBy": written(reply_by.isoformat())}
    subject = "Earlier delivery of shipment %s" % shipment_id
    text = ("Hello,\n\n"
            "We are writing about shipment %s, promised for %s: %s.\n\n"
            "Could you deliver it by %s? Several of our holiday orders are waiting for these components.\n\n"
            "Please let us know by %s whether the earlier date is possible. If it is possible only at an extra charge, tell us the charge and we will confirm.\n\n"
            "Thank you."
            % (shipment_id, facts["promisedArrival"], items, facts["requestedArrival"], facts["replyBy"]))
    return subject, text, facts


def customer_delay(result, order_id):
    """(subject, text, facts) of a notice that one placed order is likely to ship late, or None
    when the order is not among those no evaluated action helps, or is planned demand."""
    row = next((o for o in result.get("notHelpedByAnyAction", []) if o["orderId"] == order_id and not o.get("planned")), None)
    if row is None:
        return None
    kits = ", ".join("%s x %s" % (quantity(k["quantity"]), k["product"]) for k in row.get("kits", []))
    facts = {"customer": row.get("customer"), "orderId": order_id, "kits": row.get("kits", []), "dueDate": written(row["due"])}
    subject = "Your order %s" % order_id
    text = ("Hello,\n\n"
            "We are writing about your order %s%s, due to ship on %s.\n\n"
            "Components for it are arriving later than our suppliers promised, and the order is likely to ship after that date. We are sorry.\n\n"
            "We do not have a firm new date yet. We will write again as soon as the components are in our warehouse.\n\n"
            "Thank you for your patience."
            % (order_id, " (%s)" % kits if kits else "", facts["dueDate"]))
    return subject, text, facts


TEMPLATES = {"supplier_expedite": supplier_expedite, "customer_delay": customer_delay}


def check_rewording(text, template, facts):
    """Why a model's rewording cannot be used, or None when it can."""
    if not isinstance(text, str) or not text.strip():
        return "empty"
    if len(text) > MAX_DRAFT:
        return "too_long"
    extra = llm.ungrounded(text, [template, facts])
    if extra:
        return "adds:" + ",".join(extra[:5])
    missing = sorted(llm.claims(template) - llm.claims(text))
    if missing:
        return "drops:" + ",".join(missing[:5])
    return None


def draft(result, kind, target, config, tone="", complete=llm.complete):
    """{"kind", "target", "subject", "text", "source", "facts", "provider", "mock", "rejected"} or
    None when the result has nothing to write about for that target.
    source is "template" or "model"; "rejected" says why a model's text was not used."""
    made = TEMPLATES[kind](result, target)
    if made is None:
        return None
    subject, template, facts = made
    out = {"kind": kind, "target": target, "resultId": result.get("id"), "subject": subject, "text": template, "source": "template", "facts": facts,
           "provider": config.get("provider"), "mock": bool(config.get("mock")), "rejected": None}
    if not config.get("available"):
        return out
    task = {"task": "reword", "draft": template, "facts": facts}
    if tone:
        task["tone"] = str(tone)[:MAX_TONE]
    text, reason = complete(config, REWORD_SYSTEM, json.dumps(task, ensure_ascii=False))
    if text is None:
        out["rejected"] = "no_answer:" + str(reason)
        return out
    problem = check_rewording(text, template, facts)
    if problem:
        out["rejected"] = problem
        return out
    out.update(text=text.strip(), source="model")
    return out


def draft_json(payload):
    """JSON in, JSON out: {"result", "kind", "target", "tone", "overrides"} -> draft, or {"found": false}."""
    request = json.loads(payload)
    made = draft(request["result"], request["kind"], request["target"], llm.settings(request.get("overrides")), request.get("tone") or "")
    return json.dumps(dict(made, found=True) if made else {"found": False})
