/// Rules for classifying a supply shipment against its committed arrival date.
Class DecisionClock.Tests.DeliveryTest Extends %UnitTest.TestCase
{

Parameter ASOF = "2026-12-11";

Method Outcome(committed As %String, actual As %String, status As %String = "DELIVERED") As %String
{
    return ##class(DecisionClock.Delivery).Outcome(committed, actual, status, ..#ASOF)
}

Method TestDeliveredBeforeCommittedDateIsOnTime()
{
    do $$$AssertEquals(..Outcome("2026-12-05 09:00:00", "2026-12-03 15:00:00"), "OnTime")
}

Method TestDeliveredOnCommittedDayIsOnTimeWhateverTheHour()
{
    do $$$AssertEquals(..Outcome("2026-12-05 09:00:00", "2026-12-05 23:59:00"), "OnTime")
}

Method TestDeliveredTheDayAfterIsLate()
{
    do $$$AssertEquals(..Outcome("2026-12-05 09:00:00", "2026-12-06 00:01:00"), "Late")
}

Method TestOpenShipmentCommittedInTheFutureIsNotDue()
{
    do $$$AssertEquals(..Outcome("2026-12-14 09:00:00", "", "SHIPPED"), "OpenNotDue")
}

Method TestOpenShipmentCommittedOnSnapshotDayIsNotYetOverdue()
{
    do $$$AssertEquals(..Outcome("2026-12-11 09:00:00", "", "SHIPPED"), "OpenNotDue")
}

Method TestOpenShipmentCommittedBeforeSnapshotIsOverdue()
{
    do $$$AssertEquals(..Outcome("2026-12-10 09:00:00", "", "SHIPPED"), "OverdueOpen")
}

Method TestMissingCommittedDateIsUnknown()
{
    do $$$AssertEquals(..Outcome("", "2026-12-06 10:00:00"), "Unknown")
    do $$$AssertEquals(..Outcome("", "", "SHIPPED"), "Unknown")
}

Method TestCancelledShipmentIsExcludedInAnyLetterCase()
{
    do $$$AssertEquals(..Outcome("2026-12-05 09:00:00", "", "Cancelled"), "Cancelled")
    do $$$AssertEquals(..Outcome("2026-12-05 09:00:00", "2026-12-04 09:00:00", "CANCELLED"), "Cancelled")
}

Method TestCompletionGroupsOutcomesForTheKpiDenominator()
{
    do $$$AssertEquals(##class(DecisionClock.Delivery).Completion("OnTime"), "Completed")
    do $$$AssertEquals(##class(DecisionClock.Delivery).Completion("Late"), "Completed")
    do $$$AssertEquals(##class(DecisionClock.Delivery).Completion("OverdueOpen"), "Open")
    do $$$AssertEquals(##class(DecisionClock.Delivery).Completion("OpenNotDue"), "Open")
    do $$$AssertEquals(##class(DecisionClock.Delivery).Completion("Unknown"), "Excluded")
    do $$$AssertEquals(##class(DecisionClock.Delivery).Completion("Cancelled"), "Excluded")
}

Method TestDelayDaysCountsWholeDaysAndNeverGoesNegative()
{
    do $$$AssertEquals(##class(DecisionClock.Delivery).DelayDays("2026-12-05 09:00:00", "2026-12-08 08:00:00", "DELIVERED", ..#ASOF), 3)
    do $$$AssertEquals(##class(DecisionClock.Delivery).DelayDays("2026-12-05 09:00:00", "2026-12-01 08:00:00", "DELIVERED", ..#ASOF), 0)
}

Method TestDelayDaysOfAnOverdueOpenShipmentRunsToTheSnapshotDate()
{
    do $$$AssertEquals(##class(DecisionClock.Delivery).DelayDays("2026-12-08 09:00:00", "", "SHIPPED", ..#ASOF), 3)
}

Method TestDelayDaysIsEmptyWhenThereIsNothingToMeasure()
{
    do $$$AssertEquals(##class(DecisionClock.Delivery).DelayDays("2026-12-14 09:00:00", "", "SHIPPED", ..#ASOF), "")
    do $$$AssertEquals(##class(DecisionClock.Delivery).DelayDays("", "2026-12-06 10:00:00", "DELIVERED", ..#ASOF), "")
}

Method TestSnapshotDateDefaultsToTheContestSnapshot()
{
    do $$$AssertEquals(##class(DecisionClock.Config).AsOf(), "2026-12-11")
}

}
