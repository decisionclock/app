/// DecisionClock REST API. Served by the web application /decisionclock/api.
Class DecisionClock.REST.Api Extends %CSP.REST
{

Parameter CONTENTTYPE = "application/json";

Parameter CHARSET = "utf-8";

XData UrlMap [ XMLNamespace = "http://www.intersystems.com/urlmap" ]
{
<Routes>
  <Route Url="/health" Method="GET" Call="Health"/>
  <Route Url="/ui" Method="GET" Call="Ui"/>
  <Route Url="/items" Method="GET" Call="Items"/>
  <Route Url="/items/:itemId/next-lot" Method="GET" Call="NextLot"/>
  <Route Url="/overview" Method="GET" Call="Overview"/>
  <Route Url="/suppliers" Method="GET" Call="Suppliers"/>
  <Route Url="/simulations" Method="POST" Call="Simulate"/>
  <Route Url="/assistant" Method="GET" Call="Assistant"/>
  <Route Url="/news" Method="POST" Call="News"/>
  <Route Url="/drafts" Method="POST" Call="Draft"/>
  <Route Url="/results/:id" Method="GET" Call="Result"/>
  <Route Url="/decisions" Method="GET" Call="Decisions"/>
  <Route Url="/issues/:id/resolve" Method="POST" Call="ResolveIssue"/>
  <Route Url="/decisions/reset" Method="POST" Call="ResetDecisions"/>
  <Route Url="/humidity" Method="GET" Call="Humidity"/>
  <Route Url="/pipelines" Method="GET" Call="Pipelines"/>
  <Route Url="/humidity/zones" Method="GET" Call="HumidityZones"/>
  <Route Url="/humidity/refresh" Method="POST" Call="HumidityRefresh"/>
</Routes>
}

ClassMethod Health() As %Status
{
    set body = {"status": "ok", "asOf": (##class(DecisionClock.Config).AsOf()), "namespace": ($namespace)}
    return ..Send(200, body)
}

/// GET /items/{itemId}/next-lot?shipDate=YYYY-MM-DD&quantity=N&minDays=N&locationId=ID
/// shipDate defaults to the snapshot date, quantity to 1, minDays to the configured policy.
ClassMethod NextLot(itemId As %String) As %Status
{
    set shipDate = $get(%request.Data("shipDate", 1), ##class(DecisionClock.Config).AsOf())
    set quantity = $get(%request.Data("quantity", 1), 1)
    set minDays = $get(%request.Data("minDays", 1))
    set locationId = $get(%request.Data("locationId", 1))

    if (shipDate '? 4N1"-"2N1"-"2N) || ($zdateh(shipDate, 3, , , , , , , -1) = -1) return ..Fail(400, "invalid_ship_date", "shipDate must be a date in the form YYYY-MM-DD.")
    if ('$isvalidnum(quantity)) || (quantity <= 0) return ..Fail(400, "invalid_quantity", "quantity must be a number greater than 0.")
    if (minDays '= "") && (minDays '? 1.4N) return ..Fail(400, "invalid_min_days", "minDays must be a whole number of days, 0 or more.")
    if '##class(DecisionClock.Fefo).ItemExists(itemId) return ..Fail(404, "unknown_item", "There is no product with id '"_itemId_"'.")

    try {
        set body = ##class(DecisionClock.Fefo).Plan(itemId, shipDate, quantity, minDays, locationId)
    } catch ex {
        return ..Fail(500, "internal_error", ex.DisplayString())
    }
    return ..Send(200, body)
}

/// GET /items - the items that have lots in inventory, with their names, to choose from.
ClassMethod Items() As %Status
{
    try {
        set body = {"items": (##class(DecisionClock.Fefo).Items())}
    } catch ex {
        return ..Fail(500, "internal_error", ex.DisplayString())
    }
    return ..Send(200, body)
}

/// GET /overview - the headline figures of every area with their definitions and the names
/// of the native SCO KPIs that hold the same numbers.
ClassMethod Overview() As %Status
{
    try {
        set body = ##class(DecisionClock.Overview).Get()
    } catch ex {
        return ..Fail(500, "internal_error", ex.DisplayString())
    }
    return ..Send(200, body)
}

/// GET /suppliers?pageSize=N&pageIndex=N - delivery performance per supplier, lowest on-time
/// rate first, with each supplier's overdue open shipments. pageIndex starts at 0.
ClassMethod Suppliers() As %Status
{
    set pageSize = $get(%request.Data("pageSize", 1), 50)
    set pageIndex = $get(%request.Data("pageIndex", 1), 0)
    if (pageSize '? 1.4N) || (pageSize < 1) || (pageSize > 500) return ..Fail(400, "invalid_page_size", "pageSize must be a whole number from 1 to 500.")
    if pageIndex '? 1.6N return ..Fail(400, "invalid_page_index", "pageIndex must be a whole number, 0 or more.")
    try {
        set all = ##class(DecisionClock.Overview).Suppliers()
        set items = []
        for i = pageIndex * pageSize:1:((pageIndex + 1) * pageSize) - 1 {
            quit:i>=all.%Size()
            do items.%Push(all.%Get(i))
        }
        set body = {"asOf": (##class(DecisionClock.Config).AsOf())}
        do body.%Set("total", all.%Size(), "number")
        do body.%Set("pageIndex", +pageIndex, "number")
        do body.%Set("pageSize", +pageSize, "number")
        set body.definition = "onTimeRate is the percentage of completed shipments that arrived on or before the committed arrival date, compared by calendar day. Early arrivals count as on time. Open shipments are reported separately."
        set body.kpis = ["SupplierOnTimeDelivery", "SupplierOverdueShipments"]
        set body.items = items
    } catch ex {
        return ..Fail(500, "internal_error", ex.DisplayString())
    }
    return ..Send(200, body)
}

/// GET /ui - the single-page interface (ui/index.html of the repository).
ClassMethod Ui() As %Status
{
    set file = ##class(DecisionClock.Config).UiFile()
    if '##class(%File).Exists(file) return ..Fail(404, "ui_missing", "The interface file is not installed.")
    set stream = ##class(%Stream.FileCharacter).%New()
    set stream.TranslateTable = "UTF8"
    $$$QuitOnError(stream.LinkToFile(file))
    set %response.ContentType = "text/html"
    set %response.CharSet = "utf-8"
    while 'stream.AtEnd {
        write stream.Read(16000)
    }
    return $$$OK
}

/// POST /simulations - runs the warehouse twin and the Decision Clock on the current SCO data.
/// Body (all optional): horizon, demand (firm|plan), forecastShare, iterations, seed,
/// expediteDays, minLeadDays, threshold. Answers 201 with the stored result.
/// Seconds the web gateway is asked to wait for a simulation. The largest request allowed,
/// 1000 futures with planned demand and news from a supplier, took about four minutes on a laptop.
Parameter RUNTIMEOUT = 600;

ClassMethod Simulate() As %Status
{
    try {
        set text = %request.Content
        if $isobject(text) set text = text.Read(1000000)
        set params = $select($zstrip(text, "<>W") = "": {}, 1: {}.%FromJSON(text))
    } catch ex {
        return ..Fail(400, "invalid_json", "The request body must be a JSON object.")
    }
    if '$isobject(params) || 'params.%IsA("%DynamicObject") return ..Fail(400, "invalid_json", "The request body must be a JSON object.")
    set problem = ##class(DecisionClock.Simulation).Validate(params)
    if problem '= "" return ..Fail(400, $piece(problem, "|", 1), $piece(problem, "|", 2))
    // A large run takes minutes: ask the web gateway to wait for this response.
    set %response.Timeout = ..#RUNTIMEOUT
    try {
        set body = ##class(DecisionClock.Simulation).Run(params)
    } catch ex {
        if ex.Code = 5002 return ..Fail(409, "simulation_busy", "A simulation is already running. You can browse saved results and try again in a few minutes.")
        return ..Fail(500, "internal_error", ex.DisplayString())
    }
    return ..Send(201, body)
}

/// GET /results/{id} - a stored simulation result.
ClassMethod Result(id As %String) As %Status
{
    set body = ##class(DecisionClock.Simulation).Get(id)
    if body = "" return ..Fail(404, "unknown_result", "There is no simulation result with id '"_id_"'.")
    return ..Send(200, body)
}

/// GET /decisions?demand=firm|plan - the latest decision plan for that demand mode;
/// the first call runs one with default settings.
ClassMethod Decisions() As %Status
{
    set demand = $get(%request.Data("demand", 1), "firm")
    if (demand '= "firm") && (demand '= "plan") return ..Fail(400, "invalid_demand", "demand must be 'firm' or 'plan'.")
    set %response.Timeout = ..#RUNTIMEOUT
    try {
        set body = ##class(DecisionClock.Simulation).Latest(demand)
    } catch ex {
        if ex.Code = 5002 return ..Fail(409, "simulation_busy", "A simulation is already running. You can browse saved results and try again in a few minutes.")
        return ..Fail(500, "internal_error", ex.DisplayString())
    }
    return ..Send(200, body)
}

/// POST /decisions/reset - forgets every recorded decision and reopens its SCO issue.
/// The next simulation offers the actions again. With a body {"issueId": "<id>"} only the
/// decision recorded for that issue is forgotten; an id with no recorded decision forgets
/// nothing and answers {"reset": 0}.
ClassMethod ResetDecisions() As %Status
{
    try {
        set text = %request.Content
        if $isobject(text) set text = text.Read(100000)
        set request = $select($zstrip(text, "<>W") = "": {}, 1: {}.%FromJSON(text))
    } catch ex {
        return ..Fail(400, "invalid_json", "The request body must be a JSON object.")
    }
    if '$isobject(request) || 'request.%IsA("%DynamicObject") return ..Fail(400, "invalid_json", "The request body must be a JSON object.")
    // A key that is present must name one decision: an empty or non-text id never widens
    // the request to every decision.
    set only = ""
    set type = request.%GetTypeOf("issueId")
    if type '= "unassigned" {
        set only = request.issueId
        if (type '= "string") || (only = "") return ..Fail(400, "invalid_issue_id", "issueId must be the id of one issue, as a non-empty string.")
    }
    try {
        set body = {}
        do body.%Set("reset", ##class(DecisionClock.Twin.Issues).Reset(only), "number")
    } catch ex {
        return ..Fail(500, "internal_error", ex.DisplayString())
    }
    return ..Send(200, body)
}

/// POST /issues/{id}/resolve - closes a native SCO issue with a note.
/// Body: {"note": "...", "choice": "accepted" | "declined"}. choice is optional; an accepted
/// action is treated as in effect by every later simulation.
ClassMethod ResolveIssue(id As %String) As %Status
{
    set id = $zconvert(id, "I", "URL")
    try {
        set text = %request.Content
        if $isobject(text) set text = text.Read(100000)
        set body = $select($zstrip(text, "<>W") = "": {}, 1: {}.%FromJSON(text))
    } catch ex {
        return ..Fail(400, "invalid_json", "The request body must be a JSON object.")
    }
    set note = $zstrip(body.note, "<>W")
    if note = "" return ..Fail(400, "missing_note", "A note saying what was decided is required.")
    if $length(note) > 500 return ..Fail(400, "note_too_long", "The note must be at most 500 characters.")
    set choice = body.choice
    if (choice '= "") && (choice '= "accepted") && (choice '= "declined") return ..Fail(400, "invalid_choice", "choice must be 'accepted' or 'declined'.")
    set status = ##class(DecisionClock.Twin.Issues).Status(id)
    if status = "" return ..Fail(404, "unknown_issue", "There is no issue with id '"_id_"'.")
    if status = "closed" return ..Fail(409, "already_closed", "The issue is already closed.")
    // The decision is fixed with what the person saw: the terms and the day of the action in
    // the simulation the page was showing (resultId). Without one, the simulation the issue
    // was last written from; failing that, the latest plans, as before.
    set resultId = body.resultId
    if resultId '= "" {
        if '##class(DecisionClock.Twin.Issues).Context(id, resultId, .expediteDays, .minLeadDays, .decideOn) {
            return ..Fail(409, "not_in_result", "Simulation "_resultId_" does not offer this action. Reload the plan and decide on what it shows.")
        }
    } else {
        set resultId = ##class(DecisionClock.Twin.Issues).IssueResult(id)
        if '##class(DecisionClock.Twin.Issues).Context(id, resultId, .expediteDays, .minLeadDays, .decideOn) {
            set (resultId, decideOn) = ""
            do ##class(DecisionClock.Twin.Issues).Terms(id, .expediteDays, .minLeadDays)
        }
    }
    set label = $case(choice, "accepted": "Accepted: ", "declined": "Declined: ", : "")
    set code = ##class(DecisionClock.Twin.Issues).Close(id, label_note)
    if code '= 200 return ..Fail(500, "internal_error", "SCO did not close the issue (code "_code_").")
    do ##class(DecisionClock.Twin.Issues).Record(id, choice, note, expediteDays, minLeadDays, resultId, decideOn)
    set sent = {"id": (id), "status": "closed", "note": (note), "choice": (choice)}
    if resultId '= "" set sent.resultId = resultId, sent.decideOn = decideOn
    return ..Send(200, sent)
}

/// GET /pipelines - run statistics of the integration pipelines (Community Idea DPI-I-772).
ClassMethod Pipelines() As %Status
{
    try {
        set body = {"pipelines": (##class(DecisionClock.Pipeline.Log).Stats()), "kpis": ["PipelineFailedRuns", "PipelineSuccessRate"]}
        set body.note = "A pipeline that stops delivering looks like a quiet day unless its failures are counted. State: healthy, failing (1 or 2 failed runs in a row), down (3 or more) or stale (no run at all for more than two expected intervals, by the real clock)."
    } catch ex {
        return ..Fail(500, "internal_error", ex.DisplayString())
    }
    return ..Send(200, body)
}

/// GET /humidity/zones - humidity inside the warehouse by storage zone (synthetic dataset)
/// and the shippable lots kept in zones that have been humid.
ClassMethod HumidityZones() As %Status
{
    try {
        set body = ##class(DecisionClock.Humidity.Zones).State()
    } catch ex {
        return ..Fail(500, "internal_error", ex.DisplayString())
    }
    return ..Send(200, body)
}

/// GET /humidity - latest outdoor humidity, forecast, episodes with their SCO issues, feed health.
ClassMethod Humidity() As %Status
{
    try {
        set body = ##class(DecisionClock.Humidity.State).Get()
    } catch ex {
        return ..Fail(500, "internal_error", ex.DisplayString())
    }
    return ..Send(200, body)
}

/// POST /humidity/refresh - polls the weather feed now, through the SCO production.
/// Answers 200 with the current state either way; a failed poll shows in feed.lastError.
ClassMethod HumidityRefresh() As %Status
{
    try {
        set sc = ##class(DecisionClock.Humidity.Pipeline).PollNow()
        set body = ##class(DecisionClock.Humidity.State).Get()
        do body.%Set("refreshed", $$$ISOK(sc), "boolean")
        if $$$ISERR(sc) set body.refreshError = $system.Status.GetErrorText(sc)
    } catch ex {
        return ..Fail(500, "internal_error", ex.DisplayString())
    }
    return ..Send(200, body)
}

/// GET /assistant - whether the optional language model is set up, and which one. No key.
ClassMethod Assistant() As %Status
{
    try {
        set body = ##class(DecisionClock.Assistant).Settings()
    } catch ex {
        return ..Fail(500, "internal_error", ex.DisplayString())
    }
    return ..Send(200, body)
}

/// POST /news - reads a supplier's message, {"letter": "..."}, into the fields of a trial
/// run: which open shipment, which new day. It only reads: to see what the news changes,
/// send the fields to POST /simulations as arrivalOverrides. With no model set up the
/// answer is {"available": false} and the form is filled in by hand.
ClassMethod News() As %Status
{
    try {
        set text = %request.Content
        if $isobject(text) set text = text.Read(100000)
        set body = $select($zstrip(text, "<>W") = "": {}, 1: {}.%FromJSON(text))
    } catch ex {
        return ..Fail(400, "invalid_json", "The request body must be a JSON object.")
    }
    if '$isobject(body) || 'body.%IsA("%DynamicObject") return ..Fail(400, "invalid_json", "The request body must be a JSON object.")
    set letter = $zstrip(body.letter, "<>W")
    if letter = "" return ..Fail(400, "missing_letter", "letter, the text of the supplier's message, is required.")
    if $length(letter) > ##class(DecisionClock.Assistant).#MAXLETTER return ..Fail(400, "letter_too_long", "The message must be at most "_##class(DecisionClock.Assistant).#MAXLETTER_" characters.")
    try {
        set result = ##class(DecisionClock.Assistant).News(letter)
    } catch ex {
        return ..Fail(500, "internal_error", ex.DisplayString())
    }
    return ..Send(200, result)
}

/// POST /drafts - a draft of a message for a person to read, edit and send:
/// {"resultId": 12, "kind": "supplier_expedite", "target": "<shipment id>"} or
/// {"resultId": 12, "kind": "customer_delay", "target": "<order id>"}, optionally "tone".
/// Nothing is sent or stored.
ClassMethod Draft() As %Status
{
    try {
        set text = %request.Content
        if $isobject(text) set text = text.Read(100000)
        set body = $select($zstrip(text, "<>W") = "": {}, 1: {}.%FromJSON(text))
    } catch ex {
        return ..Fail(400, "invalid_json", "The request body must be a JSON object.")
    }
    if '$isobject(body) || 'body.%IsA("%DynamicObject") return ..Fail(400, "invalid_json", "The request body must be a JSON object.")
    if (body.kind '= "supplier_expedite") && (body.kind '= "customer_delay") return ..Fail(400, "invalid_kind", "kind must be 'supplier_expedite' or 'customer_delay'.")
    if body.target = "" return ..Fail(400, "missing_target", "target, a shipment id or an order id, is required.")
    if $length(body.tone) > 200 return ..Fail(400, "tone_too_long", "tone must be at most 200 characters.")
    try {
        set draft = ##class(DecisionClock.Assistant).Draft(body.resultId, body.kind, body.target, body.tone)
    } catch ex {
        return ..Fail(500, "internal_error", ex.DisplayString())
    }
    if draft = "" return ..Fail(404, "unknown_result", "There is no simulation result with id '"_body.resultId_"'.")
    if 'draft.found return ..Fail(404, "nothing_to_draft", "Simulation "_body.resultId_" has nothing to write about for '"_body.target_"'.")
    return ..Send(200, draft)
}

ClassMethod Send(status As %Integer, body As %DynamicObject) As %Status
{
    set %response.Status = status_" "_$case(status, 200: "OK", 201: "Created", 400: "Bad Request", 404: "Not Found", 409: "Conflict", : "Internal Server Error")
    set %response.ContentType = "application/json"
    do body.%ToJSON()
    return $$$OK
}

ClassMethod Fail(status As %Integer, code As %String, message As %String) As %Status
{
    return ..Send(status, {"error": {"code": (code), "message": (message)}})
}

}
