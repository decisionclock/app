/// Hourly outdoor humidity at the warehouse, observed and forecast.
/// Compiled after DecisionClock.Humidity.Model has created the SC.Data.HumidityReading object.
Class DecisionClock.Cube.Humidity Extends %DeepSee.CubeDefinition [ DependsOn = SC.Data.HumidityReading, ProcedureBlock ]
{

Parameter DOMAIN = "DecisionClock";

XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube xmlns="http://www.intersystems.com/deepsee" name="DecisionClockHumidity" displayName="Warehouse humidity" description="Hourly outdoor humidity and temperature at the warehouse from the weather feed" sourceClass="SC.Data.HumidityReading" countMeasureName="%COUNT" defaultListing="Readings">
  <dimension name="location" displayName="Location" hasAll="false">
    <hierarchy name="H1">
      <level name="locationId" displayName="Location" sourceProperty="locationId" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="kind" displayName="Observed or forecast" hasAll="false">
    <hierarchy name="H1">
      <level name="kind" displayName="Observed or forecast" sourceProperty="kind" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="level" displayName="Humidity level" hasAll="false">
    <hierarchy name="H1">
      <level name="level" displayName="Humidity level" sourceExpression="$select(%source.dataQuality&apos;=&quot;ok&quot;:&quot;Invalid&quot;,%source.breach:&quot;AboveThreshold&quot;,1:&quot;Normal&quot;)"/>
    </hierarchy>
  </dimension>
  <dimension name="priority" displayName="Priority" hasAll="false">
    <hierarchy name="H1">
      <level name="priority" displayName="Priority" sourceProperty="priority" nullReplacement="none"/>
    </hierarchy>
  </dimension>
  <dimension name="source" displayName="Source" hasAll="false">
    <hierarchy name="H1">
      <level name="source" displayName="Source" sourceProperty="source" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="observedAt" displayName="Time" type="time" sourceProperty="observedAt" hasAll="false">
    <hierarchy name="H1">
      <level name="day" displayName="Day" timeFunction="DayMonthYear"/>
      <level name="hour" displayName="Hour" timeFunction="HourNumber"/>
    </hierarchy>
  </dimension>
  <dimension name="hour" displayName="Hour" hasAll="false">
    <hierarchy name="H1">
      <level name="hour" displayName="Hour (UTC)" sourceExpression="$extract(%source.observedAt, 6, 13)_&quot;h&quot;" sort="asc"/>
    </hierarchy>
  </dimension>
  <dimension name="sixHours" displayName="Six-hour block" hasAll="false">
    <hierarchy name="H1">
      <level name="sixHours" displayName="From (UTC)" sourceExpression="$extract(%source.observedAt, 6, 10)_&quot; &quot;_$translate($justify($extract(%source.observedAt, 12, 13) \ 6 * 6, 2), &quot; &quot;, &quot;0&quot;)_&quot;h&quot;" sort="asc"/>
    </hierarchy>
  </dimension>
  <measure name="maxHumidity" displayName="Highest outdoor humidity, %" sourceProperty="humidity" aggregate="MAX" type="number" scale="1"/>
  <measure name="avgHumidity" displayName="Average outdoor humidity, %" sourceProperty="humidity" aggregate="AVG" type="number" scale="1"/>
  <measure name="maxEquivalentHumidity" displayName="Highest warehouse-equivalent humidity, %" sourceProperty="equivalentHumidity" aggregate="MAX" type="number" scale="1"/>
  <measure name="avgTemperature" displayName="Average outdoor temperature, C" sourceProperty="temperature" aggregate="AVG" type="number" scale="1"/>
  <listing name="Readings" displayName="Readings" fieldList="uid,locationId,observedAt,kind,humidity,temperature,dewPoint,equivalentHumidity,priority,source" orderBy="observedAt"/>
</cube>
}

}
