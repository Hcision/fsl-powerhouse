"""Checks for the multi-client adapters, the installer and the portable entry point."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_adapters  # noqa: E402

AGENTS = sorted(p.stem for p in (ROOT / "agents").glob("*.md"))
SKILLS = sorted(p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md"))
CLIENT_LAYOUT = {
    # client: (skills folder, agents folder, agent file pattern) under a user home
    "codex": (".agents/skills", ".codex/agents", "{}.toml"),
    "copilot": (".copilot/skills", ".copilot/agents", "{}.agent.md"),
    "gemini": (".gemini/skills", ".gemini/agents", "{}.md"),
    "antigravity": (".gemini/antigravity-cli/skills", ".gemini/config/agents", "{}.md"),
}


def frontmatter(text):
    block = re.match(r"^---\n(.+?)\n---\n", text, re.S)
    return block[1] if block else ""


class AdapterTest(unittest.TestCase):
    def test_adapters_match_canonical_agents(self):
        out = subprocess.run([sys.executable, str(ROOT / "scripts/build_adapters.py"), "--check"],
                             capture_output=True, text=True)
        self.assertEqual(0, out.returncode, out.stdout + out.stderr)

    def test_every_agent_has_every_adapter(self):
        for client, (_, _, pattern) in CLIENT_LAYOUT.items():
            for name in AGENTS:
                self.assertTrue((ROOT / "adapters" / client / "agents" / pattern.format(name)).is_file(),
                                f"{client}: {name}")

    def test_read_only_reviewers_stay_read_only_everywhere(self):
        for name in AGENTS:
            agent = build_adapters.parse_agent(ROOT / "agents" / f"{name}.md")
            codex = tomllib.loads((ROOT / f"adapters/codex/agents/{name}.toml").read_text(encoding="utf-8"))
            self.assertEqual(name, codex["name"])
            copilot = frontmatter((ROOT / f"adapters/copilot/agents/{name}.agent.md").read_text(encoding="utf-8"))
            gemini = frontmatter((ROOT / f"adapters/gemini/agents/{name}.md").read_text(encoding="utf-8"))
            antigravity = frontmatter((ROOT / f"adapters/antigravity/agents/{name}.md").read_text(encoding="utf-8"))
            if agent["read_only"]:
                self.assertEqual("read-only", codex.get("sandbox_mode"), name)
                self.assertNotIn('"edit"', copilot, name)
                self.assertIn("tools:", copilot, name)
                self.assertNotIn("write_file", gemini, name)
                self.assertNotIn('"replace"', gemini, name)
                self.assertNotIn("write_file", antigravity, name)
                self.assertNotIn("edit_file", antigravity, name)
            else:
                self.assertNotIn("sandbox_mode", codex, name)
            for skill in agent["skills"]:
                self.assertIn(skill, codex["developer_instructions"], name)

    def test_gemini_agents_use_only_known_keys(self):
        # Gemini CLI rejects agent files with keys it does not know.
        for path in (ROOT / "adapters/gemini/agents").glob("*.md"):
            keys = {line.split(":")[0] for line in frontmatter(path.read_text(encoding="utf-8")).splitlines()
                    if line and not line.startswith(" ")}
            self.assertLessEqual(keys, {"name", "description", "tools"}, path)

    def test_manifests_agree(self):
        claude = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())
        copilot = json.loads((ROOT / ".github/plugin/plugin.json").read_text())
        self.assertEqual(claude["name"], copilot["name"])
        self.assertEqual(claude["version"], copilot["version"])
        self.assertEqual("adapters/copilot/agents/", copilot["agents"])
        self.assertFalse((ROOT / "gemini-extension.json").exists(),
                         "A root Gemini extension would load agents/ in Claude format and fail; use the installer")

    def test_skills_explain_paths_for_other_clients(self):
        for name in SKILLS:
            self.assertIn("> Paths: `${CLAUDE_PLUGIN_ROOT}`", (ROOT / f"skills/{name}/SKILL.md").read_text(encoding="utf-8"), name)

    def test_portable_entry_point_routes_every_specialist(self):
        text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        for name in AGENTS:
            agent = build_adapters.parse_agent(ROOT / "agents" / f"{name}.md")
            row = re.search(rf"^\| `{name}` \|.*\| (.+) \|$", text, re.M)
            self.assertIsNotNone(row, name)
            self.assertEqual(agent["skills"], [s.strip() for s in row[1].split(",")], name)
        for rule in ("research-protocol.md", "standard-first.md", "Read-only", "explicit authorization"):
            self.assertIn(rule, text)


class InstallerTest(unittest.TestCase):
    def run_install(self, home, *args):
        env = dict(os.environ, HOME=str(home), USERPROFILE=str(home))
        env.pop("CODEX_HOME", None)
        env.pop("COPILOT_HOME", None)
        return subprocess.run([sys.executable, str(ROOT / "scripts/install.py"), *args],
                              capture_output=True, text=True, env=env)

    def test_user_install_and_uninstall_for_each_client(self):
        for client, (skills_dir, agents_dir, pattern) in CLIENT_LAYOUT.items():
            with self.subTest(client=client), tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp)
                out = self.run_install(home, "--client", client)
                self.assertEqual(0, out.returncode, out.stderr)
                for name in SKILLS:
                    skill = (home / skills_dir / name / "SKILL.md").read_text(encoding="utf-8")
                    self.assertNotIn("${CLAUDE_PLUGIN_ROOT}/", skill.split("> Paths:")[1].split("\n", 1)[1])
                for name in AGENTS:
                    agent = (home / agents_dir / pattern.format(name)).read_text(encoding="utf-8")
                    self.assertNotIn("${CLAUDE_PLUGIN_ROOT}", agent)
                    self.assertIn((home / ".fsl-powerhouse").as_posix(), agent)
                protocol = home / ".fsl-powerhouse/knowledge/research-protocol.md"
                self.assertTrue(protocol.is_file())
                self.assertTrue((home / ".fsl-powerhouse/tools/fslp_map/__main__.py").is_file())
                # Every path a skill points to must exist after install.
                for path in (home / skills_dir).rglob("SKILL.md"):
                    for target in re.findall(r"`(/[^`\s]+\.(?:md|json))`", path.read_text(encoding="utf-8")):
                        self.assertTrue(Path(target).is_file(), f"{path}: {target}")
                again = self.run_install(home, "--client", client)
                self.assertEqual(0, again.returncode, again.stderr)
                out = self.run_install(home, "--client", client, "--uninstall")
                self.assertEqual(0, out.returncode, out.stderr)
                self.assertFalse((home / skills_dir / "apex-engineering").exists())
                self.assertFalse((home / ".fsl-powerhouse").exists())

    def test_refuses_to_overwrite_foreign_skill(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            mine = home / ".gemini/skills/apex-engineering"
            mine.mkdir(parents=True)
            (mine / "SKILL.md").write_text("my own skill", encoding="utf-8")
            out = self.run_install(home, "--client", "gemini")
            self.assertNotEqual(0, out.returncode)
            self.assertIn("not installed by FSL Powerhouse", out.stderr)
            self.assertEqual("my own skill", (mine / "SKILL.md").read_text(encoding="utf-8"))

    def test_project_install_uses_relative_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            home, project = Path(tmp) / "home", Path(tmp) / "app"
            home.mkdir()
            project.mkdir()
            (project / "sfdx-project.json").write_text('{"packageDirectories": []}', encoding="utf-8")
            out = self.run_install(home, "--client", "copilot", "--scope", "project", "--project", str(project))
            self.assertEqual(0, out.returncode, out.stderr)
            agent = (project / ".github/agents/apex-engineer.agent.md").read_text(encoding="utf-8")
            self.assertIn("`.fsl-powerhouse/skills/<name>/SKILL.md`", agent)
            self.assertNotIn(str(tmp), agent)
            self.assertTrue((project / ".github/skills/salesforce-dependency-map/SKILL.md").is_file())
            self.assertFalse((home / ".copilot").exists())

    def test_claude_prints_native_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = self.run_install(Path(tmp), "--client", "claude")
            self.assertIn("/plugin install fsl-powerhouse@fsl-powerhouse", out.stdout)


if __name__ == "__main__":
    unittest.main()
