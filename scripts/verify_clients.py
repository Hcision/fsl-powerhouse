#!/usr/bin/env python3
"""Install FSL Powerhouse into each AI client found on PATH and prove it works.

For every client it (1) installs into a throwaway home folder, (2) checks that
the client itself discovers the skills and agents, using commands that need no
sign-in, and (3) runs the rename scenario from examples/fsl-pm-fixture with
the copy of the dependency map that the client installed. With --live it also
runs a headless prompt, which needs the client to be signed in.

Prints a Markdown compatibility table. Your real home folder is never touched.

  python3 scripts/verify_clients.py [--live] [--only codex,gemini]
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples" / "fsl-pm-fixture"
SKILLS = sorted(p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md"))
AGENTS = sorted(p.stem for p in (ROOT / "agents").glob("*.md"))
QUESTION = ("A field used in preventive maintenance is being renamed: MaintenancePlan.Visit_Window_Days__c "
            "becomes Visit_Window_In_Days__c (see rename.patch). Which Flow and Apex references are affected, "
            "what could break during Work Order generation, and what should I test? Use the "
            "salesforce-dependency-map skill and cite file:line.")
# What a correct answer must contain: actual references, with locations, including one outside the diff.
EXPECTED = [
    ("flow outside the diff", "flow:Set_Appointment_Window", "Set_Appointment_Window.flow-meta.xml:10"),
    ("dynamic Apex via custom metadata", "apex:GenerationAuditJob", "GenerationAuditJob.cls:5"),
    ("config record to update", "cmdt:Generation_Setting.Default", "Generation_Setting.Default.md-meta.xml:7"),
    ("caller in another package", "apex:WorkOrderRouting", "WorkOrderRouting.cls:4"),
    ("trigger in Work Order generation", "trigger:WorkOrderTrigger", "WorkOrderTrigger.trigger"),
]


def run(cmd, env, cwd=None, timeout=180):
    try:
        out = subprocess.run(cmd, env=env, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                             stdin=subprocess.DEVNULL)
        return out.returncode, out.stdout + out.stderr
    except (OSError, subprocess.TimeoutExpired) as error:
        return 1, str(error)


def version(binary, env):
    code, out = run([binary, "--version"], env)
    lines = [l for l in out.splitlines() if re.search(r"\d+\.\d+", l)]
    return lines[0].strip() if code == 0 and lines else "?"


def make_project(base):
    project = base / "sfdx-app"
    shutil.copytree(FIXTURE, project)
    git = ["git", "-c", "user.name=verify", "-c", "user.email=verify@example.com"]
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "base"], ["apply", "rename.patch"]):
        subprocess.run(git + args, cwd=project, check=True, capture_output=True)
    return project


def scenario(tool, project, env):
    code, out = run([sys.executable, str(tool), "--json", "diff", "--base", "HEAD"], env, cwd=project)
    if code != 0:
        return False, "fslp-map failed: " + out[-200:]
    report = json.loads(out)
    found = []
    for section in ("removed_impact", "changed_impact"):
        part = report.get(section) or {}
        for row in part.get("direct", []) + part.get("indirect", []):
            found.append("{} {}".format(row.get("component"), row.get("location")))
    text = "\n".join(found)
    missing = [label for label, node, where in EXPECTED if node not in text or where not in text]
    if missing:
        return False, "missing: " + ", ".join(missing)
    return True, "{} expected references found with file:line".format(len(EXPECTED))


def installer(client, env):
    return run([sys.executable, str(ROOT / "scripts" / "install.py"), "--client", client], env)


def check_claude(binary, env, home, project):
    code, out = run([binary, "plugin", "validate", str(ROOT), "--strict"], env)
    if code != 0:
        return False, "validate failed", None
    run([binary, "plugin", "marketplace", "add", str(ROOT)], env)
    code, out = run([binary, "plugin", "install", "fsl-powerhouse@fsl-powerhouse"], env)
    tools = list((home / ".claude" / "plugins" / "cache").glob("*/fsl-powerhouse/*/tools/fslp_map"))
    ok = code == 0 and bool(tools)
    return ok, "plugin validate --strict, plugin install: " + ("enabled" if ok else out[-150:]), tools[0] if tools else None


def check_codex(binary, env, home, project):
    code, out = installer("codex", env)
    if code != 0:
        return False, out[-200:], None
    code, prompt = run([binary, "debug", "prompt-input", "hi"], env, cwd=project)
    prompt = prompt.replace("\\n", "\n")
    skills = sum(1 for s in SKILLS if s + "/SKILL.md" in prompt)
    agents = sum(1 for a in AGENTS if re.search(re.escape(a) + r": \{", prompt))
    ok = skills == len(SKILLS) and agents == len(AGENTS)
    return ok, "debug prompt-input: {}/{} skills, {}/{} agents".format(skills, len(SKILLS), agents, len(AGENTS)), \
        home / ".fsl-powerhouse" / "tools" / "fslp_map"


def check_copilot(binary, env, home, project):
    code, out = run([binary, "plugin", "install", str(ROOT)], env)
    if code != 0:
        return False, out[-200:], None
    code, out = run([binary, "skill", "list"], env, cwd=project)
    skills = sum(1 for s in SKILLS if re.search(r"^\s*" + re.escape(s) + r" - ", out, re.M))
    plugin = next((home / ".copilot" / "installed-plugins").glob("*/fsl-powerhouse*"), None)
    agents = len(list(plugin.glob("adapters/copilot/agents/*.agent.md"))) if plugin else 0
    ok = skills == len(SKILLS) and agents == len(AGENTS)
    return ok, "plugin install, skill list: {}/{} skills; {} agent files in the plugin".format(
        skills, len(SKILLS), agents), plugin / "tools" / "fslp_map" if plugin else None


def check_gemini(binary, env, home, project):
    code, out = installer("gemini", env)
    if code != 0:
        return False, out[-200:], None
    code, out = run([binary, "skills", "list"], env, cwd=project)
    skills = sum(1 for s in SKILLS if re.search(r"^" + re.escape(s) + r" \[Enabled\]", out, re.M))
    errors = len(re.findall(r"Failed to load agent", out))
    ok = skills == len(SKILLS) and errors == 0
    return ok, "skills list: {}/{} skills; {} agent load errors".format(skills, len(SKILLS), errors), \
        home / ".fsl-powerhouse" / "tools" / "fslp_map"


def check_antigravity(binary, env, home, project):
    code, out = installer("antigravity", env)
    if code != 0:
        return False, out[-200:], None
    code, out = run([binary, "plugin", "list"], env, cwd=project)
    return code == 0, "installed; agy plugin list exit {}".format(code), home / ".fsl-powerhouse" / "tools" / "fslp_map"


CLIENTS = {
    "claude": ("claude", check_claude, ["-p", QUESTION]),
    "codex": ("codex", check_codex, ["exec", "--skip-git-repo-check", "-s", "read-only", QUESTION]),
    "copilot": ("copilot", check_copilot, ["--agent", "salesforce-qa-reviewer", "-p", QUESTION]),
    "gemini": ("gemini", check_gemini, ["-p", QUESTION]),
    "antigravity": ("agy", check_antigravity, ["-p", QUESTION]),
}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--live", action="store_true", help="also run a headless prompt (needs sign-in)")
    parser.add_argument("--only", help="comma-separated clients")
    args = parser.parse_args(argv)
    wanted = args.only.split(",") if args.only else list(CLIENTS)
    rows = []
    for client in wanted:
        binary_name, check, headless = CLIENTS[client]
        binary = shutil.which(binary_name)
        if not binary:
            rows.append((client, "not installed", "-", "-", "-", "not run"))
            continue
        with tempfile.TemporaryDirectory(prefix="fslp-verify-", ignore_cleanup_errors=True) as tmp:
            home = Path(tmp) / "home"
            home.mkdir()
            env = dict(os.environ, HOME=str(home), USERPROFILE=str(home))
            for var in ("CODEX_HOME", "COPILOT_HOME", "CLAUDE_CONFIG_DIR"):
                env.pop(var, None)
            project = make_project(Path(tmp))
            ok, detail, tool = check(binary, env, home, project)
            if tool and Path(tool).is_dir():
                passed, result = scenario(tool, project, env)
            else:
                passed, result = False, "no installed dependency map found"
            live = "not run"
            if args.live:
                code, out = run([binary] + headless, env, cwd=project, timeout=120)
                live = "pass" if code == 0 and "Set_Appointment_Window" in out else "fail: " + out.strip()[-120:]
            rows.append((client, version(binary, env), ("pass: " if ok else "FAIL: ") + detail,
                         ("pass: " if passed else "FAIL: ") + result, " ".join([binary_name] + headless[:-1]) + " \"…\"",
                         live))
    print("| Client | CLI version | Install and discovery | Rename scenario (installed copy) | Headless command | Live model run |")
    print("| --- | --- | --- | --- | --- | --- |")
    for row in rows:
        print("| " + " | ".join(str(c).replace("|", "/").replace("\n", " ") for c in row) + " |")
    return 0 if all("FAIL" not in r[2] + r[3] for r in rows if r[1] != "not installed") else 1


if __name__ == "__main__":
    sys.exit(main())
