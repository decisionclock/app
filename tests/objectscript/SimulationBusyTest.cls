/// One simulation at a time: a second caller is told the planner is busy, and only that
/// refusal carries the code for it.
Class DecisionClock.Tests.SimulationBusyTest Extends %UnitTest.TestCase
{

/// Runs in another process: holds the lock a simulation takes, says so, and waits.
ClassMethod Hold()
{
    lock +^DecisionClock.Result("running"):5
    set ^DecisionClock.Tests("holding") = $test
    hang 10
    lock -^DecisionClock.Result("running")
}

Method OnAfterOneTest(testname As %String) As %Status
{
    kill ^DecisionClock.Tests("holding")
    return $$$OK
}

Method TestASecondSimulationIsRefusedAsBusy()
{
    kill ^DecisionClock.Tests("holding")
    job ##class(DecisionClock.Tests.SimulationBusyTest).Hold()
    set holder = $zchild
    for i = 1:1:50 { quit:$get(^DecisionClock.Tests("holding"))  hang 0.1 }
    if '$$$AssertEquals($get(^DecisionClock.Tests("holding")), 1, "another process holds the simulation lock") return
    set caught = ""
    try {
        do ##class(DecisionClock.Simulation).Run({"demand": "firm", "iterations": 1, "pin": false})
    } catch ex {
        set caught = ex
    }
    do $system.Process.Terminate(holder)
    if '$$$AssertTrue($isobject(caught), "Run throws while another simulation holds the lock") return
    do $$$AssertEquals(caught.Name_" "_caught.Code, "DecisionClock 5002", "the refusal carries the code the API answers 409 for")
}

/// The API tells "busy" from a failure by code 5002. ERROR #5002 is also the status of every
/// ObjectScript error, but thrown as an exception such an error does not carry that code.
Method TestAnObjectScriptErrorDoesNotLookBusy()
{
    set ex = ##class(%Exception.StatusException).CreateFromStatus($system.Status.Error(5002, "<UNDEFINED>zRun+3^DecisionClock.Twin.1"))
    do $$$AssertNotEquals(ex.Code, 5002, "a status wrapped into an exception")
    try { set x = 1 / 0 } catch thrown { }
    do $$$AssertNotEquals(thrown.Code, 5002, "a system error as thrown")
}

}
