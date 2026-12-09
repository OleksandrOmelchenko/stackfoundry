"""The plugin sweep's parked findings stay fixed: P2, P5, P8 and P30 (docs/bug-reports/2026-12-04-plugin-sweep.md)."""
from tests import _support  # noqa: F401

import re
import unittest

from stackfoundry import roles

PLUGIN = _support.PLUGIN
SKILLS = PLUGIN / "skills"
AGENTS = PLUGIN / "agents"


def read(path) -> str:
    """The file with its line breaks folded, so a phrase wrapped across lines still matches."""
    return " ".join(path.read_text(encoding="utf-8").split())


def skill(name: str) -> str:
    return read(SKILLS / name / "SKILL.md")


def agent(name: str) -> str:
    return read(AGENTS / f"{name}.md")


def between(text: str, start: str, end: str) -> str:
    return text[text.index(start):text.index(end)]


# A numbered bold step label (`5. **Fan out.**`) or a numbered section heading (`## 3. Research`).
STEP_LABEL = re.compile(r"^(?: *\d+\. \*\*|## \d+\. )", re.M)


def steps(name: str) -> list[tuple[str, str]]:
    """(label, text) of each numbered step of a skill before its Tooling: from its label to the next label, line
    breaks folded."""
    raw = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8").split("\n## Tooling")[0]
    marks = list(STEP_LABEL.finditer(raw))
    out = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(raw)
        chunk = raw[m.start():end]
        label = chunk.splitlines()[0].strip() if chunk.startswith("## ") else chunk.split(".")[0].strip()
        out.append((label, " ".join(chunk.split())))
    return out


class FanOutTests(unittest.TestCase):
    """P2: the one-message fan-out check really checks something, and tech-radar's extra researcher never makes 21."""

    PHRASES = ("all in one message", "in one message", "in a single message", "in the same message")

    def test_the_one_message_check_matches_at_least_one_skill(self):
        # A check whose loop never runs passes on anything: a reworded skill would silently empty it.
        matched = [path.parent.name for path in sorted(SKILLS.glob("*/SKILL.md"))
                   if any(p in read(path) for p in self.PHRASES)]
        self.assertTrue(matched, "no skill dispatches in one message: the fan-out check would test nothing")
        for name in matched:
            with self.subTest(skill=name):
                self.assertIn("reference/parallel-runs.md", skill(name))

    def test_tech_radar_puts_the_claude_code_researcher_where_there_is_room(self):
        text = skill("tech-radar")
        step = between(text, "3. **Claude Code**", "4. **Cite and route every item.**")
        self.assertIn("in the last batch when it has room, otherwise in a batch of its own", step)
        tooling = text[text.index("## Tooling"):]
        self.assertIn("in the last batch when it has room, otherwise in a batch of its own", tooling)
        self.assertNotIn("in the last batch, asked", text)

    CAPS = ("at most 20 per message", "never more than 20 at once")
    ROLES = sorted(path.stem for path in AGENTS.glob("*.md"))

    def per_item_steps(self) -> dict[tuple[str, str], str]:
        """Every numbered step that dispatches one agent per item: "one `<role>` per <item>" (a role named with or
        without `stackfoundry:`, optionally followed by "agent"), "One verifier per", or "one per" in a step that
        names a role. Builders dispatched one at a time (**sequentially**) are not a fan-out."""
        roles = "|".join(map(re.escape, self.ROLES))
        one_role_per = re.compile(rf"\b[Oo]ne (?:`(?:stackfoundry:)?(?:{roles})`(?: agents?)? |verifier )per\b")
        one_per = re.compile(r"\b[Oo]ne per\b")
        names_role = re.compile(rf"`(?:stackfoundry:)?(?:{roles})`")
        found = {}
        for path in sorted(SKILLS.glob("*/SKILL.md")):
            for label, text in steps(path.parent.name):
                dispatches = one_role_per.search(text) or (one_per.search(text) and names_role.search(text))
                if dispatches and "**sequentially**" not in text:
                    found[(path.parent.name, label)] = text
        return found

    def test_every_per_item_step_carries_the_cap_in_its_own_text(self):
        # The cap in Tooling, or anywhere else in the file, does not reach the step that sends the agents.
        found = self.per_item_steps()
        self.assertTrue(found, "no per-item fan-out step matched: the check would test nothing")
        for must in (("bug-hunt", "5"), ("review-tests", "4"), ("design-tests", "4"),
                     ("security-review-target", "5"), ("debug", "5"), ("performance-review", "3"),
                     ("fix-verify", "4")):
            self.assertIn(must, found, f"{must} no longer matches the per-item fan-out check")
        for (name, label), text in found.items():
            with self.subTest(skill=name, step=label):
                self.assertTrue(any(cap in text for cap in self.CAPS), text[:120])

    def test_the_vote_steps_carry_the_cap_themselves(self):
        for name, start, end in (("threat-model", "4. **Challenge the gaps.**", "5. **Write**"),
                                 ("review-tests", "5. **Second vote.**", "6. **Synthesize**")):
            with self.subTest(skill=name):
                self.assertIn("at most 20 per message", between(skill(name), start, end))


class FixVerifyBriefTests(unittest.TestCase):
    """P5: the verifier is told which change to judge, and a moved base branch never widens it."""

    def test_the_brief_names_base_range_and_the_merge_base(self):
        step = between(skill("fix-verify"), "4. **Fan out.**", "5. **Second votes.**")
        for clause in ("`base:` the ref", "`git merge-base <ref> HEAD`", "never the ref itself",
                       "`range:` the commits (commit mode)", "`git diff HEAD` plus untracked files",
                       "`--report` mode: no diff at all, the scope files as they are now, judged against the finding"):
            self.assertIn(clause, step)

    def test_both_verifiers_diff_from_the_fork_point_and_judge_report_mode_without_a_diff(self):
        for name in ("fix-verifier", "web-fix-verifier"):
            with self.subTest(agent=name):
                text = agent(name)
                self.assertIn("`base:` → `git merge-base <base> HEAD`, then `git diff` against that commit", text)
                self.assertIn("`range:` → `git diff <range>`", text)
                self.assertIn("`mode: report` → no diff, the scope files as they are now, judged against the "
                              "finding", text)
                self.assertIn("`git diff HEAD` plus untracked files", text)
                self.assertNotIn("`git diff <base>`", text)
                self.assertIn("plus untracked files (`git ls-files --others --exclude-standard`); `range:`", text)
                self.assertIn("the range exactly as given", text)
                self.assertIn("with `context: uncommitted` also `git diff HEAD` plus untracked files", text)

    def test_commit_mode_normalises_the_range_before_enumerating(self):
        step = between(skill("fix-verify"), "2. **Enumerate the fixes.**", "3. **Gate once")
        self.assertIn("a single commit `<sha>` becomes `<sha>^!`", step)
        self.assertIn("a two-dot `A..B` becomes the three-dot `A...B`", step)
        self.assertIn("`git diff --name-only <normalised range>`", step)
        self.assertLess(step.index("becomes `<sha>^!`"), step.index("`git diff --name-only"))
        brief = between(skill("fix-verify"), "4. **Fan out.**", "5. **Second votes.**")
        self.assertIn("in step 2's normalised form (`<sha>^!` or `A...B`)", brief)

    def test_base_mode_also_names_untracked_files(self):
        brief = between(skill("fix-verify"), "4. **Fan out.**", "5. **Second votes.**")
        base = between(brief, "`base:` the ref", "`range:` the commits")
        self.assertIn("plus untracked files (`git ls-files --others --exclude-standard`)", base)

    def test_report_mode_shows_the_verifier_what_the_fix_changed_beyond_the_finding(self):
        brief = between(skill("fix-verify"), "4. **Fan out.**", "5. **Second votes.**")
        self.assertIn("When the tree is not clean, add `context: uncommitted`", brief)
        self.assertIn("what the fix changed beyond the finding's files (a shared helper, a caller)", brief)


class ControlPlaneFlagTests(unittest.TestCase):
    """P8: the two editing roles flag control-plane files outside roles.ROLE_OUTPUTS instead of editing them."""

    def test_skill_agent_verifier_flags_pack_json_and_rule_copies(self):
        text = agent("skill-agent-verifier")
        self.assertIn("Of the control plane you edit only `.stackfoundry/agents/**` and `.stackfoundry/rules/**`.",
                      text)
        self.assertIn("A fix that falls on any other of those files is flagged with the exact change to make, "
                      "never edited", text)
        self.assertIn("never edited: a pack's `pack.json`, `targets.json`, `ecosystems.json`, a rulebook addition",
                      text)
        self.assertIn("is rendered, never hand-edited: flag `stackfoundry render-rule <canonical> --client "
                      "<assistant> --write` as its fix", text)
        # The old body changed rulebookPaths itself, which the guard asks about.
        self.assertNotIn("and the pack's `rulebookPaths` so a refresh keeps it", text)
        self.assertNotIn("(and pack `rulebookPaths`)", text)

    def test_docs_reconciler_flags_rulebooks_profiles_and_rule_copies(self):
        text = agent("docs-reconciler")
        self.assertIn("Of the control plane you edit only `CLAUDE.md`, `AGENTS.md` and `GEMINI.md`.", text)
        self.assertIn("A fix that falls on any other of those files is flagged with the exact change to make, never "
                      "edited, however mechanical: `.stackfoundry/rules/*.md`, `.stackfoundry/profile.md`, "
                      "`.stackfoundry/targets/*.md`", text)
        self.assertIn("is rendered, never hand-edited: flag `stackfoundry render-rule <canonical> --client "
                      "<assistant> --write` as its fix", text)
        self.assertNotIn("the rulebooks (`.stackfoundry/rules/` and their copies)", text)

    def test_rendered_rulebooks_are_fixed_at_their_source_by_both_roles(self):
        for name in ("skill-agent-verifier", "docs-reconciler"):
            with self.subTest(agent=name):
                text = agent(name)
                self.assertIn("A pack rulebook (`.stackfoundry/rules/<layer>-*.md`", text)
                self.assertIn("(its `rulebookPaths` for a glob, the rule's `where` anchor for a path) plus "
                              "`stackfoundry pack render .stackfoundry/packs/<id>/pack.json --out "
                              ".stackfoundry/rules/<id>.md`", text)
                self.assertIn("A shared rulebook (`testing`, `documentation`, `dependency-bumps`, `benchmarking`) is "
                              "rendered by `stackfoundry render-rulebook`", text)
                self.assertIn("`targets.json` `testPaths`", text)
                self.assertIn("`.stackfoundry/rulebook-additions/<name>.md` (its `extraPaths`", text)
                self.assertIn("plus `stackfoundry render-rulebook <name> --write`", text)

    def test_the_verifier_edits_in_rules_only_a_hand_written_rulebook(self):
        text = agent("skill-agent-verifier")
        self.assertIn("**A rendered file is fixed at its source, never by hand**, even where you may edit", text)
        self.assertIn("In `.stackfoundry/rules/**` you edit only a hand-written repo rulebook that no command renders",
                      text)

    def test_team_agent_copies_are_rendered_from_the_canonical_file(self):
        command = "`stackfoundry render-agent .stackfoundry/agents/<name>.md --client <assistant> --write`"
        verifier = agent("skill-agent-verifier")
        self.assertIn("never hand-edited: fix the canonical file, which you own, and flag " + command, verifier)
        reconciler = agent("docs-reconciler")
        self.assertIn("never hand-edited: flag both the change to the canonical `.stackfoundry/agents/<name>.md` and "
                      + command, reconciler)
        for name, text in (("skill-agent-verifier", verifier), ("docs-reconciler", reconciler)):
            with self.subTest(agent=name):
                for folder in (".claude/agents/", ".codex/agents/", ".github/agents/", ".cursor/agents/",
                               ".gemini/agents/"):
                    self.assertIn(f"`{folder}`", text)
                tooling = text[text.index("## Tooling"):]
                self.assertIn("`stackfoundry render-agent` to stdout only (never `--write`", tooling)

    def test_the_bodies_name_exactly_what_roles_py_lets_them_write(self):
        for name in ("skill-agent-verifier", "docs-reconciler"):
            with self.subTest(agent=name):
                text = agent(name)
                for glob in roles.CONTROL_PLANE:
                    self.assertIn(f"`{glob}`", text)
                for glob in roles.ROLE_OUTPUTS[name]:
                    self.assertIn(f"`{glob}`", text)

    def test_the_dispatching_skills_say_the_same(self):
        self.assertIn("Of the control plane it edits only `.stackfoundry/agents/**` and `.stackfoundry/rules/**`",
                      skill("skill-agent-verifier"))
        self.assertIn("Of the control plane it edits only `CLAUDE.md`, `AGENTS.md` and `GEMINI.md`",
                      skill("docs-reconciler"))
        for name in ("skill-agent-verifier", "docs-reconciler"):
            with self.subTest(skill=name):
                text = skill(name)
                for clause in ("`pack.json`", "`stackfoundry pack render`",
                               "`.stackfoundry/rulebook-additions/<name>.md`",
                               "`stackfoundry render-rulebook <name> --write`", "`stackfoundry render-agent`"):
                    self.assertIn(clause, text)


class HandedGateTests(unittest.TestCase):
    """P30: a skill handed `gate:` builds nothing after its dispatch, and the callers run the gates first."""

    NO_BUILD_AFTER_DISPATCH = {
        "fix-verify": ("**Given `gate:`**, this step runs no build and no lint",
                       "nothing builds from step 4's dispatch until the last verifier and second vote has returned"),
        "review-changes": ("**Given `gate:`**, run no build and no lint",
                           "Nothing here builds after step 3's dispatch then"),
        "bug-hunt": ("**Given `gate:`**, run neither",
                     "nothing builds from step 5's dispatch until the last hunter and refutation vote has returned"),
    }

    def test_no_skill_builds_after_its_dispatch_when_handed_a_gate(self):
        for name, clauses in self.NO_BUILD_AFTER_DISPATCH.items():
            with self.subTest(skill=name):
                text = skill(name)
                for clause in clauses:
                    self.assertIn(clause, text)
                hint = (SKILLS / name / "SKILL.md").read_text(encoding="utf-8").split("argument-hint:")[1]
                self.assertIn("[gate: <result>]", hint.splitlines()[0])

    def test_fix_loop_hands_its_gate_to_fix_verify_and_review_changes(self):
        text = skill("fix-loop")
        self.assertIn("/stackfoundry:fix-verify <target> --report <report> gate: <step 4's result for it>", text)
        self.assertIn("/stackfoundry:review-changes <delta paths> --into <report> gate: <step 4's results>", text)
        step6 = between(text, "6. **Review the delta.**", "7. **Decide.**")
        self.assertIn("handed to both skills as `gate:`", step6)
        self.assertIn("so neither builds", step6)

    def test_fix_loop_baseline_gates_one_target_at_a_time_before_its_hunts(self):
        step = between(skill("fix-loop"), "2. **Baseline.**", "3. **Fix.**")
        gates = step.index("every touched target's `gate.build` and `gate.lint`, tests-only targets included, one "
                           "target at a time")
        hunt = step.index("/stackfoundry:bug-hunt <target> diff --into <report> gate: <its result>")
        review = step.index("/stackfoundry:review-changes <scope> --into <report> gate: <the results>")
        self.assertLess(gates, hunt)
        self.assertLess(gates, review)
        self.assertIn("with every touched target's result", step)
        self.assertNotIn("each touched code target's `gate.build`", step)

    def test_review_changes_never_builds_a_target_the_handed_gate_misses(self):
        step = between(skill("review-changes"), "5. **Verify every finding before relaying it.**", "6. **Rank**")
        self.assertIn("Every touched target the handed result does not cover (a tests-only one included) is listed "
                      "under Not covered as unbuilt and unlinted; it is never built here.", step)

    def test_review_changes_passes_its_gate_to_its_reviewers(self):
        step = between(skill("review-changes"), "3. **Dispatch", "4. **Deduplicate")
        self.assertIn("when this skill was handed `gate:`, `gate:` that result for the agent's target", step)

    def test_quality_sweep_gates_one_target_at_a_time_before_its_hunts(self):
        step = between(skill("quality-sweep"), "3. **Hunt.**", "4. **Fix**")
        gates = step.index("each touched target's `gate.build` and `gate.lint`, tests-only targets included, one "
                           "target at a time")
        hunt = step.index("/stackfoundry:bug-hunt <target> diff --into <report> gate: <its result>")
        self.assertLess(gates, hunt)
        self.assertIn("no hunt builds after its dispatch", step)
        self.assertIn("briefed with `concurrency: read-only, do not build` and `gate:` the results for its files' "
                      "targets", step)


class TeamOwnRuleTests(unittest.TestCase):
    """P34: a rule kept only in an assistant's folder (no canonical file) is the team's own, as the guard treats it
    (guard._rendered_copy); flagging a render-rule for it would name a command that cannot run."""

    def test_both_agents_fix_a_rule_with_no_canonical_file_in_place(self):
        for name in ("skill-agent-verifier", "docs-reconciler"):
            with self.subTest(agent=name):
                text = re.sub(r"\s+", " ", agent(name))
                self.assertIn("with no canonical `.stackfoundry/rules/<id>.md` beside it is not a copy: it is the "
                              "team's own, fixed in place", text)
        # P34 (fix-verify, round 3): the scope and the must-not lines agree, and so do the dispatching skills
        self.assertIn("a team's own rule with no canonical file", agent("skill-agent-verifier"))
        self.assertIn("a team's own rule in an assistant's folder (no canonical file)", agent("docs-reconciler"))
        for name in ("skill-agent-verifier", "docs-reconciler"):
            with self.subTest(skill=name):
                self.assertIn("a rule with no canonical file is the team's own", skill(name))


if __name__ == "__main__":
    unittest.main()
