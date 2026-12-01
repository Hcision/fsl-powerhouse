public with sharing class WorkOrderTriggerHandler {
    // Runs before insert, including work orders created by maintenance plan generation.
    public static void setVisitDeadline(List<WorkOrder> workOrders) {
        Set<Id> planIds = new Set<Id>();
        for (WorkOrder wo : workOrders) {
            if (wo.MaintenancePlanId != null) {
                planIds.add(wo.MaintenancePlanId);
            }
        }
        if (planIds.isEmpty()) {
            return;
        }
        Map<Id, MaintenancePlan> plans = new Map<Id, MaintenancePlan>(
            [SELECT Id, Visit_Window_Days__c FROM MaintenancePlan WHERE Id IN :planIds]
        );
        for (WorkOrder wo : workOrders) {
            MaintenancePlan plan = plans.get(wo.MaintenancePlanId);
            if (plan != null && wo.StartDate != null) {
                wo.EndDate = MaintenanceWindowService.windowEnd(wo.StartDate, plan.Visit_Window_Days__c);
            }
        }
    }
}
