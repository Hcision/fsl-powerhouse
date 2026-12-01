@isTest
private class MaintenanceWindowServiceTest {
    @isTest
    static void addsTheWindowToTheStart() {
        Datetime start = Datetime.newInstance(2026, 3, 1, 8, 0, 0);
        System.assertEquals(start.addDays(3), MaintenanceWindowService.windowEnd(start, 3));
        System.assertEquals(start, MaintenanceWindowService.windowEnd(start, null));
    }
}
