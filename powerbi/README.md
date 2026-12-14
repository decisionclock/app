# Power BI report

`DecisionClock.pbix` is an interactive Power BI Desktop report on the SCO data. Each page answers one question for Sam, the warehouse manager:

| Page | Question | What to do on it |
|---|---|---|
| Decisions | What should Sam decide today? | The actions still open, with the last day each one helps. Two close on 13 December. Filter by urgency, or click a bar to see one action |
| Suppliers | Which supplier should Sam chase first? | On-time rate by supplier, worst 55.6 %, overall 59.6 %, and 22 overdue shipments. Click a supplier to see its own figures |
| Stock | Which stock needs attention? | Units by shelf-life status, 64,569 of which expire within 21 days, and the 8 lots to inspect. Filter by storage zone |
| Late orders | Which customers should Sam warn? | 171 late orders worth $17,251.58, by customer. Filter by whether the order has shipped |

## Open it

Open `DecisionClock.pbix` in Power BI Desktop (Windows, free). The data is already in the file; the stack does not have to run.

## Connect it to SCO and refresh

1. Start and bootstrap the stack: see [Quick start](../README.md#quick-start).
2. Install the 64-bit InterSystems IRIS ODBC driver. The report looks for it under the name `InterSystems IRIS ODBC35`.
3. In Power BI Desktop choose **Refresh**. If it asks for an account, choose **Database** and enter your SCO account. Power BI keeps it on your computer, not in the `.pbix` file.

The connection string, without an account:

```
Driver={InterSystems IRIS ODBC35};Server=127.0.0.1;Port=1972;Database=SC
```

If you changed `SCO_SUPERSERVER_PORT`, change the port under **Transform data > Data source settings**.

## The SQL views behind it

The report reads four SQL views in the schema `DecisionClock_Report`, which any ODBC or JDBC tool can use. They call the same rules as the API and the dashboard, as of the snapshot date, so the figures agree.

| View | One row for each |
|---|---|
| `SupplierDelivery` | Supply shipment, with its outcome and days of delay |
| `StockLots` | Inventory lot, with its shelf-life status, storage zone and whether to inspect it |
| `SalesOrders` | Sales order, with its outcome and days late |
| `Decisions` | Action in the latest decision plan of each demand mode, with its deadline and gain |

Two rules when building on them: filter `Decisions` by `demand` (`plan` adds planned demand to the placed orders, `firm` has placed orders only), and do not add up the gains of different actions, because they overlap. The storage zones and the inspect flag come from this project's synthetic dataset.

The bootstrap compiles the views, so their source stays with the other classes: [the views](../src-deferred/DecisionClock/Report/), [their functions](../src/DecisionClock/Report/Functions.cls) and [their tests](../tests/objectscript/ReportViewsTest.cls).

## Screenshots

Taken on a Portuguese (Brazil) system: the comma is the decimal separator, and "Mil" on the Stock axis means thousand, not million.

![Decisions: the actions still open and the last day each one helps](screenshots/decisions.png)

![Suppliers: on-time rate by supplier](screenshots/suppliers.png)

![Stock: units by shelf-life status and the lots to inspect](screenshots/stock.png)

![Late orders: late orders by customer](screenshots/late-orders.png)
