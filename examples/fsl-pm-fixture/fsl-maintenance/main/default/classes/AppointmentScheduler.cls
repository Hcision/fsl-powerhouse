public with sharing class AppointmentScheduler {
    public static void schedule(Id policyId, Id appointmentId) {
        FSL.ScheduleResult result = FSL.ScheduleService.schedule(policyId, appointmentId);
        System.debug(result);
    }
}
