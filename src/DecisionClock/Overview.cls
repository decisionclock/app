/// Figures for the /suppliers and /overview routes.
/// They are computed from the SCO tables with the same rule classes the cubes use
/// (DecisionClock.Delivery, .ShelfLife, .Orders), so they agree with the native KPIs;
/// the smoke tests check that agreement.
Class DecisionClock.Overview
{

/// One object per supplier, worst on-time rate first.
ClassMethod Suppliers() As %DynamicArray
{
    set asOf = ##class(DecisionClock.Config).AsOf()
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT uid, supplierId, status, committedTimeOfArrival, actualTimeOfArrival, estimatedTimeOfArrival FROM SC_Data.SupplyShipment")
    while rs.%Next() {
        set id = rs.supplierId
        if id = "" set id = "Unknown"
        set outcome = ##class(DecisionClock.Delivery).Outcome(rs.committedTimeOfArrival, rs.actualTimeOfArrival, rs.status, asOf)
        set count(id, outcome) = $get(count(id, outcome)) + 1
        set delay = ##class(DecisionClock.Delivery).DelayDays(rs.committedTimeOfArrival, rs.actualTimeOfArrival, rs.status, asOf)
        if outcome = "Late" {
            set lateDays(id) = $get(lateDays(id)) + delay
            if delay > $get(maxLate(id), 0) set maxLate(id) = delay
        }
        if outcome = "OverdueOpen" {
            set overdue(id, -delay, rs.uid) = $listbuild($extract(rs.committedTimeOfArrival, 1, 10), $extract(rs.estimatedTimeOfArrival, 1, 10))
        }
    }
    set id = ""
    for {
        set id = $order(count(id))
        quit:id=""
        set onTime = +$get(count(id, "OnTime")), late = +$get(count(id, "Late"))
        set item = {"supplierId": (id), "name": (##class(DecisionClock.Orders).NameOf("Supplier", id))}
        do ..Num(item, "completedShipments", onTime + late)
        do ..Num(item, "onTime", onTime)
        do ..Num(item, "late", late)
        do ..Rate(item, "onTimeRate", onTime, onTime + late)
        do ..Num(item, "averageDaysLate", $select(late: $fnumber(lateDays(id) / late, "", 1), 1: ""))
        do ..Num(item, "longestDaysLate", $get(maxLate(id)))
        do ..Num(item, "openNotDue", +$get(count(id, "OpenNotDue")))
        do ..Num(item, "overdueOpen", +$get(count(id, "OverdueOpen")))
        set list = []
        set (days, uid) = ""
        for {
            set days = $order(overdue(id, days))
            quit:days=""
            for {
                set uid = $order(overdue(id, days, uid), 1, dates)
                quit:uid=""
                set shipment = {"shipmentId": (uid), "committedArrival": ($list(dates, 1))}
                if $list(dates, 2) = "" { do shipment.%Set("estimatedArrival", "", "null") } else { set shipment.estimatedArrival = $list(dates, 2) }
                do ..Num(shipment, "daysOverdue", -days)
                do list.%Push(shipment)
            }
        }
        set item.overdueShipments = list
        // Sort key: suppliers without completed shipments last, then lowest on-time rate first.
        set rate = $select(onTime + late: onTime / (onTime + late), 1: 2)
        set sorted(rate, id) = item
    }
    set result = []
    set (rate, id) = ""
    for {
        set rate = $order(sorted(rate))
        quit:rate=""
        for {
            set id = $order(sorted(rate, id), 1, item)
            quit:id=""
            do result.%Push(item)
        }
    }
    return result
}

ClassMethod Get() As %DynamicObject
{
    set asOf = ##class(DecisionClock.Config).AsOf()
    set overview = {"asOf": (asOf), "generatedAt": ($zdatetime($ztimestamp, 3, 1)_"Z")}

    // Suppliers
    set suppliers = ..Suppliers()
    set (onTime, completed, overdue) = 0
    set worst = ""
    set it = suppliers.%GetIterator()
    while it.%GetNext(.i, .s) {
        set onTime = onTime + s.onTime, completed = completed + s.completedShipments, overdue = overdue + s.overdueOpen
        if (worst = "") && (s.completedShipments > 0) set worst = s
    }
    set block = {"definition": "A supply shipment is on time when it arrived on or before the committed arrival date. Open shipments are not in the denominator."}
    do ..Num(block, "suppliers", suppliers.%Size())
    do ..Num(block, "completedShipments", completed)
    do ..Num(block, "onTime", onTime)
    do ..Rate(block, "onTimeRate", onTime, completed)
    do ..Num(block, "overdueOpenShipments", overdue)
    if $isobject(worst) {
        set block.lowestOnTime = {"supplierId": (worst.supplierId), "name": (worst.name)}
        do ..Num(block.lowestOnTime, "onTimeRate", worst.onTimeRate)
    }
    set block.kpis = ["SupplierOnTimeDelivery", "SupplierOverdueShipments"]
    set overview.suppliers = block

    // Stock
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT productId, quantity, expirationDate FROM SC_Data.ProductInventory")
    set (totalUnits, totalLots) = 0
    while rs.%Next() {
        set status = ##class(DecisionClock.ShelfLife).Status(rs.expirationDate, asOf)
        set units(status) = $get(units(status)) + rs.quantity
        set lots(status) = $get(lots(status)) + 1
        set totalUnits = totalUnits + rs.quantity, totalLots = totalLots + 1
        if status = "ExpiringSoon" set soon(rs.productId) = $get(soon(rs.productId)) + rs.quantity
    }
    set block = {"definition": ("Expired: expiration date on or before the snapshot date. Expiring soon: not expired, but within "_##class(DecisionClock.Config).FefoMinDays()_" days, so it cannot ship. Shares are of on-hand units.")}
    do ..Num(block, "minShelfLifeDays", ##class(DecisionClock.Config).FefoMinDays())
    do ..Num(block, "units", totalUnits)
    do ..Num(block, "lots", totalLots)
    for status = "Expired", "ExpiringSoon", "Shippable", "Unknown" {
        if (status = "Unknown") && '$data(units(status)) continue
        set part = {}
        do ..Num(part, "units", +$get(units(status)))
        do ..Num(part, "lots", +$get(lots(status)))
        do ..Rate(part, "shareOfUnits", +$get(units(status)), totalUnits)
        do block.%Set($zconvert($extract(status), "L")_$extract(status, 2, *), part)
    }
    set productId = ""
    for {
        set productId = $order(soon(productId), 1, quantity)
        quit:productId=""
        set bySize(-quantity, productId) = ""
    }
    set top = []
    set (size, productId) = ""
    for {
        set size = $order(bySize(size))
        quit:(size="")||(top.%Size()>=5)
        for {
            set productId = $order(bySize(size, productId))
            quit:(productId="")||(top.%Size()>=5)
            set entry = {"itemId": (productId), "name": (##class(DecisionClock.Orders).NameOf("Product", productId))}
            do ..Num(entry, "units", -size)
            do top.%Push(entry)
        }
    }
    set block.largestExpiringSoon = top
    set block.kpis = ["StockExpiringSoon", "StockExpired"]
    set overview.stock = block

    // Sales orders
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT orderStatus, committedShipDate, committedDeliveryDate, orderValue FROM SC_Data.SalesOrder")
    set totalOrders = 0
    while rs.%Next() {
        set outcome = ##class(DecisionClock.Orders).Outcome(rs.orderStatus, rs.committedShipDate, rs.committedDeliveryDate, asOf)
        set orders(outcome) = $get(orders(outcome)) + 1
        set value(outcome) = $get(value(outcome)) + rs.orderValue
        set totalOrders = totalOrders + 1
    }
    set block = {"definition": "Late to ship: not fully shipped and the committed ship date has passed. Late in transit: fully shipped, not closed, and the committed delivery date has passed. Each order is counted once."}
    do ..Num(block, "orders", totalOrders)
    set open = totalOrders - $get(orders("Closed")) - $get(orders("Cancelled"))
    do ..Num(block, "openOrders", open)
    do ..Num(block, "late", $get(orders("LateToShip")) + $get(orders("LateInTransit")))
    do ..Rate(block, "lateShareOfOpenOrders", $get(orders("LateToShip")) + $get(orders("LateInTransit")), open)
    do ..Num(block, "lateValue", $get(value("LateToShip")) + $get(value("LateInTransit")))
    set block.currency = "USD"
    set states = {}
    set outcome = ""
    for {
        set outcome = $order(orders(outcome), 1, n)
        quit:outcome=""
        set part = {}
        do ..Num(part, "orders", n)
        do ..Num(part, "value", value(outcome))
        do states.%Set($zconvert($extract(outcome), "L")_$extract(outcome, 2, *), part)
    }
    set block.byState = states
    set block.kpis = ["LateSalesOrders", "SalesValueByProduct"]
    set overview.salesOrders = block

    // Humidity
    set humidity = ##class(DecisionClock.Humidity.State).Get()
    set block = {"feedStatus": (humidity.feed.status), "source": (humidity.feed.source), "locationId": (humidity.locationId)}
    do ..Num(block, "threshold", humidity.threshold)
    if humidity.%GetTypeOf("latest") = "object" {
        set block.observedAt = humidity.latest.observedAt
        do ..Num(block, "outdoorHumidity", humidity.latest.humidity)
        do ..Num(block, "warehouseEquivalentHumidity", humidity.latest.equivalentHumidity)
        do block.%Set("aboveThreshold", humidity.latest.breach, "boolean")
    }
    do ..Num(block, "forecastHoursAboveThreshold", humidity.forecastHoursAboveThreshold)
    set active = []
    set it = humidity.episodes.%GetIterator()
    while it.%GetNext(.i, .episode) {
        if episode.status = "Active" do active.%Push(episode)
    }
    set block.activeEpisodes = active
    set block.kpis = ["WarehouseHumidityAlert", "WarehouseHumidityPeak", "WarehouseHumidHours"]
    set overview.humidity = block

    // Open SCO issues
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT COUNT(*) AS n FROM SC_Data.Issue WHERE status <> 'closed'")
    do rs.%Next()
    set overview.issues = {}
    do ..Num(overview.issues, "open", rs.n)

    set overview.links = {
        "dashboard": ($system.CSP.GetDefaultApp($namespace)_"/_DeepSee.UserPortal.DashboardViewer.zen?DASHBOARD=DecisionClock/Warehouse.dashboard"),
        "kpiValues": ("/api/"_$namespace_"/scbi/v1/kpi/values/{kpiName}"),
        "suppliers": "/decisionclock/api/suppliers",
        "humidity": "/decisionclock/api/humidity",
        "nextLot": "/decisionclock/api/items/{itemId}/next-lot"
    }
    return overview
}

/// Sets a JSON number, or null when the value is empty.
ClassMethod Num(target As %DynamicObject, key As %String, value As %String)
{
    if value = "" {
        do target.%Set(key, "", "null")
    } else {
        do target.%Set(key, +value, "number")
    }
}

/// Sets a percentage with one decimal, or null when there is nothing to divide by.
ClassMethod Rate(target As %DynamicObject, key As %String, part As %Numeric, whole As %Numeric)
{
    do ..Num(target, key, $select(whole > 0: $fnumber(100 * part / whole, "", 1), 1: ""))
}

}
