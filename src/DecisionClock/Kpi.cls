/// Native SCO Business KPI definitions owned by DecisionClock.
/// They are created through SCO's own KPI API class, the same one behind
/// /api/{namespace}/scbi/v1/kpi/definitions, so they appear wherever SCO lists KPIs.
Class DecisionClock.Kpi
{

/// Creates or replaces every DecisionClock KPI definition.
ClassMethod Install() As %Status
{
    set definitions = ..Definitions()
    set it = definitions.%GetIterator()
    while it.%GetNext(.key, .definition) {
        set sc = ..Replace(definition)
        if $$$ISERR(sc) return sc
        write "KPI ", definition.name, ": installed", !
    }
    return $$$OK
}

ClassMethod Definitions() As %DynamicArray
{
    set cube = "DecisionClockSupplierDelivery"
    set bySupplier = [{"name": "supplier", "label": "Supplier", "cubeDimension": "[supplier].[H1].[name]"}]
    return [
        {
            "name": "SupplierOnTimeDelivery",
            "label": "Supplier on-time delivery",
            "description": "Share of completed supply shipments that arrived on or before the committed date. Early arrivals count as on time. Open shipments are not in the denominator.",
            "type": "DeepSee", "baseObject": "SupplyShipment", "status": "Active",
            "watchingThreshold": 70, "warningThreshold": 55,
            "issueKpi": false, "defaultIssueSeverity": 3,
            "deepseeKpiSpec": {
                "namespace": ($namespace), "cube": (cube), "kpiMeasure": "%COUNT", "valueType": "percentage",
                "kpiConditions": ["[outcome].[H1].[outcome].&[OnTime]"],
                "baseConditions": ["[completion].[H1].[completion].&[Completed]"],
                "kpiDimensions": (bySupplier)
            }
        },
        {
            "name": "SupplierOverdueShipments",
            "label": "Overdue open supply shipments",
            "description": "Supply shipments not yet received whose committed arrival date is before the snapshot date.",
            "type": "DeepSee", "baseObject": "SupplyShipment", "status": "Active",
            "watchingThreshold": 1, "warningThreshold": 5,
            "issueKpi": false, "defaultIssueSeverity": 2,
            "deepseeKpiSpec": {
                "namespace": ($namespace), "cube": (cube), "kpiMeasure": "%COUNT", "valueType": "raw",
                "kpiConditions": ["[outcome].[H1].[outcome].&[OverdueOpen]"],
                "baseConditions": [],
                "kpiDimensions": (bySupplier)
            }
        },
        {
            "name": "StockExpiringSoon",
            "label": "Stock too close to expiry to ship",
            "description": "Share of on-hand units that are not expired but expire within the minimum shelf-life window. Denominator: all on-hand units.",
            "type": "DeepSee", "baseObject": "ProductInventory", "status": "Active",
            "watchingThreshold": 10, "warningThreshold": 25,
            "issueKpi": false, "defaultIssueSeverity": 3,
            "deepseeKpiSpec": {
                "namespace": ($namespace), "cube": "DecisionClockInventory", "kpiMeasure": "quantity", "valueType": "percentage",
                "kpiConditions": ["[shelfLife].[H1].[shelfLife].&[ExpiringSoon]"],
                "baseConditions": [],
                "kpiDimensions": [{"name": "item", "label": "Item", "cubeDimension": "[product].[H1].[name]"}]
            }
        },
        {
            "name": "StockExpired",
            "label": "Expired stock, units",
            "description": "On-hand units whose expiration date is on or before the snapshot date.",
            "type": "DeepSee", "baseObject": "ProductInventory", "status": "Active",
            "watchingThreshold": 1, "warningThreshold": 100,
            "issueKpi": false, "defaultIssueSeverity": 3,
            "deepseeKpiSpec": {
                "namespace": ($namespace), "cube": "DecisionClockInventory", "kpiMeasure": "quantity", "valueType": "raw",
                "kpiConditions": ["[shelfLife].[H1].[shelfLife].&[Expired]"],
                "baseConditions": [],
                "kpiDimensions": [{"name": "item", "label": "Item", "cubeDimension": "[product].[H1].[name]"}]
            }
        },
        {
            "name": "LateSalesOrders",
            "label": "Late sales orders",
            "description": "Orders not shipped by the committed ship date, or shipped and not closed by the committed delivery date.",
            "type": "DeepSee", "baseObject": "SalesOrder", "status": "Active",
            "watchingThreshold": 1, "warningThreshold": 50,
            "issueKpi": false, "defaultIssueSeverity": 2,
            "deepseeKpiSpec": {
                "namespace": ($namespace), "cube": "DecisionClockSalesOrder", "kpiMeasure": "%COUNT", "valueType": "raw",
                "kpiConditions": ["[lateness].[H1].[lateness].&[Late]"],
                "baseConditions": [],
                "kpiDimensions": [{"name": "state", "label": "Order state", "cubeDimension": "[outcome].[H1].[outcome]"}]
            }
        },
        {
            "name": "SalesValueByProduct",
            "label": "Sales order value by product",
            "description": "Sum of sales order line values in the order currency, all orders in the data.",
            "type": "DeepSee", "baseObject": "SalesOrderLine", "status": "Active",
            "watchingThreshold": 0, "warningThreshold": 0,
            "issueKpi": false, "defaultIssueSeverity": 3,
            "deepseeKpiSpec": {
                "namespace": ($namespace), "cube": "DecisionClockSalesOrderLine", "kpiMeasure": "revenue", "valueType": "raw",
                "kpiConditions": [],
                "baseConditions": [],
                "kpiDimensions": [{"name": "product", "label": "Product", "cubeDimension": "[product].[H1].[name]"}]
            }
        },
        {
            "name": "WarehouseHumidityAlert",
            "label": "Humidity above threshold at the warehouse",
            "description": "Active humidity episodes. SCO raises one issue per episode and closes it when the episode ends.",
            "type": "DeepSee", "baseObject": "HumidityEpisode", "status": "Active",
            "watchingThreshold": 0, "warningThreshold": 1,
            "issueKpi": true, "defaultIssueSeverity": 2,
            "deepseeKpiSpec": {
                "namespace": ($namespace), "cube": "DecisionClockHumidityEpisode", "kpiMeasure": "%COUNT", "valueType": "raw",
                "kpiConditions": ["[status].[H1].[status].&[Active]"],
                "baseConditions": [],
                "kpiDimensions": [{"name": "priority", "label": "Priority", "cubeDimension": "[priority].[H1].[priority]"}]
            }
        },
        {
            "name": "WarehouseHumidityPeak",
            "label": "Highest outdoor humidity at the warehouse, %",
            "description": "Highest hourly outdoor relative humidity in the weather feed window, observed and forecast.",
            "type": "DeepSee", "baseObject": "HumidityReading", "status": "Active",
            "watchingThreshold": 70, "warningThreshold": 75,
            "issueKpi": false, "defaultIssueSeverity": 3,
            "deepseeKpiSpec": {
                "namespace": ($namespace), "cube": "DecisionClockHumidity", "kpiMeasure": "maxHumidity", "valueType": "raw",
                "kpiConditions": [],
                "baseConditions": [],
                "kpiDimensions": [{"name": "kind", "label": "Observed or forecast", "cubeDimension": "[kind].[H1].[kind]"}]
            }
        },
        {
            "name": "PipelineFailedRuns",
            "label": "Failed integration pipeline runs",
            "description": "Runs of an integration pipeline, such as the weather feed, that ended in an error.",
            "type": "DeepSee", "baseObject": "PipelineRun", "status": "Active",
            "watchingThreshold": 1, "warningThreshold": 3,
            "issueKpi": false, "defaultIssueSeverity": 2,
            "deepseeKpiSpec": {
                "namespace": ($namespace), "cube": "DecisionClockPipelineRun", "kpiMeasure": "%COUNT", "valueType": "raw",
                "kpiConditions": ["[outcome].[H1].[outcome].&[Failed]"],
                "baseConditions": [],
                "kpiDimensions": [{"name": "pipeline", "label": "Pipeline", "cubeDimension": "[pipeline].[H1].[pipeline]"}]
            }
        },
        {
            "name": "PipelineSuccessRate",
            "label": "Integration pipeline success rate",
            "description": "Share of integration pipeline runs that finished without an error.",
            "type": "DeepSee", "baseObject": "PipelineRun", "status": "Active",
            "watchingThreshold": 95, "warningThreshold": 80,
            "issueKpi": false, "defaultIssueSeverity": 3,
            "deepseeKpiSpec": {
                "namespace": ($namespace), "cube": "DecisionClockPipelineRun", "kpiMeasure": "%COUNT", "valueType": "percentage",
                "kpiConditions": ["[outcome].[H1].[outcome].&[Success]"],
                "baseConditions": [],
                "kpiDimensions": [{"name": "pipeline", "label": "Pipeline", "cubeDimension": "[pipeline].[H1].[pipeline]"}]
            }
        },
        {
            "name": "WarehouseHumidHours",
            "label": "Hours above the humidity threshold",
            "description": "Number of hourly readings with outdoor relative humidity above the threshold.",
            "type": "DeepSee", "baseObject": "HumidityReading", "status": "Active",
            "watchingThreshold": 1, "warningThreshold": 12,
            "issueKpi": false, "defaultIssueSeverity": 3,
            "deepseeKpiSpec": {
                "namespace": ($namespace), "cube": "DecisionClockHumidity", "kpiMeasure": "%COUNT", "valueType": "raw",
                "kpiConditions": ["[level].[H1].[level].&[AboveThreshold]"],
                "baseConditions": [],
                "kpiDimensions": [{"name": "kind", "label": "Observed or forecast", "cubeDimension": "[kind].[H1].[kind]"}]
            }
        }
    ]
}

/// Deletes the definition if it exists, then creates it, so a rerun picks up changes.
ClassMethod Replace(definition As %DynamicObject) As %Status
{
    // SCO's KPI API class reports through %response, which exists only inside a web request.
    if '$isobject($get(%response)) new %response set %response = ##class(%CSP.Response).%New()
    try {
        if ..Exists(definition.name) do ##class(SC.Core.API.KPI.KpiApiImpl).DeleteKpiDefinition(definition.name)
        do ##class(SC.Core.API.KPI.KpiApiImpl).CreateKpiDefinition(definition)
    } catch ex {
        return $$$ERROR($$$GeneralError, "KPI "_definition.name_": "_ex.DisplayString())
    }
    if '..Exists(definition.name) return $$$ERROR($$$GeneralError, "KPI "_definition.name_" was not created")
    return $$$OK
}

ClassMethod Exists(name As %String) As %Boolean
{
    set rs = ##class(%SQL.Statement).%ExecDirect(, "SELECT COUNT(*) AS n FROM SC_Core_Analytics_KPI.KpiDefinition WHERE name = ?", name)
    do rs.%Next()
    return rs.n > 0
}

}
