/// Run log of integration pipelines, kept as a custom SCO object (SC_Data.PipelineRun) so
/// that failures are data: counted by a cube, shown as native SCO KPIs and on the dashboard.
/// Implements Community Idea DPI-I-772 (production error statistics) for the weather feed.
/// A feed that silently stops looks the same as a quiet day; this makes the difference visible.
Class DecisionClock.Pipeline.Log
{

Parameter CUBE = "DecisionClockPipelineRun";

/// Minutes allowed on top of two expected intervals before a pipeline counts as stale.
Parameter STALEGRACE = 5;

/// Records one finished run. Never throws: bookkeeping must not break the pipeline itself.
ClassMethod Record(pipeline As %String, succeeded As %Boolean, records As %Integer = 0, error As %String = "")
{
    try {
        set uid = "RUN|"_pipeline_"|"_$translate($zdatetime($ztimestamp, 8, 1), " :")_"|"_$increment(^DecisionClock.Run)
        set rs = ##class(%SQL.Statement).%ExecDirect(, "INSERT INTO SC_Data.PipelineRun (uid, pipeline, startedAt, outcome, records, error) VALUES (?, ?, ?, ?, ?, ?)",
            uid, pipeline, $zdatetime($ztimestamp, 3, 1), $select(succeeded: "Success", 1: "Failed"), +records, $extract(error, 1, 512))
        if rs.%SQLCODE < 0 throw ##class(%Exception.SQL).CreateFromSQLCODE(rs.%SQLCODE, rs.%Message)
        if ##class(%DeepSee.Utils).%CubeExists(..#CUBE) do ##class(%DeepSee.Utils).%BuildCube(..#CUBE, 0, 0)
    } catch ex {
        set ^DecisionClock.Feed(pipeline, "logError") = ex.DisplayString()
    }
}

/// Per pipeline: runs, failures, success rate, last success, last failure and its error,
/// how many runs have failed in a row, and how long ago the last run was.
///
/// A pipeline with no run for more than two expected intervals (plus STALEGRACE minutes) is
/// "stale", whatever its last runs were: a feed that is no longer polled records no failures,
/// so its last state would otherwise stand for ever. This is measured against the real
/// clock, not the snapshot date. now is a UTC time "YYYY-MM-DD HH:MM:SS"; the default is
/// the current time, and tests pass a later one.
ClassMethod Stats(now As %String = "") As %DynamicArray
{
    if now = "" set now = $zdatetime($ztimestamp, 3, 1)
    set result = []
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT %EXACT(pipeline) AS pipeline, COUNT(*) AS runs, SUM(CASE WHEN outcome = 'Failed' THEN 1 ELSE 0 END) AS failed, MAX(CASE WHEN outcome = 'Success' THEN startedAt END) AS lastSuccess, MAX(CASE WHEN outcome = 'Failed' THEN startedAt END) AS lastFailure, MAX(startedAt) AS lastRun, SUM(records) AS records FROM SC_Data.PipelineRun GROUP BY %EXACT(pipeline) ORDER BY 1")
    while rs.%Next() {
        set entry = {"pipeline": (rs.pipeline)}
        do entry.%Set("runs", +rs.runs, "number")
        do entry.%Set("failedRuns", +rs.failed, "number")
        do entry.%Set("successRate", $fnumber(100 * (rs.runs - rs.failed) / rs.runs, "", 1), "number")
        do entry.%Set("recordsWritten", +rs.records, "number")
        do entry.%Set("lastSuccess", rs.lastSuccess, $select(rs.lastSuccess = "": "null", 1: "string"))
        do entry.%Set("lastFailure", rs.lastFailure, $select(rs.lastFailure = "": "null", 1: "string"))
        set (streak, lastError) = ""
        set runs = ##class(%SQL.Statement).%ExecDirect(, "SELECT outcome, error FROM SC_Data.PipelineRun WHERE pipeline = ? ORDER BY startedAt DESC, ID DESC", rs.pipeline)
        set streak = 0, counting = 1
        while runs.%Next() {
            if runs.outcome = "Failed" {
                if lastError = "" set lastError = runs.error
                if counting set streak = streak + 1
            } else {
                set counting = 0
            }
            if 'counting && (lastError '= "") quit
        }
        do entry.%Set("consecutiveFailures", streak, "number")
        do entry.%Set("lastError", lastError, $select(lastError = "": "null", 1: "string"))
        set interval = ##class(DecisionClock.Config).PipelineIntervalMinutes(rs.pipeline)
        set since = $system.SQL.DATEDIFF("mi", rs.lastRun, now)
        set stale = since > ((2 * interval) + ..#STALEGRACE)
        set entry.lastRun = rs.lastRun
        do entry.%Set("expectedIntervalMinutes", +interval, "number")
        do entry.%Set("minutesSinceLastRun", +since, "number")
        do entry.%Set("stale", stale, "boolean")
        set entry.state = $select(stale: "stale", streak = 0: "healthy", streak < 3: "failing", 1: "down")
        do result.%Push(entry)
    }
    return result
}

}
