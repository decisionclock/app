/// The optional language model: off unless a provider is set (see python/decisionclock/llm.py).
/// It reads free text into form fields that a person checks. It calculates nothing, decides
/// nothing and writes nothing to SCO; the calculation is python/decisionclock/assistant.py.
Class DecisionClock.Assistant
{

/// The longest supplier message that is read.
Parameter MAXLETTER = 4000;

/// Which model is in use: {"available", "provider", "model", "mock", "reason"}. Never the key.
ClassMethod Settings() As %DynamicObject
{
    set request = {"overrides": (##class(DecisionClock.Config).LlmOverrides())}
    return {}.%FromJSON(##class(DecisionClock.Py).CallJson("assistant", "settings_json", request.%ToJSON()))
}

/// Reads a supplier's message into the fields of the "News from a supplier" form:
/// {"available", "found", "fields": {"shipmentId", "supplierName", "committed", "newArrival", "quote"}, "rejected", ...}.
/// The shipment is always one of those on their way and the quote is always in the message;
/// an answer of the model that fails a check is dropped. Nothing is run or saved.
ClassMethod News(letter As %String) As %DynamicObject
{
    set raw = ##class(DecisionClock.Twin.Source).Raw()
    set request = {"letter": (letter), "asOf": (##class(DecisionClock.Config).AsOf()), "raw": {"inbound": (raw.inbound), "names": (raw.names)},
        "overrides": (##class(DecisionClock.Config).LlmOverrides())}
    return {}.%FromJSON(##class(DecisionClock.Py).CallJson("assistant", "news_json", request.%ToJSON()))
}

/// A draft of a message that follows from a stored simulation result: kind is
/// "supplier_expedite" (target: a shipment id) or "customer_delay" (target: an order id).
/// Written from a template with the facts of the result; reworded by the model when one is
/// set up and its text keeps to those facts ("source" says which). Nothing is sent.
/// Returns "" when there is no such result, and {"found": false} when the result has
/// nothing to write about for the target.
ClassMethod Draft(resultId As %String, kind As %String, target As %String, tone As %String = "") As %DynamicObject
{
    if resultId '? 1.N return ""
    set result = ##class(DecisionClock.Simulation).Get(resultId)
    if '$isobject(result) return ""
    set request = {"result": (result), "kind": (kind), "target": (target), "tone": (tone), "overrides": (##class(DecisionClock.Config).LlmOverrides())}
    return {}.%FromJSON(##class(DecisionClock.Py).CallJson("drafts", "draft_json", request.%ToJSON()))
}

}
