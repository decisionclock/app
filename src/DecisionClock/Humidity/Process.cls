/// Business process of the SCO production: stores the readings of one feed response,
/// updates humidity episodes, refreshes the cubes and lets SCO raise KPI issues.
Class DecisionClock.Humidity.Process Extends Ens.BusinessProcess [ ClassType = persistent ]
{

Method OnRequest(pRequest As DecisionClock.Humidity.FeedRequest, Output pResponse As DecisionClock.Humidity.FeedResponse) As %Status
{
    set pResponse = ##class(DecisionClock.Humidity.FeedResponse).%New()
    set sc = ##class(DecisionClock.Humidity.Pipeline).Ingest(pRequest.Body, .result)
    if $$$ISERR(sc) {
        do ##class(DecisionClock.Humidity.Pipeline).RecordFailure(sc)
        return sc
    }
    set pResponse.Readings = result.readings
    set pResponse.Episodes = result.episodes
    set pResponse.ActiveEpisodes = result.activeEpisodes
    set pResponse.NewIssues = result.newIssues
    return $$$OK
}

}
