/// The humidity pipeline: weather feed -> readings -> episodes -> cubes -> KPI issues.
/// Called by the production items DecisionClock.Humidity.FeedService and .Process.
/// The calculations are in python/decisionclock/humidity.py.
Class DecisionClock.Humidity.Pipeline
{

/// Requests the hourly humidity and temperature for the warehouse from the weather feed.
ClassMethod Fetch(Output url As %String, Output body As %String) As %Status
{
    set (url, body) = ""
    set warehouse = ##class(DecisionClock.Config).WarehouseId()
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT coordinates FROM SC_Data.Location WHERE uid = ?", warehouse)
    if 'rs.%Next() return $$$ERROR($$$GeneralError, "Warehouse "_warehouse_" is not in SC_Data.Location")
    set latitude = $zstrip($piece(rs.coordinates, ",", 1), "<>W")
    set longitude = $zstrip($piece(rs.coordinates, ",", 2), "<>W")
    if ('$isvalidnum(latitude)) || ('$isvalidnum(longitude)) return $$$ERROR($$$GeneralError, "Warehouse "_warehouse_" has no usable coordinates")

    set day = $zdateh(##class(DecisionClock.Config).AsOf(), 3)
    set url = ##class(DecisionClock.Config).WeatherUrl()_"?latitude="_latitude_"&longitude="_longitude
    set url = url_"&hourly=relative_humidity_2m,temperature_2m&timezone=GMT"
    set url = url_"&start_date="_$zdate(day - 3, 3)_"&end_date="_$zdate(day + 2, 3)

    do ##class(%Net.URLParser).Parse(url, .parts)
    set request = ##class(%Net.HttpRequest).%New()
    set request.Server = $get(parts("host"))
    if $get(parts("port")) '= "" set request.Port = parts("port")
    if $get(parts("scheme")) = "https" {
        set request.Https = 1
        set request.SSLConfiguration = $get(^DecisionClock.Config("sslConfiguration"), "ISC.FeatureTracker.SSL.Config")
    }
    set request.Timeout = 15
    set sc = request.Get($get(parts("path"))_"?"_$get(parts("query")))
    if $$$ISERR(sc) return $$$ERROR($$$GeneralError, "Weather feed "_request.Server_" did not answer: "_$system.Status.GetErrorText(sc))
    set status = request.HttpResponse.StatusCode
    if status '= 200 return $$$ERROR($$$GeneralError, "Weather feed "_request.Server_" answered HTTP "_status)
    set body = request.HttpResponse.Data.Read(3000000)
    return $$$OK
}

/// Stores one feed response. result: {readings, episodes, activeEpisodes, newIssues}.
ClassMethod Ingest(body As %String, Output result As %DynamicObject) As %Status
{
    set result = {"readings": 0, "episodes": 0, "activeEpisodes": 0, "newIssues": 0}
    try {
        set feed = {}.%FromJSON(body)
    } catch ex {
        return $$$ERROR($$$GeneralError, "Weather feed response is not JSON")
    }
    // One ingest at a time: the scheduled poll and a manual refresh may overlap, and SCO's
    // KPI issue update is not safe to run twice at once for the same KPI.
    lock +^DecisionClock.Feed("weather", "ingest"):60
    if '$test return $$$ERROR($$$GeneralError, "Another humidity update is still running")
    try {
        set request = {"feed": (feed), "locationId": (##class(DecisionClock.Config).WarehouseId()), "now": (##class(DecisionClock.Config).AsOfTime())}
        do request.%Set("threshold", +##class(DecisionClock.Config).HumidityThreshold(), "number")
        set indoor = ##class(DecisionClock.Config).WarehouseTemperature()
        if indoor '= "" do request.%Set("warehouseTemperature", +indoor, "number")
        set out = {}.%FromJSON(##class(DecisionClock.Py).CallJson("humidity", "process_json", request.%ToJSON()))
        if out.readings.%Size() = 0 throw ##class(%Exception.General).%New("DecisionClock", 5001, , "Weather feed response has no hourly values")

        set statement = ##class(%SQL.Statement).%New()
        $$$ThrowOnError(statement.%Prepare("INSERT OR UPDATE INTO SC_Data.HumidityReading (uid, locationId, source, observedAt, kind, humidity, temperature, dewPoint, equivalentHumidity, breach, priority, dataQuality) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"))
        set it = out.readings.%GetIterator()
        while it.%GetNext(.i, .r) {
            set rs = statement.%Execute(r.uid, r.locationId, r.source, ..Stamp(r.observedAt), r.kind, r.humidity, r.temperature, r.dewPoint, r.equivalentHumidity, +r.breach, r.priority, r.dataQuality)
            if rs.%SQLCODE < 0 throw ##class(%Exception.SQL).CreateFromSQLCODE(rs.%SQLCODE, rs.%Message)
            set result.readings = result.readings + 1
        }

        set statement = ##class(%SQL.Statement).%New()
        $$$ThrowOnError(statement.%Prepare("INSERT OR UPDATE INTO SC_Data.HumidityEpisode (uid, locationId, source, startedAt, lastSeenAt, endedAt, status, priority, readingCount, peakHumidity, peakEquivalentHumidity) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"))
        set it = out.episodes.%GetIterator()
        while it.%GetNext(.i, .e) {
            set rs = statement.%Execute(e.uid, e.locationId, e.source, ..Stamp(e.startedAt), ..Stamp(e.lastSeenAt), ..Stamp(e.endedAt), e.status, e.priority, e.readingCount, e.peakHumidity, e.peakEquivalentHumidity)
            if rs.%SQLCODE < 0 throw ##class(%Exception.SQL).CreateFromSQLCODE(rs.%SQLCODE, rs.%Message)
            set result.episodes = result.episodes + 1
            if e.status = "Active" set result.activeEpisodes = result.activeEpisodes + 1
        }

        for cube = "DecisionClockHumidity", "DecisionClockHumidityEpisode" {
            if ##class(%DeepSee.Utils).%CubeExists(cube) $$$ThrowOnError(##class(%DeepSee.Utils).%BuildCube(cube, 0, 0))
        }
        set result.newIssues = ##class(DecisionClock.Humidity.Issues).Update()
        do ..RecordSuccess(result)
    } catch ex {
        lock -^DecisionClock.Feed("weather", "ingest")
        return ex.AsStatus()
    }
    lock -^DecisionClock.Feed("weather", "ingest")
    return $$$OK
}

/// "2026-12-11T08:00" -> "2026-12-11 08:00:00"; "" stays "".
ClassMethod Stamp(value As %String) As %String
{
    if value = "" return ""
    return $translate($extract(value, 1, 16), "T", " ")_":00"
}

ClassMethod RecordSuccess(result As %DynamicObject)
{
    set ^DecisionClock.Feed("weather", "lastSuccess") = $zdatetime($ztimestamp, 3, 1)
    set ^DecisionClock.Feed("weather", "lastResult") = result.%ToJSON()
    set ^DecisionClock.Feed("weather", "consecutiveFailures") = 0
    set ^DecisionClock.Feed("weather", "successes") = $get(^DecisionClock.Feed("weather", "successes")) + 1
    do ##class(DecisionClock.Pipeline.Log).Record("weather", 1, result.readings)
}

ClassMethod RecordFailure(sc As %Status)
{
    set ^DecisionClock.Feed("weather", "lastFailure") = $zdatetime($ztimestamp, 3, 1)
    set ^DecisionClock.Feed("weather", "lastError") = $system.Status.GetErrorText(sc)
    set ^DecisionClock.Feed("weather", "consecutiveFailures") = $get(^DecisionClock.Feed("weather", "consecutiveFailures")) + 1
    set ^DecisionClock.Feed("weather", "failures") = $get(^DecisionClock.Feed("weather", "failures")) + 1
    do ##class(DecisionClock.Pipeline.Log).Record("weather", 0, 0, $system.Status.GetErrorText(sc))
}

/// Runs one poll through the production, exactly as the scheduled service does.
ClassMethod PollNow() As %Status
{
    set sc = ##class(Ens.Director).CreateBusinessService("Decision Clock Weather Feed", .service)
    if $$$ISERR(sc) return sc
    return service.ProcessInput("")
}

}
