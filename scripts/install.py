#!/usr/bin/env python3
"""Install FSL Powerhouse skills and specialist agents for an AI coding assistant.

Usage (shell):
  python3 scripts/install.py --client codex                 # user level
  python3 scripts/install.py --client copilot --scope project --project ~/work/my-sfdx-app
  python3 scripts/install.py --client gemini --uninstall

Clients: codex, copilot (Copilot CLI and VS Code), gemini, antigravity, generic.
For Claude Code, use the plugin marketplace instead; the script prints the commands.

What it does:
  1. Copies skills/, agents/, knowledge/, tools/ and AGENTS.md into a home folder:
     ~/.fsl-powerhouse (user scope) or <project>/.fsl-powerhouse (project scope).
  2. Copies every skill into the client's skill folder and the generated agent
     adapters (adapters/<client>/agents) into the client's agent folder.
  3. Rewrites ${CLAUDE_PLUGIN_ROOT} and ${CLAUDE_SKILL_DIR} to real paths: absolute
     at user scope, relative to the project root at project scope, so a project
     install can be committed and shared.
  4. Records every file it wrote, so --uninstall removes exactly those files.
It refuses to overwrite a skill or agent it did not install, unless --force.
Stdlib only, Python 3.9+, works on Linux, macOS and Windows.
"""

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
HOME_NAME = ".fsl-powerhouse"
RECORD = "installed.json"
TEXT_SUFFIXES = {".md", ".toml", ".json", ".txt", ".py", ".html"}
PAYLOAD = ["skills", "agents", "knowledge", "tools", "AGENTS.md", "LICENSE"]


def env_home(var, default):
    value = os.environ.get(var)
    return Path(value).expanduser() if value else Path.home() / default


def client_dirs(client, scope, project):
    """Return (skills_dir, agents_dir) for a client, following each tool's documentation."""
    user = scope == "user"
    base = Path.home() if user else project
    if client == "codex":
        # Skills: .agents/skills (repo) or ~/.agents/skills. Agents: .codex/agents or $CODEX_HOME/agents.
        return (base / ".agents" / "skills",
                (env_home("CODEX_HOME", ".codex") if user else project / ".codex") / "agents")
    if client in ("copilot", "vscode"):
        if user:
            home = env_home("COPILOT_HOME", ".copilot")
            return home / "skills", home / "agents"
        return project / ".github" / "skills", project / ".github" / "agents"
    if client == "gemini":
        return base / ".gemini" / "skills", base / ".gemini" / "agents"
    if client == "antigravity":
        if user:
            return (Path.home() / ".gemini" / "antigravity-cli" / "skills",
                    Path.home() / ".gemini" / "config" / "agents")
        return project / ".agents" / "skills", project / ".agents" / "agents"
    if client == "generic":
        return None, None
    raise SystemExit("Unknown client: " + client)


def adapter_name(client):
    return "copilot" if client == "vscode" else client


def rewrite(text, root_ref, skill_ref=None):
    text = text.replace("${CLAUDE_PLUGIN_ROOT}", root_ref)
    if skill_ref is not None:
        text = text.replace("${CLAUDE_SKILL_DIR}", skill_ref)
    return text


def ref(path, scope, project):
    """How installed files point to a path: absolute for a user, project-relative for a project."""
    if scope == "project":
        return Path(os.path.relpath(path, project)).as_posix()
    return path.as_posix()


def copy_file(src, dst, root_ref, skill_ref, written, dry):
    if not dry:
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix in TEXT_SUFFIXES:
            text = src.read_text(encoding="utf-8")
            dst.write_text(rewrite(text, root_ref, skill_ref), encoding="utf-8", newline="\n")
        else:
            shutil.copyfile(src, dst)
    written.append(str(dst))


def load_record(home):
    try:
        return json.loads((home / RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_record(home, record, dry):
    if not dry:
        home.mkdir(parents=True, exist_ok=True)
        (home / RECORD).write_text(json.dumps(record, indent=1, sort_keys=True), encoding="utf-8")


def owned(record):
    return {f for files in record.values() for f in files}


def check_free(paths, record, force):
    mine = owned(record)
    clashes = [str(p) for p in paths if p.exists() and str(p) not in mine
               and not any(f.startswith(str(p) + os.sep) or f.startswith(str(p) + "/") for f in mine)]
    if clashes and not force:
        raise SystemExit("These already exist and were not installed by FSL Powerhouse:\n  "
                         + "\n  ".join(clashes) + "\nRemove them or rerun with --force.")


def remove(files, dry, stops):
    """Delete files, then the folders they leave empty, never climbing to a folder in stops."""
    stops = {Path(s) for s in stops}
    for f in sorted(set(files), key=len, reverse=True):
        p = Path(f)
        if p.is_file() and not dry:
            p.unlink()
        for parent in p.parents:
            if parent in stops:
                break
            try:
                if dry or any(parent.iterdir()):
                    break
                parent.rmdir()
            except OSError:
                break


def install(args):
    scope, client = args.scope, args.client
    project = Path(args.project).expanduser().resolve() if args.project else Path.cwd()
    if scope == "project" and not (project / "sfdx-project.json").is_file() and not args.force:
        raise SystemExit("{} has no sfdx-project.json. Pass --project <your SFDX project> or --force.".format(project))
    home = (Path.home() if scope == "user" else project) / HOME_NAME
    record = load_record(home)
    key = client + ":" + scope

    if args.uninstall:
        files = record.pop(key, [])
        if not files:
            print("Nothing recorded for {} at {} scope.".format(client, scope))
            return 0
        skills_dir, agents_dir = client_dirs(client, scope, project)
        remove(files, args.dry_run, [skills_dir, agents_dir])
        message = "Removed {} files for {} ({} scope).".format(len(files), client, scope)
        if set(record) <= {"payload"}:
            # Last client gone: remove the shared files too.
            remove(record.get("payload", []) + [str(home / RECORD)], args.dry_run, [home.parent])
            message += " Removed the shared files in " + str(home) + "."
        else:
            save_record(home, record, args.dry_run)
        print(("Would do: " if args.dry_run else "") + message)
        return 0

    root_ref = ref(home, scope, project)
    written = []
    # 1. The shared payload that skills and agents point to.
    for item in PAYLOAD:
        src = SOURCE / item
        sources = [src] if src.is_file() else [p for p in sorted(src.rglob("*")) if p.is_file()
                                                and "__pycache__" not in p.parts]
        for path in sources:
            rel = path.relative_to(SOURCE)
            skill_ref = None
            if rel.parts[0] == "skills":
                skill_ref = ref(home / "skills" / rel.parts[1], scope, project)
            # AGENTS.md explains the variables, so it keeps them literally.
            copy_file(path, home / rel, "${CLAUDE_PLUGIN_ROOT}" if item == "AGENTS.md" else root_ref,
                      skill_ref, written, args.dry_run)
    gitignore = home / ".gitignore"
    if scope == "project" and not args.dry_run:
        home.mkdir(parents=True, exist_ok=True)
        gitignore.write_text("installed.json\n", encoding="utf-8")
    record["payload"] = sorted(set(record.get("payload", [])) | set(written) | ({str(gitignore)} if scope == "project" else set()))

    # 2. Skills and agents where the client discovers them.
    skills_dir, agents_dir = client_dirs(client, scope, project)
    client_files = []
    if skills_dir is not None:
        skills = sorted(p.parent for p in (SOURCE / "skills").glob("*/SKILL.md"))
        agents = sorted((SOURCE / "adapters" / adapter_name(client) / "agents").glob("*"))
        if not agents:
            raise SystemExit("No adapters for {}. Run: python3 scripts/build_adapters.py".format(client))
        clients = {k: v for k, v in record.items() if k != "payload"}
        check_free([skills_dir / s.name for s in skills] + [agents_dir / a.name for a in agents], clients, args.force)
        for skill in skills:
            skill_ref = ref(skills_dir / skill.name, scope, project)
            for path in sorted(skill.rglob("*")):
                if path.is_file():
                    copy_file(path, skills_dir / skill.name / path.relative_to(skill), root_ref, skill_ref,
                              client_files, args.dry_run)
        for agent in agents:
            copy_file(agent, agents_dir / agent.name, root_ref, None, client_files, args.dry_run)
        stale = set(record.get(key, [])) - set(client_files)
        remove(stale, args.dry_run, [skills_dir, agents_dir])
        record[key] = sorted(client_files)
    save_record(home, record, args.dry_run)

    verb = "Would install" if args.dry_run else "Installed"
    print("{} FSL Powerhouse for {} ({} scope).".format(verb, client, scope))
    print("  Shared files: " + str(home))
    if skills_dir is not None:
        print("  Skills:       {} ({} skills)".format(skills_dir, len(list((SOURCE / "skills").glob("*/SKILL.md")))))
        print("  Agents:       {} ({} agents)".format(agents_dir, len(list((SOURCE / "agents").glob("*.md")))))
    print("  Entry point:  " + str(home / "AGENTS.md"))
    print("Next: " + NEXT[adapter_name(client)])
    return 0


NEXT = {
    "codex": "start `codex` in your Salesforce project, type /skills, or ask for $salesforce-dependency-map.",
    "copilot": "run `copilot skill list` in your Salesforce project, then `copilot --agent salesforce-qa-reviewer`.",
    "gemini": "run `gemini skills list`, then start `gemini` in your Salesforce project and type /agents.",
    "antigravity": "start `agy` in your Salesforce project and type /agents and /skills.",
    "generic": "tell your assistant to read AGENTS.md in the folder above and follow it.",
}

CLAUDE = """Claude Code installs FSL Powerhouse as a plugin. Run these inside a Claude Code session:
  /plugin marketplace add Hcision/fsl-powerhouse
  /plugin install fsl-powerhouse@fsl-powerhouse
Or from a shell:
  claude plugin marketplace add Hcision/fsl-powerhouse
  claude plugin install fsl-powerhouse@fsl-powerhouse"""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[1], formatter_class=argparse.RawDescriptionHelpFormatter,
                                     epilog="\n".join(__doc__.split("\n")[2:]))
    parser.add_argument("--client", required=True,
                        choices=["claude", "codex", "copilot", "vscode", "gemini", "antigravity", "generic"])
    parser.add_argument("--scope", choices=["user", "project"], default="user")
    parser.add_argument("--project", help="Salesforce DX project folder for --scope project (default: current folder)")
    parser.add_argument("--uninstall", action="store_true", help="remove the files this script installed")
    parser.add_argument("--force", action="store_true", help="overwrite skills or agents that already exist")
    parser.add_argument("--dry-run", action="store_true", help="show what would happen without writing")
    args = parser.parse_args(argv)
    if args.client == "claude":
        print(CLAUDE)
        return 0
    return install(args)


if __name__ == "__main__":
    sys.exit(main())
