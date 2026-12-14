/// Reporting view: one row for each action of the latest decision plans, with the last day it
/// still helps. Filter on demand: "plan" adds planned demand to the placed orders, "firm" has
/// placed orders only. Never add the two up, nor the gains of different actions.
Class DecisionClock.Report.Decisions [ ClassType = view, DdlAllowed, Not ProcedureBlock, SqlTableName = Decisions, ViewQuery = {
SELECT demand, resultId, asOf, type, urgency, action, supplierId, supplierName, shipmentId, committedArrival, helpsFrom, decideBy, daysLeft,
  lateOrdersAvoided, lateValueAvoided, lateValueAvoidedPlacedOrders, helpShare, difficulty, issueStatus, choice
FROM DecisionClock_Report.DecisionRows()
} ]
{
}
