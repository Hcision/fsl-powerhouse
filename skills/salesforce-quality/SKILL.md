---
name: salesforce-quality
description: Review a Salesforce change or audit a whole repository before merge or release, including impact beyond the diff, standard-versus-custom fit, acceptance-criteria traceability, Apex, Jest and Flow test runs, Salesforce Code Analyzer, regression scope and 2GP packaging readiness. Use for code review, repository audits, pre-deployment checks or when asked whether a change is ready to ship.
---

# Implementation audit, Salesforce Code Analyzer, regression and delivery

> Paths: `${CLAUDE_PLUGIN_ROOT}` is the FSL Powerhouse folder that holds `skills/`, `agents/`, `knowledge/` and `tools/` (in a clone or plugin install, two folders above this file), and `${CLAUDE_SKILL_DIR}` is the folder of this file. Claude Code fills them in. In other tools, resolve them from this file's location, or use the paths the FSL Powerhouse installer wrote.

Read `${CLAUDE_PLUGIN_ROOT}/knowledge/research-protocol.md`. From `${CLAUDE_PLUGIN_ROOT}/knowledge/sources.json`, select only the topics needed among delivery, architecture, release. Follow links to the specific official page and record the verification date, applicability and environment. Ask for missing decisive evidence when it blocks a safe implementation.

Pick the mode from the request. **Change review** covers a diff, branch or pull request. **Repository audit** covers the whole project or a named area, when no diff is given or the person asks for an audit. Both apply `${CLAUDE_PLUGIN_ROOT}/knowledge/standard-first.md`, and both follow dependencies past the files in scope with the `salesforce-dependency-map` skill: run `fslp-map diff --base <ref>` for a change, `fslp-map status` and `fslp-map impact` on the riskiest components for an audit.

1. Read the work item and acceptance criteria, inspect the repo and record baseline test status. Trace each acceptance criterion to implementation and test evidence.
2. Review design, newest applicable official guidance, security, performance, rollback and behavior through normal UI/API paths. Record severity and location for each confirmed finding.
3. Apply scoped fixes when requested, run targeted Apex/Jest/Flow checks and Code Analyzer where installed, then run the relevant regression suite and report exact commands and outcomes.
4. For 2GP inspect dependencies, namespace, package version, metadata coverage, install/upgrade behavior and post-deploy steps. Use only an explicitly authorized sandbox or scratch org for validation.

Before reporting a finding, name the concrete input, record or user action that triggers it. If you cannot, drop it or move it to the questions. Look for bugs, risks at the volume the org runs, missing tests, slow paths, and custom code that a standard feature or existing component already covers.

Report each material finding as four parts:

1. **Where:** file and line, or the component name.
2. **Consequence:** what users or the business see when it happens.
3. **Smallest sound fix:** the least change that removes the cause, standard feature first. Never drop sharing, CRUD and FLS checks, bulk safety, error handling or a test to make a fix smaller.
4. **Test that catches it:** the Apex, Jest or Flow test, or the manual step, that fails today and passes after the fix.

Order findings by consequence. End with a verdict (ready, ready after the listed fixes, or not ready), the checks you ran, and a **Not checked** list that names what needs an org check: references the map flags as dynamic, managed or not in source, configuration records, and anything only the org holds.

Return decisions and findings with source URLs, implementation evidence, checks performed and unresolved items.
