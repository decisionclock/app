/// The reporting views that external BI tools read: same figures as the API, and safe to group.
/// Needs a bootstrapped stack: the views are compiled by the setup, over the contest data.
Class DecisionClock.Tests.ReportViewsTest Extends %UnitTest.TestCase
{

/// First row of a query as values joined with "|", or the SQL error.
Method Row(sql As %String, args...) As %String
{
    set rs = ##class(%SQL.Statement).%ExecDirect(, sql, args...)
    if rs.%SQLCODE < 0 return "SQLCODE "_rs.%SQLCODE_" "_rs.%Message
    if 'rs.%Next() return ""
    set text = ""
    for i = 1:1:rs.%ResultColumnCount { set text = text_$select(i = 1: "", 1: "|")_rs.%GetData(i) }
    return text
}

Method TestSupplierFiguresAreThoseOfTheOverview()
{
    set suppliers = ##class(DecisionClock.Overview).Get().suppliers
    set want = suppliers.onTime_"|"_suppliers.completedShipments_"|"_suppliers.overdueOpenShipments
    do $$$AssertEquals(..Row("SELECT SUM(onTime), SUM(completed), SUM(overdue) FROM DecisionClock_Report.SupplierDelivery"), want)
}

Method TestStockFiguresAreThoseOfTheOverview()
{
    set stock = ##class(DecisionClock.Overview).Get().stock
    for pair = "Expired:expired", "ExpiringSoon:expiringSoon", "Shippable:shippable" {
        set part = stock.%Get($piece(pair, ":", 2))
        do $$$AssertEquals(..Row("SELECT COUNT(*), SUM(quantity) FROM DecisionClock_Report.StockLots WHERE shelfStatus = ?", $piece(pair, ":", 1)), part.lots_"|"_part.units, pair)
    }
}

Method TestOrderFiguresAreThoseOfTheOverview()
{
    set orders = ##class(DecisionClock.Overview).Get().salesOrders
    do $$$AssertEquals(..Row("SELECT COUNT(*), SUM(openOrder), SUM(late) FROM DecisionClock_Report.SalesOrders"), orders.orders_"|"_orders.openOrders_"|"_orders.late)
    do $$$AssertEquals(+..Row("SELECT SUM(orderValue) FROM DecisionClock_Report.SalesOrders WHERE late = 1"), +orders.lateValue)
}

/// A join that matches twice would count stock or orders double.
Method TestNoRowIsLostOrRepeated()
{
    for spec = "SupplierDelivery:SupplyShipment:shipmentId", "StockLots:ProductInventory:lotId", "SalesOrders:SalesOrder:orderId" {
        set rows = ..Row("SELECT COUNT(*) FROM SC_Data."_$piece(spec, ":", 2))
        do $$$AssertEquals(..Row("SELECT COUNT(*), COUNT(DISTINCT "_$piece(spec, ":", 3)_") FROM DecisionClock_Report."_$piece(spec, ":", 1)), rows_"|"_rows, spec)
    }
}

Method TestLotsToInspectAreThoseOfTheHumidZones()
{
    set (lots, units) = 0
    set it = ##class(DecisionClock.Humidity.Zones).State().zones.%GetIterator()
    while it.%GetNext(, .zone) { if zone.status = "inspect" set lots = lots + zone.exposedLots, units = units + zone.exposedUnits }
    do $$$AssertTrue(lots > 0, "the dataset has lots to inspect")
    do $$$AssertEquals(..Row("SELECT COUNT(*), SUM(quantity) FROM DecisionClock_Report.StockLots WHERE inspect = 1"), lots_"|"_units)
}

Method TestDecisionsAreThoseOfTheLatestPlans()
{
    for demand = "plan", "firm" {
        set id = $get(^DecisionClock.Result("latest", demand))
        if id = "" continue
        set it = ##class(DecisionClock.Simulation).Get(id).decisions.%GetIterator()
        set count = 0
        while it.%GetNext(, .d) {
            set count = count + 1
            set shipment = $select($isobject(d.shipment): d.shipment.shipmentId, 1: "")
            set got = ..Row("SELECT resultId, urgency, TO_CHAR(decideBy, 'YYYY-MM-DD'), lateOrdersAvoided, issueStatus FROM DecisionClock_Report.Decisions WHERE demand = ? AND type = ? AND (shipmentId = ? OR type = 'reallocate')", demand, d.type, shipment)
            do $$$AssertEquals($piece(got, "|", 1, 3), id_"|"_d.group_"|"_d.decideBy, demand_" "_d.type)
            do $$$AssertEquals(+$piece(got, "|", 4), +d.expectedLateAvoidedIfDecidedToday)
            do $$$AssertEquals($piece(got, "|", 5), d.issueStatus)
        }
        do $$$AssertEquals(..Row("SELECT COUNT(*) FROM DecisionClock_Report.Decisions WHERE demand = ?", demand), count)
    }
}

/// BI tools group by any column. IRIS can return an empty label for a computed one, so the
/// rows under an empty label must be exactly the rows that have no value.
Method TestEveryColumnKeepsItsLabelWhenGrouped()
{
    set columns = ##class(%SQL.Statement).%ExecDirect(, "SELECT TABLE_NAME AS v, COLUMN_NAME AS c FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = 'DecisionClock_Report'")
    set count = 0
    while columns.%Next() {
        set view = columns.%Get("v"), column = columns.%Get("c"), count = count + 1
        set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT "_column_" AS label, COUNT(*) AS n FROM DecisionClock_Report."_view_" GROUP BY "_column)
        set unlabelled = 0
        while rs.%Next() { if rs.%Get("label") = "" set unlabelled = unlabelled + rs.%Get("n") }
        do $$$AssertEquals(rs.%SQLCODE_"|"_unlabelled, "100|"_..Row("SELECT COUNT(*) FROM DecisionClock_Report."_view_" WHERE "_column_" IS NULL"), view_"."_column)
    }
    do $$$AssertTrue(count > 40, count_" columns checked")
}

}
