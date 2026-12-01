# fslp-map

A searchable dependency map of a Salesforce DX project, part of [FSL Powerhouse](https://github.com/Hcision/fsl-powerhouse).

It reads Apex classes and triggers, Flow XML, Lightning web components, objects, fields, formulas, validation rules, permission sets, custom metadata records and the 2GP package directories in `sfdx-project.json`. It answers what a change affects, which Field Service process runs a component, and what still needs an org check. Standard library only, Python 3.9 or later.

```sh
pipx install "git+https://github.com/Hcision/fsl-powerhouse"   # or: python -m pip install --user "git+https://github.com/Hcision/fsl-powerhouse"
cd path/to/your-sfdx-project
fslp-map build
fslp-map impact MaintenancePlan.Visit_Window_Days__c
fslp-map diff --base origin/main
fslp-map explain --process preventive-maintenance-generation
fslp-map html          # writes .fslp/map.html
fslp-map watch         # rebuilds the map and the HTML when files change
```

Without installing, run it from a checkout: `python3 path/to/fsl-powerhouse/tools/fslp_map impact ...` (`py` or `python` on Windows).

Every query re-reads changed files first, using file hashes, so the map is never older than the source. Add `--json` for machine-readable output and `--no-refresh` to skip the re-read.

What it cannot see: references in reports, list views, page layouts, email templates, integrations and anything stored only in the org. It marks references it found only in strings or matched only by field name, and components that depend on org configuration or managed-package internals.
