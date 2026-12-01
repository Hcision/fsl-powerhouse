---
name: salesforce-dependency-map
description: Build and query a dependency map of the Salesforce DX project to answer architecture questions, explain Field Service business processes, and find everything a change affects across Apex, Flow, LWC, objects, fields, formulas, validation rules, permission sets, custom metadata and 2GP packages. Use before reviewing or planning a change, when asked what uses a field, class or flow, what breaks if something is renamed, or how a process such as work order generation runs in this codebase.
---

# Dependency map and change impact

> Paths: `${CLAUDE_PLUGIN_ROOT}` is the FSL Powerhouse folder that holds `skills/`, `agents/`, `knowledge/` and `tools/` (in a clone or plugin install, two folders above this file), and `${CLAUDE_SKILL_DIR}` is the folder of this file. Claude Code fills them in. In other tools, resolve them from this file's location, or use the paths the FSL Powerhouse installer wrote.

The approach is adapted from [Understand Anything](https://github.com/Egonex-AI/Understand-Anything) by Yuxiang Lin (MIT License): build a graph once, refresh it from file fingerprints, read only the slice a question needs, and answer change impact from the graph. Here the graph is built by a deterministic parser for Salesforce metadata instead of a language model, so every edge points to a file and line.

## Run the map

Use `fslp-map` when it is on PATH. Otherwise run `python3 ${CLAUDE_PLUGIN_ROOT}/tools/fslp_map` (on Windows, `py` or `python` instead of `python3`). Run it from the Salesforce DX project, or pass `--root <project>`. Add `--json` when you will process the output.

1. `fslp-map build` the first time. Every later query re-reads only the files whose hash changed, so the map is never older than the source.
2. Pick the command for the question:
   - **What uses this, what breaks if it changes:** `fslp-map impact <Object.Field | Class | flow | component | file>`
   - **What a branch or uncommitted change affects:** `fslp-map diff --base <ref>`. It lists references to removed or renamed fields that remain, and components outside the diff that use what changed.
   - **How a Field Service process runs here:** `fslp-map explain --process <id>`; `fslp-map explain` lists the process ids.
   - **Where something is:** `fslp-map search <words>`, then `fslp-map show <id>`.
3. Open each cited `file:line` before you rely on it. The map tells you where to look; the source is the evidence.
4. For the person, write `fslp-map html` (the page is `.fslp/map.html`) or run `fslp-map watch` to keep it current while they edit.

## Read the result honestly

- `inferred` means matched by field name only, and `ambiguous` means the name exists on several objects. Confirm both in the code.
- `dynamic` means a string built or read at run time, including custom metadata values. Nothing checks these at deploy; they fail when the path runs. They need an org check.
- `managed` means the behavior lives in a managed package such as Field Service. Check the package documentation, not the code.
- `not_in_source` means a component uses a field or object this project does not define: it exists only in the org or another package, or it was renamed or deleted.
- `undeclared_dependency` means a component in one 2GP package uses another package it does not depend on in `sfdx-project.json`.
- The map cannot see reports, list views, page layouts, email templates, integrations or anything stored only in the org. Say so in the answer.

## Answer with

The question restated, the components that matter with their `file:line`, the Field Service process they run in and why, how each reference breaks (deploy, run time, access or configuration), the tests that exist and the ones missing, and what still needs an org check. Read `${CLAUDE_SKILL_DIR}/reference.md` for the node and edge types and the JSON shape.
