/// How a sales order stands against its committed dates on the snapshot date.
///
/// An order that is not fully shipped (Open, PartialShip) is late once its committed ship
/// date has passed. A fully shipped order (FullShip) is late once its committed delivery date
/// has passed without the order being closed. Dates are compared by calendar day; the
/// committed day itself is not late.
Class DecisionClock.Orders
{

/// One of: Closed, LateToShip, LateInTransit, AwaitingShipment, InTransit, Cancelled, Unknown.
ClassMethod Outcome(status As %String, committedShip As %String, committedDelivery As %String, asOf As %String = "") As %String
{
    set status = $zconvert(status, "U")
    if status = "CLOSED" return "Closed"
    if status = "CANCELLED" return "Cancelled"
    set today = ##class(DecisionClock.Delivery).Day($select(asOf = "": ##class(DecisionClock.Config).AsOf(), 1: asOf))
    if (status = "OPEN") || (status = "PARTIALSHIP") {
        set due = ##class(DecisionClock.Delivery).Day(committedShip)
        if due = "" return "Unknown"
        return $select(due < today: "LateToShip", 1: "AwaitingShipment")
    }
    if status = "FULLSHIP" {
        set due = ##class(DecisionClock.Delivery).Day(committedDelivery)
        if due = "" return "Unknown"
        return $select(due < today: "LateInTransit", 1: "InTransit")
    }
    return "Unknown"
}

/// Late, OnTrack, Closed or Excluded: the grouping behind the late-orders KPI.
ClassMethod Lateness(outcome As %String) As %String
{
    return $case(outcome, "LateToShip": "Late", "LateInTransit": "Late", "AwaitingShipment": "OnTrack", "InTransit": "OnTrack", "Closed": "Closed", : "Excluded")
}

/// Whole days past the date that made the order late; "" when it is not late.
ClassMethod DaysLate(status As %String, committedShip As %String, committedDelivery As %String, asOf As %String = "") As %String
{
    set outcome = ..Outcome(status, committedShip, committedDelivery, asOf)
    set today = ##class(DecisionClock.Delivery).Day($select(asOf = "": ##class(DecisionClock.Config).AsOf(), 1: asOf))
    if outcome = "LateToShip" return today - ##class(DecisionClock.Delivery).Day(committedShip)
    if outcome = "LateInTransit" return today - ##class(DecisionClock.Delivery).Day(committedDelivery)
    return ""
}

/// Outcome of the order with this uid; "Unknown" when there is no such order.
ClassMethod OutcomeOf(orderId As %String) As %String
{
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT orderStatus, committedShipDate, committedDeliveryDate FROM SC_Data.SalesOrder WHERE uid = ?", orderId)
    if 'rs.%Next() return "Unknown"
    return ..Outcome(rs.orderStatus, rs.committedShipDate, rs.committedDeliveryDate)
}

/// Display name of a row of an SC_Data table ("Product", "Customer", ...); the uid when there is no name.
ClassMethod NameOf(table As %String, uid As %String) As %String
{
    if uid = "" return ""
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT name FROM SC_Data."_table_" WHERE uid = ?", uid)
    if rs.%Next() && (rs.name '= "") return rs.name
    return uid
}

}
