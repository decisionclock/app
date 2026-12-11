/// Runs of integration pipelines by outcome and day (Community Idea DPI-I-772).
/// Compiled after DecisionClock.Humidity.Model has created the SC.Data.PipelineRun object.
Class DecisionClock.Cube.PipelineRun Extends %DeepSee.CubeDefinition [ DependsOn = SC.Data.PipelineRun, ProcedureBlock ]
{

Parameter DOMAIN = "DecisionClock";

XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube xmlns="http://www.intersystems.com/deepsee" name="DecisionClockPipelineRun" displayName="Integration pipeline runs" description="Runs of integration pipelines with their outcome" sourceClass="SC.Data.PipelineRun" countMeasureName="%COUNT" defaultListing="Runs">
  <dimension name="pipeline" displayName="Pipeline" hasAll="false">
    <hierarchy name="H1">
      <level name="pipeline" displayName="Pipeline" sourceProperty="pipeline" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="outcome" displayName="Outcome" hasAll="false">
    <hierarchy name="H1">
      <level name="outcome" displayName="Outcome" sourceProperty="outcome" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="startedAt" displayName="Day" hasAll="false" type="time" sourceProperty="startedAt">
    <hierarchy name="H1">
      <level name="day" displayName="Day" timeFunction="DayMonthYear"/>
    </hierarchy>
  </dimension>
  <measure name="records" displayName="Records written" sourceProperty="records" aggregate="SUM" type="integer"/>
  <listing name="Runs" displayName="Runs" fieldList="uid,pipeline,startedAt,outcome,records,error" orderBy="startedAt DESC"/>
</cube>
}

}
