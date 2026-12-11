/// Inventory lots by remaining shelf life on the snapshot date
/// Everything that depends on "today" is calculated from the snapshot date (DecisionClock.Config).
Class DecisionClock.Cube.Inventory Extends %DeepSee.CubeDefinition [ DependsOn = (SC.Data.ProductInventory, DecisionClock.ShelfLife, DecisionClock.Orders, DecisionClock.Config), ProcedureBlock ]
{

Parameter DOMAIN = "DecisionClock";

XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube xmlns="http://www.intersystems.com/deepsee" name="DecisionClockInventory" displayName="Inventory by shelf life" description="Inventory lots by remaining shelf life on the snapshot date" sourceClass="SC.Data.ProductInventory" countMeasureName="%COUNT" defaultListing="Details">
  <dimension name="product" displayName="Item" hasAll="false">
    <hierarchy name="H1">
      <level name="name" displayName="Item" sourceExpression="##class(DecisionClock.Orders).NameOf(&quot;Product&quot;, %source.productId)" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="productId" displayName="Item ID" hasAll="false">
    <hierarchy name="H1">
      <level name="productId" displayName="Item ID" sourceProperty="productId" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="shelfLife" displayName="Shelf life" hasAll="false">
    <hierarchy name="H1">
      <level name="shelfLife" displayName="Shelf life" sourceExpression="##class(DecisionClock.ShelfLife).Status(%source.expirationDate)" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="location" displayName="Location" hasAll="false">
    <hierarchy name="H1">
      <level name="locationId" displayName="Location" sourceProperty="siteLocationId" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="expirationDate" displayName="Expiration date" type="time" sourceProperty="expirationDate" hasAll="false">
    <hierarchy name="H1">
      <level name="week" displayName="Week" timeFunction="WeekYear"/>
      <level name="day" displayName="Day" timeFunction="DayMonthYear"/>
    </hierarchy>
  </dimension>
  <measure name="quantity" displayName="Quantity, units" sourceProperty="quantity" aggregate="SUM" type="number"/>
  <measure name="minDaysLeft" displayName="Fewest days of shelf life left" sourceExpression="##class(DecisionClock.ShelfLife).DaysLeft(%source.expirationDate)" aggregate="MIN" type="integer"/>
  <listing name="Details" displayName="Lots" fieldList="uid,productId,siteLocationId,quantity,quantityUom,expirationDate" orderBy="expirationDate"/>
</cube>
}

}
