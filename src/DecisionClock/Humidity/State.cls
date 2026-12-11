/// Current humidity picture for the API: latest reading, forecast, episodes, their SCO issues
/// and the health of the weather feed.
Class DecisionClock.Humidity.State
{

/// The pipeline whose runs say whether the weather feed is still polled.
Parameter PIPELINE = "weather";

/// now is the real UTC time "YYYY-MM-DD HH:MM:SS" the polling health is judged at; the
/// default is the current time, and tests pass a later one. The readings themselves are
/// judged against the snapshot time, as everything else in the snapshot is.
ClassMethod Get(now As %String = "") As %DynamicObject
{
    set warehouse = ##class(DecisionClock.Config).WarehouseId()
    set threshold = ##class(DecisionClock.Config).HumidityThreshold()
    set indoor = ##class(DecisionClock.Config).WarehouseTemperature()

    set readings = []
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT uid, source, observedAt, kind, humidity, temperature, dewPoint, equivalentHumidity, breach, priority, dataQuality FROM SC_Data.HumidityReading WHERE locationId = ? ORDER BY observedAt", warehouse)
    while rs.%Next() {
        set reading = {"source": (rs.source), "observedAt": (rs.observedAt), "kind": (rs.kind), "priority": (rs.priority), "dataQuality": (rs.dataQuality)}
        for name = "humidity", "temperature", "dewPoint", "equivalentHumidity" {
            set value = rs.%Get(name)
            if value = "" { do reading.%Set(name, "", "null") } else { do reading.%Set(name, +value, "number") }
        }
        do reading.%Set("breach", ''rs.breach, "boolean")
        if rs.priority = "" do reading.%Set("priority", "", "null")
        do readings.%Push(reading)
    }
    set request = {"readings": (readings), "now": (##class(DecisionClock.Config).AsOfTime())}
    do request.%Set("threshold", +threshold, "number")
    set summary = {}.%FromJSON(##class(DecisionClock.Py).CallJson("humidity", "state_json", request.%ToJSON()))

    set state = {"locationId": (warehouse), "asOf": (##class(DecisionClock.Config).AsOf()), "now": (##class(DecisionClock.Config).AsOfTime()_"Z")}
    do state.%Set("threshold", +threshold, "number")
    set state.thresholdProvenance = "demo_assumption"
    if indoor = "" {
        do state.%Set("warehouseTemperature", "", "null")
    } else {
        do state.%Set("warehouseTemperature", +indoor, "number")
    }
    set state.warehouseTemperatureProvenance = "user_assumption"

    // Two clocks: the readings are fresh or old against the snapshot time, the polling is
    // alive or silent against the real one. The feed is "ok" only when both are.
    set polling = ..Polling(now)
    set pollingState = $select($isobject(polling): polling.state, 1: "")
    set feed = {"status": (..FeedStatus(summary.feedStatus, pollingState)), "url": (##class(DecisionClock.Config).WeatherUrl())}
    set feed.readingsStatus = summary.feedStatus
    if $isobject(polling) {
        set feed.pollingState = polling.state
        set feed.lastRun = polling.lastRun
        do feed.%Set("minutesSinceLastRun", polling.minutesSinceLastRun, "number")
        do feed.%Set("expectedIntervalMinutes", polling.expectedIntervalMinutes, "number")
    } else {
        do feed.%Set("pollingState", "", "null")
    }
    set feed.lastSuccess = $get(^DecisionClock.Feed("weather", "lastSuccess"))
    do feed.%Set("successes", +$get(^DecisionClock.Feed("weather", "successes")), "number")
    do feed.%Set("failures", +$get(^DecisionClock.Feed("weather", "failures")), "number")
    // The run log is the one source of the failure streak, so that /humidity and /pipelines
    // cannot disagree; the feed counters stand in only when no run has been logged.
    set streak = $select($isobject(polling): polling.consecutiveFailures, 1: +$get(^DecisionClock.Feed("weather", "consecutiveFailures")))
    do feed.%Set("consecutiveFailures", +streak, "number")
    if streak > 0 {
        set feed.lastFailure = $select($isobject(polling) && (polling.lastFailure '= ""): polling.lastFailure, 1: $get(^DecisionClock.Feed("weather", "lastFailure")))
        set feed.lastError = $select($isobject(polling) && (polling.lastError '= ""): polling.lastError, 1: $get(^DecisionClock.Feed("weather", "lastError")))
    }
    if readings.%Size() > 0 set feed.source = readings.%Get(0).source
    set state.feed = feed

    do ..Copy(summary, state, "latest")
    do ..Copy(summary, state, "forecastPeak")
    do state.%Set("forecastHoursAboveThreshold", +summary.forecastHoursAboveThreshold, "number")

    set episodes = []
    set sql = "SELECT e.uid, e.startedAt, e.lastSeenAt, e.endedAt, e.status, e.priority, e.readingCount, e.peakHumidity, e.peakEquivalentHumidity, "
    set sql = sql_"(SELECT TOP 1 i.uid FROM SC_Data.Issue i WHERE i.impactedObjectId = e.uid AND i.impactedObjectType = 'HumidityEpisode' ORDER BY i.recordCreatedTime DESC) AS issueId "
    set sql = sql_"FROM SC_Data.HumidityEpisode e WHERE e.locationId = ? ORDER BY e.startedAt DESC"
    set rs = ##class(%SQL.Statement).%ExecDirect(, sql, warehouse)
    while rs.%Next() {
        set episode = {"episodeId": (rs.uid), "status": (rs.status), "priority": (rs.priority), "startedAt": (..Iso(rs.startedAt)), "lastSeenAt": (..Iso(rs.lastSeenAt))}
        if rs.endedAt = "" { do episode.%Set("endedAt", "", "null") } else { set episode.endedAt = ..Iso(rs.endedAt) }
        do episode.%Set("hoursAboveThreshold", +rs.readingCount, "number")
        do episode.%Set("peakHumidity", +rs.peakHumidity, "number")
        if rs.peakEquivalentHumidity = "" { do episode.%Set("peakEquivalentHumidity", "", "null") } else { do episode.%Set("peakEquivalentHumidity", +rs.peakEquivalentHumidity, "number") }
        if rs.issueId = "" {
            do episode.%Set("issueId", "", "null")
        } else {
            set episode.issueId = rs.issueId
            set issue = ##class(%SQL.Statement).%ExecDirect(, "SELECT status, severity, description FROM SC_Data.Issue WHERE uid = ?", rs.issueId)
            if issue.%Next() {
                set episode.issueStatus = issue.status
                do episode.%Set("issueSeverity", +issue.severity, "number")
                set episode.issueDescription = issue.description
            }
        }
        do episodes.%Push(episode)
    }
    set state.episodes = episodes
    set state.notes = [
        "The alert is raised from outdoor relative humidity in the weather feed, as the task requires.",
        "Warehouse-equivalent humidity is an estimate from the dew point and an assumed indoor temperature. It is not a measurement inside the warehouse and only sets the priority of an alert.",
        "A failed or stale feed is reported as such and is never read as low humidity. feed.status is ok only while the readings are fresh and the feed is still polled on time; feed.pollingState is the state GET /pipelines gives."
    ]
    return state
}

/// The run statistics of the weather pipeline at the real time now, or "" when no run of it
/// has been logged. The same figures GET /pipelines gives.
ClassMethod Polling(now As %String = "") As %DynamicObject
{
    set it = ##class(DecisionClock.Pipeline.Log).Stats(now).%GetIterator()
    while it.%GetNext(.i, .entry) {
        if entry.pipeline = ..#PIPELINE return entry
    }
    return ""
}

/// One status of the feed from its two sides: the readings ("ok", "stale" or "unavailable",
/// by the snapshot clock) and the polling ("healthy", "failing", "down" or "stale" by the
/// real clock, "" when no run is logged).
/// - "unavailable": there is no valid observed reading at all.
/// - "stale": polling has stopped, or the newest reading is old.
/// - "down", "failing": the last polls failed (three or more, or one or two in a row).
/// - "ok": the readings are fresh and the last poll succeeded in time.
/// Silence outranks failures, as it does in the pipeline state: a feed nobody polls
/// records no new failure.
ClassMethod FeedStatus(readings As %String, polling As %String) As %String
{
    if readings = "unavailable" return "unavailable"
    if polling = "stale" return "stale"
    if (polling = "down") || (polling = "failing") return polling
    return readings
}

ClassMethod Copy(from As %DynamicObject, to As %DynamicObject, key As %String)
{
    if from.%GetTypeOf(key) = "object" {
        do to.%Set(key, from.%Get(key))
    } else {
        do to.%Set(key, "", "null")
    }
}

/// "2026-12-11 08:00:00" -> "2026-12-11T08:00:00Z"
ClassMethod Iso(value As %String) As %String
{
    if value = "" return ""
    return $translate($extract(value, 1, 19), " ", "T")_"Z"
}

}
