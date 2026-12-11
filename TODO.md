# Review follow-up

Reviewed on 2026-12-11. `[x]` is done and checked as its note says, `[~]` is partly done, `[ ]` is open.
This list records the findings and verification gaps from the project review.

## Confirmed issues

- [x] **P1 — Isolate the smoke test that resets decisions.**
  `tests/smoke/test_decisions.py`, `Ui.test_reset_with_nothing_recorded_changes_nothing`,
  calls `POST /decisions/reset` before asserting that zero records were removed.
  Running it against a populated development stack deletes recorded decisions before
  the assertion fails. Use an isolated test namespace/stack or a scoped fixture;
  do not invoke a global reset against existing user decisions.
  Acceptance: a pre-existing decision and its issue state survive the test unchanged.
  The reviewed test run had no recorded decisions before it started.
  Done 2026-12-11, `86c8bba`: the route takes `{"issueId"}`; the smoke test resets an id nothing is recorded for and compares every recorded decision before and after; a Python test fails on an unscoped reset in `tests/smoke`. Checked: `make check`.

- [x] **P2 — Make `/humidity.feed.status` reflect actual polling health.**
  `src/DecisionClock/Humidity/State.cls`, `Get`, derives the status from readings
  relative to the fixed snapshot time. Real polling failures and elapsed time since
  the last poll do not change that status, so it can remain `ok` after polling stops.
  Reuse or reconcile the real-clock health logic in `DecisionClock.Pipeline.Log`.
  Acceptance: stopped polling becomes stale, repeated failures are reported, and a
  successful recovery clears the appropriate state; `/humidity` and `/pipelines`
  do not contradict each other. Verify real elapsed time as well as controlled-clock tests.
  Done 2026-12-11, `4fb3082`: `feed.status` combines reading age with the real-clock run statistics of `/pipelines` (`pollingState`, `minutesSinceLastRun`). Checked with a shifted clock and real failed polls in unit tests and a smoke test. **Not checked:** a wait of real elapsed time on a live stack.

- [x] **P2 — Distinguish falling below the usefulness threshold from zero benefit.**
  `ui/index.html`, `renderHeadline`, says “After Sun 13 Dec it no longer helps.”
  The reproduced example in `docs/EVIDENCE_CASE.md` still avoids 0.29 late orders
  on 14 December and 0.02 on 15 December. These gains are below the threshold of
  one expected order, not zero. Audit calendar labels, detail text and explanations
  for the same distinction, including non-default `threshold` values accepted by the API.
  Acceptance: labels describe the configured threshold and agree with the daily gains.
  Done 2026-12-11, `437cfc0`: every such sentence says "avoids less than <threshold> on average" with the threshold of the plan; checked on rendered text in `tests/python/test_ui_wording.py` (threshold 1 and 0.5). **Not checked:** by eye in a browser. The API group id `no_longer_helps` is unchanged.

- [x] **P2 — Limit headline claims to the actions actually evaluated.**
  `ui/index.html`, `renderHeadline`, says “Nothing you can decide today would save
  an order.” The planner only evaluates a shortlist and applies a minimum expected
  gain. It has not proved that every possible action is ineffective.
  Acceptance: the headline names the evaluated actions and threshold; customer and
  tour text preserves uncertainty and does not imply that lateness is inevitable.
  Done 2026-12-11, `fd9de03`: the headline counts the evaluated actions and names the threshold, the line under it lists them; Customers and the tour say "more likely than not", "none of the evaluated actions", "a forecast". **Not checked:** by eye in a browser.

## Forecast validation

- [x] **P2 — Add reproducible temporal validation of supplier delays.**
  A preliminary diagnostic trained on 835 deliveries completed before 2026-12-01
  and evaluated 427 shipments shipped on or after that date and delivered before
  2026-12-11. The supplier-history median had MAE **2.323 days**, compared with
  **2.204 days** for the committed date without adjustment. Mean predicted late
  probability was **30.72%**, versus an observed **45.67%**; Brier score was
  **0.2752**, versus **0.2706** for pooled history (lower is better).
  This diagnostic tested the unconditional distribution from `DelayModel.delays_for`,
  not conditional `sample_arrival` or the full warehouse twin. It used only completed
  shipments, which can bias the sample; these are contest data, not independent
  operational outcomes. Do not treat these figures as a definitive accuracy verdict.
  Acceptance: retain a repeatable evaluation script, temporal cutoffs, sample counts,
  simple baselines, error and calibration metrics; evaluate conditional arrival forecasts
  using only information available at prediction time and account for unfinished shipments.
  Done 2026-12-11, `124bd4c`: `tools/validate_delays.py` -> `docs/DELAY_VALIDATION.md`. Part A reproduces the figures above; part B scores the conditional arrival forecast on four past days against three baselines, with unfinished shipments kept in. Result: better than the committed date or ETA taken as certain, no better than pooled history, too sure at both ends.

- [~] **P2 — Validate order forecasts separately from simulation correctness.**
  Passing tests, stable seeds and a reproducible demonstration do not establish
  predictive accuracy or the real-world effect of expediting. Obtain independent
  outcomes and historical snapshots where available; otherwise state the validation
  limit explicitly. Acceptance: compare predicted late-order risks with held-out
  outcomes and distinguish placed orders from synthetic planned demand.
  Limit stated 2026-12-11 (`124bd4c`, README "Known limits", `docs/DELAY_VALIDATION.md` "Limits"): the data has no stock of a past day and no outcome after the snapshot, so late-order risks cannot be compared with held-out outcomes. The comparison itself stays open until such data exists.

## Remaining interface checks

None of these was run on 2026-12-11: Chrome showed an error page for the interface (two attempts), so nothing below was seen in a browser.
The label pass (`97ddc51`) was checked on rendered text in `tests/python/test_ui_wording.py`, not by eye.

- [ ] **P2 — Verify the complete accept → persist → recalculate flow in SCO.**
  On isolated test data, accept a decision through the browser and confirm the stored
  choice, note, shown `resultId`, expedite terms and effective date. Include an old
  screen after a newer run and the same action in both demand modes. Verify that
  the next simulation applies the accepted terms. This flow was not exercised in the
  browser during the review; existing unit tests cover parts of it.

- [ ] **P2 — Inspect synthetic delayed and discontinuous decision windows in the browser.**
  Contest examples did not exercise these cases. Acceptance: gaps are visible,
  future `helpsFrom` is explicit, displayed gains correspond to the displayed day,
  and accepting a future action does not apply it prematurely.

- [ ] **P3 — Check narrow/mobile layouts and keyboard interaction.**
  The visual review covered a desktop Chrome window. Verify navigation, the wide
  calendar, forms, tables, the tour and decision controls at narrow widths, including
  focus visibility, readable labels and access to off-screen content.

- [ ] **P3 — Verify the browser reset flow on disposable decisions.**
  Confirm the intended reset scope, reopened issues and recalculated plan, including
  the empty-state case. The browser reset action was not exercised in this review.
  Keep this separate from fixing the destructive smoke-test setup above.

## Verification already completed

- `make check` after the fixes of 2026-12-11: **437 tests passed** — 275 Python, 77 ObjectScript, 85 smoke (before them: 404).
- Dedicated UI script/layout checks: **7 passed**; these do not replace visual checks.
- Desktop Chrome: Decisions in both demand modes, action detail, Customers,
  Warehouse and Next lot inspected; mock customer draft and FEFO lookup worked.
- Browser What if trial completed: expected late orders 396.8 → 396.8 for the
  selected shipment/date; no action group or deadline changed.
- `tools/evidence_case.py` reproduced `docs/EVIDENCE_CASE.md` without differences.
- Supplier-history extraction excludes deliveries on or after the snapshot date;
  no leakage of those deliveries into that training history was found.
