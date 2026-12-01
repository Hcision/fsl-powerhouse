public with sharing class GenerationAuditJob implements Queueable {
    public void execute(QueueableContext context) {
        Generation_Setting__mdt setting = Generation_Setting__mdt.getInstance('Default');
        // The field name comes from configuration, so the compiler cannot check it.
        String soql = 'SELECT Id, ' + setting.Window_Field__c + ' FROM MaintenancePlan WHERE WorkOrderGenerationStatus = \'Unsuccessful\'';
        for (SObject plan : Database.query(soql)) {
            System.debug(plan.get(setting.Window_Field__c));
        }
    }
}
