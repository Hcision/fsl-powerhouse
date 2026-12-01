trigger WorkOrderTrigger on WorkOrder (before insert) {
    WorkOrderTriggerHandler.setVisitDeadline(Trigger.new);
}
