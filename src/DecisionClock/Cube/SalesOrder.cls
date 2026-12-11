/// Sales orders against their committed ship and delivery dates on the snapshot date
/// Everything that depends on "today" is calculated from the snapshot date (DecisionClock.Config).
Class DecisionClock.Cube.SalesOrder Extends %DeepSee.CubeDefinition [ DependsOn = (SC.Data.SalesOrder, DecisionClock.Orders, DecisionClock.Config), ProcedureBlock ]
{

Parameter DOMAIN = "DecisionClock";

XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube xmlns="http://www.intersystems.com/deepsee" name="DecisionClockSalesOrder" displayName="Sales orders" description="Sales orders against their committed ship and delivery dates on the snapshot date" sourceClass="SC.Data.SalesOrder" countMeasureName="%COUNT" defaultListing="Details">
  <dimension name="outcome" displayName="Order state" hasAll="false">
    <hierarchy name="H1">
      <level name="outcome" displayName="Order state" sourceExpression="##class(DecisionClock.Orders).Outcome(%source.orderStatus, %source.committedShipDate, %source.committedDeliveryDate)" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="lateness" displayName="Late or on track" hasAll="false">
    <hierarchy name="H1">
      <level name="lateness" displayName="Late or on track" sourceExpression="##class(DecisionClock.Orders).Lateness(##class(DecisionClock.Orders).Outcome(%source.orderStatus, %source.committedShipDate, %source.committedDeliveryDate))" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="status" displayName="Order status" hasAll="false">
    <hierarchy name="H1">
      <level name="status" displayName="Order status" sourceProperty="orderStatus" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="customer" displayName="Customer" hasAll="false">
    <hierarchy name="H1">
      <level name="name" displayName="Customer" sourceExpression="##class(DecisionClock.Orders).NameOf(&quot;Customer&quot;, %source.customerId)" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="committedShipDate" displayName="Committed ship date" type="time" sourceProperty="committedShipDate" hasAll="false">
    <hierarchy name="H1">
      <level name="week" displayName="Week" timeFunction="WeekYear"/>
      <level name="day" displayName="Day" timeFunction="DayMonthYear"/>
    </hierarchy>
  </dimension>
  <measure name="orderValue" displayName="Order value" sourceProperty="orderValue" aggregate="SUM" type="number" scale="2"/>
  <measure name="maxDaysLate" displayName="Longest delay, days" sourceExpression="##class(DecisionClock.Orders).DaysLate(%source.orderStatus, %source.committedShipDate, %source.committedDeliveryDate)" aggregate="MAX" type="integer"/>
  <listing name="Details" displayName="Orders" fieldList="uid,customerId,orderStatus,committedShipDate,committedDeliveryDate,orderValue,orderCurrency" orderBy="committedShipDate"/>
</cube>
}

}
