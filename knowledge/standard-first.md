# Standard first: engineering judgment before custom Apex, Flow or LWC

Adapted from the build ladder and review rules of [Ponytail](https://github.com/DietrichGebert/ponytail) by Dietrich Gebert (MIT License). Rewritten for Salesforce and Field Service; the Field Service rows below come from the reference files in this repository, each read from an official Salesforce page.

## 1. Trace before you choose

Read the requirement, then the behavior that exists today. Map what already runs on the records involved: triggers, record-triggered flows, validation rules, formulas, managed-package logic and the components that call them. Use the dependency map (`salesforce-dependency-map` skill) to find every component that touches the objects and fields, including ones no diff shows. Lazy about the solution, never about reading.

## 2. Stop at the first rung that fully works

1. **Does it need to exist?** The current behavior or an existing setting may already meet the requirement. Name anything requested that nobody needs in one line, and leave it out.
2. **Already in this project or org?** An existing class, flow, component, field, permission set or custom metadata type. Reuse it the way the surrounding code does.
3. **A standard Field Service feature or setting?** Check the table below and the area's skill before designing anything.
4. **A standard platform feature?** Formula field, validation rule, record-triggered flow, standard invocable action, Lightning Data Service, a base component.
5. **A managed-package or standard API?** The `FSL` Apex namespace, a Field Service standard action or REST resource.
6. **Only then, the minimum custom code**, inside the structure the project already has: its trigger framework, handler pattern, naming and test style.

## 3. When custom development is justified, say why

State the trade-off in four lines, so a reviewer can disagree with something concrete:

- **Standard option considered:** what it is, with the official source.
- **What it cannot do here:** the specific requirement it fails, with evidence.
- **Cost of the custom route:** tests to maintain, limits at the expected volume, coupling to managed-package behavior, upgrade risk.
- **Decision:** what you build, and the smallest version of it.

## 4. Never cut

Sharing and CRUD/FLS enforcement, bulk-safe code at the expected volume (maintenance generation can insert up to 2,600 work orders per plan in one run), error handling that prevents data loss or silent partial updates, tests for logic with a branch, a loop, a parser, money, dates or security, and accessibility in components. Small because it is necessary, never small because a check was dropped.

## Field Service features that custom work often duplicates

| Requirement | Standard feature to check first | Skill |
| --- | --- | --- |
| Recurring visits and generated work orders | Maintenance plans, maintenance assets and maintenance work rules | `fsl-preventive-maintenance` |
| Earliest start and due date on generated appointments | `MaintenanceWindowStartDays` and `MaintenanceWindowEndDays` on the plan | `fsl-preventive-maintenance` |
| Start generation from code | Standard action `generateWorkOrders` | `fsl-preventive-maintenance` |
| Available time slots for a customer | `FSL.AppointmentBookingService.getSlots`, or the Get Service Appointment Time Slots action | `fsl-scheduling` |
| Schedule one appointment from automation | `FSL.ScheduleService.schedule`, or the `scheduleServiceAppointment` action (API 62.0 and later) | `fsl-scheduling` |
| Custom dispatcher button on the Gantt | The `FSL.CustomGantt*Action` interfaces | `fsl-dispatch-console` |
| Ad hoc list of appointments for a dispatcher | Platform event `FSL__CreateFilterEvent__e` | `fsl-dispatch-console` |
| Limit work per period for a resource or contractor | Capacity-based resources and work capacity limits | `fsl-workforce-territories` |
| Parts used on a job and stock levels | `ProductConsumed` against a `ProductItem` | `fsl-inventory` |
| Customer report with signatures | Standard action `createServiceReport`, Document Builder | `fsl-operations` |
| Customer books or tracks the technician | Appointment Assistant self-service scheduling and real-time location | `fsl-customer-engagement` |
| Persona access | The managed package permission sets created from Field Service Settings | `fsl-security-licensing` |

A row is a place to start, not a verdict: confirm the feature, its license and its limits for the org and release in scope.
