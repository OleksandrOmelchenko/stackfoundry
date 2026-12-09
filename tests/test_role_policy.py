"""guards.json → roles: the project's own file sets each role rule (roles.py R1-R4) to ask, deny, or allow (no
opinion); a nested file cannot loosen them, and the main session is never judged by them."""
import json
import unittest

from tests._support import TempRepo, run_cli, write

FIX_VERIFIER = "---\nname: api-fix-verifier\ndescription: Verifies fixes in api. Read-only.\ntools: Read, Bash\n---\nB.\n"
WEB_RESEARCHER = "---\nname: team-web-researcher\ndescription: Answers web questions.\ntools: Read, WebFetch\n---\nB.\n"
AGENTS = {".stackfoundry/agents/api-fix-verifier.md": FIX_VERIFIER,
          ".stackfoundry/agents/team-web-researcher.md": WEB_RESEARCHER}
EXPECTED = {"ask": "ask", "allow": None, "deny": "deny"}


def guards(roles=None, **more) -> str:
    data = {"schemaVersion": 1, **more}
    if roles is not None:
        data["roles"] = roles
    return json.dumps(data)


def decide(root, tool, agent=None, cwd=None, **tool_input):
    event = {"hook_event_name": "PreToolUse", "tool_name": tool, "cwd": str(cwd or root), "tool_input": tool_input}
    if agent:
        event["agent_type"] = agent
    proc = run_cli(["guard"], stdin=json.dumps(event), env={"CLAUDE_PROJECT_DIR": str(root)})
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)["hookSpecificOutput"] if proc.stdout.strip() else None


def decision(root, tool, agent=None, cwd=None, **tool_input):
    out = decide(root, tool, agent, cwd, **tool_input)
    return out and out["permissionDecision"]


class EachRuleTests(unittest.TestCase):
    """Each key at ask, allow and deny, for a plugin agent and a materialized one."""

    CASES = (  # key, (plugin agent, materialized agent), tool, tool_input: a call only that key's rule judges
        ("readOnlyWrites", ("stackfoundry:fix-verifier", "api-fix-verifier"), "Bash",
         {"command": "echo repro > scratch.txt"}),
        ("readOnlyWrites", ("stackfoundry:fix-verifier", "api-fix-verifier"), "PowerShell",
         {"command": "New-Item -ItemType File scratch.txt"}),
        ("controlPlane", ("stackfoundry:fix-verifier", "api-fix-verifier"), "Edit",
         {"file_path": "CLAUDE.md"}),
        ("webWrites", ("stackfoundry:web-researcher", "team-web-researcher"), "Write",
         {"file_path": "src/notes.md"}),
    )

    def test_each_setting_decides_its_rule(self):
        for key, agents, tool, tool_input in self.CASES:
            for value, expected in EXPECTED.items():
                with TempRepo({".stackfoundry/guards.json": guards({key: value}), **AGENTS}) as root:
                    for agent in agents:
                        with self.subTest(key=key, value=value, agent=agent, tool=tool):
                            self.assertEqual(decision(root, tool, agent, **tool_input), expected)

    def test_a_deny_names_the_setting(self):
        with TempRepo({".stackfoundry/guards.json": guards({"readOnlyWrites": "deny"})}) as root:
            out = decide(root, "Bash", "stackfoundry:fix-verifier", command="echo x > scratch.txt")
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("roles.readOnlyWrites", out["permissionDecisionReason"])

    def test_the_default_is_ask(self):
        # No roles object, an empty one, or a value the hook does not know: every rule asks, as before.
        for data in (guards(), guards({}), guards({"readOnlyWrites": "yes", "controlPlane": "ALLOW"}),
                     guards(["allow"]), None):
            files = {".stackfoundry/guards.json": data} if data else {}
            with self.subTest(guards=data), TempRepo(files) as root:
                self.assertEqual(decision(root, "Bash", "stackfoundry:fix-verifier", command="echo x > s.txt"), "ask")
                self.assertEqual(decision(root, "Edit", "stackfoundry:test-writer", file_path="CLAUDE.md"), "ask")
                self.assertEqual(decision(root, "Write", "stackfoundry:web-researcher", file_path="a.md"), "ask")


class InteractionTests(unittest.TestCase):
    """One key never silences another rule, and allow pre-approves nothing."""

    def test_allowing_one_rule_leaves_the_others(self):
        with TempRepo({".stackfoundry/guards.json": guards({"readOnlyWrites": "allow"}), "CLAUDE.md": "x"}) as root:
            self.assertIsNone(decision(root, "Bash", "stackfoundry:fix-verifier", command="echo x > s.txt"))
            self.assertEqual(decision(root, "Bash", "stackfoundry:fix-verifier", command="echo x > CLAUDE.md"), "ask")
        with TempRepo({".stackfoundry/guards.json": guards({"controlPlane": "allow"})}) as root:
            self.assertEqual(decision(root, "Bash", "stackfoundry:fix-verifier", command="echo x > CLAUDE.md"), "ask")
            self.assertIsNone(decision(root, "Bash", "stackfoundry:test-writer", command="echo x > CLAUDE.md"))

    def test_the_strictest_rule_wins(self):
        policy = {"readOnlyWrites": "ask", "controlPlane": "deny"}
        with TempRepo({".stackfoundry/guards.json": guards(policy)}) as root:
            self.assertEqual(decision(root, "Bash", "stackfoundry:fix-verifier",
                                      command="echo x > s.txt && echo x > CLAUDE.md"), "deny")

    def test_allow_still_meets_the_generated_command_and_git_rules(self):
        data = guards({"readOnlyWrites": "allow", "controlPlane": "allow", "webWrites": "allow"},
                      generated=[{"glob": "gen/**", "regenerate": "run make gen"}],
                      commands=[{"pattern": r"\bdeploy\b", "decision": "ask", "reason": "deploys are the owner's"}],
                      git={"writes": "deny"})
        with TempRepo({".stackfoundry/guards.json": data}) as root:
            self.assertEqual(decision(root, "Write", "stackfoundry:web-researcher", file_path="gen/x.cs"), "deny")
            self.assertEqual(decision(root, "Bash", "stackfoundry:fix-verifier", command="./deploy > out.txt"), "ask")
            self.assertEqual(decision(root, "Bash", "stackfoundry:fix-verifier", command="git commit -m x"), "deny")


class ScopeTests(unittest.TestCase):
    """Only the project's own file counts, and only for subagents."""

    def test_a_nested_guards_file_cannot_lift_the_rules(self):
        lifted = guards({"readOnlyWrites": "allow", "controlPlane": "allow", "webWrites": "allow"})
        with TempRepo({".stackfoundry/guards.json": guards(), "pkg/.stackfoundry/guards.json": lifted,
                       "pkg/keep.txt": "x"}) as root:
            pkg = root / "pkg"
            self.assertEqual(decision(root, "Bash", "stackfoundry:fix-verifier", cwd=pkg, command="echo x > s.txt"),
                             "ask")
            self.assertEqual(decision(root, "Edit", "stackfoundry:test-writer", cwd=pkg,
                                      file_path=str(root / "CLAUDE.md")), "ask")
            self.assertEqual(decision(root, "Write", "stackfoundry:web-researcher", file_path="pkg/notes.md"), "ask")
            check = run_cli(["guard", "--check", "--root", str(root)])
        self.assertEqual(check.returncode, 1, check.stdout)
        self.assertIn("pkg/.stackfoundry/guards.json: roles is read only from the project's own guards.json",
                      check.stdout)

    def test_a_nested_deny_cannot_tighten_them_either(self):
        # The setting is the project's: a nested file is never read for it, whatever it says.
        with TempRepo({".stackfoundry/guards.json": guards({"readOnlyWrites": "allow"}),
                       "pkg/.stackfoundry/guards.json": guards({"readOnlyWrites": "deny"}), "pkg/k.txt": "x"}) as root:
            self.assertIsNone(decision(root, "Bash", "stackfoundry:fix-verifier", cwd=root / "pkg",
                                       command="echo x > s.txt"))

    def test_the_main_session_is_unaffected(self):
        deny_all = guards({"readOnlyWrites": "deny", "controlPlane": "deny", "webWrites": "deny"})
        with TempRepo({".stackfoundry/guards.json": deny_all}) as root:
            self.assertIsNone(decision(root, "Bash", command="echo x > CLAUDE.md"))
            self.assertIsNone(decision(root, "Edit", file_path=".stackfoundry/profile.md"))
            self.assertIsNone(decision(root, "Bash", "general-purpose", command="echo x > CLAUDE.md"))


class CheckTests(unittest.TestCase):
    """guard --check validates the roles object of the project's own file."""

    def check(self, roles):
        with TempRepo({".stackfoundry/guards.json": guards(roles)}) as root:
            return run_cli(["guard", "--check", "--root", str(root)])

    def test_valid_settings_pass(self):
        proc = self.check({"readOnlyWrites": "allow", "controlPlane": "deny", "webWrites": "ask"})
        self.assertEqual(proc.returncode, 0, proc.stdout)

    def test_unknown_keys_and_values_are_reported(self):
        for roles, words in (({"readOnly": "allow"}, "roles.readOnly: unknown rule"),
                             ({"controlPlane": "yes"}, "roles.controlPlane must be ask, allow or deny"),
                             ({"webWrites": None}, "roles.webWrites must be ask, allow or deny"),
                             (["allow"], "roles must be an object")):
            with self.subTest(roles=roles):
                proc = self.check(roles)
                self.assertEqual(proc.returncode, 1, proc.stdout)
                self.assertIn(words, proc.stdout)


if __name__ == "__main__":
    unittest.main()
