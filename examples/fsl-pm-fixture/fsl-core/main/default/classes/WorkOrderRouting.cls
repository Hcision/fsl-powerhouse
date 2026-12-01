public with sharing class WorkOrderRouting {
    // Lives in FSL Core but calls into FSL Maintenance, which FSL Core does not depend on.
    public static Datetime deadline(WorkOrder wo, Decimal days) {
        return MaintenanceWindowService.windowEnd(wo.StartDate, days);
    }
}
