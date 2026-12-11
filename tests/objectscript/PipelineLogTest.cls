/// Pipeline run log (Community Idea DPI-I-772): failures are counted, not lost.
Class DecisionClock.Tests.PipelineLogTest Extends %UnitTest.TestCase
{

Parameter PIPELINE = "unittest-pipeline";

Method Cleanup()
{
    set name = ..#PIPELINE
    &sql(DELETE FROM SC_Data.PipelineRun WHERE pipeline = :name)
    kill ^DecisionClock.Config("pipelineIntervalMinutes", name)
    do ##class(%DeepSee.Utils).%BuildCube("DecisionClockPipelineRun", 0, 0)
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

/// The UTC time some minutes from now, in the form Stats takes.
ClassMethod Later(minutes As %Integer) As %String
{
    return $system.SQL.DATEADD("mi", minutes, $zdatetime($ztimestamp, 3, 1))
}

Method Mine(now As %String = "") As %DynamicObject
{
    set stats = ##class(DecisionClock.Pipeline.Log).Stats(now)
    set it = stats.%GetIterator()
    while it.%GetNext(.i, .entry) {
        if entry.pipeline = ..#PIPELINE return entry
    }
    return ""
}

Method TestRunsAreCountedByOutcome()
{
    do ##class(DecisionClock.Pipeline.Log).Record(..#PIPELINE, 1, 120)
    do ##class(DecisionClock.Pipeline.Log).Record(..#PIPELINE, 0, 0, "HTTP 503")
    do ##class(DecisionClock.Pipeline.Log).Record(..#PIPELINE, 1, 30)
    do ##class(DecisionClock.Pipeline.Log).Record(..#PIPELINE, 1, 0)
    set mine = ..Mine()
    do $$$AssertEquals(mine.runs, 4)
    do $$$AssertEquals(mine.failedRuns, 1)
    do $$$AssertEquals(mine.successRate, 75)
    do $$$AssertEquals(mine.recordsWritten, 150)
    do $$$AssertEquals(mine.consecutiveFailures, 0)
    do $$$AssertEquals(mine.state, "healthy")
    do $$$AssertEquals(mine.lastError, "HTTP 503")
}

Method TestFailuresInARowChangeTheState()
{
    do ##class(DecisionClock.Pipeline.Log).Record(..#PIPELINE, 1, 10)
    do ##class(DecisionClock.Pipeline.Log).Record(..#PIPELINE, 0, 0, "timeout")
    do $$$AssertEquals(..Mine().state, "failing")
    do ##class(DecisionClock.Pipeline.Log).Record(..#PIPELINE, 0, 0, "timeout")
    do ##class(DecisionClock.Pipeline.Log).Record(..#PIPELINE, 0, 0, "connection refused")
    set mine = ..Mine()
    do $$$AssertEquals(mine.consecutiveFailures, 3)
    do $$$AssertEquals(mine.state, "down")
    do $$$AssertEquals(mine.lastError, "connection refused")
    do ##class(DecisionClock.Pipeline.Log).Record(..#PIPELINE, 1, 10)
    do $$$AssertEquals(..Mine().state, "healthy")
}

Method TestAPipelineThatIsNoLongerPolledIsStale()
{
    do ##class(DecisionClock.Pipeline.Log).Record(..#PIPELINE, 1, 10)
    set mine = ..Mine()
    do $$$AssertEquals(mine.state, "healthy")
    do $$$AssertEquals(mine.stale, 0)
    do $$$AssertEquals(mine.expectedIntervalMinutes, 60)
    do $$$AssertTrue(mine.minutesSinceLastRun <= 1)
    do $$$AssertTrue(mine.lastRun '= "")
    // One missed poll is not yet silence; two are.
    do $$$AssertEquals(..Mine(..Later(90)).state, "healthy")
    set later = ..Mine(..Later(180))
    do $$$AssertEquals(later.state, "stale")
    do $$$AssertEquals(later.stale, 1)
    do $$$AssertTrue(later.minutesSinceLastRun >= 179)
    do $$$AssertEquals(later.consecutiveFailures, 0)
    // The next poll brings the state back.
    do ##class(DecisionClock.Pipeline.Log).Record(..#PIPELINE, 1, 10)
    do $$$AssertEquals(..Mine().state, "healthy")
}

Method TestSilenceIsReportedApartFromFailures()
{
    do ##class(DecisionClock.Pipeline.Log).Record(..#PIPELINE, 1, 10)
    do ##class(DecisionClock.Pipeline.Log).Record(..#PIPELINE, 0, 0, "timeout")
    do $$$AssertEquals(..Mine().state, "failing")
    set later = ..Mine(..Later(180))
    do $$$AssertEquals(later.state, "stale")
    do $$$AssertEquals(later.consecutiveFailures, 1)
    do $$$AssertEquals(later.lastError, "timeout")
}

Method TestTheExpectedIntervalIsASetting()
{
    set ^DecisionClock.Config("pipelineIntervalMinutes", ..#PIPELINE) = 10
    do ##class(DecisionClock.Pipeline.Log).Record(..#PIPELINE, 1, 10)
    set later = ..Mine(..Later(30))
    do $$$AssertEquals(later.expectedIntervalMinutes, 10)
    do $$$AssertEquals(later.state, "stale")
}

Method TestTheCubeSeesTheRuns()
{
    do ##class(DecisionClock.Pipeline.Log).Record(..#PIPELINE, 0, 0, "boom")
    do ##class(DecisionClock.Pipeline.Log).Record(..#PIPELINE, 1, 5)
    set rs = ##class(%DeepSee.ResultSet).%ExecuteDirect("SELECT FROM [DecisionClockPipelineRun] WHERE ([pipeline].[H1].[pipeline].&["_..#PIPELINE_"], [outcome].[H1].[outcome].&[Failed])", , .sc)
    do $$$AssertStatusOK(sc)
    do $$$AssertEquals(rs.%GetOrdinalValue(1), 1)
}

Method TestAnUnreachableWeatherFeedLeavesAFailedRun()
{
    set before = 0
    &sql(SELECT COUNT(*) INTO :before FROM SC_Data.PipelineRun WHERE pipeline = 'weather' AND outcome = 'Failed')
    do ##class(DecisionClock.Humidity.Pipeline).RecordFailure($$$ERROR($$$GeneralError, "unit test: feed unreachable"))
    set after = 0
    &sql(SELECT COUNT(*) INTO :after FROM SC_Data.PipelineRun WHERE pipeline = 'weather' AND outcome = 'Failed')
    do $$$AssertEquals(after, before + 1)
    &sql(DELETE FROM SC_Data.PipelineRun WHERE pipeline = 'weather' AND error LIKE '%unit test: feed unreachable%')
    do ##class(DecisionClock.Humidity.Pipeline).RecordSuccess({"readings": 0})
}

}
