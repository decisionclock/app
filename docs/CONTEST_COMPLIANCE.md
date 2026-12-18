# Contest compliance

How each requirement of the InterSystems "Holiday Rush Supply Chain" contest is met, and how to check it. All commands assume a bootstrapped stack (`make up && make bootstrap`). Status is as of 17 December 2026.

## Required

| Requirement | Where | How to check | Status |
|---|---|---|---|
| Runs on `intersystems/supplychainorchestrator-community:2026.1-1.7.3` | `compose.yaml` | `grep image: compose.yaml` | Done |
| Open-source repository with an English README that starts with a TL;DR | `README.md`, `LICENSE` (MIT) | Read the first lines of the README | Done; published at <https://github.com/decisionclock/app> |
| Task 1: supplier performance KPI, native SCO | KPIs `SupplierOnTimeDelivery`, `SupplierOverdueShipments` on cube `DecisionClockSupplierDelivery` | `GET /api/SC/scbi/v1/kpi/values/SupplierOnTimeDelivery?expandDimension=supplier`; `tests/smoke/test_supplier_kpi.py` | Done |
| Task 2: next-expiring lot API | `GET /decisionclock/api/items/{itemId}/next-lot` over `SC_Data.ProductInventory` | `tests/smoke/test_next_lot.py` | Done |
| Task 3: humidity alerts from external weather data | SCO production items `Decision Clock Weather Feed` and `Decision Clock Humidity Process`, custom SCO objects, issue KPI `WarehouseHumidityAlert`, native SCO issues | `GET /decisionclock/api/humidity`; `tests/smoke/test_humidity.py`; `tests/objectscript/HumidityPipelineTest.cls` | Done, against a synthetic weather feed (see below) |
| Task 4: dashboard | IRIS BI dashboard `DecisionClock/Warehouse`, 10 widgets | Open the dashboard link from `GET /decisionclock/api/overview`; `tests/smoke/test_dashboard.py` | Done |
| No code changes during voting (21 to 27 December) | | Git history | Planned: freeze on 18 December |

## Bonuses claimed

| Bonus | Where | How to check | Status |
|---|---|---|---|
| Embedded Python | `python/decisionclock/`, called through `src/DecisionClock/Py.cls` | `tests/python`, and any REST route that computes (next lot, humidity, simulations) | Done |
| Docker | `compose.yaml`, `Makefile` | `make up && make bootstrap && make check` | Done |
| Custom dataset | `data/synthetic/zone-humidity/`, `tools/generate_zone_humidity.py` | `GET /decisionclock/api/humidity/zones`; `tests/python/test_zones.py`; `tests/smoke/test_zones.py` | Done |
| Community Idea | DPI-I-772, `src/DecisionClock/Pipeline/Log.cls` and what is built on it | `GET /decisionclock/api/pipelines`; `tests/smoke/test_pipelines.py` | Done; the idea is marked "Community Opportunity" on the Ideas Portal (checked 17 December 2026) |
| IPM package | `module.xml`, `scripts/ipm-install.sh` | `make reset && make up && make ipm && make check` | Done: version 1.0.0 is in the public registry |
| Power BI | [`powerbi/`](../powerbi/README.md): `DecisionClock.pbix` and the SQL views in `DecisionClock_Report` it reads | Open the `.pbix` in Power BI Desktop; to refresh from SCO, follow `powerbi/README.md`; `tests/objectscript/ReportViewsTest.cls` | Done |
| Bug reports for SCO | [#87](https://github.com/intersystems-community/sco-bug-reports/issues/87), [#88](https://github.com/intersystems-community/sco-bug-reports/issues/88) | Follow the steps in each report | Filed |
| Online demo | <https://38-244-190-116.sslip.io>, `deploy/` | Open the link; no sign-in | Done |
| Video | <https://youtu.be/zb644LWEZrE> | Watch it (1:31) | Done |
| Articles | [English article](https://community.intersystems.com/post/decision-clock-which-supply-chain-decisions-expire-first) | | English published; Spanish translation waiting for moderation |
| Survey | | | Done |

Not claimed: Tableau.

## Things a judge should know

- **Snapshot date.** Everything is calculated as of 11 December 2026 08:00 UTC (`DecisionClock.Config.AsOf`), not the system clock, so results do not change with the day the stack is started.
- **Weather.** The stack ships with a synthetic weather feed (`weather-mock/`, source `synthetic_mock`) shaped like the Open-Meteo API, so the humidity scenario is the same on every machine and needs no internet. The feed URL is a setting.
- **Synthetic data is labelled.** The zone humidity dataset and the weather feed are synthetic and say so in the API responses and the interface. The demand-plan view of the Decision Clock uses planned demand from the contest dataset, labelled as planned.
- **What bootstrap changes in SCO** is listed in the README: it clears the "change password" flag of the built-in accounts and switches IRIS BI on for the namespace web application. This is for a local demo, not for an exposed server.
- **Full check from nothing:** `make reset && make up && make bootstrap && make check`.
