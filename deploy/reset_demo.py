#!/usr/bin/env python3
"""Puts a public demo back to its first state: forgets the decisions visitors recorded
(their SCO issues reopen) and simulates both demand modes again, so the next visitor
opens a fresh plan without waiting.

    python3 deploy/reset_demo.py https://<demo host>/decisionclock/api

Meant for cron on the demo host, once a night. Only one simulation runs at a time: while
a visitor's is running, this waits and tries again. Exits non-zero if it could not finish.
"""
import json
import sys
import time
import urllib.error
import urllib.request


class Failed(Exception):
    pass


def http(base):
    """An api(path, body) that POSTs JSON to the DecisionClock API and returns (status, JSON)."""
    def api(path, body):
        request = urllib.request.Request(base.rstrip("/") + "/" + path, method="POST", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=900) as response:
                status, text = response.status, response.read().decode()
        except urllib.error.HTTPError as error:
            with error:
                status, text = error.code, error.read().decode()
        try:
            return status, json.loads(text)
        except ValueError:
            return status, {"error": {"code": "not_json", "message": text[:200]}}
    return api


def problem(status, body):
    error = body.get("error") or {}
    return "HTTP %s %s: %s" % (status, error.get("code", ""), error.get("message", ""))


def reset(api, wait=time.sleep, log=print, attempts=60, pause=30):
    status, body = api("decisions/reset", {})
    if status != 200:
        raise Failed("reset failed, " + problem(status, body))
    count = body.get("reset", 0)
    log("%s %s forgotten" % (count, "decision" if count == 1 else "decisions"))
    # Always simulate, also after forgetting nothing: an earlier run may have stopped half way.
    for demand in ("plan", "firm"):
        for _ in range(attempts):
            status, body = api("simulations", {"demand": demand})
            if status == 201:
                log("%s: simulation %s, %s s" % (demand, body.get("id"), body.get("seconds")))
                break
            if status != 409 or (body.get("error") or {}).get("code") != "simulation_busy":
                raise Failed("simulation (%s) failed, %s" % (demand, problem(status, body)))
            wait(pause)
        else:
            raise Failed("simulation (%s): the planner is still busy after %s tries" % (demand, attempts))


def main(argv):
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    stamp = lambda text: print(time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()), text, flush=True)
    try:
        reset(http(argv[1]), log=stamp)
    except (Failed, OSError) as error:
        stamp("FAILED: %s" % error)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
