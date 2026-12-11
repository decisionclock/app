/// Settings shared by DecisionClock cubes, KPIs and services.
Class DecisionClock.Config
{

/// The contest data is a snapshot taken on this day. Everything that depends on "today"
/// (overdue shipments, remaining shelf life, late orders) is calculated from this date,
/// not from the system clock, so the numbers do not drift after the snapshot.
Parameter DEFAULTASOF = "2026-12-11";

/// A lot may ship only if it has more than this many days of shelf life left on the ship date.
Parameter DEFAULTFEFOMINDAYS = 21;

/// Where the decisionclock Python package lives inside the container.
Parameter DEFAULTPYTHONPATH = "/opt/decisionclock/python";

ClassMethod FefoMinDays() As %Integer
{
    return $get(^DecisionClock.Config("fefoMinDays"), ..#DEFAULTFEFOMINDAYS)
}

/// The single-page interface served at /decisionclock/api/ui.
ClassMethod UiFile() As %String
{
    return $get(^DecisionClock.Config("uiFile"), "/opt/decisionclock/ui/index.html")
}

ClassMethod PythonPath() As %String
{
    return $get(^DecisionClock.Config("pythonPath"), ..#DEFAULTPYTHONPATH)
}

/// The moment "now" inside the snapshot day, UTC: weather hours after it are forecasts.
ClassMethod AsOfTime() As %String
{
    return ..AsOf()_"T"_$get(^DecisionClock.Config("asOfHour"), "08:00")
}

/// Weather feed in Open-Meteo format. The default is the synthetic weather-mock container;
/// https://api.open-meteo.com/v1/forecast has the same interface for live data.
ClassMethod WeatherUrl() As %String
{
    return $get(^DecisionClock.Config("weatherUrl"), "http://weather-mock:8080/v1/forecast")
}

/// The warehouse whose weather is watched.
ClassMethod WarehouseId() As %String
{
    return $get(^DecisionClock.Config("warehouseId"), "LOC-WARE-001")
}

/// How often a pipeline is expected to run, in minutes. The weather feed service polls
/// every hour (see DecisionClock.Setup); a pipeline with no setting is taken to be hourly too.
ClassMethod PipelineIntervalMinutes(pipeline As %String) As %Integer
{
    return $get(^DecisionClock.Config("pipelineIntervalMinutes", pipeline), 60)
}

/// Outdoor relative humidity (percent) above which an alert is raised. A demo assumption.
ClassMethod HumidityThreshold() As %Numeric
{
    return $get(^DecisionClock.Config("humidityThreshold"), 75)
}

/// Assumed air temperature inside the warehouse, degrees C. An assumption, not a measurement:
/// it is used only to estimate how humid the outdoor air would be once indoors.
/// Set to "" for an unheated warehouse to switch the estimate off.
ClassMethod WarehouseTemperature() As %String
{
    return $get(^DecisionClock.Config("warehouseTemperature"), 18)
}

/// Settings of the optional language model that take precedence over the environment of the
/// container: {"provider", "model", "baseUrl"}, each only when set. The API key is not a
/// setting: it is read from the environment by python/decisionclock/llm.py and nowhere else.
ClassMethod LlmOverrides() As %DynamicObject
{
    set overrides = {}
    for name = "provider", "model", "baseUrl" {
        set value = $get(^DecisionClock.Config("llm", name))
        if value '= "" do overrides.%Set(name, value)
    }
    return overrides
}

/// Snapshot date as YYYY-MM-DD.
ClassMethod AsOf() As %String
{
    return $get(^DecisionClock.Config("asOf"), ..#DEFAULTASOF)
}

/// Changes the snapshot date. Cubes must be rebuilt afterwards.
ClassMethod SetAsOf(date As %String) As %Status
{
    if $zdateh(date, 3, , , , , , , -1) = -1 return $$$ERROR($$$GeneralError, "Not a YYYY-MM-DD date: "_date)
    set ^DecisionClock.Config("asOf") = date
    return $$$OK
}

}
