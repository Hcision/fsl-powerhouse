# FSL Powerhouse: portable entry point

FSL Powerhouse is a set of specialists and playbooks for Salesforce and Salesforce Field Service work. This file lets any AI assistant use them, including tools with no plugin or subagent support. Claude Code, Codex, GitHub Copilot, Gemini CLI and Antigravity can load the same files natively; see the README.

## Where the files are

`FSLP` below means the FSL Powerhouse folder: the one holding this file, `skills/`, `agents/`, `knowledge/` and `tools/`. In a clone that is the repository root. After `scripts/install.py`, it is `~/.fsl-powerhouse` or `<project>/.fsl-powerhouse`. Inside skills and agents, `${CLAUDE_PLUGIN_ROOT}` means `FSLP`, and `${CLAUDE_SKILL_DIR}` means the folder of the skill file being read.

## Rules for every task

1. **Official sources.** Follow `FSLP/knowledge/research-protocol.md`: check Salesforce behavior against current official documentation, cite the URLs, and label what is official guidance, repository evidence and assumption.
2. **Standard first.** Before proposing custom Apex, Flow or LWC, apply `FSLP/knowledge/standard-first.md`.
3. **Read-only reviewers stay read-only.** A specialist whose description starts with "Read-only" returns findings. It does not create, edit or delete files, apart from the dependency map's `.fslp/` cache.
4. **Approval for org changes.** Production writes, deployment, flow activation and changes in a ticketing tool require the user's explicit authorization in the conversation.

## Load a specialist without native subagents

1. Pick the specialist from the table.
2. Read `FSLP/agents/<specialist>.md` and adopt it as your instructions for the task.
3. Read `FSLP/skills/<skill>/SKILL.md` for each skill in the table row (the same list as the `skills:` field of the agent file, without the `fsl-powerhouse:` prefix). Read a skill's `reference.md` when the skill tells you to.
4. Work, then report in the format the agent file asks for.

To use one playbook without a specialist, read only its `SKILL.md`. `FSLP/knowledge/fsl-topic-map.md` names the skill for each Field Service area.

| Specialist | Use it for | Skills to load |
| --- | --- | --- |
| `field-service-architect` | Cross-cutting Field Service design or a full solution review | fsl-architecture, fsl-scheduling, fsl-preventive-maintenance, fsl-mobile-offline, fsl-operations, salesforce-dependency-map |
| `field-service-maintenance-reviewer` | Read-only review of maintenance plans, recurrence and work order generation | fsl-preventive-maintenance, apex-engineering, salesforce-dependency-map |
| `field-service-scheduling-reviewer` | Read-only review of scheduling, booking, policies, Gantt and optimization | fsl-scheduling, fsl-architecture, fsl-workforce-territories, fsl-dispatch-console |
| `field-service-mobile-reviewer` | Read-only review of mobile, offline sync and technician flows | fsl-mobile-offline, fsl-operations, lwc-engineering |
| `field-service-operations-reviewer` | Read-only review of execution, inventory, assets, coverage and customer engagement | fsl-operations, fsl-inventory, fsl-assets-entitlements, fsl-customer-engagement |
| `field-service-troubleshooter` | Read-only diagnosis when something in Field Service fails | fsl-troubleshooting, fsl-scheduling, fsl-security-licensing, salesforce-dependency-map |
| `apex-engineer` | Writing or reviewing Apex, limits and bulkification | apex-engineering, salesforce-quality, salesforce-dependency-map |
| `flow-specialist` | Flows, validation rules, permission sets, Flow versus Apex | flow-configuration, salesforce-quality, salesforce-dependency-map |
| `lwc-engineer` | Lightning Web Components and Jest tests | lwc-engineering, salesforce-quality, salesforce-dependency-map |
| `salesforce-architect` | Architecture, integrations, standard versus custom | salesforce-architecture, flow-configuration, salesforce-release-watch, salesforce-dependency-map |
| `salesforce-qa-reviewer` | Read-only change review or repository audit before merge or release | salesforce-quality, salesforce-ticket-delivery, salesforce-dependency-map |
| `salesforce-security-reviewer` | Read-only review of sharing, permissions and exposed entry points | salesforce-security |
| `salesforce-release-analyst` | Read-only analysis of how a Salesforce release affects the org | salesforce-release-watch |

## Change impact from the command line

Run from the Salesforce DX project (use `py` or `python` on Windows):

```sh
python3 FSLP/tools/fslp_map impact MaintenancePlan.Visit_Window_Days__c   # what uses this, how it breaks
python3 FSLP/tools/fslp_map diff --base origin/main                       # what a branch affects beyond its diff
python3 FSLP/tools/fslp_map explain --process preventive-maintenance-generation
python3 FSLP/tools/fslp_map html                                          # writes .fslp/map.html
```

Cite the `file:line` it returns after opening the file, and list what it flags as dynamic, managed or not in source as needing an org check. The `salesforce-dependency-map` skill explains the output.
