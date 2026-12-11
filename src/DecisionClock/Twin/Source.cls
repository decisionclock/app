/// Reads the rows the warehouse twin needs from the SCO tables. Read-only.
/// The snapshot itself is assembled in python/decisionclock/snapshot.py.
Class DecisionClock.Twin.Source
{

ClassMethod Raw() As %DynamicObject
{
    set asOf = ##class(DecisionClock.Config).AsOf()
    set today = ##class(DecisionClock.Delivery).Day(asOf)
    set raw = {"asOf": (asOf)}

    set raw.lots = ..Rows("SELECT uid AS id, productId AS item, quantity, expirationDate AS expiry FROM SC_Data.ProductInventory WHERE siteLocationId = ?", "quantity", ##class(DecisionClock.Config).WarehouseId())
    set raw.inbound = ..Rows("SELECT uid AS id, supplierId AS supplier, committedTimeOfArrival AS committed, estimatedTimeOfArrival AS eta FROM SC_Data.SupplyShipment WHERE actualTimeOfArrival IS NULL AND (status IS NULL OR UPPER(status) <> 'CANCELLED')")
    set raw.inboundLines = ..Rows("SELECT l.supplyShipmentId AS shipment, l.productId AS item, l.quantityShipped AS quantity FROM SC_Data.SupplyShipmentLine l JOIN SC_Data.SupplyShipment s ON s.uid = l.supplyShipmentId WHERE s.actualTimeOfArrival IS NULL", "quantity")
    set raw.orders = ..Rows("SELECT uid AS id, customerId AS customer, committedShipDate AS due, orderValue AS value FROM SC_Data.SalesOrder WHERE UPPER(orderStatus) IN ('OPEN', 'PARTIALSHIP')", "value")
    set raw.orderLines = ..Rows("SELECT l.salesOrderId AS ""order"", l.productId AS product, l.quantity, (SELECT SUM(s.quantityShipped) FROM SC_Data.SalesShipmentLine s WHERE s.salesOrderLineId = l.uid) AS shipped FROM SC_Data.SalesOrderLine l JOIN SC_Data.SalesOrder o ON o.uid = l.salesOrderId WHERE UPPER(o.orderStatus) IN ('OPEN', 'PARTIALSHIP')", "quantity,shipped")
    set raw.bom = ..Rows("SELECT productId AS product, itemId AS item, quantity FROM SC_Data.BOM", "quantity")
    set raw.plan = ..Rows("SELECT productId AS product, startDate AS start, timeFrameDays AS days, quantity FROM SC_Data.DemandPlan", "days,quantity")
    // What each kit sells for, to value planned demand that nobody has ordered yet.
    set raw.prices = ..Rows("SELECT product, price, currency, COUNT(*) AS lines FROM (SELECT productId AS product, value / quantity AS price, valueCurrency AS currency FROM SC_Data.SalesOrderLine WHERE quantity > 0 AND value IS NOT NULL) GROUP BY product, price, currency", "price,lines")
    set raw.placed = ..Rows("SELECT l.productId AS product, o.committedShipDate AS day, SUM(l.quantity) AS quantity FROM SC_Data.SalesOrderLine l JOIN SC_Data.SalesOrder o ON o.uid = l.salesOrderId WHERE o.committedShipDate IS NOT NULL GROUP BY l.productId, o.committedShipDate", "quantity")

    // Display names only: they take no part in the calculation.
    set raw.names = {"suppliers": (..Rows("SELECT uid AS id, name FROM SC_Data.Supplier")), "products": (..Rows("SELECT uid AS id, name FROM SC_Data.Product")), "customers": (..Rows("SELECT uid AS id, name FROM SC_Data.Customer"))}

    // Supplier history: arrival day minus committed day, for shipments that arrived before the snapshot.
    set history = []
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT supplierId, committedTimeOfArrival, actualTimeOfArrival FROM SC_Data.SupplyShipment WHERE actualTimeOfArrival IS NOT NULL AND committedTimeOfArrival IS NOT NULL")
    while rs.%Next() {
        set arrived = ##class(DecisionClock.Delivery).Day(rs.actualTimeOfArrival)
        set committed = ##class(DecisionClock.Delivery).Day(rs.committedTimeOfArrival)
        if (arrived = "") || (committed = "") || (arrived >= today) continue
        set row = {"supplier": (rs.supplierId)}
        do row.%Set("delay", arrived - committed, "number")
        do history.%Push(row)
    }
    set raw.history = history
    return raw
}

/// Runs a query and returns its rows as objects keyed by column alias.
/// Columns named in `numeric` become JSON numbers (empty becomes 0); the rest are strings.
/// 1 when the shipment is one the planner reads as on its way: the same condition as the
/// inbound rows of Raw(), with a committed date.
ClassMethod IsOpenShipment(id As %String) As %Boolean
{
    set n = 0
    &sql(SELECT COUNT(*) INTO :n FROM SC_Data.SupplyShipment WHERE uid = :id AND actualTimeOfArrival IS NULL AND committedTimeOfArrival IS NOT NULL AND (status IS NULL OR UPPER(status) <> 'CANCELLED'))
    return n > 0
}

ClassMethod Rows(sql As %String, numeric As %String = "", args...) As %DynamicArray
{
    set statement = ##class(%SQL.Statement).%New()
    $$$ThrowOnError(statement.%Prepare(sql))
    set rs = statement.%Execute(args...)
    if rs.%SQLCODE < 0 throw ##class(%Exception.SQL).CreateFromSQLCODE(rs.%SQLCODE, rs.%Message)
    set columns = rs.%GetMetadata().columns
    set rows = []
    while rs.%Next() {
        set row = {}
        for i = 1:1:columns.Count() {
            set name = columns.GetAt(i).colName
            set value = rs.%GetData(i)
            if $listfind($listfromstring(numeric), name) {
                do row.%Set(name, +value, "number")
            } elseif value = "" {
                do row.%Set(name, "", "null")
            } else {
                do row.%Set(name, value, "string")
            }
        }
        do rows.%Push(row)
    }
    return rows
}

}
