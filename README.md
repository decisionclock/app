# Decision Clock

**TL;DR.** Decision Clock tells a warehouse manager which decisions are about to stop being possible: for each corrective action, such as asking a supplier for an earlier delivery, it shows the last day on which the action still saves orders. It runs on the CrunchCo holiday dataset in InterSystems Supply Chain Orchestrator (SCO), does all four contest tasks with native SCO features, starts with three commands, and is checked by 404 automated tests.

**[Watch the 91-second demo on YouTube](https://youtu.be/zb644LWEZrE)** — Can Sam wait until Monday to call the supplier?

**[Try the live demo](https://38-244-190-116.sslip.io)** — no sign-in. It runs on a small shared server: a new simulation takes several minutes there, only one runs at a time, and the decisions visitors record are reset every night at 04:00 UTC.

[![The first view: what to decide today, and until when each action still helps](docs/img/decisions.jpg)](https://youtu.be/zb644LWEZrE)

**In one minute**

- **What to decide today.** On the contest data the first row is: ask Prairie Crunch Snacks to deliver the shipment promised for 14 December two days sooner.
- **Until when it is worth deciding.** Decided on 11 December it avoids 9.79 late orders on average; on the 12th, 6.35; on the 13th, 1.84; on the 14th, 0.29. The window closes on 13 December. [One decision followed end to end](docs/EVIDENCE_CASE.md) shows every figure and how to recompute it.
- **How sure that is.** The page calls it a close call: it helps in 69% of 200 simulated futures, and of the $2,439 of orders it keeps on time only $185 is in orders customers have placed; the rest is planned demand. What the supplier would charge is not in the data.
- **Where the AI is.** The page header reads "Decision Clock AI" because a language model can optionally read a supplier's message into a form and reword a draft message. It is off by default, computes nothing, and has been tested only against a stand-in, not a real model. See [Optional AI assistance](#optional-ai-assistance).

**Where to look**

| Contest task | In this README | In the running stack |
|---|---|---|
| 1. Supplier performance KPI | [Supplier performance KPI](#1-supplier-performance-kpi) | Warehouse view, and the SCO dashboard |
| 2. Next-expiring lot API | [Next-expiring lot API](#2-next-expiring-lot-api) | Next lot view; `GET /decisionclock/api/items/{itemId}/next-lot` |
| 3. Humidity alerts | [Humidity alerts](#3-humidity-alerts) | Warehouse view; `GET /decisionclock/api/humidity` |
| 4. Dashboard | [Warehouse dashboard](#4-warehouse-dashboard) | Dashboard link under Quick start |
| Beyond the tasks | [How the clock works](#how-the-clock-works) | Decisions, What if and Customers views |
| Bonuses | [Bonus table](#bonus-table) | |

Built for the InterSystems programming contest "Holiday Rush Supply Chain" on the required image `intersystems/supplychainorchestrator-community:2026.1-1.7.3`.

## What it shows on the contest data

All figures are calculated as of the data snapshot date, 11 December 2026, not from the system clock.

| Question | Answer in the data |
|---|---|
| Do suppliers deliver when they promised? | 59.6 % of 1,667 completed supply shipments arrived on or before the committed date. The best supplier is at 67.0 %, the worst at 55.6 %. 22 open shipments are already overdue. |
| Which lot do I ship next? | For each item: the first lot that expires more than 21 days after the ship date, a pick plan across lots, and the shortage if stock runs out. |
| How much stock can still ship? | 52.6 % of on-hand units (64,569 of 122,783) expire within 21 days and cannot ship. Another 5,091 units are expired. |
| Which orders are late? | 171 of 670 open sales orders: 93 not shipped by the committed ship date, 78 shipped but not closed by the committed delivery date. |
| Is humidity a problem? | Two episodes above the 75 % threshold in the demo weather feed. Both reached about 90 % outdoors, but only one matters indoors (see "Dew point" below). |

## Quick start

Requirements:

- Docker with Compose v2, `git`, `make`, `bash` and Python 3.9+ on the host (Python is used only by the tests).
- About 8 GB of free disk space; the SCO image is 6.5 GB.
- Free local ports 52773 (web) and 1972 (IRIS superserver). Override them with `SCO_WEB_PORT` and `SCO_SUPERSERVER_PORT`.
- Network access to `containers.intersystems.com`, Docker Hub and GitHub on the first run.
- No `sudo` and no manual steps in the SCO user interface.

Tested on macOS (Apple Silicon) and, in CI, on Linux amd64: the quick start below from an empty volume, bootstrap run twice, then `make check`. On Windows, CI checks only the checkout (line endings), the shell scripts, the compose file and the Python unit tests; the stack itself has not been run on Windows.

```bash
git clone <this repository> decision-clock && cd decision-clock
make up          # start SCO, the web gateway and the weather mock
make bootstrap   # fetch the contest dataset, load it, create cubes, KPIs, dashboard, pipeline
make check       # optional: run all tests
```

`make bootstrap` takes about two minutes and is safe to repeat. Then open:

- Interface (decisions, what if, customers, warehouse, next lot): <http://127.0.0.1:52773/decisionclock/api/ui>
- Dashboard: <http://127.0.0.1:52773/csp/sc/_DeepSee.UserPortal.DashboardViewer.zen?DASHBOARD=DecisionClock/Warehouse.dashboard>
- Overview API: <http://127.0.0.1:52773/decisionclock/api/overview>

Sign in with the default account of the SCO Community image (`SuperUser`, password `SYS`). Other commands: `make down` stops the stack and keeps the data, `make reset` deletes the data volume, `make logs` follows the logs.

**Taking new code into a running stack.** After `git pull`, run `make update`: it restarts the containers, recompiles the classes and repeats the bootstrap. The data volume is kept, and with it the recorded decisions, the SCO issues and the stored simulations. The restart is needed because IRIS processes keep a Python module for as long as they live: without it the classes are new and the calculation is still the old one. `make reset` is not an update: it deletes the decisions.

### What bootstrap changes in SCO

Everything is local to the development container and repeatable from an empty volume:

- Loads the 17 contest CSV files. 16 go through SCO's own `DataLoader`; `BOM.csv` is loaded by this project because the built-in loader skips it.
- Clears the "change password at next login" flag of the built-in accounts, which otherwise makes every REST call answer 401. Passwords are not changed. Do not expose this container to a network.
- Switches IRIS BI on for the `/csp/sc` web application, which ships with it off.
- Adds two business hosts to the SCO production and creates the web application `/decisionclock/api`.

## Try it in five minutes

After the quick start, open the interface. Each step says what the contest data shows.

1. **Decisions.** The headline names today's most urgent action. Red bars close within two days, blue ones can wait; each bar ends on the last day the action still saves orders.
2. **Click the first row.** The panel gives the last day (13 December), what the action is worth, and the label *Close call*. Open **Why** for the reasoning in plain sentences.
3. **Orders affected.** 53 orders become less likely to be late and none more likely; placed orders and planned demand are named apart.
4. **What if this shipment comes on another day?** The link opens the *What if* view with the shipment chosen. Set the arrival to 17 December and press **Try it** (two simulations, which can take several minutes): about 405.8 orders ship late instead of 396.8, and the list shows which decisions move. Nothing is saved. With `DECISIONCLOCK_LLM_PROVIDER=mock` in `.env` a supplier's message can be pasted and read into the form instead.
5. **Customers.** The placed orders that are likely to ship late and that none of the evaluated actions helps, with a draft notice for each. Nothing is sent.
6. **Warehouse** and **Next lot.** The SCO KPIs with a link to the SCO dashboard, humidity by storage zone, and the lot of any item that ships next.

To see a decision feed back, pick one of the common decisions in step 2 and record it: the SCO issue closes and the next simulation counts the action as taken. **Start over** at the bottom of the page undoes it.

## The four contest tasks

### 1. Supplier performance KPI

- Cube `DecisionClockSupplierDelivery` over SCO supply shipments.
- Native SCO KPIs `SupplierOnTimeDelivery` (by supplier) and `SupplierOverdueShipments`.
- A shipment is on time when it arrived on or before the committed arrival date, compared by calendar day. Early arrivals count as on time. Open shipments are not in the denominator; overdue open shipments are a separate KPI so they are not hidden.
- SCO's built-in shipment cube counts only arrivals within 8 hours of the committed time as on time, which gives 15 % on this data and measures open shipments against the system clock. That is why Decision Clock has its own cube.

### 2. Next-expiring lot API

`GET /decisionclock/api/items/{itemId}/next-lot?shipDate=YYYY-MM-DD&quantity=N&minDays=N`

- Returns the next lot to ship, a pick plan across lots for the requested quantity, the unfilled quantity, and every skipped lot with its reason (`expired`, `expires_too_soon`, `no_stock`, `blocked`, `unknown_expiry`).
- A lot can ship only if it expires **more than** 21 days after the ship date. A lot expiring exactly 21 days later is skipped; the contest data has such lots. `minDays` changes the window.
- The rules are a pure Python module (`python/decisionclock/fefo.py`) run through Embedded Python.

```bash
curl -u SuperUser:SYS "http://127.0.0.1:52773/decisionclock/api/items/PART004/next-lot?quantity=500"
```

### 3. Humidity alerts

```
weather feed ──HTTP──> Business Service ──> Business Process ──> SCO custom objects
(Open-Meteo format)    (SCO production)     (SCO production)     HumidityReading, HumidityEpisode
                                                                        │
                              native SCO Issue <── issue KPI <── cubes ─┘
```

- A business service in the SCO production polls the feed every hour. Readings and episodes are stored as custom SCO objects created through the SCO Data Model API, so they also appear in the SCO Data API.
- An episode is a continuous run of hours above the threshold. SCO raises one issue per active episode through its issue KPI mechanism, does not duplicate it on later polls, and closes it when the episode ends.
- A feed that fails or goes stale is reported as such. It is never read as low humidity, and the last known data stays in place. `feed.status` in `GET /humidity` is `ok` only while the readings are fresh and the feed is still polled on time: it turns `stale` when polling stops (by the real clock, not the snapshot date), `failing` or `down` when the last polls failed, and back to `ok` after the next good poll. `feed.pollingState` is the state `GET /pipelines` gives for the same feed, so the two cannot disagree.
- By default the feed is the `weather-mock` container: a fixed synthetic series in Open-Meteo format, labelled `synthetic_mock` everywhere. It keeps the demo reproducible, because the snapshot date is in the future. The live Open-Meteo API has the same interface.

**Dew point.** The alert itself uses outdoor relative humidity, as the task asks. But outdoor humidity says little about a heated warehouse: cold air at 92 % holds little water, and at 18 °C indoors the same air is at about 30 %. DecisionClock computes the dew point and the humidity the outdoor air would have at warehouse temperature, and uses it only to set the issue's priority. In the demo feed a cold foggy night (92.3 % outdoors, 29.6 % indoor equivalent) is low priority, while a warm wet front (89.7 % outdoors, 81.1 % indoor equivalent) is high priority. The warehouse temperature (18 °C) and the threshold (75 %) are assumptions and are labelled as such in the API. The indoor figure is an estimate, not a measurement.

### 4. Warehouse dashboard

![IRIS BI dashboard DecisionClock/Warehouse](docs/img/dashboard.jpg)

- Native IRIS BI dashboard `DecisionClock/Warehouse`: supplier on-time delivery, shipments by outcome, stock by shelf life, sales orders by state and by customer, sales value by product, humidity and humidity episodes.
- Kept in source control as the class `DecisionClock.Dashboard.Container` and loaded during bootstrap.
- Backed by the cubes `DecisionClockInventory`, `DecisionClockSalesOrder`, `DecisionClockSalesOrderLine`, `DecisionClockHumidity`, `DecisionClockHumidityEpisode` and the supplier cube above.
- Shares are of on-hand units; orders are counted once each; order lines are counted separately from orders.

## Custom dataset: humidity inside the warehouse

The contest data has outdoor weather only. `data/synthetic/zone-humidity/` adds hourly sensor readings for three storage zones and an item-to-zone assignment: 243 readings, generated with a fixed seed by `tools/generate_zone_humidity.py`, described in [its README](data/synthetic/zone-humidity/README.md). It is synthetic, labelled as such everywhere, and supplements the contest data without replacing any of it.

Bootstrap loads it into three custom SCO objects. `GET /humidity/zones` and the interface then answer what the outdoor alert cannot: on the snapshot morning outdoor humidity is 89.7 %, but only the receiving dock is damp (99 % at 9.6 °C, five hours above the threshold), and 8 shippable lots of PART012 and PART015 are kept there, 12,506 units, to be inspected first. The ambient racking and the cool room are below 50 %.

## Community idea: statistics of integration errors

Implements [DPI-I-772](https://ideas.intersystems.com/ideas/DPI-I-772), which asks for a chart or KPI of production errors. For Sam the point is simple: a weather feed that has silently stopped looks exactly like a dry day. So every poll of the feed is recorded as a run with its outcome.

- Each run is a row of the custom SCO object `PipelineRun` (pipeline, time, Success or Failed, records written, error text), written by the pipeline itself whether it succeeds or fails.
- The cube `DecisionClockPipelineRun` counts runs by pipeline, outcome and day. Two native SCO KPIs sit on it: `PipelineFailedRuns` and `PipelineSuccessRate`.
- The warehouse dashboard has a widget "Integration pipeline runs: succeeded and failed".
- `GET /pipelines` gives runs, failures, success rate, last success, last error and a state: healthy, failing (one or two failed runs in a row), down (three or more) or stale (no run at all for more than two expected intervals, measured against the real clock, so a feed that is simply no longer polled does not stay "healthy"). The interface turns its feed line into a warning when the feed is not healthy.

Any other pipeline can use the same log with one call: `do ##class(DecisionClock.Pipeline.Log).Record(name, succeeded, records, error)`.

## How the clock works

```mermaid
flowchart LR
  data["SCO data: orders, lots, shipments, bills of materials"] --> snap["Snapshot of 11 December"]
  snap --> twin["Warehouse twin (Embedded Python)"]
  hist["Each supplier's past delays"] --> futures
  twin --> futures["200 simulated futures"]
  futures --> windows["For each action: the last day it still saves orders"]
  windows --> issues["SCO issues, one per decision due today"]
  windows --> page["The page: Decisions, What if, Customers"]
  weather["Weather feed"] --> humidity["Humidity process in SCO"] --> issues
  model["Optional language model"] -. "reads a supplier's message into a form" .-> page
  model -. "rewords a draft message" .-> page
```

![A decision opened: the last day, what it is worth, how sure that is, and the reasoning](docs/img/decision-panel.jpg)

![What if: a supplier's message read into the form, and what a later arrival changes](docs/img/what-if.jpg)

Most supply chain views rank problems by size. This one ranks decisions by how long they stay open. Open `http://localhost:52773/decisionclock/api/ui` (the browser asks for the SCO login).

- **The twin.** `python/decisionclock/twin.py` replays the warehouse day by day from the snapshot date: inbound shipments arrive, lots that no longer meet the 21-day rule drop out, and each kit order ships only when every component on its bill of materials is there, first expired first out. Only materials limit shipping; the data has no labour or dock capacity.
- **Uncertainty.** Each open inbound shipment draws its delay from that supplier's own completed shipments before the snapshot (259 to 304 per supplier). Every action is judged on the same simulated futures, so a difference comes from the action and not from luck.
- **The clock.** For each candidate action every decision day from the snapshot to the horizon is simulated, and the last one on which it still avoids at least one late order on average is its deadline. Nothing is assumed about the gain falling over time: a full search written separately in the tests must give the same days. A window need not be unbroken: the response lists every day that works (`helpfulDays`) and the days inside the window that do not (`gapDays`), and the interface cuts those out of the bar; an action that does not help today is never named as today's action. The candidates are a shortlist, not a proven best choice: at most three shipments, picked on the first 40 scenarios among shipments carrying a component an order waited for, plus one change of priority. Actions are grouped into *Decide today* (the window closes today or within the next two days, so it cannot be left for the next review), *Can wait* and a folded list of actions under the bar (group `no_longer_helps` in the API): on no decision day do they avoid at least the threshold, one late order on average unless a run sets another. Under the bar is not zero: in the evidence case the same request still avoids 0.29 of an order a day after its deadline, and the interface words it as "avoids less than one late order on average", with the threshold of the run. Candidates: expedite one inbound shipment by two days, serve the smallest waiting orders first, or both. An empty calendar means none of these candidates clears the bar, not that nothing could. How much the answer changes with the seed, the number of futures and the share of planned demand is measured in [docs/STABILITY.md](docs/STABILITY.md): the first row and its deadline are the same in all 15 runs, a deadline is accurate to a day, and with placed orders only no action saves a whole order in any run. One decision is followed from the shipment to the orders and through every decision day in [docs/EVIDENCE_CASE.md](docs/EVIDENCE_CASE.md).
- **Native issues.** Each *Decide today* row becomes one SCO issue (`SC_Data.Issue`, category `DecisionClock`). Recording the decision closes it through the SCO issue API. A later run does not reopen an issue a person closed.
- **The first screen.** The headline names the most urgent action, the line under it says what it is worth and its last day. Placed orders and planned demand are counted apart, never added into one late figure. "Why" in the decision panel gives the reasoning in plain sentences built from the plan's own figures; no language model is involved.
- **Humidity, shelf life and the calendar together.** Stock kept in a storage zone that has been humid appears in the same calendar as "Inspect ... before it ships", with the first day the simulation picks it and the orders that ship from it. Lots still ship in order of expiry and nothing is written off; the row says by when a look is needed. The zone data is the synthetic dataset below.
- **Start over.** "Start over" at the bottom of the page (`POST /decisions/reset`) forgets the recorded decisions and reopens their SCO issues, for a demonstration or a decision recorded by mistake.
- **Five views.** *Decisions* holds only the verdict and the calendar; a click on a row opens that decision, with what to record first and the reasoning, the affected orders and a draft message folded under it. *What if* tries news from a supplier. *Customers* lists the placed orders likely to ship late that none of the evaluated actions helps. *Warehouse* has the SCO figures and humidity by zone. *Next lot* is the FEFO lookup. The address keeps the open view.
- **First visit.** The page opens with a short tour that points at each part in turn (Next, Back, Skip, "Don't show again"); "Show me around" in the header starts it again. The choice is kept in the browser only.
- **Decisions feed back.** A decision is recorded as done or not done. An action that is done becomes part of the baseline: the next simulation counts the shipment as expedited (or the priority as changed), stops offering that action, and shows the outlook with and without the decisions taken. Orders, stock and shipments in SCO are not changed; the supplier is not contacted.

What it finds on the contest data, 200 simulated futures, orders due by 25 December:

| Demand | Orders | Expected late | Decisions |
|---|---|---|---|
| Placed orders only (the API default) | 263 | about 85, of which 82 were already past their ship date on the snapshot day | None. Component stock and inbound cover the open orders; no candidate saves a whole order. |
| Placed orders plus the part of the demand plan not yet ordered (shown first in the interface) | 754 | about 400 | PART008 runs short. Expediting the shipments that carry it helps only if decided by 13 or 14 December, so two of the three expedites are *Decide today* and become SCO issues; changing order priority stays useful until 22 December. |

The second row is planned demand, not customer orders, and the screen says so. The interface opens on it because that is where decisions are still open; one click switches to placed orders only. Bootstrap runs both once, so the page opens with a result. The demand plan is four to ten times larger than the orders placed so far, so the two rows bracket what the season may bring. Planned orders have ids that start with `PLAN|`.

## REST API

Base path `/decisionclock/api`, HTTP Basic authentication with an SCO account, JSON responses. Errors look like `{"error": {"code": "...", "message": "..."}}`.

| Method | Path | Returns |
|---|---|---|
| GET | `/health` | Service status and snapshot date |
| GET | `/overview` | Headline figures for suppliers, stock, sales orders and humidity, each with its definition and the names of the SCO KPIs holding the same numbers |
| GET | `/suppliers` | On-time rate, lateness and overdue open shipments per supplier, worst first; `pageSize`, `pageIndex` |
| POST | `/decisions/reset` | Forget the recorded decisions and reopen their SCO issues. With `{"issueId": "..."}` only the decision recorded for that issue |
| GET | `/items` | Items that have lots in inventory, with their names |
| GET | `/items/{itemId}/next-lot` | Next lot to ship and pick plan, with the item's name |
| GET | `/ui` | The single-page interface: decisions, what-if trial, customers to tell, warehouse figures, next-lot lookup |
| POST | `/simulations` | One simulation runs at a time. A concurrent calculation returns HTTP 409 (`simulation_busy`). Saved plans remain available. Runs the twin and the Decision Clock on current SCO data. Optional body: `demand` (`firm` or `plan`), `horizon`, `iterations` (10 to 1000; the default 200 answers in about 12 seconds for placed orders and 22 with planned demand, 1000 in about 46 and 98, and a trial run with news computes the plan twice, 199 seconds at 1000, all measured on an Apple Silicon laptop; the route asks the web gateway to wait up to 10 minutes), `seed`, `expediteDays`, `minLeadDays`, `forecastShare`, `threshold`, `pin` (`false` for a trial run that does not replace the result shown in the interface or touch SCO issues), `arrivalOverrides` (news from a supplier, trial runs only: `{"<shipment id>": "YYYY-MM-DD"}` makes an open shipment arrive on that day in every simulated future; the response then carries `change`, the difference from the same run without the news: expected late orders, their value, and every action whose group or last day moved. Nothing is written to the shipment) |
| GET | `/results/{id}` | A stored simulation result |
| GET | `/decisions` | Latest result for `demand=firm` or `demand=plan`; the first call runs one |
| POST | `/issues/{id}/resolve` | Closes a native SCO issue with a note: `{"note": "...", "choice": "accepted"}`. `choice` is optional, `accepted` or `declined`. `resultId` is optional and names the simulation the decision was taken on (the interface sends the one it shows); `409 not_in_result` if that simulation does not offer the action. An accepted action is in effect in every later simulation, on the terms it was offered with in that simulation (days earlier, minimum lead time) and from the day it was agreed for (the snapshot day, or the first day it helps when that is later), whatever the settings of the later run. Without `resultId` the simulation the issue was last written from is used |
| GET | `/pipelines` | Run statistics and state of the integration pipelines |
| GET | `/humidity/zones` | Humidity by storage zone and the shippable lots to inspect, from the synthetic zone dataset |
| GET | `/humidity` | Latest reading, forecast, episodes with their SCO issues, feed health |
| POST | `/humidity/refresh` | Polls the weather feed now, through the SCO production |

Native SCO KPIs created by Decision Clock, readable at `/api/SC/scbi/v1/kpi/values/{name}`: `SupplierOnTimeDelivery`, `SupplierOverdueShipments`, `StockExpiringSoon`, `StockExpired`, `LateSalesOrders`, `SalesValueByProduct`, `WarehouseHumidityAlert`, `WarehouseHumidityPeak`, `WarehouseHumidHours`, `PipelineFailedRuns`, `PipelineSuccessRate`.

The percentage KPIs of SCO 1.7.3 round up to a whole number. The project's own routes compute rates from the raw counts and show one decimal.


## Optional AI assistance

Off by default, and nothing depends on it: every number on the screen comes from the simulator, with or without a model.

| The model does | The model does not | Checked how |
|---|---|---|
| Reads a supplier's message into two form fields: which shipment, which new day | Run the trial simulation, rank or compute anything | Stand-in over HTTP, both wire formats |
| Rewords a draft to a supplier or a customer | Change a date, a quantity or an id: such a rewording is dropped and the template is shown | Stand-in over HTTP, both wire formats |
| | Write to SCO or send anything to anyone | By construction: it has no such route |
| | | **A real model: not tested** |

What a model is used for:

- **Reading a supplier's message.** Paste the message under **News from a supplier** and the model fills in the two fields of the form (which open shipment, which new day) and shows the sentence it read them from. A person checks the fields and runs the trial simulation themselves.
- **Wording a draft.** The request to a supplier for an earlier delivery, and the notice to a customer whose order is likely to ship late, are written from a template with the figures of the plan; this works with no model at all. A model may reword the draft, and its text is used only if every date, quantity and identifier is one of the plan's and none of the template's is missing. Otherwise the template is shown. A person edits the draft and sends it from their own mail.

What it cannot do, by construction:

- It computes nothing and ranks nothing. `POST /news` returns form fields; the trial run is a separate request the person makes.
- It writes nothing to SCO and sends nothing to anyone.
- Its answer is kept only if the shipment is one of those on their way, the date exists and is within 60 days of the snapshot, and the quoted sentence is literally in the message. Anything else is dropped and the form stays manual. The message is treated as untrusted text: an instruction hidden in it can at most fill in the same two fields.

| Variable (in `.env`) | Meaning |
|---|---|
| `DECISIONCLOCK_LLM_PROVIDER` | empty (off), `anthropic`, `openai` (any OpenAI-compatible server), `mock` or `mock-openai` |
| `DECISIONCLOCK_LLM_MODEL` | model id; defaults to `claude-opus-5-5` for `anthropic`, required for `openai` |
| `DECISIONCLOCK_LLM_BASE_URL` | where the API is, for an OpenAI-compatible server or a proxy |
| `DECISIONCLOCK_LLM_API_KEY` | the key. It stays in the environment of the `sco` container: it is not stored in the database, returned by the API, logged or sent to the browser |

`mock` and `mock-openai` use the `llm-mock` container: a stand-in with fixed rules that answers in the Anthropic Messages format and in the OpenAI chat completions format. It needs no key and no internet access, is labelled as a stand-in in the interface, and can be told to misbehave (`[mock: invent]`, `[mock: wrong]`, `[mock: garbage]`, `[mock: refuse]`, `[mock: error]`, `[mock: slow]` anywhere in the message) to show that a wrong answer is dropped.

With a cloud provider, two things are sent to that provider and nothing else: for a pasted message, the message and the list of open shipments (shipment id, supplier name, promised date); for a draft, the template text and its facts (the supplier or customer name, the shipment or order id, items and quantities, the dates).

What is tested: both wire formats, every check and every failure, against the stand-in over HTTP, in the Python and the ObjectScript tests. **Not tested: a real model.** No request has been made to a cloud provider from this project.

| Method | Path | Purpose |
|---|---|---|
| GET | `/assistant` | Whether a model is set up, and which: `available`, `provider`, `model`, `mock`, `reason` |
| POST | `/drafts` | `{"resultId", "kind": "supplier_expedite" or "customer_delay", "target": shipment id or order id, "tone"}` to `{"subject", "text", "source": "template" or "model", "facts", "rejected"}`. Nothing is sent or stored |
| POST | `/news` | `{"letter": "..."}` (at most 4000 characters) to `{"found", "fields": {"shipmentId", "supplierName", "committed", "newArrival", "quote"}, "rejected"}`; `{"available": false}` with no model |

## Tests

`make check` needs a running, bootstrapped stack and runs:

| Suite | Count | What it checks |
|---|---|---|
| `tests/python` | 247 | FEFO rules, dew point and episode logic, the weather mock, the warehouse twin, Monte Carlo, scoring and the Decision Clock on control cases; no IRIS needed |
| `tests/objectscript` | 73 | Delivery, shelf-life and order rules; the humidity and Decision Clock issue life cycles on real SCO objects |
| `tests/smoke` | 84 | REST end to end. Expected values are recomputed from the contest CSV files, independently of the application code; simulation results are compared with a run built straight from the CSV files |

### Test report

Last full run: 11 December 2026, `make check` on an Apple Silicon laptop with Docker Desktop. On every push CI runs the quick start from an empty volume on Linux amd64 (`make up && make bootstrap && make bootstrap && make check`). Bootstrap is run twice on purpose, to prove a repeat does not break or duplicate anything.

| Suite | Result |
|---|---|
| `tests/python` | 247 of 247 passed |
| `tests/objectscript` | 73 of 73 passed |
| `tests/smoke` | 84 of 84 passed |

Measured in the container: a decision plan with 200 simulated futures takes about 3 seconds on placed orders and about 18 seconds with plan demand. The timings are from an Apple Silicon laptop. Not tested: running the stack on a Windows host.

## Install as an IPM package

### Install from this checkout

To install `decision-clock` 1.0.0 from the source code, run these commands from the repository root on a fresh local stack.

```bash
make up
make ipm         # instead of make bootstrap; same result, installed through IPM
make check
```

### Install from the community registry

`decision-clock` 1.0.0 is published in the [InterSystems community registry](https://pm.community.intersystems.com/packages/decision-clock/latest/manifest). Before the release, we tested the install command on a clean SCO 2026.1-1.7.3 instance using a local IPM filesystem repository populated from the built archive.

Use a separate fresh local stack for this install. From the repository root, start SCO and open an IRIS session without running `make ipm` or `make bootstrap`.

```bash
make up
bash scripts/wait-for-sco.sh
docker compose exec sco iris session IRIS -U %SYS
```

At the IRIS prompt, restore IPM if needed, switch to the SCO namespace and check the registry configuration.

```objectscript
if '##class(%Dictionary.CompiledClass).%ExistsId("%IPM.Main") do $system.OBJ.Load("/usr/irissys/dist/install/misc/zpm.xml", "ck-d")
zpm "enable -map -globally"
zn "SC"
zpm "repo -list"
```

If IPM prints `No repositories found`, run `zpm "repo -r -n registry -url https://pm.community.intersystems.com/"`. The SCO container needs network access to the registry. Then run these commands at the `SC>` prompt.

```objectscript
zpm "install decision-clock"
zpm "list"
write ##class(%Dictionary.CompiledClass).%ExistsId("DecisionClock.Setup"),!
```

**Verify the package.** Look for `[SC|decision-clock] Activate SUCCESS`, a `decision-clock` entry with the published version in the list, and `1` from the class check.

**Finish application setup.** On an empty instance, `classes installed, setup NOT run` means the package is installed and the contest data is still missing. Run `bash scripts/fetch-data.sh` in a second host terminal from the repository root. Then run this at the `SC>` prompt, using the package directory printed by the installer if it differs.

```objectscript
do ##class(DecisionClock.Setup).Run("/opt/decisionclock/data/contest/", "/usr/irissys/mgr/decisionclock/")
```

Expect `DecisionClock bootstrap: OK`. Enter `halt` to leave IRIS and run `make check` on the host to verify the application.

### Installation notes

- **IPM on this image.** The SCO Community image records IPM 0.10.7 as installed but has no IPM classes, so the `zpm` command does not exist. `scripts/ipm-install.sh` restores them from the installer file inside the image (`/usr/irissys/dist/install/misc/zpm.xml`) and maps them with `zpm "enable -map -globally"`. No network is needed. The installer prints "Cannot downgrade zpm from version 0.10.7 to 0.10.5"; the classes are compiled before that check and the command works.
- **Where the files go.** Python code, the interface, the synthetic dataset and the deferred classes are copied to `<mgr>/decisionclock/`.
- **Weather.** The synthetic weather feed is a compose service. Without it the humidity pipeline reports the feed as unavailable and everything else works.

## Repository layout

| Path | Content |
|---|---|
| `compose.yaml`, `Makefile`, `webgateway/` | Local stack; ports bound to 127.0.0.1 |
| `scripts/` | Dataset download (pinned commit), bootstrap, test runner, discovery probes |
| `src/DecisionClock/` | ObjectScript: setup, rules, cubes, KPIs, REST, humidity pipeline |
| `src-deferred/` | Cubes and dashboard that depend on the custom SCO objects; compiled after those are created |
| `data/synthetic/zone-humidity/` | Synthetic zone humidity dataset and its description |
| `python/decisionclock/` | Calculation modules for Embedded Python |
| `weather-mock/` | Synthetic weather feed |
| `llm-mock/` | Stand-in for a language model API, for the optional AI assistance |
| `ui/` | The single-page interface, served by the REST class |
| `tools/` | Snapshot builder from the CSV files (second route for tests) and a local proxy for interface work |
| `tests/` | The three test suites |
| `docs/` | Contest compliance table and screenshots |

The contest dataset is downloaded by `scripts/fetch-data.sh` and is not stored in this repository. `compose.yaml` and `webgateway/` are derived from `intersystems-community/sco-community-setup-example` (MIT).

## Known limits

- The dashboard does not yet show the snapshot date or have a date filter.
- The ended humidity episode in the demo feed has no issue, because issues are raised only while an episode is active.
- Definitions of "late order" and the 21-day boundary are choices made for this entry; they are stated in the API responses and easy to change in `DecisionClock.Orders` and `DecisionClock.Config`.
- The simulation treats supplier delays as independent and assumes received components have 60 days of shelf life; the data has no expiry dates for inbound stock.
- **How accurate the forecast is, is only partly known.** The arrival forecast for a shipment was scored on four past days of the contest data, from what was known on each day ([docs/DELAY_VALIDATION.md](docs/DELAY_VALIDATION.md), repeat with `python3 tools/validate_delays.py`): it does better than taking the committed date or the ETA as certain, a supplier's own history does no better than all suppliers together, and it is too sure at both ends. The late-order figures are not validated against outcomes: that needs the stock of a past day and what happened to the orders afterwards, and the data holds one snapshot. Planned demand is an assumption, never an outcome. Passing tests and a repeatable example show the calculation is consistent, not that it is accurate.
- A full run takes about 3 seconds on placed orders and about 18 seconds with plan demand (200 futures, Apple Silicon laptop); it runs inside the request.
- Expedite cost and late penalties are not in the data, so nothing is ranked by profit. Rows are ordered by urgency (the last day an action still works) and, within the same urgency, by the value of the orders kept on time, then by their number. Each row shows the value of the orders it keeps on time: a placed order counts with its order value, planned demand with the price the kit has on placed orders. That is order value, not profit.

## Team

Developer Community profiles:

- [Anastasia Samoilova](https://community.intersystems.com/user/anastasia-samoilova)
- [Nikolai Semenov](https://community.intersystems.com/user/nicks)
- [Leonardo Carvalho](https://community.intersystems.com/user/leonardo-bastos)

## License

MIT, see [LICENSE](LICENSE).

## Bonus table

| Bonus Title | Proof | Added |
|---|---|---|
| Embedded Python | `python/decisionclock/`, `src/DecisionClock/Py.cls`, `src/DecisionClock/Setup.cls` | + |
| Docker container usage | `compose.yaml`, `Makefile` | + |
| Custom dataset | `data/synthetic/zone-humidity/`, `tools/generate_zone_humidity.py`, `GET /humidity/zones` | + |
| IPM Package Deployment | [Install and verify](#install-as-an-ipm-package) · `zpm "install decision-clock"` · [package in the public registry](https://pm.community.intersystems.com/packages/decision-clock/latest/manifest) | + |
| Community Idea implementation | [DPI-I-772](https://ideas.intersystems.com/ideas/DPI-I-772): `src/DecisionClock/Pipeline/Log.cls`, cube `DecisionClockPipelineRun`, KPIs `PipelineFailedRuns` and `PipelineSuccessRate`, dashboard widget, `GET /pipelines` | + |
| Find a Bug in Supply Chain Orchestrator | [#87](https://github.com/intersystems-community/sco-bug-reports/issues/87) ProductInventoryCube marks lots as expired before their expiration time. [#88](https://github.com/intersystems-community/sco-bug-reports/issues/88) ConsolidatedInventoryCube reports stock at the upper limit as above it. | + |
| BI tools usage: Power BI | [Power BI report](powerbi/README.md): `powerbi/DecisionClock.pbix`, four pages (Decisions, Suppliers, Stock, Late orders) over SQL views in the schema `DecisionClock_Report` | + |
| Online demo | [38-244-190-116.sslip.io](https://38-244-190-116.sslip.io), no sign-in · `deploy/` | + |
| Article on Developer Community | [Decision Clock: which supply chain decisions expire first](https://community.intersystems.com/post/decision-clock-which-supply-chain-decisions-expire-first) | + |
| Video on YouTube | [Decision Clock AI demo (1:31)](https://youtu.be/zb644LWEZrE) | + |
| Survey | Contest survey completed by the team | + |
