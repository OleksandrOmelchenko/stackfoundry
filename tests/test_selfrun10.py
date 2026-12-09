"""Regressions for what the tenth self-run (read-only verify, then the plugin used on this repo) found."""
import json
import unittest

from tests._support import TempRepo, run_cli, write

from stackfoundry import manifest, rulebooks, select_tests

GUARDS = json.dumps({"schemaVersion": 1, "generated": []})
RULE = "---\ndescription: Web rulebook.\npaths:\n  - \"web/**\"\n---\n\n# Web\n"
AGENT = "---\nname: web-bug-hunter\ndescription: Hunts bugs in web.\ntools: Read\n---\n\n# Hunter\n"


def _targets(test_paths: list[str], packs: list[str] | None = None) -> str:
    return json.dumps({"schemaVersion": 1, "targets": [
        {"name": "web", "paths": ["web/**"], "testPaths": test_paths, "packs": packs or []}]})


def _pack(rulebook_paths: list[str]) -> str:
    return json.dumps({"rulebookPaths": rulebook_paths})


class ProfileDriftTests(unittest.TestCase):
    """P1: a shared rulebook that no longer equals its render from today's profile is reported."""

    def test_untouched_rulebook_behind_the_profile_asks_for_a_re_render(self):
        with TempRepo({".stackfoundry/targets.json": _targets(["web/tests/**"])}) as root:
            out, text = rulebooks.render(root, "testing")
            write(root, {out: text})
            manifest.record(root, [out], "reference/rulebooks/testing.md", "generated")
            row = next(r for r in manifest.diff(root) if r["file"] == out)
            self.assertEqual((row["action"], row["outdated"]), ("none", False))
            write(root, {".stackfoundry/targets.json": _targets(["web/spec/**"])})
            row = next(r for r in manifest.diff(root) if r["file"] == out)
        self.assertEqual((row["action"], row["outdated"]),
                         ("re-render with render-rulebook --write (the profile changed)", True))

    def test_a_profile_it_cannot_render_from_is_not_drift(self):
        with TempRepo({".stackfoundry/targets.json": _targets(["web/tests/**"])}) as root:
            out, text = rulebooks.render(root, "testing")
            write(root, {out: text})
            manifest.record(root, [out], "reference/rulebooks/testing.md", "generated")
            write(root, {".stackfoundry/targets.json": "{"})
            row = next(r for r in manifest.diff(root) if r["file"] == out)
        self.assertEqual(row["action"], "none")


class FrameworkLinkTests(unittest.TestCase):
    """P2: §15 links a tooling pack only when its rulebook covers a test path."""

    def test_a_ci_pack_is_not_a_test_framework(self):
        files = {".stackfoundry/targets.json": _targets(["web/tests/**"], ["tooling-ci", "tooling-jest", "tooling-x"]),
                 ".stackfoundry/packs/tooling-ci/pack.json": _pack([".github/**"]),
                 ".stackfoundry/packs/tooling-jest/pack.json": _pack(["web/**/*.test.ts", "web/tests/**"])}
        with TempRepo(files) as root:
            text = rulebooks.render(root, "testing")[1]
        notes = text.split("## 15. Framework notes")[1]
        self.assertIn("[tooling-jest](tooling-jest.md)", notes)
        self.assertIn("[tooling-x](tooling-x.md)", notes)  # no pack.json: kept, never dropped silently
        self.assertNotIn("tooling-ci", notes)


class AffectedFilesTests(unittest.TestCase):
    """P3: `{files}` in affectedCommand is filled, or the whole suite runs with a note."""

    DATA = {"targets": [{"name": "web", "paths": ["web/src/**"], "testPaths": ["web/tests/**"], "tests": [
        {"name": "unit", "command": "pytest web/tests", "affectedCommand": "pytest {files} -q",
         "paths": ["web/tests/**"], "covers": ["web/src/**"]}]}]}

    def run_for(self, files: list[str]) -> dict:
        return select_tests.plan(self.DATA, files)["runs"][0]

    def test_changed_test_files_fill_the_placeholder(self):
        run = self.run_for(["web/tests/test_a.py", "web/tests/my test.py", "web/src/a.py"])
        self.assertEqual(run["command"], 'pytest web/tests/test_a.py "web/tests/my test.py" -q')
        self.assertNotIn("fallback", run)

    def test_only_source_changed_runs_the_whole_suite_and_says_so(self):
        run = self.run_for(["web/src/a.py"])
        self.assertEqual(run["command"], "pytest web/tests")
        self.assertIn("{files}", run["fallback"])
        self.assertIn("whole suite", select_tests.render(select_tests.plan(self.DATA, ["web/src/a.py"])))

    def test_a_command_without_the_placeholder_is_used_as_written(self):
        data = json.loads(json.dumps(self.DATA))
        data["targets"][0]["tests"][0]["affectedCommand"] = "pytest --lf"
        self.assertEqual(select_tests.plan(data, ["web/src/a.py"])["runs"][0]["command"], "pytest --lf")


class RenderedCopyGuardTests(unittest.TestCase):
    """P5: an assistant's copy of a canonical rulebook or team agent is not hand-edited."""

    def decide(self, root, project, rel: str):
        payload = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Edit",
                              "tool_input": {"file_path": str(project / rel)}})
        proc = run_cli(["guard"], stdin=payload, env={"CLAUDE_PROJECT_DIR": str(project)})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)["hookSpecificOutput"] if proc.stdout.strip() else None

    def test_copies_are_denied_and_their_sources_are_not(self):
        project = "Проєкт"  # a non-ASCII path, as on the owner's machine
        files = {f"{project}/.stackfoundry/guards.json": GUARDS,
                 f"{project}/.stackfoundry/rules/capability-web.md": RULE,
                 f"{project}/.claude/rules/capability-web.md": RULE,
                 f"{project}/.stackfoundry/rules/testing.md": RULE,
                 f"{project}/.claude/rules/testing.md": RULE,
                 f"{project}/.claude/rules/authoring.md": RULE,
                 f"{project}/.stackfoundry/agents/web-bug-hunter.md": AGENT,
                 f"{project}/.claude/agents/web-bug-hunter.md": AGENT,
                 f"{project}/.claude/agents/web-reviewer.md": AGENT}
        with TempRepo(files) as root:
            p = root / project
            rule = self.decide(root, p, ".claude/rules/capability-web.md")
            shared = self.decide(root, p, ".claude/rules/testing.md")
            agent = self.decide(root, p, ".claude/agents/web-bug-hunter.md")
            free = [self.decide(root, p, rel) for rel in (".stackfoundry/rules/capability-web.md",
                                                           ".claude/rules/authoring.md",
                                                           ".claude/agents/web-reviewer.md")]
        self.assertEqual(rule["permissionDecision"], "deny")
        self.assertIn("render-rule .stackfoundry/rules/capability-web.md --client claude-code", rule["permissionDecisionReason"])
        self.assertIn(".stackfoundry/rulebook-additions/testing.md", shared["permissionDecisionReason"])
        self.assertIn("render-agent .stackfoundry/agents/web-bug-hunter.md", agent["permissionDecisionReason"])
        self.assertEqual(free, [None, None, None])  # the source, the repo's own rule, an assistant-only agent

    def test_the_copy_check_holds_without_a_guards_file(self):
        # C40: the check is built in, not a guards.json rule, so it holds with no guards.json and with an empty one.
        for guards in (None, "{}"):
            files = {".stackfoundry/rules/capability-web.md": RULE, ".claude/rules/capability-web.md": RULE}
            if guards is not None:
                files[".stackfoundry/guards.json"] = guards
            with self.subTest(guards=guards), TempRepo(files) as root:
                found = self.decide(root, root, ".claude/rules/capability-web.md")
                self.assertEqual(found and found["permissionDecision"], "deny")
                self.assertIsNone(self.decide(root, root, "src/app.py"))


class PackFolderTests(unittest.TestCase):
    """P6: `pack check` takes a pack's folder."""

    def test_a_folder_reads_its_pack_json(self):
        with TempRepo({".stackfoundry/packs/tooling-x/pack.json": "{}"}) as root:
            folder = run_cli(["pack", "check", str(root / ".stackfoundry/packs/tooling-x")])
            file = run_cli(["pack", "check", str(root / ".stackfoundry/packs/tooling-x/pack.json")])
        self.assertNotIn("cannot read", folder.stderr)
        self.assertEqual((folder.returncode, folder.stdout), (file.returncode, file.stdout))


class ProductCheckTests(unittest.TestCase):
    """P7: `product check` with no file checks the profile and its brief."""

    def test_no_file_checks_both(self):
        files = {".stackfoundry/product.json": json.dumps({"schemaVersion": 1, "name": "Shop", "domainId": "shop"}),
                 ".stackfoundry/domain/shop.json": json.dumps({"schemaVersion": 1, "id": "shop", "capabilities": []})}
        with TempRepo(files) as root:
            proc = run_cli(["product", "check", "--root", str(root)])
        self.assertIn(proc.returncode, (0, 1), proc.stderr)
        self.assertIn("product Shop:", proc.stdout)
        self.assertIn("domain brief shop:", proc.stdout)

    def test_no_product_profile_still_needs_a_file(self):
        with TempRepo() as root:
            proc = run_cli(["product", "check", "--root", str(root)])
        self.assertEqual(proc.returncode, 2)
        self.assertIn("check needs a file", proc.stderr)


class ScheduleCheckTests(unittest.TestCase):
    """P8: `schedule check` with nothing recorded and no names is not a failure."""

    def test_nothing_recorded_says_so_and_exits_0(self):
        with TempRepo({".stackfoundry/targets.json": _targets(["web/tests/**"])}) as root:
            text = run_cli(["schedule", "check", "--root", str(root)], env={"HOME": str(root), "USERPROFILE": str(root)})
            data = run_cli(["schedule", "check", "--json", "--root", str(root)],
                           env={"HOME": str(root), "USERPROFILE": str(root)})
        self.assertEqual(text.returncode, 0, text.stdout + text.stderr)
        self.assertIn("no scheduled skills recorded", text.stdout)
        self.assertEqual((json.loads(data.stdout)["recorded"], json.loads(data.stdout)["skills"]), (False, {}))


if __name__ == "__main__":
    unittest.main()
