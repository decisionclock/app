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

Parameter RESULT = 990003;

/// Stores a simulation that offers an expedite of one shipment and lists one late order.
Method StoreResult()
{
    set result = {"id": (..#RESULT), "asOf": "2026-12-11", "snapshot": {"demand": "unittest"},
        "decisions": [{"type": "expedite", "group": "decide_today", "decideBy": "2026-12-13", "ordersShownForDecisionOn": "2026-12-11",
            "shipment": {"shipmentId": "TEST-SHIPMENT-DRAFT", "supplier": "SUP-T", "supplierName": "Test Bakery", "committedArrival": "2026-12-18",
                "items": [{"item": "ITEM-T", "name": "Test tin", "quantity": 240}], "expediteDays": 2, "minLeadDays": 1}}],
        "notHelpedByAnyAction": [{"orderId": "TEST-ORDER-DRAFT", "due": "2026-12-14", "lateProbability": 0.9, "customer": "Test Gifts", "kits": [{"product": "Test Box", "quantity": 12}]}]}
    set ^DecisionClock.Result(..#RESULT) = result.%ToJSON()
}

Method TestWithNoModelADraftIsTheTemplate()
{
    do ..StoreResult()
    do ..Use("disabled")
    set draft = ##class(DecisionClock.Assistant).Draft(..#RESULT, "supplier_expedite", "TEST-SHIPMENT-DRAFT")
    do $$$AssertEquals(draft.source, "template")
    do $$$AssertTrue(draft.text [ "Could you deliver it by 16 December 2026?", draft.text)
    do $$$AssertTrue(draft.text [ "240 x Test tin")
    set notice = ##class(DecisionClock.Assistant).Draft(..#RESULT, "customer_delay", "TEST-ORDER-DRAFT")
    do $$$AssertTrue(notice.text [ "your order TEST-ORDER-DRAFT (12 x Test Box), due to ship on 14 December 2026", notice.text)
    kill ^DecisionClock.Result(..#RESULT)
}

Method TestTheStandInRewordsADraftAndABadRewordingIsDropped()
{
    do ..StoreResult()
    for provider = "mock", "mock-openai" {
        do ..Use(provider)
        set draft = ##class(DecisionClock.Assistant).Draft(..#RESULT, "supplier_expedite", "TEST-SHIPMENT-DRAFT")
        do $$$AssertEquals(draft.source, "model", provider_": "_draft.rejected)
        do $$$AssertTrue(draft.text [ "Would it be possible to deliver it by 16 December 2026?", draft.text)
        set bad = ##class(DecisionClock.Assistant).Draft(..#RESULT, "supplier_expedite", "TEST-SHIPMENT-DRAFT", "[mock: wrong]")
        do $$$AssertEquals(bad.source, "template")
        do $$$AssertEquals(bad.rejected, "adds:15,SHIP-INVENTED-BY-MOCK")
        do $$$AssertTrue(bad.text [ "Could you deliver it by 16 December 2026?")
        set short = ##class(DecisionClock.Assistant).Draft(..#RESULT, "supplier_expedite", "TEST-SHIPMENT-DRAFT", "[mock: drop]")
        do $$$AssertEquals(short.source, "template")
        do $$$AssertEquals($extract(short.rejected, 1, 6), "drops:")
    }
    kill ^DecisionClock.Result(..#RESULT)
}

Method TestThereIsNoDraftWithoutAResultOrATarget()
{
    do ..StoreResult()
    do ..Use("disabled")
    do $$$AssertEquals(##class(DecisionClock.Assistant).Draft(990099, "supplier_expedite", "TEST-SHIPMENT-DRAFT"), "")
    do $$$AssertEquals(##class(DecisionClock.Assistant).Draft("latest", "supplier_expedite", "TEST-SHIPMENT-DRAFT"), "")
    do $$$AssertEquals(##class(DecisionClock.Assistant).Draft(..#RESULT, "supplier_expedite", "NO-SUCH-SHIPMENT").found, 0)
    kill ^DecisionClock.Result(..#RESULT)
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
