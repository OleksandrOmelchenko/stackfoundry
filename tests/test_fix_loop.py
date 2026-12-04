"""The fix loop: rounds of fix, verify, review and hunt until clean (docs/specifications/fix-loop.md)."""
import json
import unittest

from tests._support import HAS_GIT, PLUGIN, TempRepo, git, run_cli, write

from stackfoundry import tracker


@unittest.skipUnless(HAS_GIT, "git not available")
class LabelledSideEffectsTests(unittest.TestCase):
    """A loop records its whole run and each round apart; ending one never ends the other."""

    def setUp(self):
        self._repo = TempRepo({".stackfoundry/targets.json": "{}\n", "src/app.py": "x = 1\n", "src/lib.py": "y = 1\n"})
        self.root = self._repo.__enter__()
        self.addCleanup(self._repo.__exit__, None, None, None)
        git(self.root, "init", "-q")
        git(self.root, "add", "src")
        git(self.root, "commit", "-qm", "init")

    def cli(self, *args):
        return run_cli(["side-effects", *args, "--root", str(self.root), "--json"])

    def changes(self, proc) -> list[str]:
        return json.loads(proc.stdout)["changes"]

    def test_a_round_lists_only_its_own_changes_and_the_run_lists_them_all(self):
        self.assertEqual(self.cli("start", "--label", "fix-loop").returncode, 0)
        write(self.root, {"src/app.py": "x = 2\n"})  # round 1
        self.assertEqual(self.cli("start", "--label", "fix-loop-round").returncode, 0)
        write(self.root, {"src/lib.py": "y = 2\n"})  # round 2
        round_two = self.cli("end", "--label", "fix-loop-round")
        self.assertEqual(round_two.returncode, 1, round_two.stderr)  # 1 = changes listed, not a failure
        self.assertEqual(self.changes(round_two), ["changed: src/lib.py"])
        run = self.cli("end", "--label", "fix-loop")
        self.assertEqual(self.changes(run), ["changed: src/app.py", "changed: src/lib.py"])

    def test_the_unnamed_state_is_kept_apart_from_a_label(self):
        self.assertEqual(self.cli("start").returncode, 0)
        self.assertEqual(self.cli("start", "--label", "fix-loop").returncode, 0)
        write(self.root, {"src/app.py": "x = 3\n"})
        self.assertEqual(self.changes(self.cli("end", "--label", "fix-loop")), ["changed: src/app.py"])
        unnamed = self.cli("end")
        self.assertEqual(unnamed.returncode, 1, unnamed.stderr)  # still recorded: the label did not end it
        self.assertEqual(self.changes(unnamed), ["changed: src/app.py"])

    def test_a_bad_label_or_an_unstarted_one_cannot_run(self):
        for bad in ("Fix Loop", "../x", "a_b", "-x", "x" * 65):
            with self.subTest(label=bad):
                self.assertEqual(self.cli("start", "--label", bad).returncode, 2)
        proc = self.cli("end", "--label", "never-started")
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertIn("side-effects start --label never-started", proc.stderr)


class FixLoopSkillTests(unittest.TestCase):
    def read(self, rel: str) -> str:
        return " ".join((PLUGIN / rel).read_text(encoding="utf-8").split())

    def test_it_asks_once_and_arguments_skip_the_questions(self):
        text = self.read("skills/fix-loop/SKILL.md")
        for clause in ("1. **Ask once.**", "skipping each question whose argument was given",
                       "Claude decides (stops on convergence, ceiling 10)", "🔴+🟡 (Recommended)",
                       "🔴+🟡 + cheap 🔵", "Park them for me (Recommended)",
                       "The loop then asks nothing until its report"):
            self.assertIn(clause, text)

    def test_each_round_fixes_gates_verifies_then_reviews_and_hunts_its_own_delta(self):
        text = self.read("skills/fix-loop/SKILL.md")
        order = ["3. **Fix.**", "4. **Gate.**", "5. **Verify.**", "6. **Review the delta.**", "7. **Decide.**"]
        self.assertEqual([text.index(s) for s in order], sorted(text.index(s) for s in order))
        for clause in ("stackfoundry side-effects start --label fix-loop-round",
                       "stackfoundry side-effects end --label fix-loop-round --json --allow <report>",
                       "/stackfoundry:fix-verify <target> --report <report>",
                       "/stackfoundry:review-changes <delta paths> --into <report>",
                       "never what the fix was for", "never edits a marker itself",
                       "${CLAUDE_PLUGIN_ROOT}/reference/read-only-gates.md",
                       "${CLAUDE_PLUGIN_ROOT}/reference/parallel-runs.md"):
            self.assertIn(clause, text)

    def test_what_the_first_run_on_this_repo_taught_it(self):
        # The first run (2026-12-04, the UI-experience report) found five gaps in the loop itself.
        text = self.read("skills/fix-loop/SKILL.md")
        # 1. Stakes: a target listing data integrity would have parked every finding in it.
        self.assertIn("The failure decides, not the target: when a target lists a stake, its other findings are "
                      "ordinary.", text)
        # 2. The delta is per file, and an uncommitted file's diff holds earlier work too.
        self.assertIn("name with each path the regions this round changed", text)
        self.assertIn("A caller may name, with each path, the regions it changed",
                      self.read("skills/review-changes/SKILL.md"))
        # 3. review-changes already runs per-category diff hunters: one more bug-hunt over the same files repeated it.
        self.assertIn("no separate bug-hunt runs over the same files", text)
        step6 = text.split("6. **Review the delta.**")[1].split("7. **Decide.**")[0]
        self.assertNotIn("/stackfoundry:bug-hunt", step6)
        # 4. A subagent's permission prompt held rounds of an "unattended" run.
        self.assertIn("A permission prompt is the one pause it cannot avoid", text)
        self.assertIn("Never change a permission setting to avoid one.", text)
        # 5. A gate run on one platform let a crash on the others through.
        self.assertIn("The gate proves this machine's platform only", text)
        # The clean rule counts parked findings as settled, which is how the first run stopped.
        self.assertIn("Every open finding at or above the chosen severity is closed or parked", text)

    def test_it_stops_by_four_rules_in_order(self):
        text = self.read("skills/fix-loop/SKILL.md")
        rules = ["**Clean.**", "**Cap.**", "**No progress.**", "**Red twice.**"]
        self.assertEqual([text.index(r) for r in rules], sorted(text.index(r) for r in rules))
        self.assertIn("The agreed number of rounds, or 10 under \"Claude decides\"", text)

    def test_it_parks_what_needs_a_person_and_never_commits(self):
        text = self.read("skills/fix-loop/SKILL.md")
        for clause in ("**Needs you:**", "a sign-off the profile's *Who decides* reserves",
                       "has a high-stakes failure and step 1 said park", "failed fix-verify twice",
                       "a control-plane or `generated` file", "a permission denial", "never tries another way round",
                       "Never commits, pushes or opens a PR"):
            self.assertIn(clause, text)

    def test_the_building_blocks_take_the_loops_arguments(self):
        self.assertIn("/stackfoundry:fix-loop --report <report> --rounds 2 --fix cheap",
                      self.read("skills/quality-sweep/SKILL.md"))
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/reference/parallel-runs.md", self.read("skills/quality-sweep/SKILL.md"))
        self.assertIn("`diff --files <a,b,…>`", self.read("skills/bug-hunt/SKILL.md"))
        self.assertIn("`--into <report>`", self.read("skills/review-changes/SKILL.md"))
        self.assertIn("fix-loop", self.read("skills/walkthrough/SKILL.md"))

    def test_a_report_with_a_fix_loop_section_passes_the_tracker_check(self):
        template = (PLUGIN / "reference/trackers/bug-report.md").read_text(encoding="utf-8")
        self.assertIn("## Fix loop", template)
        report = ("# Bugs\n\n**Open:** 🟡 B2\n\n## Findings\n\n### B1 🔴 ✅ FIXED — one\n\n### B2 🟡 ⬜ OPEN — two\n\n"
                  "**Needs you:** pick the retention period.\n\n## Fix loop\n\n"
                  "- Round 1: fixed B1 · ✅ B1 · new B2 · parked B2. Stopped: no progress.\n")
        self.assertEqual(tracker.check(report), [])


if __name__ == "__main__":
    unittest.main()
