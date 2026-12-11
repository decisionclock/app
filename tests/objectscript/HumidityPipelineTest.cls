/// Life cycle of humidity episodes and their SCO issues, run against the real SCO objects
/// with a throw-away location so the demo data is left untouched.
Class DecisionClock.Tests.HumidityPipelineTest Extends %UnitTest.TestCase
{

Parameter LOCATION = "LOC-TEST-HUMIDITY";

/// Last pipeline run that existed before these tests: runs they add are removed afterwards,
/// so the weather feed statistics show real polls only.
Property LastRunBefore As %Integer;

Method OnBeforeAllTests() As %Status
{
    set last = 0
    &sql(SELECT MAX(ID) INTO :last FROM SC_Data.PipelineRun)
    set ..LastRunBefore = +last
    return $$$OK
}

Method OnAfterAllTests() As %Status
{
    set last = ..LastRunBefore
    &sql(DELETE FROM SC_Data.PipelineRun WHERE ID > :last)
    do ##class(%DeepSee.Utils).%BuildCube("DecisionClockPipelineRun", 0, 0)
    return $$$OK
}

Method OnBeforeOneTest(testname As %String) As %Status
{
    do ..Clean()
    return $$$OK
}

Method OnAfterOneTest(testname As %String) As %Status
{
    kill ^DecisionClock.Config("warehouseId"), ^DecisionClock.Config("weatherUrl")
    do ..Clean()
    return $$$OK
}

ClassMethod Clean()
{
    do ##class(%SQL.Statement).%ExecDirect(, "DELETE FROM SC_Data.Issue WHERE impactedObjectId %STARTSWITH ?", "HUM|"_..#LOCATION)
    do ##class(%SQL.Statement).%ExecDirect(, "DELETE FROM SC_Data.HumidityEpisode WHERE locationId = ?", ..#LOCATION)
    do ##class(%SQL.Statement).%ExecDirect(, "DELETE FROM SC_Data.HumidityReading WHERE locationId = ?", ..#LOCATION)
    do ##class(%DeepSee.Utils).%BuildCube("DecisionClockHumidity", 0, 0)
    do ##class(%DeepSee.Utils).%BuildCube("DecisionClockHumidityEpisode", 0, 0)
}

/// A feed with one value per hour of the snapshot day starting at 00:00, at 16 C.
ClassMethod Feed(humidities As %String) As %String
{
    set times = [], values = [], temperatures = []
    for i = 1:1:$length(humidities, ",") {
        do times.%Push(##class(DecisionClock.Config).AsOf()_"T"_$translate($justify(i - 1, 2), " ", "0")_":00")
        do values.%Push(+$piece(humidities, ",", i))
        do temperatures.%Push(16)
    }
    return {"source": "synthetic_mock", "hourly": {"time": (times), "relative_humidity_2m": (values), "temperature_2m": (temperatures)}}.%ToJSON()
}

ClassMethod Issues(status As %String = "") As %Integer
{
    set sql = "SELECT COUNT(*) AS n FROM SC_Data.Issue WHERE impactedObjectId %STARTSWITH ?"
    if status '= "" set sql = sql_" AND status = '"_status_"'"
    set rs = ##class(%SQL.Statement).%ExecDirect(, sql, "HUM|"_..#LOCATION)
    do rs.%Next()
    return rs.n
}

ClassMethod Rows(table As %String) As %Integer
{
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT COUNT(*) AS n FROM SC_Data."_table_" WHERE locationId = ?", ..#LOCATION)
    do rs.%Next()
    return rs.n
}

Method TestEpisodeRaisesOneIssueAndRepeatedPollsDoNotDuplicateIt()
{
    set ^DecisionClock.Config("warehouseId") = ..#LOCATION
    do $$$AssertStatusOK(##class(DecisionClock.Humidity.Pipeline).Ingest(..Feed("60,90,91,92"), .result))
    do $$$AssertEquals(result.readings, 4)
    do $$$AssertEquals(result.activeEpisodes, 1)
    do $$$AssertEquals(result.newIssues, 1)
    do $$$AssertEquals(..Issues("open"), 1)

    do $$$AssertStatusOK(##class(DecisionClock.Humidity.Pipeline).Ingest(..Feed("60,90,91,92"), .result))
    do $$$AssertEquals(result.newIssues, 0)
    do $$$AssertEquals(..Issues(), 1)
    do $$$AssertEquals(..Rows("HumidityReading"), 4)
    do $$$AssertEquals(..Rows("HumidityEpisode"), 1)
}

Method TestIssueGetsDescriptionSeverityAndNumbers()
{
    set ^DecisionClock.Config("warehouseId") = ..#LOCATION
    do $$$AssertStatusOK(##class(DecisionClock.Humidity.Pipeline).Ingest(..Feed("60,90,91,92"), .result))
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT description, severity, issueCategory, issueData, triggerType, impactedObjectType FROM SC_Data.Issue WHERE impactedObjectId %STARTSWITH ?", "HUM|"_..#LOCATION)
    do $$$AssertTrue(rs.%Next())
    do $$$AssertTrue(rs.description [ "92%", rs.description)
    do $$$AssertEquals(rs.severity, 1)
    do $$$AssertEquals(rs.issueCategory, "Humidity")
    do $$$AssertEquals(rs.triggerType, "KPI")
    do $$$AssertEquals(rs.impactedObjectType, "HumidityEpisode")
    do $$$AssertEquals({}.%FromJSON(rs.issueData).peakHumidity, 92)
}

Method TestScoClosesTheIssueWhenTheEpisodeEnds()
{
    set ^DecisionClock.Config("warehouseId") = ..#LOCATION
    do $$$AssertStatusOK(##class(DecisionClock.Humidity.Pipeline).Ingest(..Feed("60,90,91,92"), .result))
    do $$$AssertEquals(..Issues("open"), 1)
    do $$$AssertStatusOK(##class(DecisionClock.Humidity.Pipeline).Ingest(..Feed("60,90,91,92,60"), .result))
    do $$$AssertEquals(result.activeEpisodes, 0)
    do $$$AssertEquals(..Issues("open"), 0)
    do $$$AssertEquals(..Issues("closed"), 1)
}

Method TestNewEpisodeAfterRecoveryRaisesANewIssue()
{
    set ^DecisionClock.Config("warehouseId") = ..#LOCATION
    do $$$AssertStatusOK(##class(DecisionClock.Humidity.Pipeline).Ingest(..Feed("90,90,60"), .result))
    do $$$AssertStatusOK(##class(DecisionClock.Humidity.Pipeline).Ingest(..Feed("90,90,60,90"), .result))
    do $$$AssertEquals(result.newIssues, 1)
    do $$$AssertEquals(..Rows("HumidityEpisode"), 2)
    do $$$AssertEquals(..Issues("open"), 1)
}

Method TestBrokenResponsesAreErrorsNotReadings()
{
    set ^DecisionClock.Config("warehouseId") = ..#LOCATION
    do $$$AssertStatusNotOK(##class(DecisionClock.Humidity.Pipeline).Ingest("<html>Bad gateway</html>", .result))
    do $$$AssertStatusNotOK(##class(DecisionClock.Humidity.Pipeline).Ingest("{""hourly"":{}}", .result))
    do $$$AssertEquals(..Rows("HumidityReading"), 0)
}

Method TestUnreachableFeedIsRecordedAndKeepsTheLastKnownData()
{
    set before = ##class(DecisionClock.Humidity.State).Get()
    set ^DecisionClock.Config("weatherUrl") = "http://weather-mock:8080/no-such-path"
    do $$$AssertStatusNotOK(##class(DecisionClock.Humidity.Pipeline).PollNow())
    set during = ##class(DecisionClock.Humidity.State).Get()
    do $$$AssertTrue(during.feed.consecutiveFailures >= 1)
    do $$$AssertTrue(during.feed.lastError [ "404", during.feed.lastError)
    do $$$AssertEquals(during.latest.humidity, before.latest.humidity)
    do $$$AssertEquals(during.episodes.%Size(), before.episodes.%Size())

    kill ^DecisionClock.Config("weatherUrl")
    do $$$AssertStatusOK(##class(DecisionClock.Humidity.Pipeline).PollNow())
    do $$$AssertEquals(##class(DecisionClock.Humidity.State).Get().feed.consecutiveFailures, 0)
}

/// The readings are judged by the snapshot clock, the polling by the real one; either can
/// take the feed out of "ok".
Method TestTheFeedStatusCombinesReadingsAndPolling()
{
    for case = "ok|healthy|ok", "ok||ok", "ok|stale|stale", "ok|failing|failing", "ok|down|down", "stale|healthy|stale", "stale|down|down", "unavailable|healthy|unavailable", "unavailable|stale|unavailable" {
        do $$$AssertEquals(##class(DecisionClock.Humidity.State).FeedStatus($piece(case, "|", 1), $piece(case, "|", 2)), $piece(case, "|", 3), case)
    }
}

Method TestAFeedThatIsNoLongerPolledStopsBeingOk()
{
    do $$$AssertStatusOK(##class(DecisionClock.Humidity.Pipeline).PollNow())
    set now = ##class(DecisionClock.Humidity.State).Get()
    do $$$AssertEquals(now.feed.status, "ok")
    do $$$AssertEquals(now.feed.pollingState, "healthy")
    do $$$AssertTrue(now.feed.minutesSinceLastRun <= 1)
    // One missed poll is not yet silence.
    do $$$AssertEquals(##class(DecisionClock.Humidity.State).Get($system.SQL.DATEADD("mi", 90, $zdatetime($ztimestamp, 3, 1))).feed.status, "ok")
    // The same readings three hours of real time later, with no poll in between.
    set later = ##class(DecisionClock.Humidity.State).Get($system.SQL.DATEADD("mi", 180, $zdatetime($ztimestamp, 3, 1)))
    do $$$AssertEquals(later.feed.status, "stale")
    do $$$AssertEquals(later.feed.pollingState, "stale")
    do $$$AssertEquals(later.feed.readingsStatus, "ok")
    do $$$AssertTrue(later.feed.minutesSinceLastRun >= 179)
    do $$$AssertEquals(later.feed.expectedIntervalMinutes, 60)
    do $$$AssertEquals(later.latest.humidity, now.latest.humidity)
    // A poll brings it back.
    do $$$AssertStatusOK(##class(DecisionClock.Humidity.Pipeline).PollNow())
    do $$$AssertEquals(##class(DecisionClock.Humidity.State).Get().feed.status, "ok")
}

Method TestRepeatedFailuresShowInTheFeedStatusAndARecoveryClearsThem()
{
    do $$$AssertStatusOK(##class(DecisionClock.Humidity.Pipeline).PollNow())
    set ^DecisionClock.Config("weatherUrl") = "http://weather-mock:8080/no-such-path"
    do $$$AssertStatusNotOK(##class(DecisionClock.Humidity.Pipeline).PollNow())
    set feed = ##class(DecisionClock.Humidity.State).Get().feed
    do $$$AssertEquals(feed.status, "failing")
    do $$$AssertEquals(feed.consecutiveFailures, 1)
    do $$$AssertStatusNotOK(##class(DecisionClock.Humidity.Pipeline).PollNow())
    do $$$AssertStatusNotOK(##class(DecisionClock.Humidity.Pipeline).PollNow())
    set feed = ##class(DecisionClock.Humidity.State).Get().feed
    do $$$AssertEquals(feed.status, "down")
    do $$$AssertEquals(feed.consecutiveFailures, 3)
    // The humidity state and the pipeline statistics tell the same story.
    set polling = ##class(DecisionClock.Humidity.State).Polling()
    do $$$AssertEquals(feed.pollingState, polling.state)
    do $$$AssertEquals(feed.lastError, polling.lastError)

    kill ^DecisionClock.Config("weatherUrl")
    do $$$AssertStatusOK(##class(DecisionClock.Humidity.Pipeline).PollNow())
    set feed = ##class(DecisionClock.Humidity.State).Get().feed
    do $$$AssertEquals(feed.status, "ok")
    do $$$AssertEquals(feed.consecutiveFailures, 0)
}

}
