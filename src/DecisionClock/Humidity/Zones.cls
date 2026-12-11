/// Humidity by storage zone, from the synthetic zone humidity dataset
/// (data/synthetic/zone-humidity). The dataset is loaded into three custom SCO objects:
/// SC_Data.StorageZone, SC_Data.ZoneHumidityReading and SC_Data.StorageZoneItem.
/// The assessment is python/decisionclock/zones.py.
Class DecisionClock.Humidity.Zones
{

/// Loads the dataset files into SCO. Safe to repeat: rows are replaced by uid.
ClassMethod Load(dir As %String) As %Status
{
    try {
        set data = {}.%FromJSON(##class(DecisionClock.Py).CallJson("zones", "read_dataset_json", {"directory": (dir)}.%ToJSON()))
        set it = data.zones.%GetIterator()
        while it.%GetNext(.i, .z) {
            do ..Run("INSERT OR UPDATE INTO SC_Data.StorageZone (uid, locationId, name, kind, temperatureSetpoint, source) VALUES (?, ?, ?, ?, ?, ?)", z.zoneId, z.locationId, z.name, z.kind, z.temperatureSetpoint, z.source)
        }
        set it = data.readings.%GetIterator()
        while it.%GetNext(.i, .r) {
            set uid = "ZH|"_r.zoneId_"|"_$translate(r.observedAt, "-:")
            do ..Run("INSERT OR UPDATE INTO SC_Data.ZoneHumidityReading (uid, zoneId, observedAt, humidity, temperature, source) VALUES (?, ?, ?, ?, ?, ?)", uid, r.zoneId, $translate(r.observedAt, "T", " ")_":00", r.humidity, r.temperature, r.source)
        }
        set it = data.itemZones.%GetIterator()
        while it.%GetNext(.i, .link) {
            do ..Run("INSERT OR UPDATE INTO SC_Data.StorageZoneItem (uid, itemId, zoneId, source) VALUES (?, ?, ?, ?)", "ZI|"_link.itemId, link.itemId, link.zoneId, link.source)
        }
        set ^DecisionClock.Dataset("zoneHumidity") = {"name": (data.meta.name), "version": (data.meta.version), "seed": (data.meta.seed)}.%ToJSON()
        write "Zone humidity dataset: ", data.zones.%Size(), " zones, ", data.readings.%Size(), " readings, ", data.itemZones.%Size(), " item links (seed ", data.meta.seed, ")", !
    } catch ex {
        return ex.AsStatus()
    }
    return $$$OK
}

ClassMethod Run(sql As %String, args...)
{
    set rs = ##class(%SQL.Statement).%ExecDirect(, sql, args...)
    if rs.%SQLCODE < 0 throw ##class(%Exception.SQL).CreateFromSQLCODE(rs.%SQLCODE, rs.%Message)
}

/// Zones with their latest reading, status and the lots to inspect, worst first.
ClassMethod State() As %DynamicObject
{
    set warehouse = ##class(DecisionClock.Config).WarehouseId()
    set rows = "DecisionClock.Twin.Source"
    set request = {
        "now": (##class(DecisionClock.Config).AsOfTime()),
        "threshold": (##class(DecisionClock.Config).HumidityThreshold()),
        "minDays": (##class(DecisionClock.Config).FefoMinDays())
    }
    set request.zones = $classmethod(rows, "Rows", "SELECT uid AS zoneId, name, kind FROM SC_Data.StorageZone WHERE locationId = ?", "", warehouse)
    set request.readings = $classmethod(rows, "Rows", "SELECT r.zoneId, r.observedAt, r.humidity, r.temperature FROM SC_Data.ZoneHumidityReading r JOIN SC_Data.StorageZone z ON z.uid = r.zoneId WHERE z.locationId = ?", "humidity,temperature", warehouse)
    set request.itemZones = $classmethod(rows, "Rows", "SELECT itemId, zoneId FROM SC_Data.StorageZoneItem")
    set request.lots = $classmethod(rows, "Rows", "SELECT uid AS id, productId AS item, quantity, expirationDate AS expiry FROM SC_Data.ProductInventory WHERE siteLocationId = ?", "quantity", warehouse)
    set body = {
        "asOf": (##class(DecisionClock.Config).AsOf()),
        "locationId": (warehouse),
        "threshold": (request.threshold),
        "synthetic": true,
        "source": "synthetic_zone_sensor",
        "note": "Zone readings and the item-to-zone assignment come from this project's synthetic dataset, not from the contest data. Lots are listed for inspection, never written off."
    }
    set body.dataset = {}.%FromJSON($get(^DecisionClock.Dataset("zoneHumidity"), "{}"))
    set body.zones = [].%FromJSON(##class(DecisionClock.Py).CallJson("zones", "assess_json", request.%ToJSON()))
    return body
}

}
