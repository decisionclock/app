/// Humidity episodes: continuous periods above the threshold. The issue KPI is defined on this cube.
/// Compiled after DecisionClock.Humidity.Model has created the SC.Data.HumidityEpisode object.
Class DecisionClock.Cube.HumidityEpisode Extends %DeepSee.CubeDefinition [ DependsOn = SC.Data.HumidityEpisode, ProcedureBlock ]
{

Parameter DOMAIN = "DecisionClock";

XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube xmlns="http://www.intersystems.com/deepsee" name="DecisionClockHumidityEpisode" displayName="Humidity episodes" description="Continuous periods of outdoor humidity above the threshold at the warehouse" sourceClass="SC.Data.HumidityEpisode" countMeasureName="%COUNT" defaultListing="Episodes">
  <dimension name="location" displayName="Location" hasAll="false">
    <hierarchy name="H1">
      <level name="locationId" displayName="Location" sourceProperty="locationId" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="status" displayName="Status" hasAll="false">
    <hierarchy name="H1">
      <level name="status" displayName="Status" sourceProperty="status" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="priority" displayName="Priority" hasAll="false">
    <hierarchy name="H1">
      <level name="priority" displayName="Priority" sourceProperty="priority" nullReplacement="none"/>
    </hierarchy>
  </dimension>
  <measure name="hours" displayName="Hours above threshold" sourceProperty="readingCount" aggregate="SUM" type="integer"/>
  <measure name="peakHumidity" displayName="Peak outdoor humidity, %" sourceProperty="peakHumidity" aggregate="MAX" type="number" scale="1"/>
  <measure name="peakEquivalentHumidity" displayName="Peak warehouse-equivalent humidity, %" sourceProperty="peakEquivalentHumidity" aggregate="MAX" type="number" scale="1"/>
  <listing name="Episodes" displayName="Episodes" fieldList="uid,locationId,startedAt,lastSeenAt,endedAt,status,priority,readingCount,peakHumidity,peakEquivalentHumidity" orderBy="startedAt"/>
</cube>
}

}
