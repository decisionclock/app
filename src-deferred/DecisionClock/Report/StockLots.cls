/// Reporting view: one row for each inventory lot, judged by DecisionClock.ShelfLife.
/// The storage zone and the inspect flag come from the synthetic zone humidity dataset.
/// Computed columns need the CAST: without it IRIS returns no label when a query groups by them.
Class DecisionClock.Report.StockLots [ ClassType = view, DdlAllowed, Not ProcedureBlock, SqlTableName = StockLots, ViewQuery = {
SELECT %EXACT(l.uid) AS lotId, %EXACT(l.productId) AS itemId, %EXACT(p.name) AS itemName, %EXACT(p.productCategory) AS category,
  l.quantity AS quantity, CAST(l.expirationDate AS DATE) AS expirationDate,
  CAST(DecisionClock_Report.ShelfDaysLeft(l.expirationDate) AS INTEGER) AS daysLeft,
  CAST(DecisionClock_Report.ShelfStatus(l.expirationDate) AS VARCHAR(32)) AS shelfStatus,
  %EXACT(z.uid) AS zoneId, %EXACT(z.name) AS zoneName,
  CASE WHEN i.lotId IS NULL THEN 0 ELSE 1 END AS inspect
FROM SC_Data.ProductInventory l
  LEFT JOIN SC_Data.Product p ON p.uid = l.productId
  LEFT JOIN SC_Data.StorageZoneItem k ON k.itemId = l.productId
  LEFT JOIN SC_Data.StorageZone z ON z.uid = k.zoneId
  LEFT JOIN DecisionClock_Report.LotsToInspect() i ON i.lotId = l.uid
} ]
{
}
