/// Business service of the SCO production: polls the weather feed over HTTP and hands the
/// response to the humidity process. A failed poll is an error in the production event log
/// and is recorded as "feed unavailable"; it is never treated as a low-humidity reading.
Class DecisionClock.Humidity.FeedService Extends Ens.BusinessService
{

Parameter ADAPTER = "Ens.InboundAdapter";

Property TargetConfigName As %String(MAXLEN = 128) [ InitialExpression = "Decision Clock Humidity Process" ];

Parameter SETTINGS = "TargetConfigName:Basic:selector?context={Ens.ContextSearch/ProductionItems?targets=1&productionName=@productionId}";

Method OnProcessInput(pInput As %RegisteredObject, Output pOutput As %RegisteredObject) As %Status
{
    set sc = ##class(DecisionClock.Humidity.Pipeline).Fetch(.url, .body)
    if $$$ISERR(sc) {
        do ##class(DecisionClock.Humidity.Pipeline).RecordFailure(sc)
        return sc
    }
    set request = ##class(DecisionClock.Humidity.FeedRequest).%New()
    set request.Url = url
    set request.Body = body
    return ..SendRequestSync(..TargetConfigName, request, .pOutput, 120)
}

}
