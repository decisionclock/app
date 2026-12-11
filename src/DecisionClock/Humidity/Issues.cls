/// Native SCO issues for humidity episodes.
///
/// SCO itself raises and closes the issues: WarehouseHumidityAlert is an issue KPI, and the
/// call below is the one behind POST /api/{namespace}/scbi/v1/kpiissues. One issue is raised
/// per active episode; while the episode lasts, repeated polls find the existing issue instead
/// of creating another, and SCO closes it when the episode is no longer active.
/// Afterwards the open issues get a specific description, a severity and the supporting numbers.
Class DecisionClock.Humidity.Issues
{

Parameter KPI = "WarehouseHumidityAlert";

/// Returns the number of issues raised by this call.
ClassMethod Update() As %Integer
{
    // SCO's API class reports through %response, which exists only inside a web request.
    if '$isobject($get(%response)) new %response set %response = ##class(%CSP.Response).%New()
    set answer = ##class(SC.Core.API.KPI.IssueApiImpl).UpdateKpiIssues({"kpi": (..#KPI)})
    set raised = $select($isobject(answer): +answer.newIssue, 1: 0)
    do ..Describe()
    return raised
}

/// Fills in the details of every open humidity issue from its episode.
ClassMethod Describe()
{
    set threshold = ##class(DecisionClock.Config).HumidityThreshold()
    set indoor = ##class(DecisionClock.Config).WarehouseTemperature()
    set sql = "SELECT i.uid AS issueId, e.uid AS episodeId, e.locationId, e.startedAt, e.lastSeenAt, e.priority, e.readingCount, e.peakHumidity, e.peakEquivalentHumidity, e.source "
    set sql = sql_"FROM SC_Data.Issue i JOIN SC_Data.HumidityEpisode e ON e.uid = i.impactedObjectId "
    set sql = sql_"WHERE i.triggerObjectId = ? AND i.impactedObjectType = 'HumidityEpisode' AND i.status <> 'closed'"
    set rs = ##class(%SQL.Statement).%ExecDirect(, sql, ..#KPI)
    while rs.%Next() {
        set text = "Outdoor humidity up to "_rs.peakHumidity_"% (limit "_threshold_"%) at "_rs.locationId_" since "_$extract(rs.startedAt, 1, 16)_" UTC."
        if rs.priority = "high" set text = text_" Check moisture-sensitive stock."
        if rs.priority = "low" set text = text_" Cold air: low risk indoors."
        set data = {"episodeId": (rs.episodeId), "locationId": (rs.locationId), "startedAt": (rs.startedAt), "lastSeenAt": (rs.lastSeenAt), "priority": (rs.priority), "source": (rs.source)}
        do data.%Set("hoursAboveThreshold", +rs.readingCount, "number")
        do data.%Set("peakHumidity", +rs.peakHumidity, "number")
        do data.%Set("threshold", +threshold, "number")
        if rs.peakEquivalentHumidity '= "" {
            do data.%Set("estimatedHumidityAtWarehouseTemperature", +rs.peakEquivalentHumidity, "number")
            do data.%Set("assumedWarehouseTemperatureC", +indoor, "number")
        }
        // SCO severity: 1 is the most severe.
        set severity = $case(rs.priority, "high": 1, "low": 3, : 2)
        set update = ##class(%SQL.Statement).%ExecDirect(, "UPDATE SC_Data.Issue SET description = ?, severity = ?, urgency = ?, issueCategory = 'Humidity', issueData = ?, source = ? WHERE uid = ?", $extract(text, 1, 128), severity, severity, $extract(data.%ToJSON(), 1, 512), rs.source, rs.issueId)
    }
}

}
