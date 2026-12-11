/// The optional language model, against the llm-mock container of the compose project:
/// real HTTP in both wire formats, no key, no internet.
Class DecisionClock.Tests.AssistantTest Extends %UnitTest.TestCase
{

Method Use(provider As %String)
{
    kill ^DecisionClock.Config("llm")
    if provider '= "" set ^DecisionClock.Config("llm", "provider") = provider
}

Method OnBeforeOneTest(testname As %String) As %Status
{
    merge ..Saved = ^DecisionClock.Config("llm")
    return $$$OK
}

Method OnAfterOneTest(testname As %String) As %Status
{
    kill ^DecisionClock.Config("llm")
    merge ^DecisionClock.Config("llm") = ..Saved
    kill ..Saved
    return $$$OK
}

Property Saved As %String [ MultiDimensional ];

/// An open shipment and the name of its supplier, from SCO.
Method Shipment(Output id As %String, Output supplier As %String, Output committed As %String)
{
    &sql(SELECT TOP 1 s.uid, p.name, s.committedTimeOfArrival INTO :id, :supplier, :committed
         FROM SC_Data.SupplyShipment s JOIN SC_Data.Supplier p ON p.uid = s.supplierId
         WHERE s.actualTimeOfArrival IS NULL AND s.committedTimeOfArrival IS NOT NULL AND (s.status IS NULL OR UPPER(s.status) <> 'CANCELLED') ORDER BY s.uid)
    set committed = $extract(committed, 1, 10)
}

Method TestWithNoProviderTheModelIsOff()
{
    do ..Use("disabled")
    set settings = ##class(DecisionClock.Assistant).Settings()
    do $$$AssertEquals(settings.available, 0)
    do $$$AssertEquals(settings.provider, "disabled")
    set result = ##class(DecisionClock.Assistant).News("Shipment X will arrive on 2026-12-20.")
    do $$$AssertEquals(result.available, 0)
    do $$$AssertEquals(result.found, 0)
}

Method TestTheStandInReadsAMessageInBothFormats()
{
    do ..Shipment(.id, .supplier, .committed)
    do $$$AssertNotEquals(id, "")
    for provider = "mock", "mock-openai" {
        do ..Use(provider)
        set settings = ##class(DecisionClock.Assistant).Settings()
        do $$$AssertEquals(settings.available, 1, provider)
        do $$$AssertEquals(settings.mock, 1)
        set result = ##class(DecisionClock.Assistant).News("Dear team, shipment "_id_" is late: it will now arrive on 20 December. Regards")
        do $$$AssertEquals(result.found, 1, provider_": "_result.rejected)
        do $$$AssertEquals(result.fields.shipmentId, id)
        do $$$AssertEquals(result.fields.newArrival, "2026-12-20")
        do $$$AssertEquals(result.fields.supplierName, supplier)
        do $$$AssertEquals(result.fields.committed, committed)
        do $$$AssertEquals(result.fields.quote, "Dear team, shipment "_id_" is late: it will now arrive on 20 December.")
        do $$$AssertEquals(result.mock, 1)
    }
}

Method TestWhatAMisbehavingModelSaysIsDropped()
{
    do ..Shipment(.id, .supplier, .committed)
    do ..Use("mock")
    for case = "invent|unknown_shipment", "wrong|invalid_date", "garbage|not_json", "refuse|no_answer:refusal", "error|no_answer:http_500" {
        set result = ##class(DecisionClock.Assistant).News("Shipment "_id_" will now arrive on 20 December. [mock: "_$piece(case, "|")_"]")
        do $$$AssertEquals(result.found, 0, case)
        do $$$AssertEquals(result.rejected, $piece(case, "|", 2))
        do $$$AssertEquals(result.%GetTypeOf("fields"), "null")
    }
}

Method TestAMessageAboutNoOpenShipmentFindsNothing()
{
    do ..Use("mock")
    set result = ##class(DecisionClock.Assistant).News("Season's greetings from all of us! Our office is closed on 25 December.")
    do $$$AssertEquals(result.found, 0)
    do $$$AssertEquals(result.rejected, "nothing_found")
}

Method TestAModelThatCannotBeReachedIsReportedNotRaised()
{
    do ..Use("mock")
    set ^DecisionClock.Config("llm", "baseUrl") = "http://llm-mock:9"
    set result = ##class(DecisionClock.Assistant).News("Shipment X will arrive on 2026-12-20.")
    do $$$AssertEquals(result.found, 0)
    do $$$AssertTrue((result.rejected = "no_answer:unreachable") || (result.rejected = "no_answer:timeout"), result.rejected)
}

}
