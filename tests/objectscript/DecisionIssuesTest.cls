/// Decision Clock rows as native SCO issues: created once, refreshed, closed, never reopened.
Class DecisionClock.Tests.DecisionIssuesTest Extends %UnitTest.TestCase
{

Parameter SHIPMENT = "TEST-SHIPMENT-DC";

Method Result(id As %Integer, group As %String) As %DynamicObject
{
    return {"id": (id), "snapshot": {"demand": "unittest"}, "decisions": [{"type": "expedite", "group": (group), "decideBy": "2026-12-12", "expectedLateAvoidedIfDecidedToday": 3.5, "shipment": {"shipmentId": (..#SHIPMENT), "supplier": "SUP-TEST"}}]}
}

Method Uid() As %String
{
    return "DC|expedite|"_..#SHIPMENT
}

Method Count() As %Integer
{
    set uid = ..Uid()
    &sql(SELECT COUNT(*) INTO :n FROM SC_Data.Issue WHERE uid = :uid)
    return n
}

Method Cleanup()
{
    set uid = ..Uid()
    &sql(DELETE FROM SC_Data.Issue WHERE uid = :uid)
    do ##class(DecisionClock.Twin.Issues).Forget(uid)
    do ##class(DecisionClock.Twin.Issues).Forget("DC|reallocate|smallest_first-unittest")
    do ##class(DecisionClock.Twin.Issues).Forget("DC|combined|"_..#SHIPMENT)
}

Method TestOnlyAcceptedDecisionsReachThePlanner()
{
    do ##class(DecisionClock.Twin.Issues).Record(..Uid(), "declined", "too expensive")
    do $$$AssertEquals(##class(DecisionClock.Twin.Issues).Accepted().expedite.%Get(..#SHIPMENT), "")
    do ##class(DecisionClock.Twin.Issues).Record(..Uid(), "accepted", "asked the supplier", 3, 4)
    set accepted = ##class(DecisionClock.Twin.Issues).Accepted()
    do $$$AssertEquals(accepted.expedite.%Get(..#SHIPMENT).days, 3)
    do $$$AssertEquals(accepted.expedite.%Get(..#SHIPMENT).minLeadDays, 4)
    do $$$AssertEquals(##class(DecisionClock.Twin.Issues).Choice(..Uid()), "accepted")
    do ##class(DecisionClock.Twin.Issues).Forget(..Uid())
    do $$$AssertEquals(##class(DecisionClock.Twin.Issues).Accepted().expedite.%Get(..#SHIPMENT), "")
}

Method TestARecordWithoutTermsMeansTwoDaysAndOneDayOfLead()
{
    do ##class(DecisionClock.Twin.Issues).Record(..Uid(), "accepted", "asked the supplier")
    set terms = ##class(DecisionClock.Twin.Issues).Accepted().expedite.%Get(..#SHIPMENT)
    do $$$AssertEquals(terms.days, 2)
    do $$$AssertEquals(terms.minLeadDays, 1)
}

Method TestTermsOfAnActionThatIsInNoPlanAreEmpty()
{
    do ##class(DecisionClock.Twin.Issues).Terms(..Uid(), .days, .lead)
    do $$$AssertEquals(days_"|"_lead, "|")
}

Method TestAnAcceptedCombinedActionCountsAsBoth()
{
    do ##class(DecisionClock.Twin.Issues).Record("DC|combined|"_..#SHIPMENT, "accepted", "both")
    set accepted = ##class(DecisionClock.Twin.Issues).Accepted()
    do $$$AssertEquals(accepted.expedite.%Get(..#SHIPMENT).days, 2)
    do $$$AssertEquals(accepted.orderPolicy, "smallest_first")
}

Method TestAnnotateAddsTheRecordedChoiceAndNote()
{
    set result = ..Result(1, "decide_today")
    do ##class(DecisionClock.Twin.Issues).Sync(result)
    do ##class(DecisionClock.Twin.Issues).Record(..Uid(), "accepted", "asked the supplier")
    set result.decisionsInEffect = [{"type": "expedite", "shipment": {"shipmentId": (..#SHIPMENT)}}]
    do ##class(DecisionClock.Twin.Issues).Annotate(result)
    do $$$AssertEquals(result.decisions.%Get(0).issueChoice, "accepted")
    do $$$AssertEquals(result.decisionsInEffect.%Get(0).note, "asked the supplier")
}

Method OnBeforeOneTest(testname As %String) As %Status
{
    do ..Cleanup()
    return $$$OK
}

Method OnAfterOneTest(testname As %String) As %Status
{
    do ..Cleanup()
    return $$$OK
}

Method TestDecideTodayCreatesOneNativeIssue()
{
    set counts = ##class(DecisionClock.Twin.Issues).Sync(..Result(1, "decide_today"))
    do $$$AssertEquals(counts.created, 1)
    set issue = ##class(SC.Data.Issue).uidIndexOpen(..Uid())
    do $$$AssertEquals(issue.status, "open")
    do $$$AssertEquals(issue.issueCategory, "DecisionClock")
    do $$$AssertEquals(issue.impactedObjectId, ..#SHIPMENT)
    do $$$AssertEquals(issue.description, "Ask SUP-TEST to deliver TEST-SHI sooner; decide by 2026-12-12: 3.5 fewer late orders.")
    set named = ..Result(1, "decide_today")
    set named.decisions.%Get(0).shipment.supplierName = "Cocoa Ridge Chocolatiers of the North"
    set named.decisions.%Get(0).type = "combined"
    set named.decisions.%Get(0).expectedLateAvoidedIfDecidedToday = 146.52
    set text = ##class(DecisionClock.Twin.Issues).Describe(named.decisions.%Get(0))
    do $$$AssertEquals(text, "Ask Cocoa Ridge Chocolatiers to deliver TEST-SHI sooner, smallest orders first; decide by 2026-12-12: 146.52 fewer late orders.")
    do $$$AssertTrue($length(text) <= 128)
}

Method TestSecondRunUpdatesInsteadOfDuplicating()
{
    do ##class(DecisionClock.Twin.Issues).Sync(..Result(1, "decide_today"))
    set counts = ##class(DecisionClock.Twin.Issues).Sync(..Result(2, "decide_today"))
    do $$$AssertEquals(counts.created, 0)
    do $$$AssertEquals(counts.updated, 1)
    do $$$AssertEquals(..Count(), 1)
    set issue = ##class(SC.Data.Issue).uidIndexOpen(..Uid())
    do $$$AssertEquals({}.%FromJSON(issue.issueData).resultId, 2)
}

Method TestOtherGroupsCreateNothing()
{
    do ##class(DecisionClock.Twin.Issues).Sync(..Result(1, "can_wait"))
    do ##class(DecisionClock.Twin.Issues).Sync(..Result(2, "no_longer_helps"))
    do $$$AssertEquals(..Count(), 0)
}

Method TestResetForgetsTheDecisionAndReopensItsIssue()
{
    do ##class(DecisionClock.Twin.Issues).Sync(..Result(1, "decide_today"))
    do $$$AssertEquals(##class(DecisionClock.Twin.Issues).Close(..Uid(), "Expedited with the carrier."), 200)
    do ##class(DecisionClock.Twin.Issues).Record(..Uid(), "accepted", "Expedited with the carrier.", 2, 1)
    do $$$AssertEquals(##class(DecisionClock.Twin.Issues).Reset(..Uid()), 1)
    do $$$AssertEquals(##class(DecisionClock.Twin.Issues).Choice(..Uid()), "")
    set issue = ##class(SC.Data.Issue).uidIndexOpen(..Uid())
    do $$$AssertEquals(issue.status, "open")
    do $$$AssertEquals(issue.resolutionNote, "")
    do $$$AssertEquals(##class(DecisionClock.Twin.Issues).Reset(..Uid()), 0)
}

Method TestIssueClosedByAPersonIsNotReopened()
{
    do ##class(DecisionClock.Twin.Issues).Sync(..Result(1, "decide_today"))
    do $$$AssertEquals(##class(DecisionClock.Twin.Issues).Close(..Uid(), "Expedited with the carrier."), 200)
    set counts = ##class(DecisionClock.Twin.Issues).Sync(..Result(2, "decide_today"))
    do $$$AssertEquals(counts.created + counts.updated, 0)
    set issue = ##class(SC.Data.Issue).uidIndexOpen(..Uid())
    do $$$AssertEquals(issue.status, "closed")
    do $$$AssertEquals(issue.resolutionNote, "Expedited with the carrier.")
}

Method TestIssueIsClosedWhenTheActionLeavesDecideToday()
{
    do ##class(DecisionClock.Twin.Issues).Sync(..Result(1, "decide_today"))
    set counts = ##class(DecisionClock.Twin.Issues).Sync(..Result(2, "no_longer_helps"))
    do $$$AssertEquals(counts.closed, 1)
    do $$$AssertEquals(##class(DecisionClock.Twin.Issues).Status(..Uid()), "closed")
}

Method TestIssueClosedAutomaticallyIsReopenedWhenUrgentAgain()
{
    do ##class(DecisionClock.Twin.Issues).Sync(..Result(1, "decide_today"))
    do ##class(DecisionClock.Twin.Issues).Sync(..Result(2, "can_wait"))
    set counts = ##class(DecisionClock.Twin.Issues).Sync(..Result(3, "decide_today"))
    do $$$AssertEquals(counts.created, 1)
    do $$$AssertEquals(..Count(), 1)
    set issue = ##class(SC.Data.Issue).uidIndexOpen(..Uid())
    do $$$AssertEquals(issue.status, "open")
    do $$$AssertEquals(issue.resolutionNote, "")
}

Method TestAnnotateAddsTheLiveIssueState()
{
    set result = ..Result(1, "decide_today")
    do ##class(DecisionClock.Twin.Issues).Sync(result)
    do ##class(DecisionClock.Twin.Issues).Annotate(result)
    do $$$AssertEquals(result.decisions.%Get(0).issueId, ..Uid())
    do $$$AssertEquals(result.decisions.%Get(0).issueStatus, "open")
}

Method TestValidateFillsDefaultsAndRejectsBadInput()
{
    set params = {}
    do $$$AssertEquals(##class(DecisionClock.Simulation).Validate(params), "")
    do $$$AssertEquals(params.horizon, "2026-12-25")
    do $$$AssertEquals(params.iterations, 200)
    do $$$AssertEquals(params.demand, "firm")
    do $$$AssertEquals($piece(##class(DecisionClock.Simulation).Validate({"iterations": 5}), "|"), "invalid_iterations")
    do $$$AssertEquals($piece(##class(DecisionClock.Simulation).Validate({"iterations": 20.5}), "|"), "invalid_iterations")
    do $$$AssertEquals($piece(##class(DecisionClock.Simulation).Validate({"horizon": "2026-13-40"}), "|"), "invalid_horizon")
    do $$$AssertEquals($piece(##class(DecisionClock.Simulation).Validate({"horizon": "2026-12-01"}), "|"), "invalid_horizon")
    do $$$AssertEquals($piece(##class(DecisionClock.Simulation).Validate({"horizon": "2027-06-01"}), "|"), "invalid_horizon")
    do $$$AssertEquals($piece(##class(DecisionClock.Simulation).Validate({"demand": "wishes"}), "|"), "invalid_demand")
    do $$$AssertEquals($piece(##class(DecisionClock.Simulation).Validate({"forecastShare": 1.5}), "|"), "invalid_forecastshare")
}

}
