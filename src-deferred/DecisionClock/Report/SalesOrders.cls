/// Reporting view: one row for each sales order, judged by DecisionClock.Orders.
/// Computed columns need the CAST: without it IRIS returns no label when a query groups by them.
Class DecisionClock.Report.SalesOrders [ ClassType = view, DdlAllowed, Not ProcedureBlock, SqlTableName = SalesOrders, ViewQuery = {
SELECT orderId, customerId, customerName, status, placedDate, committedShipDate, committedDeliveryDate, orderValue, currency, outcome, daysLate,
  CASE WHEN outcome IN ('LateToShip', 'LateInTransit') THEN 1 ELSE 0 END AS late,
  CASE WHEN outcome IN ('LateToShip', 'LateInTransit', 'AwaitingShipment', 'InTransit') THEN 1 ELSE 0 END AS openOrder
FROM (SELECT %EXACT(o.uid) AS orderId, %EXACT(o.customerId) AS customerId, %EXACT(c.name) AS customerName, %EXACT(o.orderStatus) AS status,
    CAST(o.orderPlacedDate AS DATE) AS placedDate, CAST(o.committedShipDate AS DATE) AS committedShipDate, CAST(o.committedDeliveryDate AS DATE) AS committedDeliveryDate,
    o.orderValue AS orderValue, %EXACT(o.orderCurrency) AS currency,
    CAST(DecisionClock_Report.OrderOutcome(o.orderStatus, o.committedShipDate, o.committedDeliveryDate) AS VARCHAR(32)) AS outcome,
    CAST(DecisionClock_Report.OrderDaysLate(o.orderStatus, o.committedShipDate, o.committedDeliveryDate) AS INTEGER) AS daysLate
  FROM SC_Data.SalesOrder o LEFT JOIN SC_Data.Customer c ON c.uid = o.customerId)
} ]
{
}
