# How stable the recommendations are

The Decision Clock rests on simulated futures, so the same data can give a slightly different answer with another random seed or another number of futures. This page shows how much, on the contest data with the snapshot day 11 December 2026.

Produced by `python3 tools/stability.py --json docs/stability-runs.json` on 11 December 2026: 25 runs of the planner straight from the contest CSV files, with no SCO involved. Every run is in [`stability-runs.json`](stability-runs.json). The seeds were not chosen for their results: 20261211 is the application's default, the others are 1, 2, 3 and 4. Shipments are named by the first eight characters of their id.

## What holds in every run

- **Placed orders only: nothing to decide.** In all 6 runs about 85 of 263 placed orders ship late (85.4 to 85.7), and no action saves a whole order: the best expedite avoids 0.6 of one. This does not depend on the seed. Every recommendation below exists only when planned demand is counted, and is a statement about demand customers have not placed yet.
- **With planned demand, the first row is the same in all 15 runs.** Expediting shipment `deb80f67` is offered every time, always under "decide today", always with 13 December as its last day. It avoids 9.0 to 11.6 late orders; at 1000 futures the range narrows to 9.9 to 10.4.
- **The change of priority is offered in all 15 runs and can always wait**, until 21 or 22 December, avoiding 38.5 to 41.5 late orders. It is a trade-off in every run: it helps small orders at the cost of large ones.
- **Every expedite is a close call in every run.** The most reliable one, `deb80f67`, leaves fewer orders late in 64% to 75% of the futures; the others in 36% to 58%. No run calls an expedite a clear call.
- **No window has a gap** in any run, and none opens later than the snapshot day.
- **The shelf life assumed for inbound lots does not matter here.** With 30, 60 or 90 days the actions, their groups, days and gains are the same; the late count moves by 0.14 of an order.

## What moves, and why

| What | How much | Why |
|---|---|---|
| Last day of the change of priority, alone or combined with an expedite | 21 or 22 December | On the last day of a window the gain is close to the threshold of one order (in three runs looked at day by day it was 0.7 to 1.3 on 22 December), so the seed decides which side it falls on. The group does not change: it can wait either way. |
| Last day of the expedite of `7754ad7c` | 12 or 13 December | The same effect: its gain on 13 December is close to one order. It is "decide today" in every run where it is offered. |
| Group of the expedite of `460f6db3` | "decide today" (last day 13 December) in 4 runs, "can wait" (14 December) in 5 | Its gain on 14 December is close to one order, and the line between the two groups is a window that closes within two days of the snapshot. Read it as: decide by 13 December to be safe. |
| Which shipments are offered | `deb80f67` in 15 of 15 runs; `7754ad7c` in 12; `1a2c5e98` and `460f6db3` in 9 each | At most three shipments are offered, picked on the first 40 futures of the run. The second and third places are close, and the seed decides between three shipments of similar worth. This is the shortlist the README describes, not a proven best choice. |
| Gain of an action | within about 15% of its middle value at 100 futures, about 3% at 1000 | Sampling noise. It falls as the number of futures grows, as it should. |
| Expected late orders with planned demand | 395.7 to 401.5 | Sampling noise, about 1.5%. |

## What depends on the planned demand

The share of the demand plan counted as orders changes the answer more than anything else on this page, because almost all of the risk is in planned demand:

| Share of the plan counted | Expected late orders | Expedite of `deb80f67` | Change of priority |
|---|---|---|---|
| none (placed orders only) | about 85 | saves less than one order | saves nothing |
| 0.5 | 117.4 | decide today, by 13 December, 2.7 fewer late | can wait until 23 December, 2.5 fewer late |
| 0.75 | 280.8 | can wait until 15 December, 12.9 fewer late | can wait until 22 December, 24.5 fewer late |
| 1.0 | 395.7 to 401.5 | decide today, by 13 December, 9.0 to 11.6 fewer late | can wait until 21 or 22 December, 38.5 to 41.5 fewer late |

The deadline of the expedite is not monotonic in the share: at 0.75 it is later than at 0.5 and at 1.0. With less planned demand there is less to save, so the window is short because the gain is small; with all of it the stock runs out sooner, so the window is short because the components are needed earlier. The honest reading is that the date of this decision depends on how much of the plan one believes, and that the interface's two modes, placed orders only and with planned demand, are the two ends of that range.

## What this means for a decision

- The one action worth a decision on 11 December, if the demand plan is believed, is the expedite of `deb80f67`, by 13 December. That is stable.
- It is a close call, not a clear one: it helps in about two futures out of three, and what the supplier charges for it is not in the data.
- Treat a deadline as accurate to a day, not to the hour: a window's last day moved by one day between runs for three of the seven actions.
- 200 futures, the default, give the same groups and the same first row as 1000. 1000 futures take about two minutes per run here, 200 about 20 seconds.

## Every run

### Seeds and futures, planned demand

| Futures | Seed | Planned share | Shelf life | Late orders | Action | Group | Last day | Gain today | Value | Call | Helps in |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 100 | 20261211 | 1.0 | 60 | 398.99 | expedite deb80f67 | decide_today | 2026-12-13 | 11.54 | 2840 | close_call | 69% |
|  |  |  |  |  | expedite 7754ad7c | decide_today | 2026-12-13 | 10.07 | 2612 | close_call | 45% |
|  |  |  |  |  | expedite 460f6db3 | decide_today | 2026-12-13 | 7.08 | 1765 | close_call | 46% |
|  |  |  |  |  | combined deb80f67 | can_wait | 2026-12-22 | 47.22 | 6468 | trade_off | 100% |
|  |  |  |  |  | reallocate smallest_first | can_wait | 2026-12-22 | 40.07 | 4223 | trade_off | 100% |
| 100 | 1 | 1.0 | 60 | 395.72 | expedite deb80f67 | decide_today | 2026-12-13 | 9.03 | 2247 | close_call | 64% |
|  |  |  |  |  | expedite 1a2c5e98 | decide_today | 2026-12-13 | 7.34 | 1823 | close_call | 58% |
|  |  |  |  |  | expedite 460f6db3 | can_wait | 2026-12-14 | 7.87 | 1967 | close_call | 56% |
|  |  |  |  |  | combined deb80f67 | can_wait | 2026-12-21 | 44.08 | 5958 | trade_off | 100% |
|  |  |  |  |  | reallocate smallest_first | can_wait | 2026-12-21 | 38.47 | 4115 | trade_off | 100% |
| 100 | 2 | 1.0 | 60 | 400.64 | expedite 7754ad7c | decide_today | 2026-12-12 | 7.67 | 1999 | close_call | 36% |
|  |  |  |  |  | expedite deb80f67 | decide_today | 2026-12-13 | 10.9 | 2688 | close_call | 75% |
|  |  |  |  |  | expedite 1a2c5e98 | decide_today | 2026-12-13 | 8.47 | 2049 | close_call | 57% |
|  |  |  |  |  | combined 7754ad7c | can_wait | 2026-12-21 | 47.12 | 6215 | trade_off | 100% |
|  |  |  |  |  | reallocate smallest_first | can_wait | 2026-12-21 | 41.44 | 4454 | trade_off | 100% |
| 100 | 3 | 1.0 | 60 | 399.23 | expedite 7754ad7c | decide_today | 2026-12-12 | 8.11 | 2042 | close_call | 37% |
|  |  |  |  |  | expedite deb80f67 | decide_today | 2026-12-13 | 11.03 | 2723 | close_call | 69% |
|  |  |  |  |  | expedite 1a2c5e98 | decide_today | 2026-12-13 | 6.2 | 1516 | close_call | 53% |
|  |  |  |  |  | combined deb80f67 | can_wait | 2026-12-21 | 47.05 | 6488 | trade_off | 100% |
|  |  |  |  |  | reallocate smallest_first | can_wait | 2026-12-21 | 40.24 | 4335 | trade_off | 100% |
| 100 | 4 | 1.0 | 60 | 400.57 | expedite 7754ad7c | decide_today | 2026-12-12 | 9.22 | 2410 | close_call | 43% |
|  |  |  |  |  | expedite deb80f67 | decide_today | 2026-12-13 | 11.62 | 2958 | close_call | 68% |
|  |  |  |  |  | expedite 460f6db3 | decide_today | 2026-12-13 | 8.41 | 2122 | close_call | 55% |
|  |  |  |  |  | combined deb80f67 | can_wait | 2026-12-22 | 49.06 | 6890 | trade_off | 100% |
|  |  |  |  |  | reallocate smallest_first | can_wait | 2026-12-22 | 41.17 | 4379 | trade_off | 100% |
| 200 | 20261211 | 1.0 | 60 | 396.79 | expedite deb80f67 | decide_today | 2026-12-13 | 9.79 | 2439 | close_call | 69% |
|  |  |  |  |  | expedite 7754ad7c | decide_today | 2026-12-13 | 8.09 | 2103 | close_call | 36% |
|  |  |  |  |  | expedite 460f6db3 | can_wait | 2026-12-14 | 6.96 | 1762 | close_call | 51% |
|  |  |  |  |  | combined deb80f67 | can_wait | 2026-12-22 | 46.52 | 6264 | trade_off | 100% |
|  |  |  |  |  | reallocate smallest_first | can_wait | 2026-12-22 | 40.3 | 4297 | trade_off | 100% |
| 200 | 1 | 1.0 | 60 | 397.21 | expedite deb80f67 | decide_today | 2026-12-13 | 9.96 | 2482 | close_call | 70% |
|  |  |  |  |  | expedite 1a2c5e98 | decide_today | 2026-12-13 | 6.61 | 1659 | close_call | 56% |
|  |  |  |  |  | expedite 460f6db3 | can_wait | 2026-12-14 | 7.82 | 1986 | close_call | 55% |
|  |  |  |  |  | combined deb80f67 | can_wait | 2026-12-21 | 45.45 | 6181 | trade_off | 100% |
|  |  |  |  |  | reallocate smallest_first | can_wait | 2026-12-21 | 39.23 | 4194 | trade_off | 100% |
| 200 | 2 | 1.0 | 60 | 399.3 | expedite 7754ad7c | decide_today | 2026-12-12 | 7.76 | 1997 | close_call | 37% |
|  |  |  |  |  | expedite deb80f67 | decide_today | 2026-12-13 | 10.59 | 2607 | close_call | 72% |
|  |  |  |  |  | expedite 1a2c5e98 | decide_today | 2026-12-13 | 7.14 | 1738 | close_call | 54% |
|  |  |  |  |  | combined 7754ad7c | can_wait | 2026-12-21 | 47.05 | 6207 | trade_off | 99% |
|  |  |  |  |  | reallocate smallest_first | can_wait | 2026-12-21 | 41.38 | 4477 | trade_off | 99% |
| 200 | 3 | 1.0 | 60 | 400.04 | expedite deb80f67 | decide_today | 2026-12-13 | 10.85 | 2669 | close_call | 71% |
|  |  |  |  |  | expedite 7754ad7c | decide_today | 2026-12-13 | 7.98 | 2029 | close_call | 38% |
|  |  |  |  |  | expedite 1a2c5e98 | decide_today | 2026-12-13 | 6.62 | 1644 | close_call | 51% |
|  |  |  |  |  | combined deb80f67 | can_wait | 2026-12-22 | 48.11 | 6585 | trade_off | 100% |
|  |  |  |  |  | reallocate smallest_first | can_wait | 2026-12-22 | 41.45 | 4478 | trade_off | 100% |
| 200 | 4 | 1.0 | 60 | 401.49 | expedite 7754ad7c | decide_today | 2026-12-12 | 8.8 | 2265 | close_call | 41% |
|  |  |  |  |  | expedite deb80f67 | decide_today | 2026-12-13 | 10.78 | 2742 | close_call | 67% |
|  |  |  |  |  | expedite 460f6db3 | decide_today | 2026-12-13 | 7.93 | 1978 | close_call | 52% |
|  |  |  |  |  | combined deb80f67 | can_wait | 2026-12-22 | 48.89 | 6796 | trade_off | 100% |
|  |  |  |  |  | reallocate smallest_first | can_wait | 2026-12-22 | 41.51 | 4458 | trade_off | 100% |
| 1000 | 20261211 | 1.0 | 60 | 397.21 | expedite deb80f67 | decide_today | 2026-12-13 | 9.85 | 2458 | close_call | 67% |
|  |  |  |  |  | expedite 7754ad7c | decide_today | 2026-12-13 | 8.15 | 2114 | close_call | 38% |
|  |  |  |  |  | expedite 460f6db3 | decide_today | 2026-12-13 | 7.51 | 1915 | close_call | 50% |
|  |  |  |  |  | combined deb80f67 | can_wait | 2026-12-22 | 46.36 | 6251 | trade_off | 100% |
|  |  |  |  |  | reallocate smallest_first | can_wait | 2026-12-22 | 40.01 | 4255 | trade_off | 100% |
| 1000 | 1 | 1.0 | 60 | 397.68 | expedite deb80f67 | decide_today | 2026-12-13 | 10.3 | 2565 | close_call | 69% |
|  |  |  |  |  | expedite 1a2c5e98 | decide_today | 2026-12-13 | 6.69 | 1683 | close_call | 55% |
|  |  |  |  |  | expedite 460f6db3 | can_wait | 2026-12-14 | 8.11 | 2041 | close_call | 53% |
|  |  |  |  |  | combined deb80f67 | can_wait | 2026-12-21 | 46.07 | 6268 | trade_off | 100% |
|  |  |  |  |  | reallocate smallest_first | can_wait | 2026-12-21 | 39.4 | 4191 | trade_off | 100% |
| 1000 | 2 | 1.0 | 60 | 397.94 | expedite 7754ad7c | decide_today | 2026-12-12 | 8.06 | 2090 | close_call | 37% |
|  |  |  |  |  | expedite deb80f67 | decide_today | 2026-12-13 | 10.43 | 2591 | close_call | 71% |
|  |  |  |  |  | expedite 1a2c5e98 | decide_today | 2026-12-13 | 7.02 | 1763 | close_call | 53% |
|  |  |  |  |  | combined 7754ad7c | can_wait | 2026-12-21 | 45.99 | 6112 | trade_off | 100% |
|  |  |  |  |  | reallocate smallest_first | can_wait | 2026-12-21 | 40.07 | 4297 | trade_off | 100% |
| 1000 | 3 | 1.0 | 60 | 396.33 | expedite 7754ad7c | decide_today | 2026-12-12 | 7.99 | 2055 | close_call | 36% |
|  |  |  |  |  | expedite deb80f67 | decide_today | 2026-12-13 | 10.31 | 2570 | close_call | 69% |
|  |  |  |  |  | expedite 1a2c5e98 | decide_today | 2026-12-13 | 7.33 | 1845 | close_call | 56% |
|  |  |  |  |  | combined deb80f67 | can_wait | 2026-12-21 | 45.68 | 6223 | trade_off | 100% |
|  |  |  |  |  | reallocate smallest_first | can_wait | 2026-12-21 | 39.1 | 4155 | trade_off | 100% |
| 1000 | 4 | 1.0 | 60 | 397.98 | expedite 7754ad7c | decide_today | 2026-12-12 | 7.49 | 1924 | close_call | 37% |
|  |  |  |  |  | expedite deb80f67 | decide_today | 2026-12-13 | 10.15 | 2529 | close_call | 68% |
|  |  |  |  |  | expedite 460f6db3 | can_wait | 2026-12-14 | 8.07 | 2032 | close_call | 54% |
|  |  |  |  |  | combined deb80f67 | can_wait | 2026-12-21 | 46.4 | 6310 | trade_off | 100% |
|  |  |  |  |  | reallocate smallest_first | can_wait | 2026-12-21 | 40.02 | 4275 | trade_off | 99% |

| Action | Offered in | Groups | Last day | Gain today | Call |
|---|---|---|---|---|---|
| combined 7754ad7c | 3 of 15 runs | can_wait | 2026-12-21 | 45.99 to 47.12 | trade_off |
| combined deb80f67 | 12 of 15 runs | can_wait | 2026-12-21 to 2026-12-22 | 44.08 to 49.06 | trade_off |
| expedite 1a2c5e98 | 9 of 15 runs | decide_today | 2026-12-13 | 6.2 to 8.47 | close_call |
| expedite 460f6db3 | 9 of 15 runs | can_wait, decide_today | 2026-12-13 to 2026-12-14 | 6.96 to 8.41 | close_call |
| expedite 7754ad7c | 12 of 15 runs | decide_today | 2026-12-12 to 2026-12-13 | 7.49 to 10.07 | close_call |
| expedite deb80f67 | 15 of 15 runs | decide_today | 2026-12-13 | 9.03 to 11.62 | close_call |
| reallocate smallest_first | 15 of 15 runs | can_wait | 2026-12-21 to 2026-12-22 | 38.47 to 41.51 | trade_off |

### Placed orders only

| Futures | Seed | Planned share | Shelf life | Late orders | Action | Group | Last day | Gain today | Value | Call | Helps in |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 100 | 20261211 | none | 60 | 85.74 | expedite d9882c88 | no_longer_helps |  | 0.6 | 49 | none | 7% |
|  |  |  |  |  | expedite b4983ee8 | no_longer_helps |  | 0.47 | 37 | none | 5% |
|  |  |  |  |  | expedite a91f55ee | no_longer_helps |  | 0.41 | 28 | none | 5% |
|  |  |  |  |  | combined a91f55ee | no_longer_helps |  | -0.39 | -258 | none | 8% |
|  |  |  |  |  | reallocate smallest_first | no_longer_helps |  | -0.49 | -268 | none | 8% |
| 100 | 1 | none | 60 | 85.42 | expedite 81b8b7b9 | no_longer_helps |  | 0.28 | 16 | none | 4% |
|  |  |  |  |  | expedite a4d7b9fc | no_longer_helps |  | 0.28 | 16 | none | 4% |
|  |  |  |  |  | expedite 5b2b1e26 | no_longer_helps |  | 0.21 | 12 | none | 3% |
|  |  |  |  |  | combined 5b2b1e26 | no_longer_helps |  | -0.61 | -278 | none | 6% |
|  |  |  |  |  | reallocate smallest_first | no_longer_helps |  | -0.64 | -280 | none | 6% |
| 100 | 2 | none | 60 | 85.42 | expedite d9882c88 | no_longer_helps |  | 0.42 | 24 | none | 6% |
|  |  |  |  |  | expedite 81b8b7b9 | no_longer_helps |  | 0.21 | 12 | none | 3% |
|  |  |  |  |  | expedite 313fe7b5 | no_longer_helps |  | 0.14 | 8 | none | 2% |
|  |  |  |  |  | combined d9882c88 | no_longer_helps |  | -0.58 | -276 | none | 6% |
|  |  |  |  |  | reallocate smallest_first | no_longer_helps |  | -0.64 | -280 | none | 6% |
| 200 | 20261211 | none | 60 | 85.61 | expedite d9882c88 | no_longer_helps |  | 0.44 | 33 | none | 6% |
|  |  |  |  |  | expedite b4983ee8 | no_longer_helps |  | 0.45 | 30 | none | 6% |
|  |  |  |  |  | expedite a91f55ee | no_longer_helps |  | 0.38 | 24 | none | 5% |
|  |  |  |  |  | combined a91f55ee | no_longer_helps |  | -0.46 | -266 | none | 7% |
|  |  |  |  |  | reallocate smallest_first | no_longer_helps |  | -0.54 | -273 | none | 7% |
| 200 | 1 | none | 60 | 85.66 | expedite a4d7b9fc | no_longer_helps |  | 0.45 | 28 | none | 6% |
|  |  |  |  |  | expedite 81b8b7b9 | no_longer_helps |  | 0.31 | 20 | none | 4% |
|  |  |  |  |  | expedite 5b2b1e26 | no_longer_helps |  | 0.14 | 8 | none | 2% |
|  |  |  |  |  | combined 5b2b1e26 | no_longer_helps |  | -0.43 | -268 | none | 9% |
|  |  |  |  |  | reallocate smallest_first | no_longer_helps |  | -0.46 | -270 | none | 9% |
| 200 | 2 | none | 60 | 85.38 | expedite d9882c88 | no_longer_helps |  | 0.38 | 24 | none | 5% |
|  |  |  |  |  | expedite 81b8b7b9 | no_longer_helps |  | 0.28 | 18 | none | 4% |
|  |  |  |  |  | expedite 313fe7b5 | no_longer_helps |  | 0.1 | 6 | none | 1% |
|  |  |  |  |  | combined d9882c88 | no_longer_helps |  | -0.62 | -276 | none | 5% |
|  |  |  |  |  | reallocate smallest_first | no_longer_helps |  | -0.69 | -283 | none | 5% |

| Action | Offered in | Groups | Last day | Gain today | Call |
|---|---|---|---|---|---|
| combined 5b2b1e26 | 2 of 6 runs | no_longer_helps | none | -0.61 to -0.43 | none |
| combined a91f55ee | 2 of 6 runs | no_longer_helps | none | -0.46 to -0.39 | none |
| combined d9882c88 | 2 of 6 runs | no_longer_helps | none | -0.62 to -0.58 | none |
| expedite 313fe7b5 | 2 of 6 runs | no_longer_helps | none | 0.1 to 0.14 | none |
| expedite 5b2b1e26 | 2 of 6 runs | no_longer_helps | none | 0.14 to 0.21 | none |
| expedite 81b8b7b9 | 4 of 6 runs | no_longer_helps | none | 0.21 to 0.31 | none |
| expedite a4d7b9fc | 2 of 6 runs | no_longer_helps | none | 0.28 to 0.45 | none |
| expedite a91f55ee | 2 of 6 runs | no_longer_helps | none | 0.38 to 0.41 | none |
| expedite b4983ee8 | 2 of 6 runs | no_longer_helps | none | 0.45 to 0.47 | none |
| expedite d9882c88 | 4 of 6 runs | no_longer_helps | none | 0.38 to 0.6 | none |
| reallocate smallest_first | 6 of 6 runs | no_longer_helps | none | -0.69 to -0.46 | none |

### Share of planned demand

| Futures | Seed | Planned share | Shelf life | Late orders | Action | Group | Last day | Gain today | Value | Call | Helps in |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 200 | 20261211 | 0.5 | 60 | 117.42 | expedite 7754ad7c | decide_today | 2026-12-12 | 2.91 | 613 | close_call | 24% |
|  |  |  |  |  | expedite deb80f67 | decide_today | 2026-12-13 | 2.73 | 575 | close_call | 29% |
|  |  |  |  |  | expedite 460f6db3 | decide_today | 2026-12-13 | 2.08 | 445 | close_call | 18% |
|  |  |  |  |  | combined deb80f67 | can_wait | 2026-12-23 | 4.57 | 259 | trade_off | 93% |
|  |  |  |  |  | reallocate smallest_first | can_wait | 2026-12-23 | 2.45 | -331 | trade_off | 84% |
| 200 | 20261211 | 0.75 | 60 | 280.75 | expedite 7754ad7c | decide_today | 2026-12-13 | 8.48 | 2082 | close_call | 35% |
|  |  |  |  |  | expedite deb80f67 | can_wait | 2026-12-15 | 12.87 | 3041 | close_call | 70% |
|  |  |  |  |  | expedite 460f6db3 | can_wait | 2026-12-16 | 13.71 | 3213 | close_call | 72% |
|  |  |  |  |  | combined 460f6db3 | can_wait | 2026-12-22 | 32.41 | 4435 | trade_off | 100% |
|  |  |  |  |  | reallocate smallest_first | can_wait | 2026-12-22 | 24.5 | 2003 | trade_off | 97% |

| Action | Offered in | Groups | Last day | Gain today | Call |
|---|---|---|---|---|---|
| combined 460f6db3 | 1 of 2 runs | can_wait | 2026-12-22 | 32.41 | trade_off |
| combined deb80f67 | 1 of 2 runs | can_wait | 2026-12-23 | 4.57 | trade_off |
| expedite 460f6db3 | 2 of 2 runs | can_wait, decide_today | 2026-12-13 to 2026-12-16 | 2.08 to 13.71 | close_call |
| expedite 7754ad7c | 2 of 2 runs | decide_today | 2026-12-12 to 2026-12-13 | 2.91 to 8.48 | close_call |
| expedite deb80f67 | 2 of 2 runs | can_wait, decide_today | 2026-12-13 to 2026-12-15 | 2.73 to 12.87 | close_call |
| reallocate smallest_first | 2 of 2 runs | can_wait | 2026-12-22 to 2026-12-23 | 2.45 to 24.5 | trade_off |

### Shelf life of inbound lots, days

| Futures | Seed | Planned share | Shelf life | Late orders | Action | Group | Last day | Gain today | Value | Call | Helps in |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 200 | 20261211 | 1.0 | 30 | 396.93 | expedite deb80f67 | decide_today | 2026-12-13 | 9.79 | 2439 | close_call | 69% |
|  |  |  |  |  | expedite 7754ad7c | decide_today | 2026-12-13 | 8.09 | 2103 | close_call | 36% |
|  |  |  |  |  | expedite 460f6db3 | can_wait | 2026-12-14 | 6.96 | 1762 | close_call | 51% |
|  |  |  |  |  | combined deb80f67 | can_wait | 2026-12-22 | 46.52 | 6263 | trade_off | 100% |
|  |  |  |  |  | reallocate smallest_first | can_wait | 2026-12-22 | 40.3 | 4296 | trade_off | 100% |
| 200 | 20261211 | 1.0 | 90 | 396.79 | expedite deb80f67 | decide_today | 2026-12-13 | 9.79 | 2439 | close_call | 69% |
|  |  |  |  |  | expedite 7754ad7c | decide_today | 2026-12-13 | 8.09 | 2103 | close_call | 36% |
|  |  |  |  |  | expedite 460f6db3 | can_wait | 2026-12-14 | 6.96 | 1762 | close_call | 51% |
|  |  |  |  |  | combined deb80f67 | can_wait | 2026-12-22 | 46.52 | 6264 | trade_off | 100% |
|  |  |  |  |  | reallocate smallest_first | can_wait | 2026-12-22 | 40.3 | 4297 | trade_off | 100% |

| Action | Offered in | Groups | Last day | Gain today | Call |
|---|---|---|---|---|---|
| combined deb80f67 | 2 of 2 runs | can_wait | 2026-12-22 | 46.52 | trade_off |
| expedite 460f6db3 | 2 of 2 runs | can_wait | 2026-12-14 | 6.96 | close_call |
| expedite 7754ad7c | 2 of 2 runs | decide_today | 2026-12-13 | 8.09 | close_call |
| expedite deb80f67 | 2 of 2 runs | decide_today | 2026-12-13 | 9.79 | close_call |
| reallocate smallest_first | 2 of 2 runs | can_wait | 2026-12-22 | 40.3 | trade_off |
