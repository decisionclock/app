/// Remaining shelf life of an inventory lot on the snapshot date.
/// Same rule as the next-lot API (python/decisionclock/fefo.py) with the ship date set to the
/// snapshot date: a lot is shippable only if it expires more than the configured number of
/// days later. Used by the inventory cube, so the dashboard and the API agree.
Class DecisionClock.ShelfLife
{

/// One of: Expired, ExpiringSoon, Shippable, Unknown.
ClassMethod Status(expiry As %String, asOf As %String = "", minDays As %String = "") As %String
{
    set days = ..DaysLeft(expiry, asOf)
    if days = "" return "Unknown"
    if minDays = "" set minDays = ##class(DecisionClock.Config).FefoMinDays()
    if days <= 0 return "Expired"
    if days <= minDays return "ExpiringSoon"
    return "Shippable"
}

/// Whole days from the snapshot date to the expiry date; negative when expired, "" when unknown.
ClassMethod DaysLeft(expiry As %String, asOf As %String = "") As %String
{
    set expiryDay = ##class(DecisionClock.Delivery).Day(expiry)
    if expiryDay = "" return ""
    return expiryDay - ##class(DecisionClock.Delivery).Day($select(asOf = "": ##class(DecisionClock.Config).AsOf(), 1: asOf))
}

}
