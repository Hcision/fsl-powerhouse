# Preventive maintenance fixture

A small Salesforce DX project used to test fslp-map and to demonstrate the rename scenario across AI clients. It is not deployable as is: it has no scratch org definition and depends on Field Service being enabled.

Two 2GP package directories: `fsl-core` and `fsl-maintenance`, which depends on `fsl-core`.

The custom field `MaintenancePlan.Visit_Window_Days__c` is read by:

| Component | How |
| --- | --- |
| `WorkOrderTriggerHandler` | Static SOQL, runs on WorkOrder before insert |
| `MaintenanceWindowService` | Static SOQL, invocable from a flow |
| `Set_Appointment_Window` flow | `$Record.MaintenancePlan.Visit_Window_Days__c`, runs after WorkOrder insert |
| `Window_End_Hours__c` | Formula field |
| `Visit_Window_Positive` | Validation rule |
| `maintenanceWindowBadge` | LWC `@salesforce/schema` import |
| `FSL_Maintenance_Planner` | Permission set field permission |
| `Generation_Setting.Default` | Custom metadata value naming the field |
| `GenerationAuditJob` | Dynamic SOQL built from that metadata value |

`rename.patch` renames the field and updates only the trigger handler and the service, the way a hurried change would. Everything else in the table is outside that diff.
