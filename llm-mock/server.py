"""A stand-in for a language model API, for demos and tests without a key or internet access.

It answers in two wire formats, the Anthropic Messages API (POST /v1/messages) and the
OpenAI-compatible chat completions API (POST /v1/chat/completions), so that both adapters
of python/decisionclock/llm.py are exercised over real HTTP.

It is not a model. It handles the two tasks the application sends, with fixed rules.
Reading a supplier's message: the shipment is the open shipment whose id or supplier name
the message mentions, the date is the first date written in it. Rewording a draft: a few
fixed phrases are replaced, every fact stays. Everything it returns is labelled "mock".
A marker in the supplier's message, or in the tone asked for a draft, makes it misbehave
on purpose, to show that the application checks what a model says:

    [mock: invent]   names a shipment that does not exist
    [mock: wrong]    gives a date and a quote that are not in the message;
                     in a draft, promises a discount nobody offered
    [mock: drop]     leaves the dates out of a draft
    [mock: garbage]  answers with prose, not JSON
    [mock: refuse]   declines to answer
    [mock: error]    answers HTTP 500
    [mock: slow]     answers after MOCK_SLOW_SECONDS (default 30)
"""
import json
import os
import re
import time
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODEL = "mock-extractor"
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
MONTH = "(%s)" % "|".join("%s|%s" % (m, m[:3]) for m in MONTHS)
DATES = [
    (re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b"), lambda m, today: (int(m.group(1)), int(m.group(2)), int(m.group(3)))),
    (re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?%s\b\.?(?:,?\s+(\d{4}))?" % MONTH, re.I),
     lambda m, today: (int(m.group(3)) if m.group(3) else None, month_number(m.group(2)), int(m.group(1)))),
    (re.compile(r"\b%s\b\.?\s+(\d{1,2})(?:st|nd|rd|th)?\b(?:,?\s+(\d{4}))?" % MONTH, re.I),
     lambda m, today: (int(m.group(3)) if m.group(3) else None, month_number(m.group(1)), int(m.group(2)))),
]


def month_number(word):
    return next(i + 1 for i, m in enumerate(MONTHS) if m.startswith(word.lower()[:3]))


def find_date(text, today):
    """(ISO date, the text it was written as) of the earliest-placed date in the text, or (None, None).
    A date written without a year is the next such day from today on."""
    best = None
    for pattern, read in DATES:
        for match in pattern.finditer(text):
            year, month, day = read(match, today)
            try:
                if year is None:
                    found = date(today.year, month, day)
                    if found < today:
                        found = date(today.year + 1, month, day)
                else:
                    found = date(year, month, day)
            except ValueError:
                continue
            if best is None or match.start() < best[0]:
                best = (match.start(), found.isoformat(), match.group(0))
    return (best[1], best[2]) if best else (None, None)


def sentence_with(text, fragment):
    """The sentence of the text that holds the fragment, as written."""
    at = text.find(fragment)
    if at < 0:
        return ""
    start = max(text.rfind(mark, 0, at) for mark in (". ", "! ", "? ", "\n")) + 1
    ends = [text.find(mark, at) for mark in (". ", "! ", "? ", "\n")]
    end = min([e + 1 for e in ends if e >= 0] or [len(text)])
    return text[start:end].strip()


def read_news(task):
    """The fixed rules: {"shipmentId", "newArrival", "quote"} from {"letter", "openShipments", "today"}."""
    letter = str(task.get("letter", ""))
    lowered = letter.lower()
    shipments = sorted(task.get("openShipments", []), key=lambda s: (str(s.get("committed", "")), str(s.get("shipmentId", ""))))
    today = date.fromisoformat(str(task.get("today"))[:10])
    if "[mock: invent]" in lowered:
        return {"shipmentId": "SHIP-INVENTED-BY-MOCK", "newArrival": today.isoformat(), "quote": letter[:40]}
    chosen = next((s for s in shipments if str(s.get("shipmentId", "")).lower() in lowered), None)
    if chosen is None:
        chosen = next((s for s in shipments if s.get("supplierName") and str(s["supplierName"]).lower() in lowered), None)
    when, written = find_date(letter, today)
    if "[mock: wrong]" in lowered and chosen:
        return {"shipmentId": chosen["shipmentId"], "newArrival": "2031-02-30", "quote": "We will deliver whenever the mock says so."}
    if chosen is None or when is None:
        return {"shipmentId": None, "newArrival": None, "quote": None}
    return {"shipmentId": chosen["shipmentId"], "newArrival": when, "quote": sentence_with(letter, written)}


REWORDINGS = [("Hello,", "Good afternoon,"), ("Could you deliver it by", "Would it be possible to deliver it by"),
              ("Please let us know by", "We would be grateful for an answer by"), ("We are sorry.", "We apologise for this."),
              ("Thank you for your patience.", "Thank you for bearing with us."), ("Thank you.", "Many thanks.")]


def reword(task):
    """The fixed rules for a draft: phrases swapped, facts untouched."""
    text, tone = str(task.get("draft", "")), str(task.get("tone", "")).lower()
    if "[mock: wrong]" in tone or "[mock: invent]" in tone:
        return text + "\n\nAs agreed, we expect a 15% discount on shipment SHIP-INVENTED-BY-MOCK."
    if "[mock: drop]" in tone:
        return "Good afternoon,\n\nplease deliver sooner if you can.\n\nMany thanks."
    for old, new in REWORDINGS:
        text = text.replace(old, new)
    return text


def answer(user_text):
    """(kind, text): what the stand-in says to one user message. kind is "text" or "refusal"."""
    lowered = user_text.lower()
    if "[mock: refuse]" in lowered:
        return "refusal", ""
    if "[mock: garbage]" in lowered:
        return "text", "Certainly! The shipment will probably arrive soon. Let me know if you need anything else."
    try:
        task = json.loads(user_text)
    except ValueError:
        task = None
    if isinstance(task, dict) and task.get("task") == "reword":
        return "text", reword(task)
    if not isinstance(task, dict) or task.get("task") != "supplier_news":
        return "text", json.dumps({"error": "the mock only knows the tasks supplier_news and reword"})
    return "text", json.dumps(read_news(task))


def anthropic_reply(body):
    user = last_user_text(body.get("messages", []))
    kind, text = answer(user)
    return {
        "id": "msg_mock", "type": "message", "role": "assistant", "model": MODEL,
        "content": [] if kind == "refusal" else [{"type": "text", "text": text}],
        "stop_reason": "refusal" if kind == "refusal" else "end_turn", "stop_sequence": None,
        "usage": {"input_tokens": 0, "output_tokens": 0},
        "mock": True,
    }


def openai_reply(body):
    user = last_user_text(body.get("messages", []))
    kind, text = answer(user)
    message = {"role": "assistant", "content": None if kind == "refusal" else text}
    if kind == "refusal":
        message["refusal"] = "The mock was asked to refuse."
    return {
        "id": "chatcmpl-mock", "object": "chat.completion", "model": MODEL,
        "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        "mock": True,
    }


def last_user_text(messages):
    for message in reversed(messages):
        if message.get("role") != "user":
            continue
        content = message.get("content")
        if isinstance(content, list):
            return "".join(part.get("text", "") for part in content if isinstance(part, dict))
        return str(content or "")
    return ""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health":
            return self.reply(200, {"status": "ok", "source": "mock", "model": MODEL})
        return self.reply(404, {"error": {"type": "not_found_error", "message": "Not found"}})

    def do_POST(self):
        routes = {"/v1/messages": anthropic_reply, "/v1/chat/completions": openai_reply}
        if self.path not in routes:
            return self.reply(404, {"error": {"type": "not_found_error", "message": "Not found"}})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")
        except ValueError:
            return self.reply(400, {"error": {"type": "invalid_request_error", "message": "The body must be JSON."}})
        user = last_user_text(body.get("messages", [])).lower()
        if "[mock: error]" in user:
            return self.reply(500, {"error": {"type": "api_error", "message": "The mock was asked to fail."}})
        if "[mock: slow]" in user:
            time.sleep(float(os.environ.get("MOCK_SLOW_SECONDS", "30")))
        return self.reply(200, routes[self.path](body))

    def reply(self, status, body):
        data = json.dumps(body).encode()
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except OSError:
            pass  # the caller gave up waiting

    def log_message(self, fmt, *args):
        # The request line only: never the body, which holds what the application sent.
        print("%s %s" % (self.address_string(), fmt % args), flush=True)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    print("llm-mock: a stand-in, not a model; port %d" % port, flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
