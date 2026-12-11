/// C2 - which lot of an item to ship next (first expired, first out).
/// Reads the lots from SCO inventory; the selection rules are in python/decisionclock/fefo.py.
Class DecisionClock.Fefo
{

/// Returns the plan as a dynamic object. Arguments must already be validated.
ClassMethod Plan(itemId As %String, shipDate As %String, quantity As %Numeric = 1, minDays As %Integer = "", locationId As %String = "") As %DynamicObject
{
    if minDays = "" set minDays = ##class(DecisionClock.Config).FefoMinDays()
    set sql = "SELECT uid, siteLocationId, quantity, quantityUom, expirationDate, lotNumber, status, quantityReserved FROM SC_Data.ProductInventory WHERE productId = ?"
    set statement = ##class(%SQL.Statement).%New(1)
    if locationId '= "" {
        $$$ThrowOnError(statement.%Prepare(sql_" AND siteLocationId = ?"))
        set rs = statement.%Execute(itemId, locationId)
    } else {
        $$$ThrowOnError(statement.%Prepare(sql))
        set rs = statement.%Execute(itemId)
    }
    set lots = []
    while rs.%Next() {
        set lot = {"uid": (rs.uid), "siteLocationId": (rs.siteLocationId), "quantityUom": (rs.quantityUom), "expirationDate": (rs.expirationDate), "lotNumber": (rs.lotNumber), "status": (rs.status)}
        do lot.%Set("quantity", +rs.quantity, "number")
        if rs.quantityReserved '= "" do lot.%Set("quantityReserved", +rs.quantityReserved, "number")
        do lots.%Push(lot)
    }
    set request = {"lots": (lots), "shipDate": (shipDate)}
    do request.%Set("quantity", +quantity, "number")
    do request.%Set("minDays", +minDays, "number")
    set result = {}.%FromJSON(##class(DecisionClock.Py).CallJson("fefo", "plan_json", request.%ToJSON()))

    set response = {"itemId": (itemId), "itemName": (##class(DecisionClock.Orders).NameOf("Product", itemId)), "shipDate": (shipDate), "asOf": (##class(DecisionClock.Config).AsOf())}
    do response.%Set("minShelfLifeDays", +minDays, "number")
    set response.policy = "A lot can ship only if it expires more than "_minDays_" days after the ship date."
    if locationId '= "" set response.locationId = locationId
    set it = result.%GetIterator()
    while it.%GetNext(.key, .value, .type) {
        if (type = "object") || (type = "array") {
            do response.%Set(key, value)
        } else {
            do response.%Set(key, value, type)
        }
    }
    return response
}

/// Every item that has lots in inventory, with its name and number of lots, by item id.
ClassMethod Items() As %DynamicArray
{
    set items = []
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT %EXACT(productId) AS itemId, COUNT(*) AS lots FROM SC_Data.ProductInventory GROUP BY %EXACT(productId) ORDER BY 1")
    while rs.%Next() {
        set item = {"itemId": (rs.itemId), "name": (##class(DecisionClock.Orders).NameOf("Product", rs.itemId))}
        do item.%Set("lots", +rs.lots, "number")
        do items.%Push(item)
    }
    return items
}

ClassMethod ItemExists(itemId As %String) As %Boolean
{
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT COUNT(*) AS n FROM SC_Data.Product WHERE uid = ?", itemId)
    do rs.%Next()
    return rs.n > 0
}

}
