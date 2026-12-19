"""`tracker next-id|mark|sync`: the bookkeeping of bug reports, threat models and test designs, and who uses it."""
import re
import unittest

from tests._support import PLUGIN, TempRepo, run_cli
from tests.test_docs_tools import BUG_REPORT, TEST_DESIGN
from stackfoundry import tracker

INDEX = """# Bug reports

| Report | State | Open |
|---|---|---|
| [other](2026-01-01-web.md) | open | 🔴 B1 |
| [api](2026-01-01-api.md) | partial | 🔴 B9 |
"""
REPORT = "docs/bug-reports/2026-01-01-api.md"
README = "docs/bug-reports/README.md"
DESIGN = "docs/test-designs/2026-01-01-api.md"


def read(root, rel):
    return (root / rel).read_bytes().decode("utf-8")


class NextIdTests(unittest.TestCase):
    def next(self, files, *args):
        with TempRepo(files) as root:
            proc = run_cli(["tracker", "next-id", *args], cwd=root)
        return proc.returncode, proc.stdout.strip(), proc.stderr

    def test_highest_across_files_whatever_the_marker(self):
        files = {"a-api.md": BUG_REPORT, "b-api.md": "**Open:** none\n\n### B11 🔵 🚫 WONT-FIX — x\n"}
        self.assertEqual(self.next(files, "--prefix", "B", "a-api.md", "b-api.md")[:2], (0, "B12"))

    def test_a_glob_the_shell_did_not_expand(self):
        self.assertEqual(self.next({"d/x-api.md": BUG_REPORT}, "--prefix", "B", "d/*-api.md")[:2], (0, "B5"))

    def test_a_glob_with_no_match_starts_at_one_and_a_missing_file_is_an_error(self):
        self.assertEqual(self.next({}, "--prefix", "S", "d/*-api.md")[:2], (0, "S1"))
        code, out, err = self.next({}, "--prefix", "S", "d/api.md")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("no such file", err)

    def test_the_index_readme_is_not_counted(self):
        files = {"d/README.md": "### B90 🟡 ⬜ OPEN — an example\n", "d/r.md": BUG_REPORT}
        self.assertEqual(self.next(files, "--prefix", "B", "d")[:2], (0, "B5"))

    def test_joined_hyphenated_malformed_and_banner_only_ids(self):
        self.assertEqual(tracker.next_id("B", ["### B7/B12 🟡 ⬜ OPEN — two\n"]), "B13")
        self.assertEqual(tracker.next_id("PAY", ["### PAY-3 🟡 ⬜ OPEN — x\n"]), "PAY-4")
        self.assertEqual(tracker.next_id("TD-", [TEST_DESIGN]), "TD-5")
        self.assertEqual(tracker.next_id("B", ["### B8 no severity yet\n"]), "B9")
        self.assertEqual(tracker.next_id("B", ["**Open:** 🔴 B20\n"]), "B21")

    def test_another_prefix_and_prose_do_not_count(self):
        self.assertEqual(tracker.next_id("B", ["### AB9 🟡 ⬜ OPEN — x\n\nB99 is only mentioned\n"]), "B1")

    def test_a_bad_prefix_is_refused(self):
        with self.assertRaises(ValueError):
            tracker.next_id("b", [])


class MarkTests(unittest.TestCase):
    def test_every_finding_status(self):
        for status, marker in tracker.FINDING_STATUS.items():
            with self.subTest(status=status):
                text = tracker.sync_text(tracker.mark_text(BUG_REPORT, "B3", status))
                self.assertIn(f"### B3 🟡 {marker} — missing guard\n", text)
                self.assertEqual(tracker.check(text), [])

    def test_every_row_status(self):
        for status, marker in tracker.ROW_STATUS.items():
            with self.subTest(status=status):
                note = "why" if status in tracker.NEEDS_NOTE else None
                text = tracker.sync_text(tracker.mark_text(TEST_DESIGN, "TD-1", status, note))
                self.assertIn(f"| TD-1 | a | boundary | unit | spec §2 | {marker}{' why' if note else ''} |\n", text)
                self.assertEqual(tracker.check(text), [])
                self.assertIn("· **Questions:** Q1", text)

    def test_a_status_that_needs_a_note_is_refused_without_one(self):
        for status in tracker.NEEDS_NOTE:
            for note in (None, " "):
                with self.subTest(status=status, note=note), self.assertRaisesRegex(ValueError, "needs --note"):
                    tracker.mark_text(TEST_DESIGN, "TD-1", status, note)

    def test_a_note_that_would_break_the_table_is_refused(self):
        for note in ("a | b", "a\nb"):
            with self.subTest(note=note), self.assertRaisesRegex(ValueError, "table cell"):
                tracker.mark_text(TEST_DESIGN, "TD-1", "flagged", note)

    def test_a_reviewed_row_keeps_its_test_but_not_a_flag(self):
        written = tracker.mark_text(TEST_DESIGN, "TD-1", "written", "`t.py::TestA`")
        self.assertIn("| ✅ `t.py::TestA` |", tracker.mark_text(written, "TD-1", "sound"))
        flagged = tracker.mark_text(TEST_DESIGN, "TD-1", "flagged", "WEAK: no assert")
        self.assertIn("| spec §2 | ✅ |", tracker.mark_text(flagged, "TD-1", "sound"))

    def test_an_escaped_pipe_in_the_cell_is_not_a_cell_border(self):
        row = TEST_DESIGN.replace("| spec §2 | ⬜ |", "| spec §2 | ⬜ a \\| b |")
        self.assertIn("| spec §2 | ✅ |", tracker.mark_text(row, "TD-1", "sound"))

    def test_refusals_exit_2_and_leave_the_file(self):
        duplicate = BUG_REPORT + "### B1 🔴 ⬜ OPEN — again\n"
        cases = [(BUG_REPORT, ["B99", "fixed"], "no item B99"), (BUG_REPORT, ["B1", "sound"], "not a status"),
                 (BUG_REPORT, ["B1", "partial", "--note", "x"], "--note"), (duplicate, ["B1", "fixed"], "duplicate ids"),
                 ("# notes\n", ["B1", "fixed"], "not a tracker"), (TEST_DESIGN, ["TD-1", "fixed"], "not a status")]
        for text, args, message in cases:
            with self.subTest(args=args), TempRepo({REPORT: text}) as root:
                proc = run_cli(["tracker", "mark", REPORT, *args, "--write"], cwd=root)
                self.assertEqual(proc.returncode, 2, proc.stdout)
                self.assertIn(message, proc.stderr)
                self.assertEqual((root / REPORT).read_text(encoding="utf-8"), text)

    def test_writes_the_marker_the_banner_and_the_row(self):
        with TempRepo({REPORT: BUG_REPORT, README: INDEX}) as root:
            proc = run_cli(["tracker", "mark", REPORT, "B1", "fixed", "--write"], cwd=root)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("### B1 🔴 ✅ FIXED — race in order totals", read(root, REPORT))
            self.assertIn("**Open:** 🟡 B3", read(root, REPORT))
            self.assertIn("| [api](2026-01-01-api.md) | partial | 🟡 B3 |", read(root, README))
            self.assertIn("| [other](2026-01-01-web.md) | open | 🔴 B1 |", read(root, README))


class SyncTests(unittest.TestCase):
    def test_a_tally_or_wrong_banner_is_rebuilt_by_severity(self):
        for banner in ("2 open, 1 fixed", "🔴 B1, B3", "none"):
            with self.subTest(banner=banner):
                broken = BUG_REPORT.replace("🔴 B1 · 🟡 B3", banner, 1)
                self.assertEqual(tracker.sync_text(broken), BUG_REPORT)

    def test_ids_sort_by_number(self):
        text = "# t\n\n**Open:** none\n\n" + "".join(f"### B{n} 🔵 ⬜ OPEN — x\n" for n in (10, 9, 2))
        self.assertIn("**Open:** 🔵 B2, B9, B10\n", tracker.sync_text(text))

    def test_none_open(self):
        text = BUG_REPORT.replace("⬜ OPEN", "✅ FIXED").replace("⚠️ PARTIAL", "✅ FIXED")
        self.assertIn("**Open:** none\n", tracker.sync_text(text))

    def test_a_hand_wrapped_banner_leaves_no_stale_ids_and_prose_stays(self):
        wrapped = BUG_REPORT.replace("🔴 B1 · 🟡 B3", "🔴 B1 ·\n🟡 B2, B3", 1)
        self.assertEqual(tracker.sync_text(wrapped), BUG_REPORT)
        prose = BUG_REPORT.replace("· 🟡 B3\n", "· 🟡 B3\nScope: api.\n", 1)
        self.assertEqual(tracker.sync_text(prose), prose)

    def test_a_missing_banner_goes_under_the_title(self):
        bare = BUG_REPORT.replace("**Open:** 🔴 B1 · 🟡 B3\n\n", "", 1)
        self.assertEqual(tracker.sync_text(bare), BUG_REPORT)

    def test_without_write_nothing_changes_and_the_change_is_shown(self):
        stale = BUG_REPORT.replace(" · 🟡 B3", "", 1)
        with TempRepo({REPORT: stale, README: INDEX}) as root:
            before = read(root, REPORT), read(root, README)
            proc = run_cli(["tracker", "sync", REPORT], cwd=root)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("+**Open:** 🔴 B1 · 🟡 B3", proc.stdout)
            self.assertIn(f"would write {README}", proc.stdout)
            self.assertEqual((read(root, REPORT), read(root, README)), before)

    def test_crlf_is_kept(self):
        with TempRepo() as root:
            (root / "r.md").write_bytes(BUG_REPORT.replace(" · 🟡 B3", "", 1).replace("\n", "\r\n").encode("utf-8"))
            self.assertEqual(run_cli(["tracker", "sync", "r.md", "--write"], cwd=root).returncode, 0)
            self.assertEqual((root / "r.md").read_bytes(), BUG_REPORT.replace("\n", "\r\n").encode("utf-8"))

    def test_the_index_state_word(self):
        closed = BUG_REPORT.replace("⬜ OPEN", "✅ FIXED").replace("⚠️ PARTIAL", "✅ FIXED")
        name = "2026-01-01-api.md"
        self.assertIn(f"| [api]({name}) | closed | none |", tracker.index_text(INDEX, name, closed))
        was_closed = INDEX.replace("| partial | 🔴 B9 |", "| closed | none |")
        self.assertIn(f"| [api]({name}) | open | 🔴 B1 · 🟡 B3 |", tracker.index_text(was_closed, name, BUG_REPORT))
        own_word = INDEX.replace("| partial | 🔴 B9 |", "| living | 🔴 B9 |")
        self.assertIn(f"| [api]({name}) | living | none |", tracker.index_text(own_word, name, closed))

    def test_a_design_row_lists_its_questions_and_keeps_its_state(self):
        index = INDEX.replace("| partial | 🔴 B9 |", "| written | |")
        self.assertIn("| written | TD-1, TD-3 · Q1 |", tracker.index_text(index, "2026-01-01-api.md", TEST_DESIGN))

    def test_a_missing_row_is_said_not_added(self):
        with TempRepo({DESIGN: TEST_DESIGN, "docs/test-designs/README.md": "# Test designs\n"}) as root:
            proc = run_cli(["tracker", "sync", DESIGN, "--write"], cwd=root)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("no index row", proc.stdout)
            self.assertEqual((root / "docs/test-designs/README.md").read_text(encoding="utf-8"), "# Test designs\n")

    def test_an_index_is_refused(self):
        with TempRepo({README: INDEX}) as root:
            self.assertEqual(run_cli(["tracker", "sync", README, "--write"], cwd=root).returncode, 2)

    def test_what_sync_cannot_fix_exits_1(self):
        broken = TEST_DESIGN.replace("| spec §2 | ⬜ |", "| spec §2 | later |")
        with TempRepo({DESIGN: broken}) as root:
            proc = run_cli(["tracker", "sync", DESIGN, "--write"], cwd=root)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("without a status marker", proc.stdout)


class WiringTests(unittest.TestCase):
    """The skills that keep trackers call the commands instead of describing the bookkeeping."""

    USES = {"next-id": ("bug-hunt", "review-changes", "security-review-target", "threat-model", "debug", "fix-tests"),
            "mark": ("fix-verify", "write-tests", "review-tests", "fix-tests"),
            "sync": ("bug-hunt", "review-changes", "security-review-target", "threat-model", "debug", "fix-tests",
                     "design-tests", "quality-sweep")}

    def test_each_skill_names_its_commands(self):
        for action, skills in self.USES.items():
            for skill in skills:
                with self.subTest(skill=skill, action=action):
                    text = (PLUGIN / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
                    self.assertTrue(re.search(rf"stackfoundry\s+tracker\s+{action}\b", text),
                                    f"{skill} does not name `tracker {action}`")

    def test_the_docs_reconciler_previews_in_report_mode(self):
        text = re.sub(r"\s+", " ", (PLUGIN / "agents" / "docs-reconciler.md").read_text(encoding="utf-8"))
        for phrase in ("`stackfoundry tracker sync <file> --write`", "without `--write` in report mode"):
            self.assertTrue(phrase in text, phrase)


if __name__ == "__main__":
    unittest.main()
