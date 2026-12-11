/// Custom SCO data objects for humidity monitoring, created through SCO's own Data Model API
/// (the class behind /api/{namespace}/scmodel/v1/objects). SCO generates the SC.Data classes,
/// the SQL tables and the Data API paths /humidityreadings and /humidityepisodes.
Class DecisionClock.Humidity.Model
{

ClassMethod Install() As %Status
{
    set definitions = ..Definitions()
    set it = definitions.%GetIterator()
    while it.%GetNext(.key, .definition) {
        if ##class(%Dictionary.CompiledClass).%ExistsId("SC.Data."_definition.objectName) {
            write "Custom object ", definition.objectName, ": already exists", !
            continue
        }
        // SCO's API class reports through %response, which exists only inside a web request.
        if '$isobject($get(%response)) new %response set %response = ##class(%CSP.Response).%New()
        try {
            set answer = ##class(scmodelAPI.impl).CreateCustomObject(definition)
        } catch ex {
            return $$$ERROR($$$GeneralError, "Custom object "_definition.objectName_": "_ex.DisplayString())
        }
        if '##class(%Dictionary.CompiledClass).%ExistsId("SC.Data."_definition.objectName) {
            return $$$ERROR($$$GeneralError, "Custom object "_definition.objectName_" was not created: "_$select($isobject(answer): answer.%ToJSON(), 1: answer))
        }
        write "Custom object ", definition.objectName, ": created", !
    }
    return $$$OK
}

ClassMethod Definitions() As %DynamicArray
{
    return [
        {
            "objectName": "HumidityReading",
            "description": "Hourly outdoor humidity and temperature at a warehouse from the weather feed",
            "attributes": [
                {"name": "locationId", "dataType": "String", "maxLength": 256, "required": false, "description": "warehouse location"},
                {"name": "source", "dataType": "String", "maxLength": 128, "required": false, "description": "weather data source"},
                {"name": "observedAt", "dataType": "DateTime", "required": false, "description": "hour the value applies to in UTC"},
                {"name": "kind", "dataType": "String", "maxLength": 32, "required": false, "description": "observed or forecast"},
                {"name": "humidity", "dataType": "Numeric", "required": false, "description": "outdoor relative humidity in percent"},
                {"name": "temperature", "dataType": "Numeric", "required": false, "description": "outdoor temperature in degrees C"},
                {"name": "dewPoint", "dataType": "Numeric", "required": false, "description": "dew point in degrees C"},
                {"name": "equivalentHumidity", "dataType": "Numeric", "required": false, "description": "estimated relative humidity of the same air at warehouse temperature"},
                {"name": "breach", "dataType": "Boolean", "required": false, "description": "humidity is above the threshold"},
                {"name": "priority", "dataType": "String", "maxLength": 32, "required": false, "description": "low normal or high"},
                {"name": "dataQuality", "dataType": "String", "maxLength": 32, "required": false, "description": "ok or invalid"}
            ]
        },
        {
            "objectName": "HumidityEpisode",
            "description": "A continuous period of outdoor humidity above the threshold at a warehouse",
            "attributes": [
                {"name": "locationId", "dataType": "String", "maxLength": 256, "required": false, "description": "warehouse location"},
                {"name": "source", "dataType": "String", "maxLength": 128, "required": false, "description": "weather data source"},
                {"name": "startedAt", "dataType": "DateTime", "required": false, "description": "first hour above the threshold in UTC"},
                {"name": "lastSeenAt", "dataType": "DateTime", "required": false, "description": "latest hour above the threshold in UTC"},
                {"name": "endedAt", "dataType": "DateTime", "required": false, "description": "first hour back at or below the threshold in UTC"},
                {"name": "status", "dataType": "String", "maxLength": 32, "required": false, "description": "Active or Ended"},
                {"name": "priority", "dataType": "String", "maxLength": 32, "required": false, "description": "low normal or high"},
                {"name": "readingCount", "dataType": "Integer", "required": false, "description": "hours above the threshold"},
                {"name": "peakHumidity", "dataType": "Numeric", "required": false, "description": "highest outdoor relative humidity in percent"},
                {"name": "peakEquivalentHumidity", "dataType": "Numeric", "required": false, "description": "highest estimated humidity at warehouse temperature in percent"}
            ]
        },
        {
            "objectName": "PipelineRun",
            "description": "One run of an integration pipeline with its outcome",
            "attributes": [
                {"name": "pipeline", "dataType": "String", "maxLength": 64, "required": false, "description": "pipeline name"},
                {"name": "startedAt", "dataType": "DateTime", "required": false, "description": "when the run finished in UTC"},
                {"name": "outcome", "dataType": "String", "maxLength": 32, "required": false, "description": "Success or Failed"},
                {"name": "records", "dataType": "Integer", "required": false, "description": "records written by the run"},
                {"name": "error", "dataType": "String", "maxLength": 512, "required": false, "description": "error text of a failed run"}
            ]
        },
        {
            "objectName": "StorageZone",
            "description": "A storage zone inside a warehouse from the synthetic zone humidity dataset",
            "attributes": [
                {"name": "locationId", "dataType": "String", "maxLength": 256, "required": false, "description": "warehouse location"},
                {"name": "name", "dataType": "String", "maxLength": 128, "required": false, "description": "zone name"},
                {"name": "kind", "dataType": "String", "maxLength": 32, "required": false, "description": "dock ambient or cool"},
                {"name": "temperatureSetpoint", "dataType": "Numeric", "required": false, "description": "temperature the zone is held at in degrees C"},
                {"name": "source", "dataType": "String", "maxLength": 128, "required": false, "description": "data source"}
            ]
        },
        {
            "objectName": "ZoneHumidityReading",
            "description": "Hourly humidity and temperature in a storage zone from the synthetic zone humidity dataset",
            "attributes": [
                {"name": "zoneId", "dataType": "String", "maxLength": 64, "required": false, "description": "storage zone"},
                {"name": "observedAt", "dataType": "DateTime", "required": false, "description": "hour the value applies to in UTC"},
                {"name": "humidity", "dataType": "Numeric", "required": false, "description": "relative humidity in the zone in percent"},
                {"name": "temperature", "dataType": "Numeric", "required": false, "description": "air temperature in the zone in degrees C"},
                {"name": "source", "dataType": "String", "maxLength": 128, "required": false, "description": "data source"}
            ]
        },
        {
            "objectName": "StorageZoneItem",
            "description": "Which storage zone an item is kept in from the synthetic zone humidity dataset",
            "attributes": [
                {"name": "itemId", "dataType": "String", "maxLength": 256, "required": false, "description": "product kept in the zone"},
                {"name": "zoneId", "dataType": "String", "maxLength": 64, "required": false, "description": "storage zone"},
                {"name": "source", "dataType": "String", "maxLength": 128, "required": false, "description": "data source"}
            ]
        }
    ]
}

}
