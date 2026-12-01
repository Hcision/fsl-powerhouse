<div align="center">

<img src="assets/banner.svg" alt="FSL Powerhouse: source-grounded Salesforce and Field Service delivery for Claude Code" width="100%">

<br>

[![Validate](https://github.com/Hcision/fsl-powerhouse/actions/workflows/validate.yml/badge.svg)](https://github.com/Hcision/fsl-powerhouse/actions/workflows/validate.yml)
[![Version](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2FHcision%2Ffsl-powerhouse%2Fmain%2F.claude-plugin%2Fplugin.json&query=%24.version&label=version&color=38bdf8&style=flat-square)](.claude-plugin/plugin.json)
[![License](https://img.shields.io/badge/license-MIT-22c55e?style=flat-square)](LICENSE)
[![Last commit](https://img.shields.io/github/last-commit/Hcision/fsl-powerhouse?color=a78bfa&style=flat-square)](https://github.com/Hcision/fsl-powerhouse/commits/main)
[![Stars](https://img.shields.io/github/stars/Hcision/fsl-powerhouse?color=f59e0b&style=flat-square)](https://github.com/Hcision/fsl-powerhouse/stargazers)

![Works with](https://img.shields.io/badge/works_with-Claude_Code_·_Codex_·_Copilot_·_Gemini_·_Antigravity-d97757?style=for-the-badge)
![Field Service](https://img.shields.io/badge/Field_Service-first-0b3a6b?style=for-the-badge)
![Agents](https://img.shields.io/badge/agents-13-38bdf8?style=for-the-badge)
![Skills](https://img.shields.io/badge/skills-26-22c55e?style=for-the-badge)

**[Quick start](#-quick-start)** · **[Change impact](#-change-impact)** · **[How it works](#-how-it-works)** · **[Agents](#-agents)** · **[Skills](#-skills)** · **[Live docs](#-live-documentation)** · **[Topic map](knowledge/fsl-topic-map.md)** · **[Contribute](CONTRIBUTING.md)**

</div>

---

Specialist agents and playbooks for Salesforce delivery that check official documentation before they answer. They run in Claude Code, OpenAI Codex, GitHub Copilot (CLI and VS Code), Gemini CLI and Antigravity, from one set of files. Field Service is the main focus: architecture, scheduling and optimization, preventive maintenance, mobile and offline, and service operations. Platform skills cover Apex, LWC, Flow, security, testing, packaging, releases and Jira-to-code delivery.

<table>
<tr>
<td width="33%" valign="top">

### 📖 Source-grounded

Every answer separates official guidance, what your repository shows, and assumptions. Sources are cited with the date they were checked.

</td>
<td width="33%" valign="top">

### 🛠️ Field Service first

Dedicated playbooks for scheduling, maintenance plans, mobile and operations, with API anchors read from the official guides.

</td>
<td width="33%" valign="top">

### 🔒 Safe by default

Reviewers are read-only. Deployment, activation, org writes and ticket updates need your explicit go-ahead.

</td>
</tr>
</table>

## 🚀 Quick start

Shell commands run in your terminal. Lines marked *in session* are typed inside the assistant. Every client, with user and project paths, PATH checks for Bash and PowerShell, and headless use, is in **[docs/clients.md](docs/clients.md)**.

**Claude Code** (shell)

```sh
claude plugin marketplace add Hcision/fsl-powerhouse
claude plugin install fsl-powerhouse@fsl-powerhouse
```

*In session*, the same works as `/plugin marketplace add Hcision/fsl-powerhouse` and `/plugin install fsl-powerhouse@fsl-powerhouse`.

**GitHub Copilot CLI** (shell)

```sh
copilot plugin marketplace add Hcision/fsl-powerhouse
copilot plugin install fsl-powerhouse@fsl-powerhouse
```

**Codex, Copilot in VS Code, Gemini CLI, Antigravity CLI** (shell). Clone once, then run the installer for your client (`py` instead of `python3` on Windows):

```sh
git clone https://github.com/Hcision/fsl-powerhouse ~/fsl-powerhouse
python3 ~/fsl-powerhouse/scripts/install.py --client codex          # or vscode, gemini, antigravity
python3 ~/fsl-powerhouse/scripts/install.py --client vscode --scope project --project ~/work/my-sfdx-app
```

**Any other assistant**: run the installer with `--client generic` and tell it to read `~/.fsl-powerhouse/AGENTS.md`. [AGENTS.md](AGENTS.md) explains how to load a specialist by reading its files.

Then, from your Salesforce DX project, try one of these:

> 💬 *"A field used in preventive maintenance is being renamed. Which Flow and Apex references are affected, what could break during Work Order generation, and what should I test?"*

> 💬 *"Use the FSL Powerhouse to review the scheduling flow in this repo. Determine which engine and policy it uses, verify the applicable Salesforce docs, and give me a test matrix."*

For ticket work, any tracker works. If Jira, Azure DevOps, GitHub Issues or another tool is connected to your assistant, give the ticket ID. If not, paste the ticket text or point to a file. No connection is required.

### Compatibility

Checked on 2026-12-01 with `scripts/verify_clients.py`, which installs into a throwaway home folder, checks discovery with each client's own commands, and runs the rename scenario of [examples/fsl-pm-fixture](examples/fsl-pm-fixture) with the copy of the dependency map that the client installed.

| Client | CLI version | Command tested | Result | Fallback |
| --- | --- | --- | --- | --- |
| Claude Code | 2.1.333 | `claude plugin validate . --strict`, `claude plugin install`, scenario | ✅ Plugin valid and enabled; scenario found all 5 expected references with file:line | — |
| OpenAI Codex CLI | 0.172.0 | `install.py --client codex`, `codex debug prompt-input`, scenario | ✅ 26/26 skills and 13/13 custom agents in the prompt; scenario passed | Plugin route: skills only |
| GitHub Copilot CLI | 1.0.117 | `copilot plugin install fsl-powerhouse@fsl-powerhouse`, `copilot skill list`, scenario | ✅ 26/26 skills listed, 13 agent files installed; scenario passed | `install.py --client copilot` |
| Copilot in VS Code | — | `install.py --client vscode --scope project` | ⚙️ Files written where the [VS Code docs](https://code.visualstudio.com/docs/copilot/customization/custom-agents) say; not opened in VS Code | Copilot CLI for headless runs |
| Gemini CLI | 0.71.1 | `install.py --client gemini`, `gemini skills list`, scenario | ✅ 26/26 skills enabled, 13 agents load with no error; scenario passed | — |
| Antigravity CLI | not installed | `install.py --client antigravity`, scenario | 📄 Files follow the [Antigravity docs](https://antigravity.google/docs/subagents); `agy` could not be installed here | AGENTS.md |
| Other assistants | — | `install.py --client generic` | 📄 Portable entry point | Paste the agent and skill files |

✅ exercised end to end, minus the model call. ⚙️ verified through configuration. 📄 verified against documentation only. No client could run a model in the test environment, which had no credentials: the headless runs (`claude -p`, `codex exec`, `copilot -p`, `gemini -p`) stopped at sign-in. Run `python3 scripts/verify_clients.py --live` on a signed-in machine to add that column.

## 🔎 Change impact

`tools/fslp_map` builds a dependency map of the Salesforce DX project you run it in: Apex, triggers, Flow XML, LWC, objects, fields, formulas, validation rules, permission sets, custom metadata and 2GP package boundaries. It refreshes from file hashes on every query, so it is never older than your files. Every edge points to a file and line.

```sh
python3 ~/.fsl-powerhouse/tools/fslp_map impact MaintenancePlan.Visit_Window_Days__c   # what uses this, and how it breaks
python3 ~/.fsl-powerhouse/tools/fslp_map diff --base origin/main                       # what a branch affects outside its diff
python3 ~/.fsl-powerhouse/tools/fslp_map explain --process preventive-maintenance-generation
python3 ~/.fsl-powerhouse/tools/fslp_map html                                          # searchable page in .fslp/map.html
```

In a clone, the path is `tools/fslp_map`; `pipx install git+https://github.com/Hcision/fsl-powerhouse` adds an `fslp-map` command. It flags what source cannot settle: strings read at run time, custom metadata values, managed-package behavior and fields defined only in the org. Those go to an org check. The `salesforce-dependency-map` skill teaches the agents to use it, and [tools/README.md](tools/README.md) has the details.

On the [fixture](examples/fsl-pm-fixture), renaming `MaintenancePlan.Visit_Window_Days__c` while updating two Apex classes reports what the diff missed: the record-triggered flow that sets the appointment window during work order generation (`Set_Appointment_Window.flow-meta.xml:10`), a formula, a validation rule, an LWC schema import, the permission set, a custom metadata record whose value names the field, the Queueable that builds dynamic SOQL from it (`GenerationAuditJob.cls:5`), and a class in another package with no declared dependency (`WorkOrderRouting.cls:4`).

## 🧭 How it works

```mermaid
flowchart LR
    U([You]) --> A
    subgraph Plugin [FSL Powerhouse]
        A[Agents<br/>13 specialists] --> S[Skills<br/>26 playbooks]
        S --> P[Research protocol]
        S --> R[API references]
        P --> C[Source catalog]
    end
    C --> D[(Official<br/>Salesforce docs)]
    A --> F([Findings with sources,<br/>evidence and open items])

    classDef you fill:#f59e0b,stroke:#b45309,color:#1f2937
    classDef core fill:#38bdf8,stroke:#0369a1,color:#0c1a2b
    classDef know fill:#a78bfa,stroke:#6d28d9,color:#1e1b4b
    classDef docs fill:#22c55e,stroke:#15803d,color:#052e16
    class U,F you
    class A,S core
    class P,R,C know
    class D docs
```

An agent preloads its playbooks, follows the research protocol to find the right official page, and reports what it verified and what it could not.

## 🤖 Agents

Thirteen specialists (13 agents). Your assistant delegates to them when it supports subagents, or you can name one.

| Agent | What it does | Mode |
| --- | --- | --- |
| `field-service-architect` | End-to-end Field Service design across data model, scheduling, maintenance, mobile and operations | ✏️ Can edit |
| `field-service-scheduling-reviewer` | Scheduling, appointment booking, policies, Gantt and optimization | 🔍 Read-only |
| `field-service-maintenance-reviewer` | Maintenance plans, recurrence, work order generation and volume | 🔍 Read-only |
| `field-service-mobile-reviewer` | Mobile app, offline sync and technician workflows | 🔍 Read-only |
| `field-service-operations-reviewer` | Service execution, inventory, asset coverage and customer engagement | 🔍 Read-only |
| `field-service-troubleshooter` | Diagnoses Field Service failures from symptoms | 🔍 Read-only |
| `salesforce-architect` | Architecture, integrations and standard-versus-custom fit | ✏️ Can edit |
| `apex-engineer` | Apex triggers, transactions, async jobs, integrations and tests | ✏️ Can edit |
| `lwc-engineer` | Lightning Web Components and Jest tests | ✏️ Can edit |
| `flow-specialist` | Flows and declarative configuration | ✏️ Can edit |
| `salesforce-security-reviewer` | Access, data visibility and defensive controls | 🔍 Read-only |
| `salesforce-qa-reviewer` | Acceptance criteria, regressions, tests and packaging readiness | 🔍 Read-only |
| `salesforce-release-analyst` | Seasonal releases, monthly updates and Field Service patches | 🔍 Read-only |

Read-only agents report findings, and the main session applies any change.

## 📚 Skills

26 skills: task-specific playbooks with evidence and validation requirements. Field Service is covered area by area, and the [topic map](knowledge/fsl-topic-map.md) shows which skill handles what.

<table>
<tr>
<th width="50%">🛠️ Field Service</th>
<th width="50%">⚡ Platform</th>
</tr>
<tr>
<td valign="top">

- `fsl-architecture`: product layers, lifecycle, limits 📎
- `fsl-workforce-territories`: resources, territories, shifts, capacity 📎
- `fsl-scheduling`: policies, booking, optimization 📎
- `fsl-dispatch-console`: Gantt, lists, custom actions 📎
- `fsl-preventive-maintenance`: plans, recurrence, generation 📎
- `fsl-mobile-offline`: mobile app, LWC offline, deep links 📎
- `fsl-operations`: work plans, service reports, closure 📎
- `fsl-inventory`: stock, requests, transfers, returns 📎
- `fsl-assets-entitlements`: assets, warranties, SLAs, contracts
- `fsl-customer-engagement`: live tracking, self-service booking 📎
- `fsl-security-licensing`: licenses, permission sets, sharing 📎
- `fsl-integration-data`: REST, actions, data loads, deployment 📎
- `fsl-analytics`: reports, dashboards, KPIs 📎
- `fsl-agentforce-ai`: agents and AI in Field Service 📎
- `fsl-troubleshooting`: symptom to documented cause 📎

</td>
<td valign="top">

- `apex-engineering`: triggers, limits, async, tests
- `lwc-engineering`: components, data, accessibility, Jest
- `flow-configuration`: flows and declarative automation
- `salesforce-architecture`: design decisions and integrations
- `salesforce-security`: sharing, CRUD/FLS, guest exposure

</td>
</tr>
<tr>
<th>🚢 Delivery</th>
<th>🌐 Knowledge</th>
</tr>
<tr>
<td valign="top">

- `salesforce-quality`: change review and repository audit, Code Analyzer, regression, 2GP
- `salesforce-dependency-map`: what a change affects across Apex, Flow, LWC, fields and packages
- `salesforce-ticket-delivery`: any ticket or pasted story to tested change
- `salesforce-release-watch`: release impact assessment

</td>
<td valign="top">

- `salesforce-live-docs`: answers from current official docs
- `salesforce-knowledge-grounding`: Lightning Knowledge and Agentforce Data Library

</td>
</tr>
</table>

📎 Ships a `reference.md` of facts read from official Salesforce pages, with the date and the links.

## 🌐 Live documentation

The plugin searches Salesforce's official websites when you ask about Field Service, Service Cloud, Agentforce or the platform. It needs web search and fetch access in your assistant. It starts with one precise search and up to two official pages per question, and reads more only when evidence is missing. No local import, index or refresh schedule is needed.

<details>
<summary><b>Salesforce Help articles</b></summary>

<br>

Articles on help.salesforce.com render in the browser only, so a plain web fetch often returns an empty page. The optional third-party [`sf-docs` skill](https://github.com/Jaganpro/sf-skills/tree/main/skills/sf-docs) (MIT) reads them through a headless browser.

```sh
npx skills add Jaganpro/sf-skills --skill sf-docs --agent claude-code -g
```

Its scripts need Playwright and a Chromium download. When it is installed, the research protocol uses it for pages that come back empty. Without it, the agents report the page as unverified.

</details>

<details>
<summary><b>Lightning Knowledge and Agentforce</b></summary>

<br>

Use the `salesforce-knowledge-grounding` skill to plan Lightning Knowledge article publishing, Agentforce Data Library setup and persona-based retrieval tests. For example, ask it to design a missing-part procedure for technicians and validate when the agent should answer or escalate.

Public Salesforce documentation is fetched live. Consulting your org's private Knowledge articles requires an authorized org connection.

</details>

## 🧱 What's inside

```text
fsl-powerhouse/
├── .claude-plugin/     Claude Code plugin and marketplace manifests
├── .github/plugin/     GitHub Copilot plugin manifest
├── AGENTS.md           portable entry point for any assistant
├── agents/             13 specialists
├── skills/             26 playbooks, 15 with a verified reference.md
├── knowledge/
│   ├── sources.json            curated official reference catalog
│   ├── fsl-topic-map.md        every Field Service area and its skill
│   ├── research-protocol.md    documentation workflow and research map
│   ├── standard-first.md       engineering judgment before custom code
│   └── release-baseline.md     release baseline and verified Field Service changes
├── adapters/           agent files generated for Codex, Copilot, Gemini and Antigravity
├── tools/fslp_map/     dependency map and change impact (Python, no dependencies)
├── scripts/            installer, adapter generator, client verification
├── examples/           SFDX fixture for the rename scenario
├── docs/clients.md     install and use in each client
└── tests/              catalog, manifest, adapter, installer and dependency map checks
```

## 🔧 Develop

Clone the repository and load the plugin in place from the directory containing it:

```sh
claude --plugin-dir ./fsl-powerhouse
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for how to add a topic or a verified fact. Validate before opening a pull request:

```sh
python3 scripts/build_adapters.py        # after editing anything in agents/
python3 -m unittest discover -s tests -v
claude plugin validate . --strict
```

## 🙏 Design references

[Craft Anything](https://github.com/storytold/craft-anything) informs the research-first workflow. [ECC](https://github.com/affaan-m/ECC) informs the modular agents and skills structure and the practice of writing a handoff before context compaction. [Ponytail](https://github.com/DietrichGebert/ponytail) by Dietrich Gebert (MIT) is the source of the standard-first ladder and the review format in `knowledge/standard-first.md` and `salesforce-quality`. [Understand Anything](https://github.com/Egonex-AI/Understand-Anything) by Yuxiang Lin (MIT) is the source of the dependency graph approach: fingerprint-based refresh, diff impact and a business-process view, reimplemented here as a deterministic parser for Salesforce metadata. The plugin uses original Salesforce playbooks.

Claude Code format references: [plugins](https://code.claude.com/docs/en/plugins-reference) and [plugin marketplaces](https://code.claude.com/docs/en/plugin-marketplaces).

## 📄 License

[MIT](LICENSE) © Hcision

<div align="center">
<sub>Not affiliated with or endorsed by Salesforce. Salesforce and Field Service are trademarks of Salesforce, Inc.</sub>
</div>
