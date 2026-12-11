/// Shelf-life and sales-order rules behind the warehouse dashboard.
Class DecisionClock.Tests.StockAndOrdersTest Extends %UnitTest.TestCase
{

Parameter ASOF = "2026-12-11";

Method Shelf(expiry As %String) As %String
{
    return ##class(DecisionClock.ShelfLife).Status(expiry, ..#ASOF, 21)
}

Method Order(status As %String, ship As %String, delivery As %String) As %String
{
    return ##class(DecisionClock.Orders).Outcome(status, ship, delivery, ..#ASOF)
}

Method TestLotPastItsDateIsExpired()
{
    do $$$AssertEquals(..Shelf("2026-12-10 23:59:00"), "Expired")
}

Method TestLotExpiringOnTheSnapshotDayIsExpired()
{
    do $$$AssertEquals(..Shelf("2026-12-11 18:00:00"), "Expired")
}

Method TestLotWithTwentyOneDaysLeftIsExpiringSoon()
{
    do $$$AssertEquals(..Shelf("2026-12-12 00:00:00"), "ExpiringSoon")
    do $$$AssertEquals(..Shelf("2027-01-01 13:00:00"), "ExpiringSoon")
}

Method TestLotWithTwentyTwoDaysLeftIsShippable()
{
    do $$$AssertEquals(..Shelf("2027-01-02 00:00:00"), "Shippable")
}

Method TestLotWithoutExpiryIsUnknown()
{
    do $$$AssertEquals(..Shelf(""), "Unknown")
    do $$$AssertEquals(..Shelf("soon"), "Unknown")
}

Method TestDaysLeft()
{
    do $$$AssertEquals(##class(DecisionClock.ShelfLife).DaysLeft("2027-01-01 13:00:00", ..#ASOF), 21)
    do $$$AssertEquals(##class(DecisionClock.ShelfLife).DaysLeft("2026-12-01", ..#ASOF), -10)
    do $$$AssertEquals(##class(DecisionClock.ShelfLife).DaysLeft("", ..#ASOF), "")
}

Method TestClosedOrderIsClosedWhateverItsDates()
{
    do $$$AssertEquals(..Order("Closed", "2026-11-01", "2026-11-05"), "Closed")
}

Method TestUnshippedOrderPastItsShipDateIsLateToShip()
{
    do $$$AssertEquals(..Order("Open", "2026-12-10 00:00:00", "2026-12-20"), "LateToShip")
    do $$$AssertEquals(..Order("PartialShip", "2026-12-01", "2026-12-20"), "LateToShip")
}

Method TestUnshippedOrderDueOnTheSnapshotDayIsNotLate()
{
    do $$$AssertEquals(..Order("Open", "2026-12-11 00:00:00", "2026-12-20"), "AwaitingShipment")
    do $$$AssertEquals(..Order("OPEN", "2026-12-26", "2027-01-15"), "AwaitingShipment")
}

Method TestShippedOrderIsJudgedByItsDeliveryDate()
{
    do $$$AssertEquals(..Order("FullShip", "2026-12-01", "2026-12-10"), "LateInTransit")
    do $$$AssertEquals(..Order("FullShip", "2026-12-01", "2026-12-11"), "InTransit")
    do $$$AssertEquals(..Order("FullShip", "2026-12-01", "2026-12-21"), "InTransit")
}

Method TestMissingDateOrStatusIsUnknown()
{
    do $$$AssertEquals(..Order("Open", "", "2026-12-20"), "Unknown")
    do $$$AssertEquals(..Order("FullShip", "2026-12-01", ""), "Unknown")
    do $$$AssertEquals(..Order("", "2026-12-01", "2026-12-02"), "Unknown")
}

Method TestCancelledOrderIsExcluded()
{
    do $$$AssertEquals(..Order("Cancelled", "2026-12-01", "2026-12-02"), "Cancelled")
    do $$$AssertEquals(##class(DecisionClock.Orders).Lateness("Cancelled"), "Excluded")
}

Method TestLatenessGroups()
{
    do $$$AssertEquals(##class(DecisionClock.Orders).Lateness("LateToShip"), "Late")
    do $$$AssertEquals(##class(DecisionClock.Orders).Lateness("LateInTransit"), "Late")
    do $$$AssertEquals(##class(DecisionClock.Orders).Lateness("AwaitingShipment"), "OnTrack")
    do $$$AssertEquals(##class(DecisionClock.Orders).Lateness("InTransit"), "OnTrack")
    do $$$AssertEquals(##class(DecisionClock.Orders).Lateness("Closed"), "Closed")
    do $$$AssertEquals(##class(DecisionClock.Orders).Lateness("Unknown"), "Excluded")
}

Method TestDaysLate()
{
    do $$$AssertEquals(##class(DecisionClock.Orders).DaysLate("Open", "2026-12-08", "2026-12-20", ..#ASOF), 3)
    do $$$AssertEquals(##class(DecisionClock.Orders).DaysLate("FullShip", "2026-12-01", "2026-12-09", ..#ASOF), 2)
    do $$$AssertEquals(##class(DecisionClock.Orders).DaysLate("Open", "2026-12-20", "2026-12-25", ..#ASOF), "")
}

Method TestNameLookupFallsBackToTheId()
{
    do $$$AssertEquals(##class(DecisionClock.Orders).NameOf("Product", "NO-SUCH-PRODUCT"), "NO-SUCH-PRODUCT")
    do $$$AssertEquals(##class(DecisionClock.Orders).NameOf("Product", ""), "")
}

}
