# Install and use FSL Powerhouse in each AI client

One copy of the instructions serves every client. `skills/` and `agents/` are the source. Each client gets a thin layer on top: the Claude Code plugin manifest, a Copilot plugin manifest, and generated agent files in `adapters/`.

In the steps below:

- **Shell** blocks run in your terminal: Bash on Linux and macOS, PowerShell on Windows.
- **In session** blocks are typed inside the assistant after you start it, never in the terminal.
- `~/work/my-sfdx-app` stands for your own Salesforce DX project, the folder with `sfdx-project.json`. It is separate from FSL Powerhouse.

The task used everywhere is the rename scenario. Copy it once:

```text
A field used in preventive maintenance is being renamed: MaintenancePlan.Visit_Window_Days__c becomes Visit_Window_In_Days__c. Which Flow and Apex references are affected, what could break during Work Order generation, and what should I test? Use the salesforce-dependency-map skill and cite file:line.
```

To try it without your own project, use the fixture: copy `examples/fsl-pm-fixture` somewhere, run `git init`, commit, then `git apply rename.patch`.

## Before you start

You need Python 3.9 or later for the dependency map and the installer, and Git.

**Shell (Bash)**

```sh
python3 --version && git --version
command -v claude codex copilot gemini agy           # which assistants are on PATH
echo "$PATH" | tr ':' '\n'                           # folders searched for commands
npm prefix -g                                        # npm installs commands in <this>/bin
```

**Shell (PowerShell)**

```powershell
py --version; git --version
Get-Command claude, codex, copilot, gemini, agy -ErrorAction SilentlyContinue | Select-Object Name, Source
$env:Path -split ';'
npm prefix -g                                        # npm installs commands in this folder
```

If an assistant installs but its command is not found, add the folder it was installed to (for npm, the folder printed by `npm prefix -g`, plus `/bin` on Linux and macOS) to PATH, then open a new terminal.

Every client except Claude Code uses the installer, so clone FSL Powerhouse once:

```sh
git clone https://github.com/Hcision/fsl-powerhouse ~/fsl-powerhouse
```

```powershell
git clone https://github.com/Hcision/fsl-powerhouse $HOME\fsl-powerhouse
```

The installer (`scripts/install.py`) copies the shared files to `~/.fsl-powerhouse`, or to `<project>/.fsl-powerhouse` with `--scope project`, then copies skills and agents to where the client looks for them. At project scope, paths are written relative to the project, so you can commit them for your team. `--uninstall` removes exactly what it wrote, `--dry-run` shows it first, and it refuses to overwrite a skill or agent it did not install. Update later with `git -C ~/fsl-powerhouse pull` and the same install command. On Windows, write `py` where these steps say `python3`, and `$HOME\fsl-powerhouse\scripts\install.py` for the path.

Install each client in one way only. Several clients also read `~/.agents/skills`, so two installs can show a skill twice.

## Claude Code

Executable: `claude`. Plugin format: native. Docs: [plugins](https://code.claude.com/docs/en/plugins-reference).

**Install (shell)**

```sh
claude plugin marketplace add Hcision/fsl-powerhouse
claude plugin install fsl-powerhouse@fsl-powerhouse                    # user level
claude plugin install fsl-powerhouse@fsl-powerhouse --scope project    # this project, shared through .claude/settings.json
```

Or **in session**: `/plugin marketplace add Hcision/fsl-powerhouse`, then `/plugin install fsl-powerhouse@fsl-powerhouse`.

**Confirm (shell)** `claude plugin list` shows `fsl-powerhouse` enabled. **In session**, `/agents` lists the 13 specialists.

**Run the task (shell)**

```sh
cd ~/work/my-sfdx-app
claude --agent fsl-powerhouse:field-service-maintenance-reviewer -p "<the task above>"
```

Plugin agents are named `fsl-powerhouse:<agent>`. You can also leave `--agent` out and name the specialist in the prompt.

## OpenAI Codex CLI

Executable: `codex` (`npm install -g @openai/codex`). Docs: [skills](https://developers.openai.com/codex/skills).

**Install (shell)**

```sh
python3 ~/fsl-powerhouse/scripts/install.py --client codex                                          # ~/.agents/skills and ~/.codex/agents
python3 ~/fsl-powerhouse/scripts/install.py --client codex --scope project --project ~/work/my-sfdx-app   # .agents/skills and .codex/agents
```

`CODEX_HOME` moves `~/.codex` if you set it. The 13 specialists become Codex custom agents, and the read-only ones run with `sandbox_mode = "read-only"`. Skills only, without the agents, are also available as a plugin: `codex plugin marketplace add Hcision/fsl-powerhouse` then `codex plugin add fsl-powerhouse@fsl-powerhouse`.

**Confirm.** In a shell, `codex debug prompt-input "hi"` prints what Codex would send, without signing in: the 26 skills appear with their `SKILL.md` paths and the 13 agents appear as agent types. **In session**, `/skills` lists the skills; mention one with `$salesforce-dependency-map`.

**Run the task (shell)**

```sh
cd ~/work/my-sfdx-app
codex exec -s read-only "Use the field-service-maintenance-reviewer agent. <the task above>"
```

## GitHub Copilot CLI

Executable: `copilot` (`npm install -g @github/copilot`). Docs: [CLI plugin reference](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-plugin-reference), [skills](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/cloud-agent/create-skills).

**Install (shell)**, as a plugin (skills and agents):

```sh
copilot plugin marketplace add Hcision/fsl-powerhouse
copilot plugin install fsl-powerhouse@fsl-powerhouse
```

Or with the installer, user level (`~/.copilot/skills`, `~/.copilot/agents`, moved by `COPILOT_HOME`) or project level (`.github/skills`, `.github/agents`):

```sh
python3 ~/fsl-powerhouse/scripts/install.py --client copilot
python3 ~/fsl-powerhouse/scripts/install.py --client copilot --scope project --project ~/work/my-sfdx-app
```

**Confirm (shell)** `copilot skill list` shows the 26 skills under plugin or personal skills. **In session**, `/agent` lists the specialists.

**Run the task (shell)**

```sh
cd ~/work/my-sfdx-app
copilot --agent field-service-maintenance-reviewer -p "<the task above>"
```

Read-only specialists only get the `read`, `search`, `execute` and `web` tools.

## GitHub Copilot in VS Code

VS Code reads the same files as Copilot CLI. Docs: [custom agents](https://code.visualstudio.com/docs/copilot/customization/custom-agents), [skills](https://code.visualstudio.com/docs/copilot/customization/agent-skills).

**Install (shell)**, into the project so the whole team gets it:

```sh
python3 ~/fsl-powerhouse/scripts/install.py --client vscode --scope project --project ~/work/my-sfdx-app
```

This writes `.github/agents/*.agent.md`, `.github/skills/` and `.fsl-powerhouse/`. For every project instead, use `--client copilot` at user level (`~/.copilot/agents` and `~/.copilot/skills`).

**Confirm (in VS Code)** Open the project, open Chat, and pick `field-service-maintenance-reviewer` in the agent picker. Type `/skills` to see the skills.

**Run the task** Paste the task into Chat with that agent selected. VS Code has no headless mode; use Copilot CLI for scripts.

## Google Antigravity CLI

Executable: `agy`. Google's Gemini CLI documentation now points new users to Antigravity CLI. Docs: [custom subagents](https://antigravity.google/docs/subagents), [plugins and skills](https://antigravity.google/docs/cli/plugins).

**Install Antigravity CLI (shell)**

```sh
curl -fsSL https://antigravity.google/cli/install.sh | bash
```

```powershell
irm https://antigravity.google/cli/install.ps1 | iex
```

**Install FSL Powerhouse (shell)**

```sh
python3 ~/fsl-powerhouse/scripts/install.py --client antigravity                                          # ~/.gemini/antigravity-cli/skills and ~/.gemini/config/agents
python3 ~/fsl-powerhouse/scripts/install.py --client antigravity --scope project --project ~/work/my-sfdx-app   # .agents/skills and .agents/agents
```

**Confirm (in session)** `/agents` lists the specialists under Available, and `/skills` lists the skills.

**Run the task (shell)**

```sh
cd ~/work/my-sfdx-app
agy -p "Use the field-service-maintenance-reviewer agent. <the task above>"
```

Read-only specialists get only `read_file` and `run_command`. Antigravity was not available in the test environment, so this integration is checked against the documentation only.

## Gemini CLI

Executable: `gemini` (`npm install -g @google/gemini-cli`). Docs: [skills](https://geminicli.com/docs/cli/using-agent-skills/), [subagents](https://geminicli.com/docs/core/subagents).

**Install (shell)**

```sh
python3 ~/fsl-powerhouse/scripts/install.py --client gemini                                          # ~/.gemini/skills and ~/.gemini/agents
python3 ~/fsl-powerhouse/scripts/install.py --client gemini --scope project --project ~/work/my-sfdx-app   # .gemini/skills and .gemini/agents
```

There is no Gemini extension manifest on purpose: an extension loads its `agents/` folder, which holds the Claude Code format that Gemini rejects. Gemini ignores project agents until you trust the folder.

**Confirm (shell)** `gemini skills list` shows the 26 skills as Enabled and no "Failed to load agent" line. **In session**, `/agents` lists the specialists.

**Run the task (shell)**

```sh
cd ~/work/my-sfdx-app
gemini -p "Use the field-service-maintenance-reviewer subagent. <the task above>"
```

## Any other assistant

```sh
python3 ~/fsl-powerhouse/scripts/install.py --client generic
```

This copies the shared files to `~/.fsl-powerhouse` without touching any assistant. Then tell the assistant:

```text
Read ~/.fsl-powerhouse/AGENTS.md and follow it. Act as field-service-maintenance-reviewer. <the task above>
```

[AGENTS.md](../AGENTS.md) explains how to load a specialist and its playbooks by reading files, which works in any tool that can read files. Without file access, paste `agents/<name>.md` and the `SKILL.md` files it lists.

## The dependency map without any assistant

The map is a Python script with no dependencies. It runs from any of the installed copies:

```sh
cd ~/work/my-sfdx-app
python3 ~/.fsl-powerhouse/tools/fslp_map diff --base origin/main
python3 ~/.fsl-powerhouse/tools/fslp_map impact MaintenancePlan.Visit_Window_Days__c
python3 ~/.fsl-powerhouse/tools/fslp_map html          # .fslp/map.html
```

Or install it as a command: `pipx install git+https://github.com/Hcision/fsl-powerhouse`, then `fslp-map …`.

## Check your own setup

`scripts/verify_clients.py` installs FSL Powerhouse into a throwaway home folder for every client on PATH, checks discovery, and runs the rename scenario with each installed copy. Your real configuration is not touched. Add `--live` to also run the headless command, which needs each client to be signed in.

```sh
python3 ~/fsl-powerhouse/scripts/verify_clients.py --live
```
