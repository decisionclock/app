/// The native IRIS BI dashboard "DecisionClock/Warehouse" and its pivot tables, kept in source
/// control. Compiling this class loads them into the namespace, so the dashboard is there
/// after setup without anyone building it by hand.
/// Open: /csp/sc/_DeepSee.UserPortal.DashboardViewer.zen?DASHBOARD=DecisionClock/Warehouse.dashboard
Class DecisionClock.Dashboard.Container Extends %DeepSee.UserLibrary.Container
{

XData Contents [ XMLNamespace = "http://www.intersystems.com/deepsee/library" ]
{
<items>
<pivot xmlns="http://www.intersystems.com/deepsee/library" cellWidth="84" name="SupplierOnTime" folderName="DecisionClock" title="On-time delivery by supplier" shared="true" public="true" cubeName="DecisionClockSupplierDelivery" rowTotals="false" columnTotals="false" columnTotalAgg="sum" showEmptyRows="false" showEmptyColumns="false" autoExecute="true">
  <rowLevel spec="[supplier].[H1].[name].Members"/>
  <measure spec="[Measures].[onTimeRate]"/>
</pivot>
<pivot xmlns="http://www.intersystems.com/deepsee/library" cellWidth="84" name="SupplierOutcome" folderName="DecisionClock" title="Supply shipments by supplier and outcome" shared="true" public="true" cubeName="DecisionClockSupplierDelivery" rowTotals="false" columnTotals="false" columnTotalAgg="sum" showEmptyRows="false" showEmptyColumns="false" autoExecute="true">
  <rowLevel spec="[supplier].[H1].[name].Members"/>
  <columnLevel spec="[outcome].[H1].[outcome].Members"/>
  <measure spec="[Measures].[%COUNT]"/>
</pivot>
<pivot xmlns="http://www.intersystems.com/deepsee/library" cellWidth="84" name="StockByShelfLife" folderName="DecisionClock" title="On-hand units by item and shelf life" shared="true" public="true" cubeName="DecisionClockInventory" rowTotals="false" columnTotals="true" columnTotalAgg="sum" showEmptyRows="false" showEmptyColumns="false" autoExecute="true">
  <rowLevel spec="[product].[H1].[name].Members"/>
  <columnLevel spec="[shelfLife].[H1].[shelfLife].Members"/>
  <measure spec="[Measures].[quantity]"/>
</pivot>
<pivot xmlns="http://www.intersystems.com/deepsee/library" cellWidth="84" name="StockShelfLifeTotal" folderName="DecisionClock" title="On-hand units by shelf life" shared="true" public="true" cubeName="DecisionClockInventory" rowTotals="false" columnTotals="false" columnTotalAgg="sum" showEmptyRows="false" showEmptyColumns="false" autoExecute="true">
  <rowLevel spec="[shelfLife].[H1].[shelfLife].Members"/>
  <measure spec="[Measures].[quantity]"/>
  <measure spec="[Measures].[%COUNT]"/>
  <measure spec="[Measures].[minDaysLeft]"/>
</pivot>
<pivot xmlns="http://www.intersystems.com/deepsee/library" cellWidth="84" name="SalesOrdersByState" folderName="DecisionClock" title="Sales orders by state" shared="true" public="true" cubeName="DecisionClockSalesOrder" rowTotals="false" columnTotals="false" columnTotalAgg="sum" showEmptyRows="false" showEmptyColumns="false" autoExecute="true">
  <rowLevel spec="[outcome].[H1].[outcome].Members"/>
  <measure spec="[Measures].[%COUNT]"/>
  <measure spec="[Measures].[orderValue]"/>
  <measure spec="[Measures].[maxDaysLate]"/>
</pivot>
<pivot xmlns="http://www.intersystems.com/deepsee/library" cellWidth="84" name="LateOrdersByCustomer" folderName="DecisionClock" title="Sales orders by customer: late or on track" shared="true" public="true" cubeName="DecisionClockSalesOrder" rowTotals="false" columnTotals="true" columnTotalAgg="sum" showEmptyRows="false" showEmptyColumns="false" autoExecute="true">
  <rowLevel spec="[customer].[H1].[name].Members"/>
  <columnLevel spec="[lateness].[H1].[lateness].Members"/>
  <measure spec="[Measures].[%COUNT]"/>
</pivot>
<pivot xmlns="http://www.intersystems.com/deepsee/library" cellWidth="84" name="SalesByProduct" folderName="DecisionClock" title="Sales order value by product" shared="true" public="true" cubeName="DecisionClockSalesOrderLine" rowTotals="false" columnTotals="false" columnTotalAgg="sum" showEmptyRows="false" showEmptyColumns="false" autoExecute="true">
  <rowLevel spec="[product].[H1].[name].Members"/>
  <measure spec="[Measures].[revenue]"/>
</pivot>
<pivot xmlns="http://www.intersystems.com/deepsee/library" cellWidth="84" name="UnitsByProduct" folderName="DecisionClock" title="Units ordered by product" shared="true" public="true" cubeName="DecisionClockSalesOrderLine" rowTotals="false" columnTotals="true" columnTotalAgg="sum" showEmptyRows="false" showEmptyColumns="false" autoExecute="true">
  <rowLevel spec="[product].[H1].[name].Members"/>
  <columnLevel spec="[lateness].[H1].[lateness].Members"/>
  <measure spec="[Measures].[quantity]"/>
</pivot>
<pivot xmlns="http://www.intersystems.com/deepsee/library" cellWidth="84" name="HumidityByHour" folderName="DecisionClock" title="Outdoor humidity, 6-hour peaks, observed and forecast" shared="true" public="true" cubeName="DecisionClockHumidity" rowTotals="false" columnTotals="false" columnTotalAgg="sum" showEmptyRows="false" showEmptyColumns="false" autoExecute="true">
  <rowLevel spec="[sixHours].[H1].[sixHours].Members"/>
  <measure spec="[Measures].[maxHumidity]"/>
  <measure spec="[Measures].[maxEquivalentHumidity]"/>
</pivot>
<pivot xmlns="http://www.intersystems.com/deepsee/library" cellWidth="84" name="HumidityEpisodes" folderName="DecisionClock" title="Humidity episodes" shared="true" public="true" cubeName="DecisionClockHumidityEpisode" rowTotals="false" columnTotals="false" columnTotalAgg="sum" showEmptyRows="false" showEmptyColumns="false" autoExecute="true">
  <rowLevel spec="[priority].[H1].[priority].Members"/>
  <measure spec="[Measures].[%COUNT]"/>
  <measure spec="[Measures].[hours]"/>
  <measure spec="[Measures].[peakHumidity]"/>
  <measure spec="[Measures].[peakEquivalentHumidity]"/>
</pivot>
<pivot xmlns="http://www.intersystems.com/deepsee/library" cellWidth="110" name="PipelineRuns" folderName="DecisionClock" title="Integration pipeline runs" shared="true" public="true" cubeName="DecisionClockPipelineRun" rowTotals="false" columnTotals="false" columnTotalAgg="sum" showEmptyRows="false" showEmptyColumns="false">
  <rowLevel spec="[pipeline].[H1].[pipeline].Members"/>
  <columnLevel spec="[outcome].[H1].[outcome].Members"/>
  <measure spec="[Measures].[%COUNT]"/>
</pivot>
<dashboard xmlns="http://www.intersystems.com/deepsee/library" name="Warehouse" folderName="DecisionClock" title="CrunchCo warehouse dashboard" description="Supplier delivery, stock shelf life, sales orders and humidity. All figures are calculated from the data snapshot date." shared="true" public="true" locked="false" worklistCount="0" snapTo="true" snapGrid="true" gridRows="10" gridCols="10" canResize="true" canModify="true" showTitleBar="true" backgroundColor="#F4F5F7">
  <widget name="SupplierOnTime" type="pivot" subtype="barChart" title="Supplier on-time delivery, % of completed shipments" dataSource="DecisionClock/SupplierOnTime.pivot" homeRowL="0" homeColL="0" rowSpanL="4" colSpanL="3" showToolbar="true" showToolbarOnlyWhenMaximized="false" backgroundColor="#FFFFFF" opacity="1">
    <control name="" action="applyFilter" target="SupplierOutcome" targetProperty="[supplier].[H1].[name]" location="widget" type="auto" label="Supplier" readOnly="false">
      <valueRequired>false</valueRequired>
    </control>
    <property name="legendPos">none</property>
  </widget>
  <widget name="SupplierOutcome" type="pivot" subtype="pivot" title="Supply shipments: on time, late, open overdue" dataSource="DecisionClock/SupplierOutcome.pivot" homeRowL="0" homeColL="3" rowSpanL="3" colSpanL="4" showToolbar="true" showToolbarOnlyWhenMaximized="false" backgroundColor="#FFFFFF" opacity="1">
  </widget>
  <widget name="StockByShelfLife" type="pivot" subtype="barChartStacked" title="Stock by shelf life: expired, expiring within the ship window, shippable" dataSource="DecisionClock/StockByShelfLife.pivot" homeRowL="4" homeColL="0" rowSpanL="6" colSpanL="4" showToolbar="true" showToolbarOnlyWhenMaximized="false" backgroundColor="#FFFFFF" opacity="1">
    <control name="" action="applyFilter" target="" targetProperty="[product].[H1].[name]" location="widget" type="auto" label="Item" readOnly="false">
      <valueRequired>false</valueRequired>
    </control>
  </widget>
  <widget name="StockShelfLifeTotal" type="pivot" subtype="pivot" title="On-hand units and lots by shelf life" dataSource="DecisionClock/StockShelfLifeTotal.pivot" homeRowL="0" homeColL="7" rowSpanL="2" colSpanL="3" showToolbar="true" showToolbarOnlyWhenMaximized="false" backgroundColor="#FFFFFF" opacity="1">
  </widget>
  <widget name="SalesOrdersByState" type="pivot" subtype="pivot" title="Sales orders: late to ship, late in transit, on track" dataSource="DecisionClock/SalesOrdersByState.pivot" homeRowL="2" homeColL="7" rowSpanL="2" colSpanL="3" showToolbar="true" showToolbarOnlyWhenMaximized="false" backgroundColor="#FFFFFF" opacity="1">
  </widget>
  <widget name="SalesByProduct" type="pivot" subtype="barChart" title="Sales order value by product, USD" dataSource="DecisionClock/SalesByProduct.pivot" homeRowL="3" homeColL="4" rowSpanL="4" colSpanL="3" showToolbar="true" showToolbarOnlyWhenMaximized="false" backgroundColor="#FFFFFF" opacity="1">
    <property name="legendPos">none</property>
  </widget>
  <widget name="HumidityByHour" type="pivot" subtype="lineChart" title="Humidity: outdoor and warehouse-equivalent estimate, 6-hour peaks, %" dataSource="DecisionClock/HumidityByHour.pivot" homeRowL="7" homeColL="4" rowSpanL="3" colSpanL="3" showToolbar="true" showToolbarOnlyWhenMaximized="false" backgroundColor="#FFFFFF" opacity="1">
  </widget>
  <widget name="HumidityEpisodes" type="pivot" subtype="pivot" title="Humidity episodes by priority" dataSource="DecisionClock/HumidityEpisodes.pivot" homeRowL="4" homeColL="7" rowSpanL="2" colSpanL="3" showToolbar="true" showToolbarOnlyWhenMaximized="false" backgroundColor="#FFFFFF" opacity="1">
  </widget>
  <widget name="LateOrdersByCustomer" type="pivot" subtype="pivot" title="Sales orders by customer: late or on track" dataSource="DecisionClock/LateOrdersByCustomer.pivot" homeRowL="8" homeColL="7" rowSpanL="2" colSpanL="3" showToolbar="true" showToolbarOnlyWhenMaximized="false" backgroundColor="#FFFFFF" opacity="1">
  </widget>
  <widget name="PipelineRuns" type="pivot" subtype="pivot" title="Integration pipeline runs: succeeded and failed" dataSource="DecisionClock/PipelineRuns.pivot" homeRowL="6" homeColL="7" rowSpanL="2" colSpanL="3" showToolbar="true" showToolbarOnlyWhenMaximized="false" backgroundColor="#FFFFFF" opacity="1">
  </widget>
</dashboard>
</items>
}

}
