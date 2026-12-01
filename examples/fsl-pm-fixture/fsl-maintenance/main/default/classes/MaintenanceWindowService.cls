public with sharing class MaintenanceWindowService {
    public static Datetime windowEnd(Datetime start, Decimal days) {
        return days == null ? start : start.addDays(days.intValue());
    }

    @InvocableMethod(label='Get visit window end' description='Returns the visit deadline for maintenance plans')
    public static List<Datetime> deadlines(List<Id> planIds) {
        List<Datetime> result = new List<Datetime>();
        for (MaintenancePlan plan : [SELECT Id, StartDate, Visit_Window_Days__c FROM MaintenancePlan WHERE Id IN :planIds]) {
            result.add(windowEnd(plan.StartDate, plan.Visit_Window_Days__c));
        }
        return result;
    }
}
