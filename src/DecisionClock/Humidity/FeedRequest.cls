/// One response of the weather feed on its way through the SCO production.
Class DecisionClock.Humidity.FeedRequest Extends Ens.Request
{

Property Url As %String(MAXLEN = 1000);

/// The response body (Open-Meteo style JSON).
Property Body As %String(MAXLEN = "");

}
