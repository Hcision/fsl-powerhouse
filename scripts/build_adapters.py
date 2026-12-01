#!/usr/bin/env python3
"""Generate client-specific agent files from the canonical agents/*.md.

agents/ and skills/ are the single source of truth. This script writes thin
adapters for clients that use another agent format:

  adapters/codex/agents/<name>.toml          OpenAI Codex CLI custom agents
  adapters/copilot/agents/<name>.agent.md    GitHub Copilot CLI and VS Code custom agents
  adapters/gemini/agents/<name>.md           Gemini CLI subagents
  adapters/antigravity/agents/<name>.md      Antigravity CLI custom agents

Run it after editing an agent. `--check` fails when the files are out of date,
which the test suite uses to catch drift. Stdlib only.
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "adapters"
PREFIX = "fsl-powerhouse:"
GENERATED = "Generated from agents/{name}.md by scripts/build_adapters.py. Edit the canonical file, then rerun the script."

# Read-only reviewers keep Claude Code's guarantee in each client's own terms.
READ_ONLY_TOOLS = {
    "copilot": ["read", "search", "execute", "web"],
    "gemini": ["read_file", "read_many_files", "glob", "grep_search", "list_directory",
               "run_shell_command", "web_fetch", "google_web_search"],
    "antigravity": ["read_file", "run_command"],
}
EDIT_TOOLS = {
    # Copilot and Gemini give every tool when `tools` is omitted.
    "antigravity": ["read_file", "edit_file", "write_file", "run_command"],
}


def parse_agent(path):
    text = path.read_text(encoding="utf-8")
    match = re.match(r"^---\n(.+?)\n---\n(.*)$", text, re.S)
    fields, key = {}, None
    for line in match[1].splitlines():
        if line.startswith("  - "):
            fields[key].append(line[4:].strip())
        else:
            key, _, value = line.partition(": ")
            key = key.rstrip(":")
            fields[key] = value.strip() if value else []
    skills = [s[len(PREFIX):] if s.startswith(PREFIX) else s for s in fields.get("skills", [])]
    return {
        "name": fields["name"],
        "description": fields["description"],
        "skills": skills,
        "read_only": "disallowedTools" in fields,
        "body": match[2].strip() + "\n",
    }


def portable_body(agent):
    """Claude Code preloads skills; elsewhere the agent loads them itself."""
    names = ", ".join(agent["skills"])
    body = re.sub(
        r"Your playbooks \([^)]*\) are preloaded\. If one is missing from your context, read "
        r"`\$\{CLAUDE_PLUGIN_ROOT\}/skills/<name>/SKILL\.md` before starting\.",
        "Your playbooks are the FSL Powerhouse skills " + names + ". Before starting, load each one: "
        "invoke it by name if your skill list shows it, otherwise read "
        "`${CLAUDE_PLUGIN_ROOT}/skills/<name>/SKILL.md`. `${CLAUDE_PLUGIN_ROOT}` is the FSL Powerhouse folder "
        "that holds `skills/`, `agents/`, `knowledge/` and `tools/`.",
        agent["body"], count=1)
    assert body != agent["body"], "agent {} lost its playbook sentence".format(agent["name"])
    if agent["read_only"]:
        body += "\nDo not create, edit or delete files other than the dependency map's own `.fslp/` cache.\n"
    return body


def yaml_str(value):
    return json.dumps(value, ensure_ascii=False)


def toml_str(value):
    return json.dumps(value, ensure_ascii=False)


def codex(agent):
    body = portable_body(agent)
    assert "'''" not in body
    lines = [
        "# " + GENERATED.format(name=agent["name"]),
        "name = " + toml_str(agent["name"]),
        "description = " + toml_str(agent["description"]),
    ]
    if agent["read_only"]:
        lines.append('sandbox_mode = "read-only"')
    lines.append("developer_instructions = '''\n" + body + "'''")
    return "\n".join(lines) + "\n"


def markdown(agent, extra):
    lines = ["---", "name: " + agent["name"], "description: " + yaml_str(agent["description"])]
    for key, value in extra:
        if isinstance(value, list):
            lines.append(key + ":")
            lines += ["  - " + yaml_str(v) for v in value]
        else:
            lines.append("{}: {}".format(key, value))
    lines += ["---", "", "<!-- " + GENERATED.format(name=agent["name"]) + " -->", ""]
    return "\n".join(lines) + portable_body(agent)


def copilot(agent):
    extra = [("tools", READ_ONLY_TOOLS["copilot"])] if agent["read_only"] else []
    return markdown(agent, extra)


def gemini(agent):
    extra = [("tools", READ_ONLY_TOOLS["gemini"])] if agent["read_only"] else []
    return markdown(agent, extra)


def antigravity(agent):
    tools = READ_ONLY_TOOLS["antigravity"] if agent["read_only"] else EDIT_TOOLS["antigravity"]
    extra = [
        ("tools", tools),
        ("skills", ["${CLAUDE_PLUGIN_ROOT}/skills/" + s for s in agent["skills"]]),
        ("subagent", "true"),
        ("mainAgent", "true"),
    ]
    return markdown(agent, extra)


TARGETS = {
    "codex": (codex, "{}.toml"),
    "copilot": (copilot, "{}.agent.md"),
    "gemini": (gemini, "{}.md"),
    "antigravity": (antigravity, "{}.md"),
}


def render(root=ROOT):
    files = {}
    for path in sorted((root / "agents").glob("*.md")):
        agent = parse_agent(path)
        for client, (fn, pattern) in TARGETS.items():
            files[Path("adapters") / client / "agents" / pattern.format(agent["name"])] = fn(agent)
    return files


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="fail if adapters/ is out of date")
    args = parser.parse_args(argv)
    files = render()
    expected = set(files)
    existing = {p.relative_to(ROOT) for p in OUT.glob("*/agents/*") if p.is_file()} if OUT.exists() else set()
    stale = sorted(str(p) for p in expected if not (ROOT / p).is_file()
                   or (ROOT / p).read_text(encoding="utf-8") != files[p])
    extra = sorted(str(p) for p in existing - expected)
    if args.check:
        if stale or extra:
            print("Adapters are out of date. Run: python3 scripts/build_adapters.py")
            for p in stale + extra:
                print("  " + p)
            return 1
        print("Adapters are up to date ({} files).".format(len(files)))
        return 0
    for rel, content in files.items():
        target = ROOT / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")
    for rel in extra:
        (ROOT / rel).unlink()
    print("Wrote {} adapter files, removed {}.".format(len(files), len(extra)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
