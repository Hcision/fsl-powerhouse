# Changelog

## 0.4.0

- Works in OpenAI Codex CLI, GitHub Copilot CLI and VS Code, Gemini CLI and Antigravity CLI, next to Claude Code. `skills/` and `agents/` stay the single source; `scripts/build_adapters.py` generates each client's agent format into `adapters/`, and a test fails when they drift. Read-only reviewers stay read-only in each client's own terms.
- `scripts/install.py` installs skills and agents for a client at user or project level, rewrites paths, refuses to overwrite files it did not write, and uninstalls cleanly. `AGENTS.md` is the entry point for any other assistant. `docs/clients.md` has copy-paste steps per client.
- New `salesforce-dependency-map` skill and `tools/fslp_map`: a dependency map of the SFDX project across Apex, Flow, LWC, fields, formulas, validation rules, permission sets, custom metadata and 2GP packages, with change impact beyond the diff, Field Service process context, org-check flags, a CLI and an HTML viewer. Approach adapted from Understand Anything (MIT).
- `knowledge/standard-first.md`: trace before building, check standard Field Service features first, and state the trade-off when custom work is justified. Adapted from Ponytail (MIT). Applied in the Apex, Flow, LWC and architecture skills.
- `salesforce-quality` gains change review and repository audit modes. Each finding names the location, the consequence for users, the smallest sound fix and the test that catches it.
- `examples/fsl-pm-fixture` and `scripts/verify_clients.py` prove the rename scenario in every installed client.

## 0.3.0

- A skill for every Field Service area: workforce and territories, dispatcher console, inventory, assets and coverage, customer engagement, licenses and access, APIs and integration, analytics, Agentforce and troubleshooting, next to the existing architecture, scheduling, maintenance, mobile and operations skills.
- Fourteen reference files of facts read from official Salesforce pages, including documented limits.
- `knowledge/fsl-topic-map.md` lists every area, its skill and whether it has a verified reference.
- Two new read-only agents: `field-service-troubleshooter` and `field-service-operations-reviewer`.
- Ticket delivery no longer assumes Jira. It works from any connected tracker or from pasted ticket text.
- Source catalog grows from 39 to 95 official entries.
- Contribution guide, issue and pull request templates.

## 0.2.0

- Plugin paths use `${CLAUDE_PLUGIN_ROOT}`. Agents preload their skills. Reviewers are read-only.
- Verified references for scheduling and preventive maintenance.
- Scripts that depended on unavailable tools are removed. MIT license added.

## 0.1.0

- Initial release.
