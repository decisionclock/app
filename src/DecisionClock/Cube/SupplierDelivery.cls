/// Supplier delivery performance: one fact per supply shipment, judged against the
/// supplier's committed arrival date as of the snapshot date (see DecisionClock.Delivery).
///
/// SCO's built-in SupplyShipmentCube treats "on time" as within 8 hours of the committed
/// time and counts early arrivals separately, and it measures open shipments against the
/// system clock. This cube counts early arrivals as on time and uses the snapshot date.
Class DecisionClock.Cube.SupplierDelivery Extends %DeepSee.CubeDefinition [ DependsOn = (SC.Data.SupplyShipment, DecisionClock.Delivery, DecisionClock.Config), ProcedureBlock ]
{

Parameter DOMAIN = "DecisionClock";

XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube xmlns="http://www.intersystems.com/deepsee" name="DecisionClockSupplierDelivery" displayName="Supplier delivery performance" description="Supply shipments judged against the committed arrival date, as of the snapshot date" sourceClass="SC.Data.SupplyShipment" countMeasureName="%COUNT" defaultListing="Shipments">
  <dimension name="supplier" displayName="Supplier" hasAll="false">
    <hierarchy name="H1">
      <level name="name" displayName="Supplier" sourceExpression="##class(SC.Core.Util.CubeUtil).getSupplierName(%source.supplierId)" nullReplacement="Unknown"/>
      <level name="supplierId" displayName="Supplier ID" sourceProperty="supplierId" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="outcome" displayName="Delivery outcome" hasAll="false">
    <hierarchy name="H1">
      <level name="outcome" displayName="Delivery outcome" sourceExpression="##class(DecisionClock.Delivery).Outcome(%source.committedTimeOfArrival, %source.actualTimeOfArrival, %source.status)"/>
    </hierarchy>
  </dimension>
  <dimension name="completion" displayName="Completion" hasAll="false">
    <hierarchy name="H1">
      <level name="completion" displayName="Completion" sourceExpression="##class(DecisionClock.Delivery).Completion(##class(DecisionClock.Delivery).Outcome(%source.committedTimeOfArrival, %source.actualTimeOfArrival, %source.status))"/>
    </hierarchy>
  </dimension>
  <dimension name="committedDate" displayName="Committed arrival date" type="time" sourceProperty="committedTimeOfArrival" hasAll="false">
    <hierarchy name="H1">
      <level name="month" displayName="Month" timeFunction="MonthYear"/>
      <level name="week" displayName="Week" timeFunction="WeekYear"/>
      <level name="day" displayName="Day" timeFunction="DayMonthYear"/>
    </hierarchy>
  </dimension>
  <measure name="onTimeRate" displayName="On-time rate, %" sourceExpression="$case(##class(DecisionClock.Delivery).Outcome(%source.committedTimeOfArrival, %source.actualTimeOfArrival, %source.status), &quot;OnTime&quot;:100, &quot;Late&quot;:0, :&quot;&quot;)" aggregate="AVG" type="number" scale="1"/>
  <measure name="avgDelayDays" displayName="Average delay, days" sourceExpression="##class(DecisionClock.Delivery).DelayDays(%source.committedTimeOfArrival, %source.actualTimeOfArrival, %source.status)" aggregate="AVG" type="number" scale="1"/>
  <measure name="maxDelayDays" displayName="Longest delay, days" sourceExpression="##class(DecisionClock.Delivery).DelayDays(%source.committedTimeOfArrival, %source.actualTimeOfArrival, %source.status)" aggregate="MAX" type="number"/>
  <listing name="Shipments" displayName="Shipments" fieldList="uid,supplierId,status,committedTimeOfArrival,actualTimeOfArrival,estimatedTimeOfArrival" orderBy="committedTimeOfArrival"/>
</cube>
}

}
