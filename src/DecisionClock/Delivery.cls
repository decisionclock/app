/// How a supply shipment is judged against the supplier's committed arrival date.
/// Used by the supplier delivery cube, so the KPI and the API agree by construction.
///
/// Dates are compared by calendar day: a shipment that arrives any time on the committed
/// day is on time. Early arrivals count as on time. An open shipment becomes overdue the
/// day after its committed date, measured from the snapshot date (DecisionClock.Config).
Class DecisionClock.Delivery
{

/// One of: OnTime, Late, OverdueOpen, OpenNotDue, Cancelled, Unknown.
ClassMethod Outcome(committed As %String, actual As %String, status As %String = "", asOf As %String = "") As %String
{
    if $zconvert(status, "U") = "CANCELLED" return "Cancelled"
    set committedDay = ..Day(committed)
    if committedDay = "" return "Unknown"
    set actualDay = ..Day(actual)
    if actualDay '= "" return $select(actualDay > committedDay: "Late", 1: "OnTime")
    set asOfDay = ..Day($select(asOf = "": ##class(DecisionClock.Config).AsOf(), 1: asOf))
    return $select(committedDay < asOfDay: "OverdueOpen", 1: "OpenNotDue")
}

/// Completed (OnTime, Late) is the denominator of the on-time rate; Open shipments are
/// reported separately; Excluded ones (Cancelled, Unknown) are in neither.
ClassMethod Completion(outcome As %String) As %String
{
    return $case(outcome, "OnTime": "Completed", "Late": "Completed", "OverdueOpen": "Open", "OpenNotDue": "Open", : "Excluded")
}

/// Whole days past the committed date: until arrival for delivered shipments, until the
/// snapshot date for overdue open ones. 0 for on-time deliveries, "" when not measurable.
ClassMethod DelayDays(committed As %String, actual As %String, status As %String = "", asOf As %String = "") As %String
{
    set outcome = ..Outcome(committed, actual, status, asOf)
    if outcome = "OnTime" return 0
    if outcome = "Late" return ..Day(actual) - ..Day(committed)
    if outcome = "OverdueOpen" return ..Day($select(asOf = "": ##class(DecisionClock.Config).AsOf(), 1: asOf)) - ..Day(committed)
    return ""
}

/// Calendar day of a "YYYY-MM-DD[ hh:mm:ss]" value as a $HOROLOG day number, or "" if absent or invalid.
ClassMethod Day(value As %String) As %String
{
    set date = $piece($translate(value, "T", " "), " ", 1)
    if date = "" return ""
    set day = $zdateh(date, 3, , , , , , , -1)
    return $select(day = -1: "", 1: day)
}

}
