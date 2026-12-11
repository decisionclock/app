/// Turns the "decide today" rows of a decision plan into native SCO issues (SC_Data.Issue)
/// and closes them through the SCO issue API. One issue per action, never a duplicate.
Class DecisionClock.Twin.Issues
{

Parameter CATEGORY = "DecisionClock";

/// Start of the note on issues this class closes by itself.
Parameter AUTONOTE = "Closed by DecisionClock";

/// Issue uid of a decision: the same action always maps to the same issue.
ClassMethod Uid(decision As %DynamicObject) As %String
{
    if $isobject(decision.shipment) return "DC|"_decision.type_"|"_decision.shipment.shipmentId
    return "DC|"_decision.type_"|"_decision.orderPolicy
}

/// Creates or refreshes an issue for every "decide_today" decision of the result, and closes
/// open issues of the same demand mode whose action is no longer in that group.
/// An issue a person has closed is left closed. Returns {created, updated, closed}.
ClassMethod Sync(result As %DynamicObject) As %DynamicObject
{
    set demand = result.snapshot.demand
    set (created, updated, closed) = 0
    set it = result.decisions.%GetIterator()
    while it.%GetNext(.key, .decision) {
        if decision.group '= "decide_today" continue
        set uid = ..Uid(decision)
        set wanted(uid) = ""
        set data = {"demand": (demand), "resultId": (result.id), "decideBy": (decision.decideBy), "type": (decision.type)}
        do data.%Set("expectedLateAvoided", decision.expectedLateAvoidedIfDecidedToday, "number")
        set description = ..Describe(decision)
        set status = ..Status(uid)
        if status = "" {
            set issue = ##class(SC.Data.Issue).%New()
            set issue.uid = uid, issue.status = "open", issue.triggerType = "API", issue.source = "DecisionClock"
            set issue.issueCategory = ..#CATEGORY, issue.severity = 2, issue.urgency = 1
            set issue.description = description, issue.issueData = data.%ToJSON()
            if $isobject(decision.shipment) set issue.impactedObjectType = "SupplyShipment", issue.impactedObjectId = decision.shipment.shipmentId
            $$$ThrowOnError(issue.%Save())
            set created = created + 1
        } elseif status '= "closed" {
            &sql(UPDATE SC_Data.Issue SET description = :description, issueData = :data.%ToJSON() WHERE uid = :uid)
            set updated = updated + 1
        } elseif ..ClosedByUs(uid) {
            // Closed automatically by an earlier run, not by a person: the action is urgent again.
            &sql(UPDATE SC_Data.Issue SET status = 'open', closeTime = NULL, resolutionType = NULL, resolutionNote = NULL, description = :description, issueData = :data.%ToJSON() WHERE uid = :uid)
            set created = created + 1
        }
    }
    set pattern = "%""demand"":"""_demand_"""%"
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT uid FROM SC_Data.Issue WHERE issueCategory = ? AND status <> 'closed' AND issueData LIKE ?", ..#CATEGORY, pattern)
    while rs.%Next() {
        if $data(wanted(rs.uid)) continue
        do ..Close(rs.uid, ..#AUTONOTE_": simulation "_result.id_" no longer lists this action under Decide today.")
        set closed = closed + 1
    }
    return {"created": (created), "updated": (updated), "closed": (closed)}
}

/// At most 128 characters: the limit of the SCO issue description. The longest form,
/// a combined action with a 24-character supplier name and a six-character gain, is 127.
ClassMethod Describe(decision As %DynamicObject) As %String
{
    set gain = decision.expectedLateAvoidedIfDecidedToday
    if decision.type = "reallocate" {
        set text = "Switch order priority to smallest first"
    } else {
        // The supplier by name where SCO has one; the shipment id stays, to find it by.
        set supplier = decision.shipment.supplierName
        if supplier = "" set supplier = decision.shipment.supplier
        set text = "Ask "_$extract(supplier, 1, 24)_" to deliver "_$extract(decision.shipment.shipmentId, 1, 8)_" sooner"
        if decision.type = "combined" set text = text_", smallest orders first"
    }
    return $extract(text_"; decide by "_decision.decideBy_": "_gain_" fewer late orders.", 1, 128)
}

ClassMethod ClosedByUs(uid As %String) As %Boolean
{
    set note = ""
    &sql(SELECT resolutionNote INTO :note FROM SC_Data.Issue WHERE uid = :uid)
    return $extract(note, 1, $length(..#AUTONOTE)) = ..#AUTONOTE
}

ClassMethod Status(uid As %String) As %String
{
    set status = ""
    &sql(SELECT status INTO :status FROM SC_Data.Issue WHERE uid = :uid)
    return $select(SQLCODE = 0: status, 1: "")
}

/// Closes an issue with the SCO issue API. Returns the HTTP-like status code it reports.
ClassMethod Close(uid As %String, note As %String) As %Integer
{
    if '$isobject($get(%response)) {
        new %response
        set %response = ##class(%CSP.Response).%New()
    }
    do ##class(SC.Core.API.KPI.IssueApiImpl).CloseIssue(uid, {"comment": (note)}, .code)
    return +$get(code)
}

/// Remembers what was decided for an action: choice is "accepted", "declined" or "" (a note
/// only). Accepted decisions are fed into later simulations by Accepted().
/// An expedite is stored with the terms it was offered on (days earlier, minimum lead days),
/// so a later run with other settings does not change what was agreed.
/// resultId is the simulation the action was shown in, and decideOn the day in the model the
/// decision takes effect (see Context). A record without them was made before they were kept.
/// Kept in ^DecisionClock.Decision(uid) = $listbuild(choice, note, UTC time, days, lead days, result id, decide on).
ClassMethod Record(uid As %String, choice As %String, note As %String, expediteDays As %Integer = "", minLeadDays As %Integer = "", resultId As %String = "", decideOn As %String = "")
{
    set ^DecisionClock.Decision(uid) = $listbuild(choice, note, $zdatetime($ztimestamp, 3, 1)_"Z", expediteDays, minLeadDays, resultId, decideOn)
}

/// What the action with this uid was offered on in one given simulation: the terms of its
/// expedite, and the day the decision takes effect in the model. That day is the snapshot
/// day of the simulation, or the first day the action helps when that is later: an action
/// that does not help yet is agreed for the day it starts to, not applied from today.
/// Returns 0 when there is no such simulation or it does not offer the action.
ClassMethod Context(uid As %String, resultId As %String, Output expediteDays As %Integer, Output minLeadDays As %Integer, Output decideOn As %String) As %Boolean
{
    set (expediteDays, minLeadDays, decideOn) = ""
    // Simulation ids are whole numbers; anything else names no simulation.
    if resultId '? 1.N return 0
    set result = ##class(DecisionClock.Simulation).Get(resultId)
    if '$isobject(result) return 0
    set it = result.decisions.%GetIterator()
    while it.%GetNext(.key, .decision) {
        if ..Uid(decision) '= uid continue
        if $isobject(decision.shipment) set expediteDays = decision.shipment.expediteDays, minLeadDays = decision.shipment.minLeadDays
        set decideOn = result.asOf
        if (decision.helpsFrom '= "") && (decision.helpsFrom ] result.asOf) set decideOn = decision.helpsFrom
        return 1
    }
    return 0
}

/// The simulation an open issue was last written from (kept in its issue data), or "".
ClassMethod IssueResult(uid As %String) As %String
{
    set data = ""
    &sql(SELECT issueData INTO :data FROM SC_Data.Issue WHERE uid = :uid)
    if (SQLCODE '= 0) || (data = "") return ""
    try { set id = {}.%FromJSON(data).resultId } catch ex { set id = "" }
    return id
}

/// The terms of the action with this uid in the latest plans: days earlier and minimum lead
/// days of its expedite. Both stay "" when the action has no expedite or is in no plan.
ClassMethod Terms(uid As %String, Output expediteDays As %Integer, Output minLeadDays As %Integer)
{
    set (expediteDays, minLeadDays) = ""
    for demand = "plan", "firm" {
        set id = $get(^DecisionClock.Result("latest", demand))
        if id = "" continue
        set it = ##class(DecisionClock.Simulation).Get(id).decisions.%GetIterator()
        while it.%GetNext(.key, .decision) {
            if (..Uid(decision) '= uid) || '$isobject(decision.shipment) continue
            set expediteDays = decision.shipment.expediteDays, minLeadDays = decision.shipment.minLeadDays
            return
        }
    }
}

ClassMethod Choice(uid As %String) As %String
{
    return $listget($get(^DecisionClock.Decision(uid)), 1)
}

/// Starts over: forgets the recorded decisions and reopens their SCO issues, so that the
/// next simulation offers the actions again. With a uid, only that decision. Returns how
/// many were forgotten. For demonstrations and for a decision recorded by mistake.
ClassMethod Reset(only As %String = "") As %Integer
{
    set count = 0, uid = ""
    for {
        set uid = $order(^DecisionClock.Decision(uid))
        quit:uid=""
        if (only '= "") && (uid '= only) continue
        set category = ..#CATEGORY
        &sql(UPDATE SC_Data.Issue SET status = 'open', closeTime = NULL, resolutionType = NULL, resolutionNote = NULL WHERE uid = :uid AND issueCategory = :category)
        kill ^DecisionClock.Decision(uid)
        set count = count + 1
    }
    return count
}

ClassMethod Forget(uid As %String)
{
    kill ^DecisionClock.Decision(uid)
}

/// The accepted decisions in the form the planner takes:
/// {"expedite": {shipment id: {"days": n, "minLeadDays": m, "decideOn": day}}, "orderPolicy": name, "orderPolicyFrom": day}.
/// The days are left out for a record made before they were kept: the planner then counts
/// the decision from the snapshot day, as it did at the time.
/// An accepted combined action counts as both. The uid of an action carries its shipment
/// or policy (see Uid). The terms are the recorded ones; a record without them (made before
/// terms were stored) means the defaults of that time: 2 days earlier, 1 day of lead.
ClassMethod Accepted() As %DynamicObject
{
    set expedite = {}, accepted = {}
    set uid = ""
    for {
        set uid = $order(^DecisionClock.Decision(uid), 1, record)
        quit:uid=""
        if $listget(record, 1) '= "accepted" continue
        set type = $piece(uid, "|", 2), target = $piece(uid, "|", 3, *)
        if (type = "expedite") || (type = "combined") {
            set terms = {}
            do terms.%Set("days", +$select($listget(record, 4) = "": 2, 1: $listget(record, 4)), "number")
            do terms.%Set("minLeadDays", +$select($listget(record, 5) = "": 1, 1: $listget(record, 5)), "number")
            if $listget(record, 7) '= "" set terms.decideOn = $listget(record, 7)
            do expedite.%Set(target, terms)
        }
        if type = "reallocate" set accepted.orderPolicy = target
        if type = "combined" set accepted.orderPolicy = "smallest_first"
        // The policy starts with the earliest decision that changes it; one made before the
        // day was kept counts from the snapshot day, so it leaves the day out altogether.
        if (type = "reallocate") || (type = "combined") {
            set from = $listget(record, 7)
            if from = "" { set policyFromSnapshot = 1 } elseif ($get(policyFrom) = "") || (policyFrom ] from) { set policyFrom = from }
        }
    }
    if ($get(policyFrom) '= "") && '$get(policyFromSnapshot) set accepted.orderPolicyFrom = policyFrom
    set accepted.expedite = expedite
    return accepted
}

/// Adds the live issue id, status and recorded choice to each decision of a result, and
/// the recorded note to each decision already in effect.
ClassMethod Annotate(result As %DynamicObject)
{
    set it = result.decisions.%GetIterator()
    while it.%GetNext(.key, .decision) {
        set uid = ..Uid(decision)
        set status = ..Status(uid)
        if status = "" continue
        set decision.issueId = uid
        set decision.issueStatus = status
        if ..Choice(uid) '= "" set decision.issueChoice = ..Choice(uid)
    }
    if '$isobject(result.decisionsInEffect) return
    set it = result.decisionsInEffect.%GetIterator()
    while it.%GetNext(.key, .decision) {
        set uid = ..Uid(decision)
        set record = $get(^DecisionClock.Decision(uid))
        if $listget(record, 1) '= "accepted" {
            // Accepted as part of a combined action: find that record.
            set record = "", uid = "DC|combined|"
            for {
                set uid = $order(^DecisionClock.Decision(uid), 1, candidate)
                quit:$extract(uid, 1, 12)'="DC|combined|"
                if $listget(candidate, 1) '= "accepted" continue
                if $isobject(decision.shipment) && ($piece(uid, "|", 3, *) '= decision.shipment.shipmentId) continue
                set record = candidate
                quit
            }
        }
        if record = "" continue
        set decision.issueId = uid
        set decision.note = $listget(record, 2)
        set decision.decidedAt = $listget(record, 3)
        if $listget(record, 6) '= "" set decision.decidedOnResult = $listget(record, 6)
    }
}

}
