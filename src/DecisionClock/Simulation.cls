/// Runs the decision plan (warehouse twin + Monte Carlo + Decision Clock) on a snapshot of the
/// SCO data and keeps the results. The calculation is python/decisionclock/snapshot.plan_json.
Class DecisionClock.Simulation
{

/// Fills in defaults and checks ranges. Returns "" when valid, otherwise "code|message".
ClassMethod Validate(params As %DynamicObject) As %String
{
    set asOf = ##class(DecisionClock.Config).AsOf()
    if params.horizon = "" set params.horizon = $zdate($zdateh(asOf, 3) + 14, 3)
    if (params.horizon '? 4N1"-"2N1"-"2N) || ($zdateh(params.horizon, 3, , , , , , , -1) = -1) return "invalid_horizon|horizon must be a date in the form YYYY-MM-DD."
    set ahead = $zdateh(params.horizon, 3) - $zdateh(asOf, 3)
    if (ahead < 0) || (ahead > 60) return "invalid_horizon|horizon must be from the snapshot date "_asOf_" to 60 days after it."
    if params.demand = "" set params.demand = "firm"
    // pin: false keeps a trial run out of /decisions and away from the SCO issues.
    if params.%GetTypeOf("pin") = "unassigned" do params.%Set("pin", 1, "boolean")
    if params.%GetTypeOf("pin") '= "boolean" return "invalid_pin|pin must be true or false."
    if (params.demand '= "firm") && (params.demand '= "plan") return "invalid_demand|demand must be 'firm' or 'plan'."
    for spec = "iterations|200|10|1000|1", "seed|20261211|0|2147483647|1", "expediteDays|2|1|7|1", "minLeadDays|1|0|7|1", "forecastShare|1|0|1|0", "threshold|1|0.01|1000|0" {
        set name = $piece(spec, "|", 1)
        if params.%GetTypeOf(name) = "unassigned" do params.%Set(name, +$piece(spec, "|", 2), "number")
        set value = params.%Get(name)
        set whole = $piece(spec, "|", 5)
        if ('$isvalidnum(value)) || (value < $piece(spec, "|", 3)) || (value > $piece(spec, "|", 4)) || (whole && (value '= (value \ 1))) {
            return "invalid_"_$zconvert(name, "L")_"|"_name_" must be "_$select(whole: "a whole number", 1: "a number")_" from "_$piece(spec, "|", 3)_" to "_$piece(spec, "|", 4)_"."
        }
        do params.%Set(name, +value, "number")
    }
    return ..ValidateNews(params, asOf)
}

/// News from a supplier: arrivalOverrides = {shipment id: "YYYY-MM-DD"}, the day a shipment
/// on its way will now arrive. It is a what-if: allowed in a trial run only (pin false), so
/// that it never reaches /decisions or the SCO issues. Nothing is written to the shipment.
ClassMethod ValidateNews(params As %DynamicObject, asOf As %String) As %String
{
    if params.%GetTypeOf("arrivalOverrides") = "unassigned" return ""
    set news = params.arrivalOverrides
    if '$isobject(news) || 'news.%IsA("%DynamicObject") || news.%IsA("%DynamicArray") return "invalid_arrivaloverrides|arrivalOverrides must be an object of shipment id to date, for example {""SHIP-1"": ""2026-12-20""}."
    if news.%Size() = 0 {
        do params.%Remove("arrivalOverrides")
        return ""
    }
    if params.pin return "news_needs_trial_run|arrivalOverrides is for trial runs only: send ""pin"": false."
    if news.%Size() > 20 return "invalid_arrivaloverrides|arrivalOverrides takes at most 20 shipments."
    set it = news.%GetIterator()
    while it.%GetNext(.id, .day) {
        if (day '? 4N1"-"2N1"-"2N) || ($zdateh(day, 3, , , , , , , -1) = -1) return "invalid_arrival|The arrival of "_id_" must be a date in the form YYYY-MM-DD."
        set ahead = $zdateh(day, 3) - $zdateh(asOf, 3)
        if (ahead < 0) || (ahead > 60) return "invalid_arrival|The arrival of "_id_" must be from the snapshot date "_asOf_" to 60 days after it."
        if '##class(DecisionClock.Twin.Source).IsOpenShipment(id) return "unknown_shipment|"_id_" is not a shipment on its way."
    }
    return ""
}

/// The lots that a humid storage zone puts in question, for the plan to say by when they
/// should be looked at. Empty when there is no zone data: the plan does not depend on it.
ClassMethod Exposed() As %DynamicArray
{
    set lots = []
    try {
        set zones = ##class(DecisionClock.Humidity.Zones).State().zones
        set it = zones.%GetIterator()
        while it.%GetNext(, .zone) {
            set each = zone.lotsToInspect.%GetIterator()
            while each.%GetNext(, .lot) {
                set row = {"lotId": (lot.lotId), "itemId": (lot.itemId), "zoneId": (zone.zoneId), "zoneName": (zone.name), "status": (zone.status)}
                do row.%Set("hoursAboveThreshold", +zone.hoursAboveThreshold, "number")
                do row.%Set("peakHumidity", +zone.peakHumidity, "number")
                do lots.%Push(row)
            }
        }
    } catch ex {
        set lots = []
    }
    return lots
}

/// Runs the plan and stores it. params must have passed Validate.
ClassMethod Run(params As %DynamicObject) As %DynamicObject
{
    // Only calculations compete for this lock. Latest can still serve a stored plan.
    lock +^DecisionClock.Result("running"):0
    if '$test throw ##class(%Exception.General).%New("DecisionClock", 5002, , "A simulation is already running.")
    try {
        set result = ..Calculate(params)
    } catch ex {
        lock -^DecisionClock.Result("running")
        throw ex
    }
    lock -^DecisionClock.Result("running")
    return result
}

ClassMethod Calculate(params As %DynamicObject) As %DynamicObject [ Private ]
{
    set started = $zhorolog
    // Decisions already accepted are part of the baseline of every run.
    set params.accepted = ##class(DecisionClock.Twin.Issues).Accepted()
    set request = {"raw": (##class(DecisionClock.Twin.Source).Raw()), "params": (params), "exposed": (..Exposed())}
    set result = {}.%FromJSON(##class(DecisionClock.Py).CallJson("snapshot", "plan_json", request.%ToJSON()))
    set id = $increment(^DecisionClock.Result)
    set result.id = id
    set result.createdAt = $zdatetime($ztimestamp, 3, 1)_"Z"
    set result.params = params
    do result.%Set("seconds", $fnumber($zhorolog - started, "", 1), "number")
    set ^DecisionClock.Result(id) = result.%ToJSON()
    if params.pin {
        set ^DecisionClock.Result("latest", params.demand) = id
        set result.issues = ##class(DecisionClock.Twin.Issues).Sync(result)
    }
    do ##class(DecisionClock.Twin.Issues).Annotate(result)
    return result
}

ClassMethod Get(id As %String) As %DynamicObject
{
    if (id = "") || '$data(^DecisionClock.Result(id)) return ""
    set result = {}.%FromJSON(^DecisionClock.Result(id))
    do ##class(DecisionClock.Twin.Issues).Annotate(result)
    return result
}

/// The latest stored plan for a demand mode; runs one with default settings if there is none.
ClassMethod Latest(demand As %String = "firm") As %DynamicObject
{
    set id = $get(^DecisionClock.Result("latest", demand))
    if id '= "" return ..Get(id)
    set params = {"demand": (demand)}
    if demand = "plan" do params.%Set("iterations", 100, "number")
    set problem = ..Validate(params)
    if problem '= "" throw ##class(%Exception.General).%New("DecisionClock", 5001, , $piece(problem, "|", 2))
    return ..Run(params)
}

}
