/// Reporting view: one row for each supply shipment, judged by DecisionClock.Delivery.
/// On-time rate = SUM(onTime) / SUM(completed). Overdue shipments are still open.
/// Computed columns need the CAST: without it IRIS returns no label when a query groups by them.
Class DecisionClock.Report.SupplierDelivery [ ClassType = view, DdlAllowed, Not ProcedureBlock, SqlTableName = SupplierDelivery, ViewQuery = {
SELECT shipmentId, supplierId, supplierName, status, committedDate, arrivalDate, outcome, delayDays,
  CASE WHEN outcome IN ('OnTime', 'Late') THEN 1 ELSE 0 END AS completed,
  CASE WHEN outcome = 'OnTime' THEN 1 ELSE 0 END AS onTime,
  CASE WHEN outcome = 'OverdueOpen' THEN 1 ELSE 0 END AS overdue
FROM (SELECT %EXACT(s.uid) AS shipmentId, %EXACT(s.supplierId) AS supplierId, %EXACT(p.name) AS supplierName, %EXACT(s.status) AS status,
    CAST(s.committedTimeOfArrival AS DATE) AS committedDate, CAST(s.actualTimeOfArrival AS DATE) AS arrivalDate,
    CAST(DecisionClock_Report.DeliveryOutcome(s.committedTimeOfArrival, s.actualTimeOfArrival, s.status) AS VARCHAR(32)) AS outcome,
    CAST(DecisionClock_Report.DeliveryDelayDays(s.committedTimeOfArrival, s.actualTimeOfArrival, s.status) AS INTEGER) AS delayDays
  FROM SC_Data.SupplyShipment s LEFT JOIN SC_Data.Supplier p ON p.uid = s.supplierId)
} ]
{
}
