# fslp-map reference

Compiled on 2026-12-01 from the tool's source in `tools/fslp_map/`. The behavior statements about Salesforce are linked to official pages.

## What is parsed

| Source | Nodes | Edges |
| --- | --- | --- |
| `*.cls`, `*.trigger` | `apex:<Class>`, `trigger:<Name>` | SOQL fields with relationship paths, field tokens, string field names, calls to project classes, `FSL.*` calls, triggers on objects with events, tests |
| `*.flow-meta.xml` | `flow:<Name>` | Start object and events, record element objects and fields, `$Record` paths, typed variables, Apex actions, subflows, screen components |
| `lwc/<name>/` | `lwc:<name>` | `@salesforce/schema` imports, `@salesforce/apex` imports, field strings, child components |
| `objects/<Obj>/` | `object:<Obj>`, `field:<Obj>.<Field>`, `vr:<Obj>.<Rule>` | Formula and validation rule references, lookups used to resolve relationship paths |
| `*.permissionset-meta.xml` | `permset:<Name>` | Field, object and Apex class grants |
| `customMetadata/*.md-meta.xml` | `cmdt:<Type>.<Record>` | Field values that name fields, linked to the code that reads those values |
| `sfdx-project.json` | `package:<Name>` | Cross-package edges, undeclared dependencies |

Relationship paths resolve through custom lookups in source and a built-in map of standard Field Service relationships (for example `WorkOrder.MaintenancePlan`). Polymorphic lookups such as `ServiceAppointment.ParentRecord` stop the walk and are reported as unresolved.

## How a reference breaks

| Mode | Meaning |
| --- | --- |
| `compile` | Checked when the metadata is deployed or saved: Apex, formulas, validation rules, flows |
| `schema-import` | LWC `@salesforce/schema` import: Salesforce verifies the field, prevents its deletion and cascades renames into the component ([Import Objects and Fields](https://developer.salesforce.com/docs/platform/lwc/guide/apex-schema.html)) |
| `runtime` | Built from a string: only fails when the code path runs |
| `access` | A permission grant for that exact field or class |
| `config` | A value in configuration records, to update in every org |

Process steps follow the save order in [Triggers and Order of Execution](https://developer.salesforce.com/docs/platform/apex-dev/references/apex-dev/apex-triggers-order-of-execution.html): before-save record-triggered flows, then before triggers, then validation rules, then after triggers, with after-save flows later in the sequence.

## Files

- `.fslp/graph.json`: `meta`, `nodes[]` (`id`, `type`, `name`, `file`, `line`, `package`, `attrs`, `flags`), `edges[]` (`src`, `dst`, `kind`, `file`, `line`, `evidence`, `confidence`, `mode`, `flags`), `unresolved[]`, `findings[]`.
- `.fslp/cache.json`: per-file SHA-256 and parsed facts, used for incremental refresh.
- `.fslp/map.html`: self-contained viewer with search, filters, neighborhood view, Field Service processes and an overview of flags and findings.
- The folder holds its own `.gitignore`, so the map is not committed by accident.

Process definitions live in `tools/fslp_map/fsl-processes.json`. Each lists the records the process inserts or updates, so the map can tell which triggers and flows run inside it.
