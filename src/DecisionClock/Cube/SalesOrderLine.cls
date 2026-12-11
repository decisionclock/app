/// Sales order lines by product, with the state of their order on the snapshot date
/// Everything that depends on "today" is calculated from the snapshot date (DecisionClock.Config).
Class DecisionClock.Cube.SalesOrderLine Extends %DeepSee.CubeDefinition [ DependsOn = (SC.Data.SalesOrderLine, SC.Data.SalesOrder, DecisionClock.Orders, DecisionClock.Config), ProcedureBlock ]
{

Parameter DOMAIN = "DecisionClock";

XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube xmlns="http://www.intersystems.com/deepsee" name="DecisionClockSalesOrderLine" displayName="Sales by product" description="Sales order lines by product, with the state of their order on the snapshot date" sourceClass="SC.Data.SalesOrderLine" countMeasureName="%COUNT" defaultListing="Details">
  <dimension name="product" displayName="Product" hasAll="false">
    <hierarchy name="H1">
      <level name="name" displayName="Product" sourceExpression="##class(DecisionClock.Orders).NameOf(&quot;Product&quot;, %source.productId)" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="productId" displayName="Product ID" hasAll="false">
    <hierarchy name="H1">
      <level name="productId" displayName="Product ID" sourceProperty="productId" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="outcome" displayName="Order state" hasAll="false">
    <hierarchy name="H1">
      <level name="outcome" displayName="Order state" sourceExpression="##class(DecisionClock.Orders).OutcomeOf(%source.salesOrderId)" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="lateness" displayName="Late or on track" hasAll="false">
    <hierarchy name="H1">
      <level name="lateness" displayName="Late or on track" sourceExpression="##class(DecisionClock.Orders).Lateness(##class(DecisionClock.Orders).OutcomeOf(%source.salesOrderId))" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <measure name="quantity" displayName="Units ordered" sourceProperty="quantity" aggregate="SUM" type="number"/>
  <measure name="revenue" displayName="Order line value" sourceProperty="value" aggregate="SUM" type="number" scale="2"/>
  <listing name="Details" displayName="Order lines" fieldList="uid,salesOrderId,lineNumber,productId,quantity,value,valueCurrency" orderBy="salesOrderId"/>
</cube>
}

}
