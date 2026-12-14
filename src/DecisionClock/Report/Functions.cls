/// SQL functions behind the reporting views (src-deferred/DecisionClock/Report), which external
/// BI tools read over JDBC or ODBC. They only call the rules the cubes and the API already use,
/// so a report shows the same figures as the interface.
Class DecisionClock.Report.Functions
{

ClassMethod DeliveryOutcome(committed As %String, actual As %String, status As %String) As %String(MAXLEN=32) [ SqlName = DeliveryOutcome, SqlProc ]
{
    return ##class(DecisionClock.Delivery).Outcome(committed, actual, status)
}

ClassMethod DeliveryDelayDays(committed As %String, actual As %String, status As %String) As %Integer [ SqlName = DeliveryDelayDays, SqlProc ]
{
    return ##class(DecisionClock.Delivery).DelayDays(committed, actual, status)
}

ClassMethod ShelfStatus(expiry As %String) As %String(MAXLEN=32) [ SqlName = ShelfStatus, SqlProc ]
{
    return ##class(DecisionClock.ShelfLife).Status(expiry)
}

ClassMethod ShelfDaysLeft(expiry As %String) As %Integer [ SqlName = ShelfDaysLeft, SqlProc ]
{
    return ##class(DecisionClock.ShelfLife).DaysLeft(expiry)
}

ClassMethod OrderOutcome(status As %String, committedShip As %String, committedDelivery As %String) As %String(MAXLEN=32) [ SqlName = OrderOutcome, SqlProc ]
{
    return ##class(DecisionClock.Orders).Outcome(status, committedShip, committedDelivery)
}

ClassMethod OrderDaysLate(status As %String, committedShip As %String, committedDelivery As %String) As %Integer [ SqlName = OrderDaysLate, SqlProc ]
{
    return ##class(DecisionClock.Orders).DaysLate(status, committedShip, committedDelivery)
}

/// Lots kept in a storage zone that has been humid long enough to need an inspection.
Query LotsToInspect() As %Query(ROWSPEC = "lotId:%String(MAXLEN=256)") [ SqlName = LotsToInspect, SqlProc ]
{
}

ClassMethod LotsToInspectExecute(ByRef qHandle As %Binary) As %Status
{
    set rows = []
    try {
        set it = ##class(DecisionClock.Humidity.Zones).State().zones.%GetIterator()
        while it.%GetNext(, .zone) {
            if zone.status '= "inspect" continue
            set each = zone.lotsToInspect.%GetIterator()
            while each.%GetNext(, .lot) { do rows.%Push([(lot.lotId)]) }
        }
    } catch ex {
        return ex.AsStatus()
    }
    return ..Open(.qHandle, rows)
}

ClassMethod LotsToInspectFetch(ByRef qHandle As %Binary, ByRef Row As %List, ByRef AtEnd As %Integer = 0) As %Status [ PlaceAfter = LotsToInspectExecute ]
{
    return ..Next(.qHandle, .Row, .AtEnd)
}

ClassMethod LotsToInspectClose(ByRef qHandle As %Binary) As %Status [ PlaceAfter = LotsToInspectExecute ]
{
    kill qHandle
    return $$$OK
}

/// One row for each action in the latest decision plan of each demand mode. Read from the
/// stored simulation on every call, with the live issue status and recorded choice, so there
/// is no copy to go stale. A demand mode that was never simulated has no rows: reading a
/// report must not start a simulation.
Query DecisionRows() As %Query(ROWSPEC = "demand:%String(MAXLEN=16),resultId:%Integer,asOf:%Date,type:%String(MAXLEN=32),urgency:%String(MAXLEN=32),action:%String(MAXLEN=256),supplierId:%String(MAXLEN=256),supplierName:%String(MAXLEN=256),shipmentId:%String(MAXLEN=256),committedArrival:%Date,helpsFrom:%Date,decideBy:%Date,daysLeft:%Integer,lateOrdersAvoided:%Numeric(SCALE=2),lateValueAvoided:%Numeric(SCALE=2),lateValueAvoidedPlacedOrders:%Numeric(SCALE=2),helpShare:%Numeric(SCALE=2),difficulty:%String(MAXLEN=32),issueStatus:%String(MAXLEN=32),choice:%String(MAXLEN=32)") [ SqlName = DecisionRows, SqlProc ]
{
}

ClassMethod DecisionRowsExecute(ByRef qHandle As %Binary) As %Status
{
    set rows = []
    try {
        for demand = "plan", "firm" {
            set result = ##class(DecisionClock.Simulation).Get($get(^DecisionClock.Result("latest", demand)))
            if '$isobject(result) continue
            set asOf = ..Date(result.asOf)
            set it = result.decisions.%GetIterator()
            while it.%GetNext(, .d) {
                set shipment = $select($isobject(d.shipment): d.shipment, 1: {})
                set decideBy = ..Date(d.decideBy)
                do rows.%Push([(demand), (result.id), (asOf), (d.type), (d.group), (..Action(d)), (shipment.supplier), (shipment.supplierName), (shipment.shipmentId), (..Date(shipment.committedArrival)), (..Date(d.helpsFrom)), (decideBy), ($select(decideBy = "": "", 1: decideBy - asOf)), (d.expectedLateAvoidedIfDecidedToday), (d.lateValueAvoidedIfDecidedToday), (d.lateValueAvoidedPlacedOrders), (d.difficulty.helpShare), (d.difficulty.label), (d.issueStatus), (##class(DecisionClock.Twin.Issues).Choice(##class(DecisionClock.Twin.Issues).Uid(d)))])
            }
        }
    } catch ex {
        return ex.AsStatus()
    }
    return ..Open(.qHandle, rows)
}

ClassMethod DecisionRowsFetch(ByRef qHandle As %Binary, ByRef Row As %List, ByRef AtEnd As %Integer = 0) As %Status [ PlaceAfter = DecisionRowsExecute ]
{
    return ..Next(.qHandle, .Row, .AtEnd)
}

ClassMethod DecisionRowsClose(ByRef qHandle As %Binary) As %Status [ PlaceAfter = DecisionRowsExecute ]
{
    kill qHandle
    return $$$OK
}

/// A short label for a chart.
ClassMethod Action(decision As %DynamicObject) As %String
{
    if decision.type = "reallocate" return "Serve the smallest orders first"
    set supplier = decision.shipment.supplierName
    if supplier = "" set supplier = decision.shipment.supplier
    set text = "Ask "_supplier_" to deliver "_$extract(decision.shipment.shipmentId, 1, 8)_" sooner"
    return text_$select(decision.type = "combined": ", smallest orders first", 1: "")
}

/// "YYYY-MM-DD" as a $HOROLOG day number; "" when absent.
ClassMethod Date(value As %String) As %Integer [ Internal ]
{
    return ##class(DecisionClock.Delivery).Day(value)
}

/// Rows of a query are prepared once, as a JSON array of arrays, and handed out one by one.
ClassMethod Open(ByRef qHandle As %Binary, rows As %DynamicArray) As %Status [ Internal ]
{
    kill qHandle
    set qHandle = 0, qHandle("rows") = rows
    return $$$OK
}

ClassMethod Next(ByRef qHandle As %Binary, ByRef Row As %List, ByRef AtEnd As %Integer) As %Status [ Internal ]
{
    set Row = "", AtEnd = 0
    if qHandle >= qHandle("rows").%Size() {
        set AtEnd = 1
        return $$$OK
    }
    set it = qHandle("rows").%Get(qHandle).%GetIterator()
    while it.%GetNext(.i, .value) { set $list(Row, i + 1) = value }
    set qHandle = qHandle + 1
    return $$$OK
}

}
