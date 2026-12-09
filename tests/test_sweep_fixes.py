"""Fixes for the 2026-12-04 self-run sweep of the cli and plugin targets (docs/bug-reports/2026-12-04-*-sweep.md)."""
import ast
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tokenize
import unittest
from pathlib import Path
from unittest import mock

from tests import _support
from tests._support import HAS_GIT, LAUNCHER, ROOT, TempRepo, clean_env, run_cli, write
from stackfoundry import cli, globs, guard, roles, sideeffects, survey

ROOT_GUARDS = {
    "schemaVersion": 1,
    "generated": [{"glob": "gen/**", "regenerate": "run the generator"}],
    "commands": [{"pattern": r"\bsqlcmd\b", "decision": "deny", "reason": "no direct SQL"}],
    "git": {"writes": "deny"},
}


def edit(path):
    return json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Write",
                       "tool_input": {"file_path": str(path), "content": "x"}})


def shell(cmd, cwd):
    return json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": str(cwd),
                       "tool_input": {"command": cmd}})


def decision(root, payload, agent=None):
    if agent:
        data = json.loads(payload)
        data["agent_type"] = agent
        payload = json.dumps(data)
    proc = run_cli(["guard"], stdin=payload, env={"CLAUDE_PROJECT_DIR": str(root)})
    assert proc.returncode == 0, proc.stderr
    out = proc.stdout.strip()
    return json.loads(out).get("hookSpecificOutput", {}).get("permissionDecision") if out else None


class MalformedNestedGuardsTests(unittest.TestCase):
    """C1: one wrongly shaped or unreadable guards.json never lifts the rules of another."""

    NESTED = [
        {"generated": None}, {"generated": 5}, {"commands": None}, {"commands": 7},
        {"commands": [{"pattern": "x", "tools": 5}]}, {"git": "ask"}, {"git": ["deny"]},
        {"generated": [{"glob": "gen/[z-a]*"}]},
        {"commands": [{"pattern": "a{99999999999999999999}"}]},  # OverflowError in re
        {"commands": [{"pattern": "(?:" * 3000 + "x" + ")" * 3000}]},  # RecursionError in re
        {"commands": [{"pattern": "x", "tools": [["Bash"]]}]},
    ]

    def test_each_bad_nested_file_keeps_the_roots_rules(self):
        for nested in self.NESTED:
            with self.subTest(nested=nested), TempRepo() as root:
                write(root, {".stackfoundry/guards.json": json.dumps(ROOT_GUARDS),
                             "gen/.stackfoundry/guards.json": json.dumps({"schemaVersion": 1, **nested})})
                self.assertEqual(decision(root, edit(root / "gen" / "x.json")), "deny")
                self.assertEqual(decision(root, shell("git push", root / "gen")), "deny")
                self.assertEqual(decision(root, shell("sqlcmd -Q x", root / "gen")), "deny")

    def test_a_deeply_nested_file_is_unreadable_not_a_crash(self):
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps(ROOT_GUARDS),
                         "gen/.stackfoundry/guards.json": "[" * 200000})
            self.assertEqual(decision(root, edit(root / "gen" / "x.json")), "deny")

    def test_a_bad_glob_is_skipped_alone(self):
        nested = {"schemaVersion": 1, "generated": [{"glob": "lib/[z-a]*"}, {"glob": "lib/**"}]}
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps(nested)})
            self.assertEqual(decision(root, edit(root / "lib" / "x.py")), "deny")

    # Globs that made `re` backtrack past the hook's 10 s timeout (hooks.json), after which the call goes through.
    NINE_WILDCARDS = "/**?**?**?**?**?**?**?**?**?Z"
    BRACE_RUN = "/" + "{a,a}" * 30 + "Z"
    DEEP = "/".join(["aaaaaaa"] * 40) + "/x.json"
    LIMIT = 5  # seconds, half the hook's timeout

    def timed_decision(self, root, payload):
        started = time.monotonic()
        found = decision(root, payload)
        self.assertLess(time.monotonic() - started, self.LIMIT)
        return found

    def test_slow_globs_in_a_nested_file_cannot_outlast_the_roots_deny(self):
        for glob, path in ((self.NINE_WILDCARDS, self.DEEP), (self.BRACE_RUN, "a" * 30 + "b.json")):
            with self.subTest(glob=glob), TempRepo() as root:
                write(root, {".stackfoundry/guards.json": json.dumps(ROOT_GUARDS),
                             "gen/.stackfoundry/guards.json": json.dumps(
                                 {"schemaVersion": 1, "generated": [{"glob": glob}]})})
                self.assertEqual(self.timed_decision(root, edit(root / "gen" / path)), "deny")

    def test_a_slow_glob_before_a_denying_one_in_the_same_file_is_fast(self):
        data = {"schemaVersion": 1, "generated": [{"glob": self.BRACE_RUN}, {"glob": "gen/**"}]}
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps(data)})
            self.assertEqual(self.timed_decision(root, edit(root / "gen" / ("a" * 30 + ".json"))), "deny")

    def test_a_slow_glob_in_a_deeper_file_cannot_outlast_an_intermediate_files_deny(self):
        with TempRepo() as root:
            write(root, {"pkg/.stackfoundry/guards.json": json.dumps(
                             {"schemaVersion": 1, "generated": [{"glob": "gen/**"}]}),
                         "pkg/gen/third/.stackfoundry/guards.json": json.dumps(
                             {"schemaVersion": 1, "generated": [{"glob": self.BRACE_RUN}]})})
            target = root / "pkg" / "gen" / "third" / ("a" * 30 + "b.txt")
            self.assertEqual(self.timed_decision(root, edit(target)), "deny")

    def test_a_multi_file_patch_meets_the_roots_deny_before_a_slow_nested_glob(self):
        patch = ("*** Begin Patch\n*** Add File: vendor/" + "a" * 30 + "b.txt\n+x\n"
                 "*** Update File: gen/x.json\n@@\n-a\n+b\n*** End Patch\n")
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps(ROOT_GUARDS),
                         "vendor/.stackfoundry/guards.json": json.dumps(
                             {"schemaVersion": 1, "generated": [{"glob": self.BRACE_RUN}]})})
            event = {"session_id": "s", "turn_id": "t", "cwd": str(root), "hook_event_name": "PreToolUse",
                     "tool_name": "apply_patch", "tool_input": {"command": patch}}
            self.assertEqual(self.timed_decision(root, json.dumps(event)), "deny")

    def test_the_project_roots_file_is_matched_first_across_every_path(self):
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps(ROOT_GUARDS),
                         "vendor/.stackfoundry/guards.json": json.dumps(
                             {"schemaVersion": 1, "generated": [{"glob": "**/*.txt"}]})})
            call = guard.Call(kind="edit", paths=[str(root / "vendor" / "x.txt"), str(root / "gen" / "x.json")],
                              base=root)
            with mock.patch.object(guard, "match", wraps=guard.match) as seen:
                found = guard._guards_verdict(call, root)
            self.assertEqual(found[0], "deny")
            # The root's gen/** meets both paths before vendor's file is read.
            self.assertEqual([c.args[1] for c in seen.call_args_list], ["gen/**", "gen/**"])

    def test_globs_with_many_wildcards_still_deny(self):
        data = {"schemaVersion": 1, "generated": [{"glob": "**/obj/**/*.g.*"}, {"glob": "lib/**/a/**/b/**/*.json"}]}
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps(data)})
            self.assertEqual(decision(root, edit(root / "src" / "obj" / "d" / "x.g.cs")), "deny")
            self.assertEqual(decision(root, edit(root / "lib" / "m" / "a" / "b" / "x.json")), "deny")

    def test_a_string_tools_filter_still_filters(self):
        data = {"schemaVersion": 1, "commands": [{"pattern": "deploy", "tools": "PowerShell", "reason": "r"}]}
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps(data)})
            self.assertIsNone(decision(root, shell("deploy", root)))

    def test_an_unknown_tools_filter_applies_to_every_shell(self):
        for tools in ("Bash,PowerShell", "", ["bash"], [["Bash"]]):
            data = {"schemaVersion": 1, "commands": [{"pattern": "deploy", "tools": tools, "reason": "r"}]}
            with self.subTest(tools=tools), TempRepo() as root:
                write(root, {".stackfoundry/guards.json": json.dumps(data)})
                self.assertEqual(decision(root, shell("deploy", root)), "deny")


class GlobMatcherTests(unittest.TestCase):
    """C1: globs.match never backtracks, and answers as the documented glob syntax (the module docstring) does.
    characterization: the regex form (compile_glob) is the previous matcher, so it is the oracle for every path
    without a newline."""

    GLOBS = ("*.md", "/*.md", "gen/**", "gen/", "src/**/gen/**/*.cs", "**/*.g.*", "/[a-c]?/x", "/[!a]*",
             "**/{a,bb}/*", "/a/**/b/*", "**/obj/**/*.g.*", "/a*b*c", "{x,}/y", "[", "/a{", "**", "/a/*/", "x/**/")

    def test_it_agrees_with_the_regex_form(self):
        rng = random.Random(7)
        seed_paths = ["README.md", "gen/x", "src/a/gen/b/c.cs", "obj/x/y.g.cs", "a/b", "b", "ab/x", "x/y", "y", ""]
        paths = seed_paths + ["".join(rng.choice("ab/c.gxsmdyBGo") for _ in range(rng.randint(0, 12)))
                              for _ in range(1500)]
        for glob in self.GLOBS:
            for ignore_case in (False, True):
                rx = globs.compile_glob(glob, ignore_case)
                with self.subTest(glob=glob, ignore_case=ignore_case):
                    wrong = [p for p in paths
                             if globs.match(p, glob, ignore_case) != (rx.fullmatch(globs.normalize(p)) is not None)]
                    self.assertEqual(wrong, [])

    def test_globs_that_backtrack_in_re_match_quickly(self):
        # Sized so `re` takes a few seconds on each (it doubles per brace group and grows with the cube of the
        # path for three wildcards): a revert fails here instead of hanging the suite.
        for glob, path in (("/" + "{a,a}" * 28 + "Z", "a" * 29), ("/**a**a**Z", "a" * 1600)):
            with self.subTest(glob=glob):
                started = time.monotonic()
                self.assertFalse(globs.match(path, glob))
                self.assertLess(time.monotonic() - started, 1)

    def test_a_malformed_class_raises(self):
        with self.assertRaises(re.error):
            globs.match("gen/x", "gen/[z-a]*")


class GuardCheckTests(unittest.TestCase):
    """C3, C6: guard --check reports what the hook would skip, and a crash there is not a pass."""

    def check(self, data):
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": data if isinstance(data, str) else json.dumps(data)})
            return run_cli(["guard", "--check", "--root", str(root)])

    def test_wrong_shapes_are_problems_not_crashes(self):
        for data, words in (({"schemaVersion": 1, "git": "deny"}, "git must be an object"),
                            ({"schemaVersion": 1, "generated": None}, "generated must be a list"),
                            ({"schemaVersion": 1, "commands": 5}, "commands must be a list"),
                            ({"schemaVersion": 1, "commands": [{"pattern": "x", "reason": "r", "tools": 5}]},
                             "tools must be a list"),
                            ({"schemaVersion": 1, "generated": [{"glob": "gen/[z-a]*"}]}, "glob does not compile"),
                            ({"schemaVersion": 1, "commands": [{"pattern": "a{99999999999999999999}",
                                                                  "reason": "r"}]}, "pattern does not compile"),
                            # C31: a range bound past Python's 4300-digit int() limit
                            ({"schemaVersion": 1, "commands": [{"pattern": "a{1," + "9" * 5000 + "}",
                                                                  "reason": "r"}]}, "pattern does not compile"),
                            ({"schemaVersion": 1, "commands": [{"pattern": "x", "reason": "r",
                                                                  "tools": [["Bash"]]}]}, "tools must be a list"),
                            ("[" * 200000, "invalid JSON")):
            with self.subTest(words=words):
                proc = self.check(data)
                self.assertEqual(proc.returncode, 1, proc.stderr)
                self.assertIn(words, proc.stdout)
                self.assertNotIn("internal error", proc.stderr)

    def test_a_pattern_that_compiles_is_no_problem(self):
        # C28: the backtracking heuristic is gone (configure-guards tells authors not to nest repeats instead).
        for pattern in (r"^((a+)b?)+X", r"(?:git|gh)+", r"(\s|;)+rm", r"(?i)\bdrop\s+table\b"):
            with self.subTest(pattern=pattern):
                proc = self.check({"schemaVersion": 1, "commands": [{"pattern": pattern, "reason": "r"}]})
                self.assertEqual(proc.returncode, 0, proc.stdout)
                self.assertEqual(proc.stdout.splitlines()[0], "guards.json: ok", proc.stdout)

    def test_a_usage_error_in_check_is_exit_2(self):
        # C3: only the hook (no --check) turns a usage error into 0.
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps(ROOT_GUARDS)})
            self.assertEqual(run_cli(["guard", "--check", "--bogus", "--root", str(root)]).returncode, 2)
            self.assertEqual(run_cli(["guard", "--check=1", "--root", str(root)]).returncode, 2)
            self.assertEqual(run_cli(["guard", "--bogus"]).returncode, 0)

    def test_a_nested_file_in_a_build_or_vendor_folder_is_checked(self):
        # C3: the hook applies a guards.json in any folder, so --check prunes only .git.
        for folder in ("build/x", "node_modules/pkg", "dist", "target/a"):
            with self.subTest(folder=folder), TempRepo() as root:
                write(root, {".stackfoundry/guards.json": json.dumps(ROOT_GUARDS),
                             f"{folder}/.stackfoundry/guards.json": json.dumps({"schemaVersion": 1, "git": "deny"})})
                proc = run_cli(["guard", "--check", "--root", str(root)])
                self.assertEqual(proc.returncode, 1, proc.stdout)
                self.assertIn(f"{folder}/.stackfoundry/guards.json: git must be an object", proc.stdout)

    @unittest.skipUnless(guard.CASE_INSENSITIVE_FS, "a case-insensitive file system")
    def test_a_case_variant_of_the_nested_file_is_checked(self):
        # C3: where case does not matter, the hook applies pkg/.Stackfoundry/guards.json; --check must see it too.
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps(ROOT_GUARDS),
                         "pkg/.Stackfoundry/Guards.json": json.dumps({"schemaVersion": 1, "git": "deny"})})
            proc = run_cli(["guard", "--check", "--root", str(root)])
            self.assertEqual(proc.returncode, 1, proc.stdout)
            self.assertIn("pkg/.Stackfoundry/Guards.json: git must be an object", proc.stdout)

    def test_a_nested_file_is_checked_too(self):
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps(ROOT_GUARDS),
                         "sub/.stackfoundry/guards.json": json.dumps({"schemaVersion": 1, "git": "deny"})})
            proc = run_cli(["guard", "--check", "--root", str(root)])
            self.assertEqual(proc.returncode, 1, proc.stdout)
            self.assertIn("sub/.stackfoundry/guards.json: git must be an object", proc.stdout)

    def test_this_repos_guards_pass(self):
        proc = run_cli(["guard", "--check", "--root", str(ROOT)])
        self.assertEqual(proc.returncode, 0, proc.stdout)

    def test_an_internal_error_in_check_is_exit_2(self):
        with TempRepo() as root, mock.patch.object(guard, "check_file", side_effect=TypeError("boom")):
            write(root, {".stackfoundry/guards.json": "{}"})
            self.assertEqual(cli.main(["guard", "--check", "--root", str(root)]), 2)

    def test_the_hook_still_answers_0_on_an_internal_error(self):
        with mock.patch.object(guard, "main", side_effect=OSError("closed")):
            self.assertEqual(cli.main(["guard"]), 0)


class CommandOrderTests(unittest.TestCase):
    """C6: the root's command rules and git policy are matched first, and a deny returns before a nested file's
    pattern runs (the standard library cannot interrupt a slow match)."""

    SLOW = {"schemaVersion": 1, "commands": [{"pattern": "^(.|.)*SLOW", "reason": "nested", "decision": "ask"}]}

    def seen(self, root_guards, command):
        patterns = []
        real = guard.re.search

        def spy(pattern, text, *a, **k):
            patterns.append(pattern)
            return real(pattern, text, *a, **k)

        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps(root_guards),
                         "sub/.stackfoundry/guards.json": json.dumps(self.SLOW)})
            call = guard.Call("shell", root / "sub", [], command, "Bash")
            with mock.patch.object(guard.re, "search", side_effect=spy):
                result = guard.verdict(call, root)
        return result, patterns

    def test_the_roots_deny_returns_before_a_nested_pattern_runs(self):
        result, patterns = self.seen(dict(ROOT_GUARDS, commands=[{"pattern": r"\bsqlcmd\b", "reason": "root"}]),
                                     "sqlcmd -Q x")
        self.assertEqual(result[0], "deny")
        self.assertNotIn(self.SLOW["commands"][0]["pattern"], patterns)

    def test_the_roots_git_deny_returns_before_a_nested_pattern_runs(self):
        result, patterns = self.seen({"schemaVersion": 1, "git": {"writes": "deny", "reason": "root"}},
                                     "git push origin main")
        self.assertEqual(result[0], "deny")
        self.assertNotIn(self.SLOW["commands"][0]["pattern"], patterns)

    def test_a_nested_deny_still_wins_over_the_roots_ask(self):
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps(
                             {"schemaVersion": 1, "commands": [{"pattern": "rm", "reason": "r", "decision": "ask"}]}),
                         "sub/.stackfoundry/guards.json": json.dumps(
                             {"schemaVersion": 1, "commands": [{"pattern": "rm", "reason": "n"}]})})
            call = guard.Call("shell", root / "sub", [], "rm -rf x", "Bash")
            self.assertEqual(guard.verdict(call, root)[0], "deny")


class GuardBoundsTests(unittest.TestCase):
    """C1, C6, C39 (second fix loop): every guards.json is loaded once per call; a file below the project is capped in
    size and its globs in length (the project's own file and those above it are never capped); the outermost file is
    matched first wherever the session started, and every governing file is matched."""

    def test_each_file_is_read_once_however_many_paths_it_governs(self):
        patch = ("*** Begin Patch\n*** Update File: vendor/a.txt\n@@\n-a\n+b\n"
                 + "".join(f"*** Add File: vendor/f{n}.txt\n+x\n" for n in range(40)) + "*** End Patch\n")
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps(ROOT_GUARDS),
                         "vendor/.stackfoundry/guards.json": json.dumps({"schemaVersion": 1})})
            call = guard.Call("edit", root, guard._patch_paths({"command": patch}))
            with mock.patch.object(guard, "_read_guards", wraps=guard._read_guards) as read:
                guard.verdict(call, root)
            reads = [str(c.args[0]) for c in read.call_args_list]
            self.assertEqual(len(reads), len(set(reads)), reads)

    def test_a_file_over_the_size_cap_is_unreadable_and_reported(self):
        with TempRepo() as root:
            big = {"schemaVersion": 1, "generated": [{"glob": "x/**"}], "pad": "a" * (guard.MAX_GUARDS_BYTES + 1)}
            write(root, {".stackfoundry/guards.json": json.dumps(ROOT_GUARDS),
                         "vendor/.stackfoundry/guards.json": json.dumps(big)})
            self.assertIsNone(guard._read_guards(root / "vendor" / ".stackfoundry" / "guards.json"))
            proc = run_cli(["guard", "--check", "--root", str(root)])
            self.assertEqual(proc.returncode, 1, proc.stdout)
            self.assertIn("MAX_GUARDS_BYTES", proc.stdout)
            # the root's deny still holds beside it
            self.assertEqual(decision(root, edit(root / "gen" / "a.txt")), "deny")

    def test_a_glob_over_the_length_cap_is_skipped_and_reported(self):
        long_glob = "/**" + "{a,a}" * guard.MAX_GLOB_CHARS + "Z"
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps(ROOT_GUARDS),
                         "vendor/.stackfoundry/guards.json": json.dumps(
                             {"schemaVersion": 1, "generated": [{"glob": long_glob}, {"glob": "gen/**"}]})})
            proc = run_cli(["guard", "--check", "--root", str(root)])
            self.assertEqual(proc.returncode, 1, proc.stdout)
            self.assertIn("MAX_GLOB_CHARS", proc.stdout)
            started = time.monotonic()
            self.assertEqual(decision(root, edit(root / "vendor" / "gen" / "a.txt")), "deny")
            self.assertLess(time.monotonic() - started, 5)

    def test_the_projects_own_file_is_never_capped(self):
        # C39: HEAD matched the owner's file whole; a long brace list or a large file there must still deny.
        long_glob = "{" + ",".join(f"src/Api/Generated/Model{n:03}.g.cs" for n in range(36)) + "}"
        big = {"schemaVersion": 1, "generated": [{"glob": "gen/**"}], "pad": "a" * (guard.MAX_GUARDS_BYTES + 1)}
        for data, target in (({"schemaVersion": 1, "generated": [{"glob": long_glob}]},
                              "src/Api/Generated/Model007.g.cs"), (big, "gen/x.json")):
            with self.subTest(target=target), TempRepo() as root:
                write(root, {".stackfoundry/guards.json": json.dumps(data)})
                self.assertGreater(len(json.dumps(data)) if target.startswith("gen") else len(long_glob),
                                   guard.MAX_GUARDS_BYTES if target.startswith("gen") else guard.MAX_GLOB_CHARS)
                self.assertEqual(decision(root, edit(root / target)), "deny")
                self.assertEqual(run_cli(["guard", "--check", "--root", str(root)]).returncode, 0)

    @unittest.skipUnless(os.name == "nt", "a directory junction")
    def test_a_file_above_a_project_reached_through_a_junction_is_never_capped(self):
        # C39 (fix-verify, round 4): "below the project" is judged on resolved paths, not on how many parts a spelling
        # has, so a big guards.json above a project spelled through a shorter junction is still matched in full.
        import _winapi
        big = {"schemaVersion": 1, "generated": [{"glob": "apps/api/gen/**"}], "git": {"writes": "deny"},
               "pad": "a" * (guard.MAX_GUARDS_BYTES + 1)}
        with TempRepo() as base:
            mono = base / "Users" / "me" / "source" / "repos" / "mono"
            write(mono, {".stackfoundry/guards.json": json.dumps(big), "apps/api/x.txt": "x"})
            _winapi.CreateJunction(str(mono), str(base / "m"))
            project = base / "m" / "apps" / "api"
            found = guard.verdict(guard.Call("edit", project, [str(mono / "apps" / "api" / "gen" / "x.json")]), project)
            self.assertEqual(found and found[0], "deny")
            found = guard.verdict(guard.Call("shell", mono / "apps" / "api", [], "git push origin main", "Bash"),
                                  project)
            self.assertEqual(found and found[0], "deny")

    def test_a_guards_file_beside_the_project_is_never_capped(self):
        # C39 (round 5 second vote): a sibling worktree or an added folder is not below the project; HEAD matched it in
        # full.
        long_glob = "gen/{" + ",".join(f"file{n:04}" for n in range(150)) + "}.cs"
        with TempRepo() as base:
            write(base, {"repo/.stackfoundry/guards.json": json.dumps({"schemaVersion": 1}),
                         "repo-wt/.stackfoundry/guards.json": json.dumps(
                             {"schemaVersion": 1, "generated": [{"glob": long_glob}]})})
            self.assertGreater(len(long_glob), guard.MAX_GLOB_CHARS)
            project = base / "repo"
            found = guard.verdict(guard.Call("edit", project, [str(base / "repo-wt" / "gen" / "file0007.cs")]),
                                  project)
            self.assertEqual(found and found[0], "deny")
            self.assertFalse(guard._below(base / "repo-wt", project))
            self.assertTrue(guard._below(project / "vendor", project))

    def test_a_claude_code_worktrees_own_file_is_never_capped(self):
        # C39, the user's decision: `.claude/worktrees/<name>` is a checkout of the project, so its own guards.json is
        # matched in full and --check does not report it; a file nested deeper in the worktree is capped as usual.
        long_glob = "gen/{" + ",".join(f"file{n:04}" for n in range(150)) + "}.cs"
        long_guards = json.dumps({"schemaVersion": 1, "generated": [{"glob": long_glob}]})
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1}),
                         ".claude/worktrees/feat/.stackfoundry/guards.json": long_guards,
                         ".claude/worktrees/feat/pkg/.stackfoundry/guards.json": long_guards})
            worktree = root / ".claude" / "worktrees" / "feat"
            found = guard.verdict(guard.Call("edit", root, [str(worktree / "gen" / "file0007.cs")]), root)
            nested = guard.verdict(guard.Call("edit", root, [str(worktree / "pkg" / "gen" / "file0007.cs")]), root)
            self.assertEqual(found and found[0], "deny")
            self.assertIsNone(nested)
            self.assertFalse(guard._below(worktree, root))
            self.assertTrue(guard._below(worktree / "pkg", root))
            self.assertTrue(guard._below(root / ".claude" / "worktrees", root))
            proc = run_cli(["guard", "--check", "--root", str(root)])
            self.assertNotIn(".claude/worktrees/feat/.stackfoundry/guards.json:", proc.stdout.replace(
                ".claude/worktrees/feat/.stackfoundry/guards.json: ok", ""))
            self.assertIn(".claude/worktrees/feat/pkg/.stackfoundry/guards.json:", proc.stdout)

    def test_a_linked_worktree_folder_keeps_its_exemption(self):
        # C39 (fix-verify, 2026-12-06): a `.claude/worktrees/<name>` that is a link resolves elsewhere in the project;
        # spelled as a worktree, its own file is still matched in full, and --check agrees.
        long_glob = "lg/{" + ",".join(f"file{n:04}" for n in range(150)) + "}.cs"
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1}),
                         ".git/wtdata/feat/.stackfoundry/guards.json": json.dumps(
                             {"schemaVersion": 1, "generated": [{"glob": long_glob}]}),
                         ".claude/worktrees/keep.txt": "x"})
            worktree = root / ".claude" / "worktrees" / "feat"
            if not LinkedGuardsCheckTests.link(root / ".git" / "wtdata" / "feat", worktree):
                self.skipTest("cannot create a link here")
            found = guard.verdict(guard.Call("edit", root, [str(worktree / "lg" / "file0007.cs")]), root)
            self.assertEqual(found and found[0], "deny")
            self.assertFalse(guard._below(worktree, root))
            proc = run_cli(["guard", "--check", "--root", str(root)])
            self.assertEqual(proc.returncode, 0, proc.stdout)

    def test_a_folder_linked_to_outside_is_matched_in_full_and_check_agrees(self):
        # C39 (fix-verify, 2026-12-06): "below the project" is judged on resolved paths. A nested link to a folder outside
        # the project is not below it, so its file is matched in full, and --check, judging the same way, reports
        # nothing over the caps.
        long_glob = "gen/{" + ",".join(f"file{n:04}" for n in range(150)) + "}.cs"
        files = {"glob": {"schemaVersion": 1, "generated": [{"glob": long_glob}]},
                 "size": {"schemaVersion": 1, "generated": [{"glob": "gen/**"}], "pad": "a" * (guard.MAX_GUARDS_BYTES + 1)}}
        for kind, data in files.items():
            with self.subTest(kind=kind), TempRepo() as base:
                write(base, {"repo/.stackfoundry/guards.json": json.dumps({"schemaVersion": 1}),
                             "repo/vendor/keep.txt": "x", "outer/.stackfoundry/guards.json": json.dumps(data)})
                repo = base / "repo"
                if not LinkedGuardsCheckTests.link(base / "outer", repo / "vendor" / "ext"):
                    self.skipTest("cannot create a link here")
                found = guard.verdict(guard.Call("edit", repo, [str(repo / "vendor" / "ext" / "gen" / "file0007.cs")]),
                                      repo)
                self.assertEqual(found and found[0], "deny")
                self.assertFalse(guard._below(repo / "vendor" / "ext", repo))
                proc = run_cli(["guard", "--check", "--root", str(repo)])
                self.assertEqual(proc.returncode, 0, proc.stdout)

    def test_a_linked_worktree_folder_keeps_its_exemption_in_any_spelling(self):
        # C39 (fix-verify, 2026-12-07): with the worktree folder a link and the project and path spelled differently
        # (one through a junction to the repo), neither the spelled nor the resolved path looked like a worktree; the
        # worktree is now known by its parent folder, the project's `.claude/worktrees`.
        long_glob = "lg/{" + ",".join(f"file{n:04}" for n in range(150)) + "}.cs"
        with TempRepo() as base:
            write(base, {"repo/.stackfoundry/guards.json": json.dumps({"schemaVersion": 1}),
                         "repo/wtdata/feat/.stackfoundry/guards.json": json.dumps(
                             {"schemaVersion": 1, "generated": [{"glob": long_glob}]}),
                         "repo/.claude/worktrees/keep.txt": "x"})
            repo, alias = base / "repo", base / "alias"
            if not (LinkedGuardsCheckTests.link(repo / "wtdata" / "feat", repo / ".claude" / "worktrees" / "feat")
                    and LinkedGuardsCheckTests.link(repo, alias)):
                self.skipTest("cannot create a link here")
            for project, spelled in ((repo, alias), (alias, repo), (repo, repo), (alias, alias)):
                with self.subTest(project=project.name, path=spelled.name):
                    target = spelled / ".claude" / "worktrees" / "feat" / "lg" / "file0007.cs"
                    found = guard.verdict(guard.Call("edit", project, [str(target)]), project)
                    self.assertEqual(found and found[0], "deny")

    def test_a_guards_file_under_git_is_never_capped_and_check_agrees(self):
        # C39 (fix-verify, 2026-12-07): a tool's worktree store under `.git` was capped by the hook, while --check, which
        # does not walk `.git`, said ok; HEAD matched it in full, and so does the hook again.
        long_glob = "gen/{" + ",".join(f"file{n:04}" for n in range(150)) + "}.cs"
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1}),
                         ".git/store/feat/.stackfoundry/guards.json": json.dumps(
                             {"schemaVersion": 1, "generated": [{"glob": long_glob}]})})
            store = root / ".git" / "store" / "feat"
            found = guard.verdict(guard.Call("edit", root, [str(store / "gen" / "file0007.cs")]), root)
            self.assertEqual(found and found[0], "deny")
            self.assertFalse(guard._below(store, root))
            self.assertEqual(run_cli(["guard", "--check", "--root", str(root)]).returncode, 0)

    def test_check_never_walks_a_link_out_of_the_project(self):
        # C39 (fix-verify, 2026-12-07, second pass): a walk following every link ran through a linked home folder for
        # minutes and reported a sibling repo's file through a link to the parent. Only a link whose real folder is
        # inside the project, where the caps apply, is walked in full; any other is looked into one level, as before.
        with TempRepo() as base:
            write(base, {"repo/.stackfoundry/guards.json": json.dumps({"schemaVersion": 1}), "repo/a/keep.txt": "x",
                         "sibling/.stackfoundry/guards.json": json.dumps({"schemaVersion": 1, "git": "deny"}),
                         "outer/a/b/.stackfoundry/guards.json": json.dumps({"schemaVersion": 1, "git": "deny"}),
                         "repo/mods/pkg/sub/keep.txt": "x"})
            repo = base / "repo"
            if not (LinkedGuardsCheckTests.link(base, repo / "up") and LinkedGuardsCheckTests.link(base / "outer", repo / "ext")
                    and LinkedGuardsCheckTests.link(repo / "mods", repo / "a" / "loop")
                    and LinkedGuardsCheckTests.link(repo / "a", repo / "mods" / "pkg" / "sub" / "back")):
                self.skipTest("cannot create a link here")
            proc = run_cli(["guard", "--check", "--root", str(repo)])
            self.assertEqual(proc.returncode, 0, proc.stdout)
            self.assertNotIn("sibling", proc.stdout)
            self.assertNotIn("outer", proc.stdout)

    def test_a_linked_worktree_reached_by_its_real_folder_keeps_its_exemption(self):
        # C39 (fix-verify, 2026-12-07, second pass): with `.claude/worktrees/feat` linked to `wtdata/feat`, a write named
        # through `wtdata/feat` capped the worktree's own file; any folder a worktree entry resolves to is exempt.
        long_glob = "lg/{" + ",".join(f"file{n:04}" for n in range(150)) + "}.cs"
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1}),
                         "wtdata/feat/.stackfoundry/guards.json": json.dumps(
                             {"schemaVersion": 1, "generated": [{"glob": long_glob}]}),
                         "wtdata/other/.stackfoundry/guards.json": json.dumps(
                             {"schemaVersion": 1, "generated": [{"glob": long_glob}]}),
                         ".claude/worktrees/keep.txt": "x"})
            if not LinkedGuardsCheckTests.link(root / "wtdata" / "feat", root / ".claude" / "worktrees" / "feat"):
                self.skipTest("cannot create a link here")
            for folder, expected in (("feat", "deny"), ("other", None)):
                with self.subTest(folder=folder):
                    target = root / "wtdata" / folder / "lg" / "file0007.cs"
                    found = guard.verdict(guard.Call("edit", root, [str(target)]), root)
                    self.assertEqual(found and found[0], expected)
            proc = run_cli(["guard", "--check", "--root", str(root)])
            self.assertNotIn("wtdata/feat/", proc.stdout)
            self.assertIn("wtdata/other/.stackfoundry/guards.json:", proc.stdout)

    @unittest.skipUnless(guard.CASE_INSENSITIVE_FS, "a case-insensitive file system")
    def test_a_worktree_folder_in_another_case_keeps_its_exemption(self):
        long_glob = "gen/{" + ",".join(f"file{n:04}" for n in range(150)) + "}.cs"
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1}),
                         ".Claude/Worktrees/WT/.stackfoundry/guards.json": json.dumps(
                             {"schemaVersion": 1, "generated": [{"glob": long_glob}]})})
            worktree = root / ".Claude" / "Worktrees" / "WT"
            found = guard.verdict(guard.Call("edit", root, [str(worktree / "gen" / "file0007.cs")]), root)
            self.assertEqual(found and found[0], "deny")
            self.assertEqual(run_cli(["guard", "--check", "--root", str(root)]).returncode, 0)

    def test_a_sibling_file_never_skips_a_nested_deny(self):
        # C1 (fix-verify, round 2): a time budget let a slow sibling file spend it, so pkg's deny was skipped. Every
        # governing file is matched.
        slow = {"schemaVersion": 1, "generated": [{"glob": "/**" + "{a,a}" * 100 + "Z"}] * 20}
        patch = ("*** Begin Patch\n*** Add File: vendor/" + "a" * 60 + ".txt\n+x\n"
                 "*** Update File: pkg/gen/x.json\n@@\n-a\n+b\n*** End Patch\n")
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1}),
                         "vendor/.stackfoundry/guards.json": json.dumps(slow),
                         "pkg/.stackfoundry/guards.json": json.dumps(
                             {"schemaVersion": 1, "generated": [{"glob": "gen/**"}]})})
            found = guard.verdict(guard.Call("edit", root, guard._patch_paths({"command": patch})), root)
        self.assertEqual(found and found[0], "deny")

    def test_the_outermost_file_is_matched_first_when_the_session_starts_below_it(self):
        # C6 (fix-verify, round 1): a session started in a package folder must still meet the repo's deny first.
        slow = "^(.|.)*SLOW"
        patterns = []
        real = guard.re.search

        def spy(pattern, text, *a, **k):
            patterns.append(pattern)
            return real(pattern, text, *a, **k)

        with TempRepo() as repo:
            write(repo, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1, "git": {"writes": "deny"}}),
                         "apps/api/sub/.stackfoundry/guards.json": json.dumps(
                             {"schemaVersion": 1, "commands": [{"pattern": slow, "reason": "n", "decision": "ask"}]})})
            project = repo / "apps" / "api"
            call = guard.Call("shell", project / "sub", [], "git push origin main", "Bash")
            with mock.patch.object(guard.re, "search", side_effect=spy):
                found = guard.verdict(call, project)
        self.assertEqual(found[0], "deny")
        self.assertNotIn(slow, patterns)

    def test_an_ask_with_an_ignored_filter_does_not_hide_a_deny_below_it(self):
        # C33: HEAD skipped the rule with tools ["bash"], so the deny below it spoke for the file.
        rules = [{"pattern": r"\bgit\b", "decision": "ask", "tools": ["bash"], "reason": "git asks"},
                 {"pattern": "git push --force", "reason": "never force-push"}]
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1, "commands": rules})})
            found = guard.verdict(guard.Call("shell", root, [], "git push --force origin main", "Bash"), root)
            self.assertEqual(found, ("deny", "never force-push (the rule matched the command text, quoted parts "
                                             "included)"))
            # a valid filter's ask still speaks for its file, as before
            valid = [dict(rules[0], tools=["Bash"]), rules[1]]
            write(root, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1, "commands": valid})})
            self.assertEqual(guard.verdict(guard.Call("shell", root, [], "git push --force", "Bash"), root)[0],
                             "ask")
            # no filter, or an empty one (absent by the schema), also speaks for its file (C33, round 2)
            for ask_rule in (dict(rules[0], tools=[]), {k: v for k, v in rules[0].items() if k != "tools"}):
                with self.subTest(rule=ask_rule):
                    write(root, {".stackfoundry/guards.json": json.dumps(
                        {"schemaVersion": 1, "commands": [ask_rule, rules[1]]})})
                    self.assertEqual(guard.verdict(guard.Call("shell", root, [], "git push --force", "Bash"),
                                                   root)[0], "ask")


class LinkedGuardsCheckTests(unittest.TestCase):
    """C3 (fix-verify, round 1): --check looks into a linked folder, as the hook does."""

    @staticmethod
    def link(target: Path, at: Path) -> bool:
        try:
            if os.name == "nt":
                import _winapi
                _winapi.CreateJunction(str(target), str(at))
            else:
                os.symlink(target, at, target_is_directory=True)
            return True
        except (OSError, AttributeError):
            return False

    def test_a_linked_stackfoundry_folder_and_a_linked_package_are_checked(self):
        with TempRepo() as root, tempfile.TemporaryDirectory() as outside:
            shared = Path(outside) / "shared"
            write(shared, {"guards.json": json.dumps({"schemaVersion": 1, "git": "deny"}),
                           "pkg/.stackfoundry/guards.json": json.dumps({"schemaVersion": 1, "git": "deny"})})
            write(root, {".stackfoundry/guards.json": json.dumps(ROOT_GUARDS), "a/keep.txt": "x"})
            if not (self.link(shared, root / "a" / ".stackfoundry") and self.link(shared / "pkg", root / "vendored")):
                self.skipTest("cannot create a link here")
            proc = run_cli(["guard", "--check", "--root", str(root)])
            self.assertEqual(proc.returncode, 1, proc.stdout)
            self.assertIn("a/.stackfoundry/guards.json: git must be an object", proc.stdout)
            self.assertIn("vendored/.stackfoundry/guards.json: git must be an object", proc.stdout)


@unittest.skipUnless(guard.ON_WINDOWS, "Windows path semantics")
class PowerShellPathTests(unittest.TestCase):
    """C11 (fix-verify, round 1): a PowerShell provider path is the plain path, and text passed as a cmdlet's value is
    not taken for a share."""

    def ps(self, root, command, agent="stackfoundry:test-writer"):
        return guard.verdict(guard.Call("shell", root, [], command, "PowerShell", agent=agent), root)

    def test_a_provider_qualified_path_meets_the_role_rules(self):
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1}),
                         ".stackfoundry/profile.md": "x"})
            target = f"{root}\\.stackfoundry\\profile.md"
            for spelled in ("FileSystem::\\\\?\\" + target, "Microsoft.PowerShell.Core\\FileSystem::" + target,
                            "filesystem::" + target):
                with self.subTest(spelled=spelled):
                    found = self.ps(root, f"Set-Content -LiteralPath '{spelled}' -Value x")
                    self.assertEqual(found and found[0], "ask")

    def test_value_text_shaped_like_a_share_is_no_target(self):
        # C38: XPath, protocol-relative URLs and escaped regexes passed as content asked as "a device or network path".
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1})})
            for command in ("Set-Content -Path tests/selectors.txt -Value '//div[@class]/a'",
                            "Add-Content -Path src/a.ts -Value '//cdn.example.com/lib.js'",
                            "Set-Content src/a.cs '//<auto-generated/>'",
                            "Add-Content -Path src/a.txt -Value '\\\\d+\\\\.\\\\d+'"):
                with self.subTest(command=command):
                    self.assertIsNone(self.ps(root, command))
            self.assertEqual(self.ps(root, "Set-Content -Path \\\\server\\share\\x -Value hi")[0], "ask")

    def test_a_share_target_after_another_parameter_or_an_attached_program_asks(self):
        # C38 (fix-verify, round 3): `-Encoding utf8` before the path, or a program attached to -e, must not turn the
        # written file into "content".
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1})})
            for command, shell in (("Set-Content -Encoding utf8 -Path \\\\server\\share\\x -Value hi", "PowerShell"),
                                   ("Add-Content -Encoding UTF8 \\\\server\\share\\x hi", "PowerShell"),
                                   ("perl -pi -e's/a/b/' //server/share/f", "Bash"),
                                   ("sed --expression=p -i //server/share/f", "Bash"),
                                   ("sed -i -ep //server/share/f", "Bash")):
                with self.subTest(command=command):
                    found = guard.verdict(guard.Call("shell", root, [], command, shell,
                                                     agent="stackfoundry:test-writer"), root)
                    self.assertEqual(found and found[0], "ask")

    def test_the_written_share_is_never_taken_for_content(self):
        # C38 (fix-verify, 2026-12-06): an array path, `-Path:` then a space, en-dash parameters, and a sed file written
        # before its -e (GNU sed reorders its arguments) each left the share as "content", so it went unasked.
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1})})
            for command, shell in (("Set-Content hi -Path a.txt, \\\\srv\\s\\x", "PowerShell"),
                                   ("Set-Content hi -LiteralPath src/a.txt, \\\\srv\\s\\x", "PowerShell"),
                                   ("Set-Content hi -Path: \\\\srv\\s\\x", "PowerShell"),
                                   ("Set-Content –Value hi –Path \\\\srv\\s\\x", "PowerShell"),
                                   ("Set-Content —Value hi —Path \\\\srv\\s\\x", "PowerShell"),
                                   ("sed -i //srv/share/f -e 's/a/b/'", "Bash"),
                                   ("sed -i //srv/share/f --expression='s/a/b/'", "Bash"),
                                   ("sed -i //srv/share/f -f prog.sed", "Bash"),
                                   ("sed //srv/share/f -i -e p", "Bash")):
                with self.subTest(command=command):
                    found = guard.verdict(guard.Call("shell", root, [], command, shell,
                                                     agent="stackfoundry:test-writer"), root)
                    self.assertEqual(found and found[0], "ask")
            for command in ("Set-Content -Path src/a.txt -Value: '//div[@class]/a'",
                            "Set-Content -Path src/a.txt -Value:'//div[@class]/a'",
                            "sed -i src/a.ts -e 's#//old/#//new/#'", "perl -pi -e 's#//a#//b#' src/a.pl"):
                with self.subTest(content=command):
                    shell = "Bash" if command.startswith(("sed", "perl")) else "PowerShell"
                    self.assertIsNone(guard.verdict(guard.Call("shell", root, [], command, shell,
                                                               agent="stackfoundry:test-writer"), root))

    def test_a_comment_passed_as_content_is_no_share(self):
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1})})
            for command in ("Add-Content -Path src/a.ts -Value '// TODO: cover the empty case'",
                            "Set-Content src/a.cs '// <auto-generated/>'"):
                with self.subTest(command=command):
                    self.assertIsNone(self.ps(root, command))
            self.assertEqual(self.ps(root, "Copy-Item a \\\\server\\share\\x")[0], "ask")


class ControlPlaneFolderTests(unittest.TestCase):
    """C37: removing or moving a whole control-plane folder changes every file in it, so a writer role is asked."""

    def verdict(self, root, command, shell="Bash"):
        return guard.verdict(guard.Call("shell", root, [], command, shell, agent="stackfoundry:test-writer"), root)

    def test_removing_or_moving_a_control_plane_folder_asks(self):
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1}),
                         ".github/instructions/a.instructions.md": "x"})
            for command, shell in (("rm -rf .stackfoundry", "Bash"), ("rm -rf ./.stackfoundry/", "Bash"),
                                   ("mv .stackfoundry old", "Bash"), ("rm -rf .github", "Bash"),
                                   ("Remove-Item -LiteralPath .stackfoundry -Recurse", "PowerShell")):
                with self.subTest(command=command):
                    found = self.verdict(root, command, shell)
                    self.assertEqual(found and found[0], "ask")

    def test_every_spelling_of_removing_a_control_plane_folder_asks(self):
        # C37 (fix-verify, round 3): rd, cmd /c rd, a colon-bound -Path:, and .claude (it holds CLAUDE.md).
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1}), ".claude/CLAUDE.md": "x"})
            for command, shell in (("rd .stackfoundry -Recurse", "PowerShell"),
                                   ("cmd /c rd /s /q .stackfoundry", "PowerShell"),
                                   ("Remove-Item -Path:.stackfoundry -Recurse", "PowerShell"),
                                   ("Set-Content -Path:.stackfoundry/profile.md -Value x", "PowerShell"),
                                   ("rm -rf .claude", "Bash"), ("mv .claude old", "Bash")):
                with self.subTest(command=command):
                    found = self.verdict(root, command, shell)
                    self.assertEqual(found and found[0], "ask")

    def test_other_folders_and_the_project_itself_are_left_alone(self):
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1})})
            for command in ("rm -rf build", "mv src lib", "rm -rf .github-old", "git commit -m x"):
                with self.subTest(command=command):
                    self.assertIsNone(self.verdict(root, command))


class ContentArgumentTests(unittest.TestCase):
    """C38 (fix-verify, round 4): reading an argument as content must never cost an ask HEAD gave. Every argument stays a
    possible target for the control-plane and read-only rules; content is skipped only by the share-shaped check."""

    def verdict(self, root, command, shell="PowerShell", agent="stackfoundry:test-writer"):
        found = guard.verdict(guard.Call("shell", root, [], command, shell, agent=agent), root)
        return found and found[0]

    def test_the_written_file_is_never_taken_for_content(self):
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1}), "CLAUDE.md": "x"})
            for command, shell in (("Set-Content -Val hi CLAUDE.md", "PowerShell"),
                                   ("Set-Content -Value hi -ErrorVariable e CLAUDE.md", "PowerShell"),
                                   ("Set-Content -Enc utf8 .stackfoundry/profile.md", "PowerShell"),
                                   ("Set-Content -ProgressAction SilentlyContinue .stackfoundry/profile.md", "PowerShell"),
                                   ("Set-Content -Value 'a', 'b' .stackfoundry/profile.md", "PowerShell"),
                                   ("rm -Path:.stackfoundry -Recurse", "PowerShell"),
                                   ("perl -i -pe's/x/y/e' .stackfoundry/profile.md", "Bash"),
                                   ("sed -i -e'$a end' .stackfoundry/profile.md", "Bash")):
                with self.subTest(command=command):
                    self.assertEqual(self.verdict(root, command, shell), "ask")

    def test_a_name_starting_with_a_long_dash_is_a_path(self):
        # Round 5 second vote: in sh an en or em dash marks no option, so `rm \u2013/../CLAUDE.md` names CLAUDE.md.
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1}), "\u2013/x": "x",
                         "\u2014/x": "x", "CLAUDE.md": "x"})
            for command in ("rm \u2013/../CLAUDE.md", "rm \u2014/../CLAUDE.md", "rm -rf \u2013/../.stackfoundry"):
                with self.subTest(command=command):
                    self.assertEqual(self.verdict(root, command, "Bash", agent="stackfoundry:test-designer"), "ask")

    def test_a_redirect_before_the_program_is_a_target(self):
        # Round 5 differential: `cmd /c >CLAUDE.md echo "don't"` lost HEAD's ask; the balanced form was missed by both.
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1}), "CLAUDE.md": "x"})
            for command in ('cmd /c >CLAUDE.md echo "don\'t"', "cmd /c >CLAUDE.md echo hi",
                            'cmd /k > CLAUDE.md echo "don\'t"', ">CLAUDE.md echo hi"):
                for agent in ("stackfoundry:test-writer", "stackfoundry:bug-hunter"):
                    with self.subTest(command=command, agent=agent):
                        self.assertEqual(self.verdict(root, command, "Bash", agent=agent), "ask")

    def test_a_read_only_role_still_asks_on_any_project_path(self):
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1})})
            self.assertEqual(self.verdict(root, "Set-Content -Val $v src/a.txt", agent="stackfoundry:bug-hunter"),
                             "ask")


class RoleSourceTests(unittest.TestCase):
    """C4: a role definition that is not UTF-8 cannot discard the guards.json deny."""

    def test_a_cp1251_agent_file_keeps_the_deny(self):
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps(ROOT_GUARDS)})
            (root / ".claude" / "agents").mkdir(parents=True)
            (root / ".claude" / "agents" / "api-bug-hunter.md").write_bytes(
                "---\nname: api-bug-hunter\ndescription: Поиск ошибок\n---\nТело\n".encode("cp1251"))
            roles._definition.cache_clear()
            self.assertEqual(decision(root, edit(root / "gen" / "a.txt"), agent="api-bug-hunter"), "deny")

    def test_a_failing_role_source_keeps_the_guards_verdict(self):
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps(ROOT_GUARDS)})
            call = guard.Call("edit", root, [str(root / "gen" / "a.txt")])
            with mock.patch.object(roles, "verdict", side_effect=RuntimeError("boom")):
                self.assertEqual(guard.verdict(call, root)[0], "deny")


class GuardPrintTests(unittest.TestCase):
    """C5: a closed stdout while answering is exit 0, short answer or long."""

    def test_a_closed_reader_is_exit_0(self):
        import sys
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps(ROOT_GUARDS)})
            for size in (10, 200_000):
                with self.subTest(size=size):
                    data = dict(ROOT_GUARDS, commands=[{"pattern": "sqlcmd", "reason": "r" * size}])
                    write(root, {".stackfoundry/guards.json": json.dumps(data)})
                    read_end, write_end = os.pipe()
                    os.close(read_end)  # the reader is gone before the answer is written
                    try:
                        proc = subprocess.run(
                            [sys.executable, "-I", str(ROOT / "plugins/stackfoundry/scripts/stackfoundry/cli.py"),
                             "guard"], input=shell("sqlcmd -Q x", root).encode("utf-8"), stdout=write_end,
                            stderr=subprocess.PIPE, env=clean_env(CLAUDE_PROJECT_DIR=str(root)), timeout=120)
                    finally:
                        os.close(write_end)
                    self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_an_oserror_on_print_returns_0(self):
        with mock.patch.object(guard, "decide", return_value='{"x": 1}'), \
                mock.patch("builtins.print", side_effect=BrokenPipeError()), \
                mock.patch.object(guard.sys, "stdin") as stdin:
            stdin.buffer.read.return_value = b"{}"
            self.assertEqual(guard.main(mock.Mock(check=False, client=None)), 0)


@unittest.skipUnless(guard.ON_WINDOWS, "Windows path semantics")
class WindowsPlainNameTests(unittest.TestCase):
    """C11: a stream suffix or trailing dots and spaces meet the globs as the plain name Windows creates."""

    def test_stream_and_trailing_spellings_are_denied(self):
        data = {"schemaVersion": 1, "generated": [{"glob": "**/*.g.cs"}]}
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps(data)})
            for name in ("n6.g.cs::$DATA", "n6.g.cs:alt", "n4.g.cs.", "n5.g.cs ", "n7.g.cs. ."):
                with self.subTest(name=name):
                    self.assertEqual(decision(root, edit(f"{root}\\src\\{name}")), "deny")
            self.assertEqual(decision(root, edit("\\??\\" + f"{root}\\src\\n8.g.cs")), "deny")

    def test_role_rules_relate_a_long_path_prefix(self):
        # C11: \\?\<root> and \??\<root> are the project; a device or share path that relates to nothing asks.
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1})})
            for raw in ("\\\\?\\" + f"{root}\\CLAUDE.md", "\\??\\" + f"{root}\\CLAUDE.md",
                        "\\\\localhost\\C$\\x\\CLAUDE.md", "\\\\?\\Volume{0}\\x\\CLAUDE.md"):
                with self.subTest(raw=raw):
                    self.assertEqual(decision(root, edit(raw), agent="stackfoundry:bug-hunter"), "ask")

    def test_role_rules_see_the_plain_name(self):
        with TempRepo() as root:
            write(root, {".stackfoundry/guards.json": json.dumps({"schemaVersion": 1})})
            for name in ("GEMINI.md.", "GEMINI.md::$DATA", "GEMINI.md "):
                with self.subTest(name=name):
                    self.assertEqual(decision(root, edit(f"{root}\\{name}"), agent="stackfoundry:bug-hunter"), "ask")


class WinPlainTests(unittest.TestCase):
    def test_plain_names_on_windows(self):
        with mock.patch.object(guard, "ON_WINDOWS", True):
            self.assertEqual(guard._win_plain(r"C:\r\a.g.cs::$DATA"), r"C:\r\a.g.cs")
            self.assertEqual(guard._win_plain(r"C:\r\a.g.cs. "), r"C:\r\a.g.cs")
            self.assertEqual(guard._win_plain(r"C:\r\..\a.txt"), r"C:\r\..\a.txt")
            self.assertEqual(guard._win_plain("rel/a.txt"), "rel/a.txt")
            # C11: the long-path prefix names the plain drive path, and \\?\UNC\ the share
            self.assertEqual(guard._win_plain("\\\\?\\C:\\r\\a.txt"), "C:\\r\\a.txt")
            self.assertEqual(guard._win_plain("\\??\\C:\\r\\a.txt"), "C:\\r\\a.txt")
            self.assertEqual(guard._win_plain("\\\\?\\UNC\\host\\share\\a.txt"), "\\\\host\\share\\a.txt")

    def test_untouched_elsewhere(self):
        with mock.patch.object(guard, "ON_WINDOWS", False):
            self.assertEqual(guard._win_plain("/r/a.txt. "), "/r/a.txt. ")


class RoleRelativeTests(unittest.TestCase):
    """C12: on a case-insensitive filesystem a project path in another case or Unicode form is the same folder."""

    def test_case_and_unicode_form_fold(self):
        with TempRepo() as root:
            target = root / ".stackfoundry" / "profile.md"
            write(root, {".stackfoundry/profile.md": "x"})
            with mock.patch.object(roles, "CASE_INSENSITIVE_FS", True):
                self.assertEqual(roles._rel(str(target), root, Path(str(root).upper())), ".stackfoundry/profile.md")
                self.assertEqual(roles._rel(str(target), root, root), ".stackfoundry/profile.md")
                self.assertIsNone(roles._rel(str(root.parent / "elsewhere.md"), root, root))

    def test_unicode_form_folds_only_where_the_filesystem_does(self):
        import unicodedata
        with TempRepo() as root:
            nfc = root / unicodedata.normalize("NFC", "café")
            write(nfc, {".stackfoundry/profile.md": "x"})
            target = nfc / ".stackfoundry" / "profile.md"
            nfd_project = Path(str(root) + "/" + unicodedata.normalize("NFD", "café"))
            # Path.resolve keeps the spelling it is given for a folder that does not exist under that spelling, so
            # the fold is what relates the two.
            with mock.patch.object(roles, "CASE_INSENSITIVE_FS", True), \
                    mock.patch.object(Path, "resolve", lambda self, strict=False: Path(os.path.abspath(self))):
                self.assertEqual(roles._rel(str(target), nfc, nfd_project), ".stackfoundry/profile.md")
            with mock.patch.object(roles, "CASE_INSENSITIVE_FS", False), \
                    mock.patch.object(Path, "resolve", lambda self, strict=False: Path(os.path.abspath(self))):
                self.assertIsNone(roles._rel(str(target), nfc, nfd_project))
                self.assertIsNone(roles._rel(str(target), nfc, Path(str(nfc).upper())))


class RenderNewlineTests(unittest.TestCase):
    """C7: rendered text printed to stdout is LF on every OS."""

    def test_render_rule_stdout_has_no_cr(self):
        proc = subprocess.run([__import__("sys").executable, "-I", str(ROOT / "plugins/stackfoundry/scripts/stackfoundry/cli.py"),
                               "render-rule", ".stackfoundry/rules/language-python.md", "--client", "claude-code"],
                              cwd=ROOT, capture_output=True, timeout=120, env=clean_env())
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(proc.stdout.startswith(b"---\n"))
        self.assertNotIn(b"\r", proc.stdout)


class SurveyInputTests(unittest.TestCase):
    """C8, C9: BOM manifests parse; a crafted .csproj does not stall the survey."""

    def test_bom_manifests(self):
        with TempRepo() as root:
            (root / "requirements.txt").write_bytes(b"\xef\xbb\xbfflask\nrequests\n")
            (root / "package.json").write_bytes(b'\xef\xbb\xbf{"name": "x", "dependencies": {"vue": "3"}}')
            out = json.dumps(survey.survey(root))
            for name in ("flask", "requests", "vue"):
                self.assertIn(f'"{name}"', out)
            self.assertNotIn("invalid JSON", out)

    def test_dotnet_facts_still_parse(self):
        deps, facts = survey.parse_dotnet('<Project Sdk="Microsoft.NET.Sdk.Web">\n<PropertyGroup>'
                                          '<TargetFramework> net9.0 </TargetFramework></PropertyGroup>'
                                          '<ItemGroup><PackageReference Version="1" Include="Serilog" />'
                                          '<ProjectReference Include="..\\a\\a.csproj" /></ItemGroup></Project>')
        self.assertEqual(deps, ["Serilog"])
        self.assertEqual(facts["sdk"], "Microsoft.NET.Sdk.Web")
        self.assertEqual(facts["TargetFramework"], "net9.0")
        self.assertEqual(facts["projectReferences"], ["../a/a.csproj"])

    def test_crafted_manifests_are_fast(self):
        # The old patterns took tens of seconds to minutes on these; the bound is generous so a slow runner passes.
        for parse, text in ((survey.parse_dotnet, "<Project><TargetFramework>" + " " * 20000 + "<Project " * 5000
                             + "<PackageReference " * 5000),
                            (survey.parse_maven, "<groupId>" + " " * 20000 + "<artifactId>" + " " * 20000),
                            (survey.parse_go_mod, "\n" * 200000),
                            (survey.parse_gemfile, "\n" * 200000)):
            with self.subTest(parse=parse.__name__):
                start = time.monotonic()
                parse(text)
                self.assertLess(time.monotonic() - start, 5.0)

    def test_maven_go_and_gemfile_still_parse(self):
        self.assertEqual(survey.parse_maven("<groupId> org.x </groupId><artifactId>lib</artifactId>")[0],
                         ["lib", "org.x"])
        self.assertIn("github.com/a/b", survey.parse_go_mod("module m\n\nrequire (\n\tgithub.com/a/b v1.2.3\n)\n")[0])
        self.assertEqual(survey.parse_gemfile("source 'x'\n  gem 'rails'\ngem \"pg\"\n")[0], ["rails", "pg"])


@unittest.skipUnless(HAS_GIT, "needs git")
class SideEffectsGitTests(unittest.TestCase):
    """C10: a git repo that git refuses is a could-not-run, not 'no changes'."""

    def test_refused_repo_raises(self):
        with TempRepo(git=True) as root:
            with mock.patch.object(sideeffects, "run", side_effect=sideeffects.GitError("dubious ownership")):
                with self.assertRaises(sideeffects.GitError):
                    sideeffects._status(root)

    def test_a_profile_in_a_subfolder_of_a_refused_repo_raises(self):
        with TempRepo(git=True) as root:
            sub = root / "sub"
            sub.mkdir()
            with mock.patch.object(sideeffects, "run", side_effect=sideeffects.GitError("dubious ownership")):
                with self.assertRaises(sideeffects.GitError):
                    sideeffects._status(sub)

    def test_no_git_is_hashes_only(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(sideeffects, "run", side_effect=sideeffects.GitError("not a repo")):
            self.assertEqual(sideeffects._status(Path(d)), {})


@unittest.skipUnless(shutil.which("sh") and os.name == "nt" and shutil.which("cygpath"), "Git Bash only")
class LauncherPathConversionTests(unittest.TestCase):
    """C2: with MSYS path conversion off, the launcher still finds its CLI (exit 2 would block every call).
    MSYS_NO_PATHCONV turns conversion off even when empty. MSYSTEM is dropped so the launcher cannot lean on it."""

    def test_conversion_off(self):
        rows = (("MSYS_NO_PATHCONV", "1"), ("MSYS_NO_PATHCONV", ""), ("MSYS2_ARG_CONV_EXCL", "*"),
                ("MSYS2_ARG_CONV_EXCL", ""))
        for var, value in rows:
            with self.subTest(var=var, value=value):
                env = clean_env(**{var: value})
                env.pop("MSYSTEM", None)
                proc = subprocess.run(["sh", str(LAUNCHER), "config", "docsRoot"], cwd=ROOT, capture_output=True,
                                      text=True, encoding="utf-8", timeout=120, env=env)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(proc.stdout.strip(), "docs")

    # A stand-in python3 that passes the version probe, answers the os.name probe with NT_EXIT, and prints the CLI
    # path it was handed. An MSYS shell does no conversion when it runs another MSYS program, so this sees the
    # launcher's own argument.
    STUB = ("#!/bin/sh\n"
            "case \"$1\" in\n"
            "  -c) case \"$2\" in *os.name*) exit {nt_exit} ;; *) exit 0 ;; esac ;;\n"
            "  -I) printf '%s\\n' \"$2\"; exit 0 ;;\n"
            "esac\n"
            "exit 3\n")

    def handed(self, nt_exit: int, **variables: str) -> str:
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "python3").write_text(self.STUB.format(nt_exit=nt_exit), encoding="utf-8", newline="\n")
            env = clean_env(**variables)
            env.pop("MSYSTEM", None)
            env["PATH"] = d + os.pathsep + env.get("PATH", "")
            proc = subprocess.run(["sh", str(LAUNCHER), "config", "docsRoot"], cwd=ROOT, capture_output=True,
                                  text=True, encoding="utf-8", timeout=120, env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout.strip()

    def test_a_posix_python_keeps_the_posix_path(self):
        for variables in ({"MSYS_NO_PATHCONV": "1"}, {"MSYS_NO_PATHCONV": ""}, {"MSYS2_ARG_CONV_EXCL": "*"}, {}):
            with self.subTest(variables=variables):
                self.assertRegex(self.handed(1, **variables), r"^/.*/stackfoundry/cli\.py$")

    def test_a_native_python_gets_the_windows_path_when_conversion_is_off(self):
        self.assertRegex(self.handed(0, MSYS_NO_PATHCONV="1"), r"^[A-Za-z]:/.*/stackfoundry/cli\.py$")

    def test_no_probe_runs_while_conversion_is_on(self):
        # The usual Git Bash call starts no extra Python: the os.name probe runs only when a path needs converting.
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "probes.log"
            stub = self.STUB.replace("*os.name*) exit", f"*os.name*) echo probe >> '{log.as_posix()}'; exit")
            (Path(d) / "python3").write_text(stub.format(nt_exit=0), encoding="utf-8", newline="\n")
            env = clean_env()
            for var in ("MSYSTEM", "MSYS_NO_PATHCONV", "MSYS2_ARG_CONV_EXCL"):
                env.pop(var, None)
            env["PATH"] = d + os.pathsep + env.get("PATH", "")
            proc = subprocess.run(["sh", str(LAUNCHER), "config", "docsRoot"], cwd=ROOT, capture_output=True,
                                  text=True, encoding="utf-8", timeout=120, env=env)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertFalse(log.exists(), "the os.name probe ran with conversion on")

    @unittest.skipUnless(shutil.which("cygpath"), "needs cygpath (Git Bash, MSYS2 or Cygwin)")
    def test_a_non_ascii_path_converts_under_a_c_locale(self):
        # C36: under LANG=C cygpath cut the path at its first non-ASCII character and exited 0; the guard then ran
        # nothing and the call went unguarded.
        with tempfile.TemporaryDirectory() as d:
            scripts = Path(d) / "плаг ин" / "scripts"
            shutil.copytree(LAUNCHER.parent, scripts, ignore=shutil.ignore_patterns("__pycache__"))
            env = clean_env(LANG="C", LC_ALL="C", MSYS_NO_PATHCONV="1")
            env.pop("MSYSTEM", None)
            proc = subprocess.run(["sh", str(scripts / LAUNCHER.name), "config", "docsRoot"], cwd=ROOT,
                                  capture_output=True, text=True, encoding="utf-8", timeout=120, env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.strip(), "docs")

    def test_a_cygdrive_path_is_converted_without_the_msys_variables(self):
        # Cygwin converts no argument for a Windows program. A /cygdrive/ CLI path cannot be produced from Git Bash,
        # so this pins the launcher's branch for it (characterization of the C2 fix's Cygwin case).
        text = LAUNCHER.read_text(encoding="utf-8")
        self.assertRegex(text, r"case \$cli in /cygdrive/\*\) noconv=1")


class BuildClientsVersionTests(unittest.TestCase):
    """P1: every build ships the manifest the CLI reads its version from."""

    def test_gemini_and_antigravity_builds_carry_plugin_json(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("build_clients_p1", ROOT / "scripts" / "build_clients.py")
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        with tempfile.TemporaryDirectory() as d:
            src = build.load_claude_manifest()
            build.build_gemini(src, Path(d) / "g")
            build.build_antigravity(src, Path(d) / "a")
            for name in ("g", "a"):
                self.assertTrue((Path(d) / name / ".claude-plugin" / "plugin.json").is_file(), name)


def _delimiter(token: str) -> str:
    """The quote that opens a string token: ", ', \"\"\" or '''."""
    body = token.lstrip("rRbBuUfFtT")
    return body[:3] if body[:3] in ('"""', "'''") else body[:1]


def _newer_string_syntax(source: str) -> list[int]:
    """Lines whose f-string or t-string syntax is legal from 3.12 (PEP 701) or 3.14 (t-strings) and a SyntaxError on
    3.11: inside an f-string's braces, a string opening with the f-string's own quote, a backslash, a comment, or a
    line break in a single-quoted f-string; any t-string. Needs the 3.12 tokenizer, which splits an f-string into its
    parts; `ast.parse(feature_version=(3, 11))` does not catch these."""
    tok_type = lambda name: getattr(tokenize, name, None)  # noqa: E731
    starts = {tok_type("FSTRING_START"), tok_type("TSTRING_START")} - {None}
    ends = {tok_type("FSTRING_END"), tok_type("TSTRING_END")} - {None}
    literal = {tok_type("FSTRING_MIDDLE"), tok_type("TSTRING_MIDDLE")} - {None}
    open_quotes, lines = [], []
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        line = tok.start[0]
        if tok.type == tok_type("TSTRING_START"):
            lines.append(line)
        if open_quotes and tok.type not in literal | ends:
            inner = _delimiter(tok.string) if tok.type in starts | {tokenize.STRING} else ""
            if inner and any(inner[0] == outer if len(outer) == 1 else inner == outer for outer in open_quotes):
                lines.append(line)
            elif tok.type == tokenize.COMMENT or "\\" in tok.string:
                lines.append(line)
            elif tok.type == tokenize.NL and len(open_quotes[-1]) == 1:
                lines.append(line)
        if tok.type in starts:
            open_quotes.append(_delimiter(tok.string))
        elif tok.type in ends:
            open_quotes.pop()
    return lines


def _floor_grammar_error(source: str) -> str | None:
    """What `ast.parse` in 3.11 mode rejects (PEP 695 type aliases and generics, 3.14's unparenthesised except),
    else None. It accepts every 3.12 f-string form, hence _newer_string_syntax."""
    try:
        ast.parse(source, feature_version=(3, 11))
    except SyntaxError as e:
        return f"line {e.lineno}: {e.msg}"
    return None


class PythonFloorSyntaxTests(unittest.TestCase):
    """C29: the modules and tests use no syntax newer than the 3.11 floor. On 3.11 itself the interpreter's own
    compile is the check; on a newer Python, the tokenizer and `ast` checks above stand in for it. Stdlib APIs newer
    than 3.11 are not checked here (the 3.11 CI job runs the tests that reach them)."""

    def sources(self):
        groups = [sorted(_support.SCRIPTS.rglob("*.py")), sorted((ROOT / "scripts").glob("*.py")),
                  sorted((ROOT / "tests").glob("*.py"))]
        for group in groups:
            self.assertTrue(group)  # a moved folder must not leave the check with nothing to read
        return [path for group in groups for path in group]

    def label(self, path: Path) -> str:
        return path.relative_to(ROOT).as_posix()

    @unittest.skipUnless(sys.version_info < (3, 12), "only an interpreter of the floor's grammar compiles as 3.11")
    def test_every_file_compiles_on_this_interpreter(self):
        for path in self.sources():
            with self.subTest(file=self.label(path)):
                compile(path.read_text(encoding="utf-8"), str(path), "exec")

    @unittest.skipIf(sys.version_info < (3, 12), "the 3.11 tokenizer reads an f-string as one token")
    def test_the_string_check_finds_each_newer_form(self):
        # Expected values: Python 3.10, whose f-string grammar is 3.11's, rejects each of these.
        for name, source in (("reused quote", 'x = f"{d["k"]}"\n'),
                             ("backslash in braces", 'x = f"{\'\\n\'.join(a)}"\n'),
                             ("comment in braces", 'x = f"""{a # c\n}"""\n'),
                             ("line break in a single-quoted f-string", 'x = f"{a +\n b}"\n')):
            with self.subTest(form=name):
                self.assertEqual(_newer_string_syntax(source), [1])

    @unittest.skipIf(sys.version_info < (3, 12), "the 3.11 tokenizer reads an f-string as one token")
    def test_the_string_check_passes_3_11_forms(self):
        for name, source in (("other quote inside", 'x = f"{d[\'k\']}" + f"""{d["k"]}"""\n'),
                             ("backslash in the literal part", 'x = f"a\\nb{c}"\n'),
                             ("line break in a triple-quoted f-string", 'x = f"""{a +\n b}"""\n')):
            with self.subTest(form=name):
                self.assertEqual(_newer_string_syntax(source), [])

    @unittest.skipIf(sys.version_info < (3, 14), "t-strings tokenize only from 3.14")
    def test_the_string_check_finds_a_t_string(self):
        self.assertEqual(_newer_string_syntax('x = t"{y}"\n'), [1])

    @unittest.skipIf(sys.version_info < (3, 12), "on 3.11 the compile test covers it")
    def test_the_grammar_check_finds_a_type_alias(self):
        self.assertIsNotNone(_floor_grammar_error("type X = int\n"))

    @unittest.skipIf(sys.version_info < (3, 12), "on 3.11 the compile test covers it")
    def test_no_file_uses_newer_syntax(self):
        for path in self.sources():
            source = path.read_text(encoding="utf-8")
            with self.subTest(file=self.label(path)):
                self.assertEqual(_newer_string_syntax(source), [])
                self.assertIsNone(_floor_grammar_error(source))
