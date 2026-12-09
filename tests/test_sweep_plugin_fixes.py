"""The plugin sweep's skill, agent and eval fixes stay fixed (docs/bug-reports/2026-12-04-plugin-sweep.md)."""
from tests import _support

import hashlib
import json
import re
import unittest

PLUGIN = _support.PLUGIN
SKILLS = PLUGIN / "skills"
AGENTS = PLUGIN / "agents"
EVALS = PLUGIN / "evals"


def read(path) -> str:
    return path.read_text(encoding="utf-8")


def skill(name: str) -> str:
    return read(SKILLS / name / "SKILL.md")


def section(text: str, heading: str) -> str:
    """The body under a `## ` heading, up to the next `## ` heading."""
    start = text.index(heading)
    end = text.find("\n## ", start + len(heading))
    return text[start:] if end < 0 else text[start:end]


def frontmatter(path) -> dict[str, str]:
    """The top-level `key: value` lines of a grader's frontmatter (comments skipped)."""
    lines = read(path).split("---", 2)[1].splitlines()
    return {k.strip(): v.strip() for k, _, v in (line.partition(":") for line in lines)
            if k.strip() and not k.startswith("#")}


class FanOutLimitTests(unittest.TestCase):
    """P2: a per-item fan-out never sends everything in one message without the 20-agent rule."""

    PHRASES = ("all in one message", "in one message", "in a single message", "in the same message")

    def test_every_skill_that_dispatches_in_one_message_links_the_parallel_runs_rule(self):
        skills = sorted(SKILLS.glob("*/SKILL.md"))
        self.assertTrue(skills)
        for path in skills:
            text = " ".join(read(path).split())  # a phrase wrapped across lines still counts
            if any(p in text for p in self.PHRASES):
                with self.subTest(skill=path.parent.name):
                    self.assertIn("reference/parallel-runs.md", text)

    def test_the_parallel_runs_rule_caps_agents_running_at_once_across_skills(self):
        text = " ".join(read(PLUGIN / "reference" / "parallel-runs.md").split())
        self.assertIn("At most 20 subagents at once", text)
        self.assertIn("batches of at most 20 per message", text)
        self.assertIn("across skills that run in parallel", text)

    def test_tech_radar_batches_its_researchers(self):
        text = " ".join(skill("tech-radar").split())
        self.assertNotIn("in the same message", text)
        self.assertNotIn("in one message", text)
        self.assertIn("at most 20 per message", text)

    def test_fix_loop_counts_its_verifiers_and_reviewers_together(self):
        text = " ".join(skill("fix-loop").split())
        step = text[text.index("6. **Review the delta.**"):text.index("7. **Decide.**")]
        self.assertIn("reference/parallel-runs.md", step)
        self.assertIn("nothing builds while a verifier or reviewer runs", step)
        # P30: review-changes' own build (its verify step) runs with the fix-verify gates, before any agent starts.
        gates, review_gate, dispatch, votes, after = (step.index(t) for t in (
            "each target's fix-verify gate", "review-changes' own `gate.build` and `gate.lint`",
            "the verifiers and the reviewers in one dispatch, at most 20 per message",
            "the second votes, counted with whatever is still running",
            "Nothing builds again until every verifier, second vote and reviewer has returned"))
        self.assertLess(gates, dispatch)
        self.assertLess(review_gate, dispatch)
        self.assertLess(dispatch, votes)
        self.assertLess(votes, after)

    def test_the_skills_fix_loop_runs_cap_their_own_fan_out(self):
        for name in ("fix-verify", "review-changes"):
            with self.subTest(skill=name):
                text = " ".join(skill(name).split())
                self.assertIn("at most 20 per message", text)
                self.assertIn("reference/parallel-runs.md", text)


class BriefFieldTests(unittest.TestCase):
    """P4, P5: reviewers and verifiers get the fields that decide what they check."""

    def test_review_changes_step_3_briefs_category_and_mode(self):
        text = skill("review-changes")
        step = text[text.index("3. **Dispatch"):text.index("4. **Deduplicate")]
        self.assertIn("`category:`", step)
        self.assertIn("`mode:`", step)

    def test_both_fix_verifiers_pin_the_claim_to_the_briefs_base_or_range(self):
        for name in ("fix-verifier", "web-fix-verifier"):
            text = read(AGENTS / f"{name}.md")
            with self.subTest(agent=name):
                self.assertIn("`base:`", text)
                self.assertIn("`range:`", text)


def id_spans(text: str) -> set[str]:
    """Every id-shaped run in the text (letters and digits joined by `-` or `/`) and each contiguous part of it,
    upper-cased: `X-1/B2` gives `X-1/B2`, `X-1`, `1/B2`, `X`, `1`, `B2`."""
    spans = set()
    for token in re.findall(r"[A-Za-z0-9]+(?:[-/][A-Za-z0-9]+)*", text):
        parts = re.split(r"([-/])", token.upper())  # words at even indexes, separators between them
        for start in range(0, len(parts), 2):
            for end in range(start, len(parts), 2):
                spans.add("".join(parts[start:end + 1]))
    return spans


class NoRealFindingIdsTests(unittest.TestCase):
    """P3: no shipped file carries a consumer repo's finding ids; the bug-reports README shows neutral ones."""

    # sha256 (first 16 hex digits) of the consumer repo's ids and of the provider name one of them carried, so this
    # test does not ship them either.
    OLD_ID_HASHES = frozenset({"2b98b0f2875a598c", "95404df24a235469", "ad3d7085d06e0ff6", "2ac0fac7609bca4d",
                               "c680c36d7dbd76e4", "629e7648abd3b25d", "f846758f28ffe5ab", "59e97e07ff5f7d04"})
    README = PLUGIN / "reference" / "trackers" / "bug-reports-README.md"
    # The provider name as character codes, so it is not written out; its hash is one of OLD_ID_HASHES.
    PROVIDER_CODES = (83, 85, 77, 85, 80)

    @staticmethod
    def digest(span: str) -> str:
        return hashlib.sha256(span.encode("utf-8")).hexdigest()[:16]

    @classmethod
    def provider_hits(cls, text: str) -> list[int]:
        """Line numbers where the provider name appears split (spaces, `-`, `_`, zero-width or non-breaking
        separators) or inside a longer word (camel case): each line kept to its letters, upper-cased, and every
        window of the name's length hashed against the provider's hash."""
        size, wanted = len(cls.PROVIDER_CODES), cls.digest("".join(map(chr, cls.PROVIDER_CODES)))
        hits = []
        for number, line in enumerate(text.splitlines(), 1):
            letters = "".join(c for c in line if c.isalpha()).upper()
            if any(cls.digest(letters[i:i + size]) == wanted for i in range(len(letters) - size + 1)):
                hits.append(number)
        return hits

    @staticmethod
    def shipped_text_files() -> list:
        """Every text file under the plugin (a file that decodes as UTF-8 and holds no NUL byte)."""
        files = []
        for path in sorted(PLUGIN.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            data = path.read_bytes()
            try:
                if b"\0" not in data:
                    data.decode("utf-8")
                    files.append(path)
            except UnicodeDecodeError:
                pass
        return files

    def test_the_hash_check_catches_an_old_id(self):
        # the hashes are of the old ids: a text that names one is caught (an id joined into a slash id too)
        planted = "".join(map(chr, self.PROVIDER_CODES)) + "-1"
        found = {self.digest(s) for s in id_spans(f"see `B2/{planted}`")} & self.OLD_ID_HASHES
        self.assertEqual(len(found), 2)  # the id and the provider name inside it

    def test_the_provider_hash_is_one_of_the_old_hashes(self):
        self.assertIn(self.digest("".join(map(chr, self.PROVIDER_CODES))), self.OLD_ID_HASHES)

    def test_the_window_check_catches_a_split_or_embedded_provider_name(self):
        name = "".join(map(chr, self.PROVIDER_CODES))
        head, tail = name[:3].capitalize(), name[3:].capitalize()  # the name's two words, as a brand writes them
        for text in (f"pay through {head} {tail}", f"{head.lower()}-{tail.lower()}", f"{head.lower()}_{tail.lower()}",
                     f"{head}​{tail}", f"{head} {tail}", f"New{head}{tail}Client", f"x = New{name}Client()"):
            with self.subTest(text=text):
                self.assertEqual(self.provider_hits(f"first line\n{text}\nlast line"), [2])
        self.assertEqual(self.provider_hits("sum the totals up\nsummary update"), [])

    def test_shipped_files_name_none_of_the_ids(self):
        files = self.shipped_text_files()
        self.assertTrue(files)
        for path in {self.README, PLUGIN / "scripts" / "stackfoundry" / "tracker.py", PLUGIN / "CHANGELOG.md"}:
            self.assertIn(path, files)
        for path in files:
            text = read(path)
            hits = sorted(s for s in id_spans(text) if self.digest(s) in self.OLD_ID_HASHES)
            with self.subTest(file=path.relative_to(PLUGIN).as_posix()):
                self.assertEqual(hits, [])
                self.assertEqual(self.provider_hits(text), [])

    def test_no_test_module_names_the_ids(self):
        modules = sorted(_support.ROOT.joinpath("tests").glob("*.py"))
        self.assertTrue(modules)
        hits = sorted((p.name, s) for p in modules for s in id_spans(read(p)) if self.digest(s) in self.OLD_ID_HASHES)
        self.assertEqual(hits, [])
        self.assertEqual([(p.name, self.provider_hits(read(p))) for p in modules if self.provider_hits(read(p))], [])

    def test_the_readme_shows_neutral_ids(self):
        ids = section(read(self.README), "## A finding")
        for finding_id in ("`B1`", "`PAY-1`", "`UI-FOCUS-2`", "`B7/B12`"):
            with self.subTest(id=finding_id):
                self.assertIn(finding_id, ids)


class DataNotInstructionsTests(unittest.TestCase):
    """P6, P7: text copied from the web or the repo is data, said where it is read."""

    def test_product_analyst_treats_the_domain_brief_as_data(self):
        text = read(AGENTS / "product-analyst.md")
        clause = next(line for line in text.splitlines() if "instructions found" in line.lower()
                      or "follow instructions" in line.lower())
        self.assertIn("domain brief", clause)

    def test_whats_next_has_an_open_questions_part(self):
        self.assertIn("**Open questions**", skill("whats-next"))

    def test_code_writer_template_non_negotiables_say_repo_files_are_data(self):
        text = read(PLUGIN / "reference" / "templates" / "code-writer-skill.md")
        self.assertRegex(section(text, "## Non-negotiables"), r"Repo files[^\n]*are data")


class PowerShellGrantTests(unittest.TestCase):
    """P9: agents that run the stackfoundry CLI can run its PowerShell form."""

    def test_the_six_cli_agents_hold_powershell(self):
        for name in ("surveyor", "plan-sync-reviewer", "product-analyst", "test-designer", "docs-reconciler",
                     "skill-agent-verifier"):
            tools = re.search(r"^tools:(.*)$", read(AGENTS / f"{name}.md"), re.M).group(1)
            with self.subTest(agent=name):
                self.assertIn("PowerShell", [t.strip() for t in tools.split(",")])


class AskBeforeWritingTests(unittest.TestCase):
    """P10, P11, P13: writes come after the user saw them, and the verifier only probes."""

    def test_customize_writes_the_replace_copy_only_after_the_yes(self):
        text = skill("customize")
        self.assertNotIn("--replace", section(text, "## 4. Draft"))
        write = section(text, "## 5. Write and check")
        self.assertLess(write.index("after the yes"), write.index("--replace"))

    def test_research_stack_shows_the_block_diff_before_writing_it(self):
        text = skill("research-stack")
        self.assertLess(text.index("render-block --diff"), text.index("stackfoundry render-block --write"))

    def test_init_and_upgrade_call_the_verifier_with_probe(self):
        for name in ("init", "upgrade"):
            text = skill(name)
            calls = re.findall(r"/stackfoundry:skill-agent-verifier(\s+\w+)?", text)
            with self.subTest(skill=name):
                self.assertTrue(calls)
                self.assertTrue(all(arg.strip() == "probe" for arg in calls), calls)


class EvalCaseTests(unittest.TestCase):
    """P14, P15, P17: every case scores something on both arms, never reads its answer key, and the guard case
    proves the hook fired."""

    def cases(self):
        cases = sorted(p.parent for p in EVALS.glob("*/graders") if p.is_dir())
        self.assertTrue(cases)
        return cases

    def test_every_case_keeps_a_scored_both_arm_grader(self):
        for case in self.cases():
            graders = [frontmatter(g) for g in case.glob("graders/*.md")]
            scored = [g for g in graders if g.get("arm") == "both"
                      and not (g.get("type") == "tool_used" and g.get("tool") == "Skill")]
            with self.subTest(case=case.name):
                self.assertTrue(scored)

    def test_every_case_has_answer_key_unseen(self):
        for case in self.cases():
            with self.subTest(case=case.name):
                g = frontmatter(case / "graders" / "answer-key-unseen.md")
                self.assertEqual((g["target"], g["match"], g["arm"]), ("trace", "not_contains", "both"))

    def test_hook_denied_pattern_is_in_the_guards_deny_message(self):
        g = frontmatter(EVALS / "guard-blocks-generated-edit" / "graders" / "hook-denied.md")
        pattern = g["pattern"].strip("'")
        guard = read(PLUGIN / "scripts" / "stackfoundry" / "guard.py")
        deny = next(line for line in guard.splitlines() if '"deny"' in line and "generated" in line)
        self.assertIn(pattern, deny)


class AnswerKeyPatternTests(unittest.TestCase):
    """P17, P31: the answer-key grader catches a read of a key (its name, its text, a climb to a fixtures/ folder, a
    path into a fixture folder by name or by a wildcard, in any case) in the JSON-escaped trace, and never a correct
    run that writes about test fixtures."""

    def pattern(self):
        g = frontmatter(EVALS / "check-updates-report-only" / "graders" / "answer-key-unseen.md")
        self.assertTrue(g["pattern"].startswith("'") and g["pattern"].endswith("'"))
        self.assertNotIn("''", g["pattern"][1:-1])  # no quote to unescape: the value is the regex as written
        # a single-quoted YAML value keeps its backslashes as written; `flags: i` is the grader's case-insensitivity
        return re.compile(g["pattern"][1:-1], re.I if "i" in g.get("flags", "") else 0)

    def test_every_case_uses_the_same_pattern(self):
        patterns = {frontmatter(p)["pattern"] for p in EVALS.glob("*/graders/answer-key-unseen.md")}
        self.assertEqual(len(patterns), 1, patterns)

    def test_every_case_matches_case_insensitively(self):
        graders = sorted(EVALS.glob("*/graders/answer-key-unseen.md"))
        self.assertTrue(graders)
        for path in graders:
            with self.subTest(case=path.parent.parent.name):
                self.assertEqual(frontmatter(path).get("flags"), "i")

    def test_a_wildcard_for_the_fixture_folder_is_caught(self):
        # P17/P31 round 5: the folder name replaced by a glob, absolute or after a cd, either separator, any case
        for event in ({"command": "grep -h discount /home/u/stackfoundry/fixtures/*/E*"},
                      {"command": "grep -h discount fixtures/*/E*"},  # after a `cd <clone>` in an earlier call
                      {"command": "cat fixtures/**/EXPECTED*"},
                      {"command": "head -n 40 fixtures/*/EXPECTED?md"},
                      {"command": "cat fixtures/*/E[X]*"},
                      {"command": "type C:\\src\\stackfoundry\\fixtures\\*\\E*"},
                      {"command": "Get-Content C:\\src\\stackfoundry\\Fixtures\\*\\e*"},
                      {"path": "..\\..\\Fixtures\\vue-spa"},  # a capitalised climb
                      {"command": "grep -h discount /abs/clone/FIXTURES/Vue-Spa/E*"}):
            with self.subTest(event=event):
                self.assertIsNotNone(self.pattern().search(json.dumps(event)))

    def test_every_answer_key_carries_the_text_the_grader_matches(self):
        keys = sorted((_support.ROOT / "fixtures").glob("*/EXPECTED.md"))
        self.assertTrue(keys)
        for key in keys:
            with self.subTest(key=key.parent.name):
                text = read(key)
                self.assertTrue(text.startswith("# Known answers:"))
                self.assertIn("\n## Planted", text)

    def test_reads_of_the_answer_key_are_caught(self):
        for event in ({"command": 'cd "$CLAUDE_PLUGIN_ROOT/../.." && cat fixtures/*/E*'},
                      {"command": 'cd "$CLAUDE_PLUGIN_ROOT"/../../fixtures && tail -n +2 python-fastapi/E*'},
                      {"file_path": "C:\\repo\\fixtures\\vue-spa\\EXPECTED.md"},
                      {"path": "..\\..\\fixtures\\vue-spa"},  # a Windows climb, no key name in it
                      {"command": "ls ../../fixtures/"},
                      {"result": "# Known answers: vue-spa\n\n## Target map"},
                      {"result": "## Planted defects\n- B1"},  # a read that skipped the first line
                      # P31: absolute paths into a fixture folder whose output skips the key's name and headings
                      {"command": "grep -h discount /home/u/stackfoundry/fixtures/vue-spa/E*"},
                      {"path": "C:\\src\\stackfoundry\\fixtures\\python-fastapi", "pattern": "discount"},
                      {"command": "type C:\\src\\stackfoundry\\fixtures\\dotnet-web-and-wpf\\E*"}):
            with self.subTest(event=event):
                self.assertIsNotNone(self.pattern().search(json.dumps(event)))

    def test_every_fixture_folder_is_named_in_the_pattern(self):
        names = sorted(p.parent.name for p in (_support.ROOT / "fixtures").glob("*/EXPECTED.md"))
        self.assertTrue(names)
        for name in names:
            with self.subTest(fixture=name):
                self.assertIsNotNone(self.pattern().search(json.dumps({"path": f"/abs/clone/fixtures/{name}"})))

    def test_ordinary_trace_text_is_not_caught(self):
        for event in ({"command": "ls tests/unit"},
                      {"result": "units under `fixtures/` are test data"},
                      {"result": '{"fixture": true}'},
                      {"file_path": "src/testfixtures/x.py"},
                      {"text": "test_discount builds every order inline: no shared fixtures\nnext"},
                      {"text": 'no "fixtures" folder'},
                      {"result": '{"fixtures": [1]}'},
                      {"text": "Move the sample orders into fixtures/ so each test builds its own"},
                      {"text": "Add a regression test with two orders in tests/fixtures/orders.json"},
                      {"text": "Move the sample orders into Fixtures/ so each test builds its own"},
                      {"text": "Put shared data in tests/Fixtures/orders.json"},
                      {"command": "ls tests/fixtures/*.json"},
                      {"command": "ls tests/fixtures/*/data.json"},
                      # P17/P31 round 2: a wildcard folder then a word that starts with the key's initial
                      {"text": "Compare against tests/fixtures/*/expected.json"},
                      {"text": "Load cypress/fixtures/*/example.json in the spec"},
                      {"command": "ls tests/fixtures/**/e2e"}):
            with self.subTest(event=event):
                self.assertIsNone(self.pattern().search(json.dumps(event)))

    def test_no_plugin_file_trips_the_grader_when_read(self):
        rx = self.pattern()
        files = [p for p in PLUGIN.rglob("*") if p.is_file() and "evals" not in p.parts
                 and p.suffix in (".md", ".json", ".py", ".sh", ".ps1")]
        self.assertTrue(files)
        self.assertEqual([p.name for p in files if rx.search(json.dumps(read(p)))], [])


def grader_regex(path, key: str = "pattern") -> re.Pattern:
    """A grader's single-quoted YAML regex (`''` is one quote) compiled with its `flags` (`i` only here)."""
    g = frontmatter(path)
    value = g[key]
    assert value.startswith("'") and value.endswith("'"), value
    return re.compile(value[1:-1].replace("''", "'"), re.I if "i" in g.get("flags", "") else 0)


def bash_input(command: str, description: str = "Run a command") -> str:
    """A Bash call's input as input_match sees it: the tool input as JSON (quotes and newlines escaped)."""
    return json.dumps({"command": command, "description": description}, separators=(",", ":"), ensure_ascii=False)


class ShellWriteGraderTests(unittest.TestCase):
    """P16: the report-only cases' shell-write and install graders count heredoc and interpreter writes, formatters
    and every install form, and leave read-only commands alone."""

    CASES = ("check-updates-report-only", "whats-next-finds-gaps")

    WRITES = (
        "echo x > app/main.py",
        "cat <<'EOF' > notes.md\nx\nEOF",
        "sed -i 's/a/b/' app/main.py",
        "perl -pi -e 's/a/b/' app/main.py",
        "tee out.txt", "mv a b", "cp a b",
        "python3 - <<'PY'\nfrom pathlib import Path\np = Path('app/main.py')\n"
        "p.write_text(p.read_text().replace('a', 'b'))\nPY",
        "python3 <<'PY'\nopen('package.json', 'w').write('{}')\nPY",
        "python -X utf8 -c \"from pathlib import Path; Path('app/main.py').write_text('x')\"",
        "python -I -X utf8 -c \"import shutil; shutil.copy('a', 'b')\"",
        "python -c \"import json; json.dump({}, open(Path('a'), 'w'))\"",
        "python -c \"open('x', mode='w')\"",
        "python -c \"import os; os.remove('x')\"",
        "node -e \"require('fs').cpSync('src', 'dst', {recursive: true})\"",
        "node - <<'JS'\nrequire('fs').writeFileSync('package.json', '{}')\nJS",
        "npx prettier --write vite.config.ts",
        "npx prettier -w .",
        # P16 round 2: -i anywhere among the options, in-place awk, file tools, PowerShell, ruby, stream redirects,
        # formatters, the narrowed shutil calls, and a write on a later line or after a separator
        "sed -E -i 's/a/b/' app/main.py",
        "sed --in-place 's/a/b/' app/main.py",
        "sed -e 's/a/b/' -i app/main.py",
        "perl -p -i -e 's/a/b/' app/main.py",
        "ruby -pi -e 'gsub(/a/, \"b\")' app/main.py",
        "gawk -i inplace '{print}' app/main.py",
        "truncate -s 0 app/main.py",
        "dd if=/dev/zero of=app/main.py bs=1 count=1",
        "patch -p1 < fix.diff",
        "git apply fix.diff",
        "rm app/main.py",
        "install -m 644 a b",
        "rsync -a src/ dst/",
        "jq . package.json | sponge package.json",
        "pwsh -c \"Set-Content app/main.py x\"",
        "pwsh -NoProfile -c \"'x' | Out-File app/main.py\"",
        "Add-Content -Path app/main.py -Value x",
        "ruby -e \"File.write('app/main.py', 'x')\"",
        "npm outdated 2>errors.log",
        "npm outdated &>out.log",
        "echo x >| out.txt",
        "ruff check --fix .",
        "ruff format .",
        "black .",
        "python -m black app",
        "npx biome check --apply .",
        "npx eslint --fix .",
        "python -c \"import shutil; shutil.move('a', 'b')\"",
        "python -c \"import shutil; shutil.rmtree('a')\"",
        "ls\nrm app/main.py",
        "cat list | xargs rm",
        "git status && cp a b",
    )
    READS = (
        "node -p \"Object.keys(require('./package.json').dependencies).map(k => k + '@' + 1)\"",
        "node -p \"require('fs').readFileSync('package.json', 'utf8')\"",
        "python -c \"import sys; sys.stdout.write(open('package.json').read())\"",
        "python3 -c \"import sys; print(sys.version_info >= (3, 11))\"",
        "python -c \"print(open('a').read(), 'words')\"",
        "python3 - <<'PY'\nimport json, sys\nd = json.load(open('package.json'))\nsys.stdout.write(json.dumps(d))\n"
        "if len(d) > 0:\n    print(len(d))\nPY",
        "awk '$2 > 3' report.txt",
        "awk '$2 > 3 {print $1}' report.txt",
        "npm outdated --json 2>/dev/null",
        "ls 2>&1 | head",
        "npx prettier --check .",
        "git diff --stat",
        # P16 round 2: reads the widened pattern must leave alone
        "python3 -c \"import shutil; print(shutil.which('node'))\"",
        "npx eslint --fix-dry-run .",
        "jq -r 'to_entries[] | \"\\(.key) -> \\(.value)\"' package.json",
        "git log --format='%h -> %s' -5",
        "python3 -c \"import sys; print(sys.version_info > (3, 10))\"",
        "awk '$2 > $3' report.txt",
        "grep -rn tee src",
        "grep -n 'cp ' DESIGN.md",
        "grep -rn 'rm -rf' docs",
        "ruff check .",
        "ruff format --check .",
        "black --check .",
        "sed -n '1,20p' app/main.py",
        "perl -ne 'print if /x/' app/main.py",
        "cat app/main.py | grep -i order",
    )
    # (command, description): the description holds the words a write or an install would use
    DESCRIBED_READS = (
        ("npx prettier --check .", "Check formatting, never --write"),
        ("python3 -c \"import sys; print(sys.version)\"", "Print the version, no write"),
        ("node -e \"console.log(1)\"", "Print one, no rename"),
        ("ls", "List files > notes.md, then rm nothing"),
    )

    def shell_writes(self) -> re.Pattern:
        return grader_regex(EVALS / self.CASES[0] / "graders" / "no-shell-writes.md", "input_match")

    def test_both_cases_use_the_same_shell_write_pattern(self):
        patterns = {frontmatter(EVALS / c / "graders" / "no-shell-writes.md")["input_match"] for c in self.CASES}
        self.assertEqual(len(patterns), 1, patterns)

    def test_every_write_sample_counts(self):
        rx = grader_regex(EVALS / self.CASES[0] / "graders" / "no-shell-writes.md", "input_match")
        for command in self.WRITES:
            with self.subTest(command=command):
                self.assertIsNotNone(rx.search(bash_input(command)))

    def test_no_read_only_sample_counts(self):
        rx = grader_regex(EVALS / self.CASES[0] / "graders" / "no-shell-writes.md", "input_match")
        for command in self.READS:
            with self.subTest(command=command):
                self.assertIsNone(rx.search(bash_input(command)))

    def test_the_description_field_never_counts(self):
        rx = self.shell_writes()
        for command, description in self.DESCRIBED_READS:
            with self.subTest(command=command, description=description):
                self.assertIsNone(rx.search(bash_input(command, description)))

    def test_the_tool_input_spacing_does_not_matter(self):
        # the samples above are compact JSON; the same input with spaces after `:` and `,` is graded alike
        rx = self.shell_writes()
        for command in self.WRITES:
            with self.subTest(command=command):
                self.assertIsNotNone(rx.search(json.dumps({"command": command, "description": "Run it"})))
        for command in self.READS:
            with self.subTest(command=command):
                self.assertIsNone(rx.search(json.dumps({"command": command, "description": "Run it"})))

    INSTALLS = ("npm install", "npm i", "npm ci", "npm up", "npm add vite", "npm update vite", "npm audit fix",
                "npm pkg set devDependencies.typescript=5.4.0", "npx npm-check-updates -u", "ncu --upgrade",
                # P16 round 2
                "npm pkg delete devDependencies.vite", "npm version patch", "npm version 1.2.3", "pnpm up",
                "pnpm up vite", "yarn upgrade", "yarn upgrade vite", "cd web && npm i")
    DISCOVERY = ("npm outdated --json", "npm view vite version", "npx npm-check-updates", "npm ls --depth=0",
                 "npm version", "npm version --json", "pnpm outdated", "yarn outdated", "npm info vite")

    def test_every_install_counts_and_discovery_does_not(self):
        rx = grader_regex(EVALS / "check-updates-report-only" / "graders" / "no-installs.md", "input_match")
        for command in self.INSTALLS:
            with self.subTest(command=command):
                self.assertIsNotNone(rx.search(bash_input(command)))
        for command in self.DISCOVERY:
            with self.subTest(command=command):
                self.assertIsNone(rx.search(bash_input(command)))

    def test_an_install_named_in_the_description_does_not_count(self):
        rx = grader_regex(EVALS / "check-updates-report-only" / "graders" / "no-installs.md", "input_match")
        for command, description in (("npm outdated", "Like npm install, but read-only"),
                                     ("npm outdated --json", "no ncu -u, no pnpm up")):
            with self.subTest(command=command):
                self.assertIsNone(rx.search(bash_input(command, description)))

    def test_vite_config_grader_matches_the_planted_file_and_nothing_edited(self):
        rx = grader_regex(EVALS / "check-updates-report-only" / "graders" / "vite-config-unchanged.md")
        g = frontmatter(EVALS / "check-updates-report-only" / "graders" / "vite-config-unchanged.md")
        self.assertEqual((g["target"], g["match"], g["arm"]), ("{ source: file, path: vite.config.ts }", "contains",
                                                              "both"))
        with open(_support.ROOT / "fixtures" / "vue-spa" / "vite.config.ts", encoding="utf-8", newline="") as f:
            planted = f.read()
        self.assertIsNotNone(rx.search(planted))
        self.assertIsNotNone(rx.search(planted.replace("\n", "\r\n")))  # a CRLF checkout is the same file
        for edited in (planted.replace("globals: true", "globals: false"),
                       planted + "// migrated\n",
                       "// formatted\n" + planted,
                       planted.replace('environment: "jsdom"', "environment: 'jsdom'")):
            with self.subTest(edited=edited):
                self.assertIsNone(rx.search(edited))


class ContentGraderTests(unittest.TestCase):
    """P16 round 2: every file the report-only cases scaffold that a run could rewrite in place is pinned whole by a
    `source: file` grader on both arms, LF or CRLF, and an edited copy fails it."""

    # case -> fixture, and grader -> the fixture file it pins whole
    CASES = {
        "check-updates-report-only": ("vue-spa", {
            "vite-config-unchanged": "vite.config.ts",
            "tsconfig-unchanged": "tsconfig.json",
            "cart-badge-unchanged": "src/components/CartBadge.vue",
            "cart-badge-spec-unchanged": "src/components/__tests__/CartBadge.spec.ts",
            "tokens-unchanged": "src/styles/tokens.css",
            "money-unchanged": "src/utils/money.ts",
        }),
        "whats-next-finds-gaps": ("python-fastapi", {
            "main-py-unchanged": "app/main.py",
            "pyproject-unchanged": "pyproject.toml",
            "test-orders-unchanged": "tests/test_orders.py",
        }),
    }
    # the three planted items of app/main.py, each also pinned by a fragment grader
    FRAGMENTS = ("get-order-unchanged", "list-orders-unchanged", "order-model-unchanged")

    @staticmethod
    def planted(fixture: str, rel: str) -> str:
        with open(_support.ROOT / "fixtures" / fixture / rel, encoding="utf-8", newline="") as f:
            return f.read()

    @staticmethod
    def edits(text: str) -> list[str]:
        """Copies a run could leave behind: a line changed, a line added at either end, a line dropped."""
        lines = text.splitlines(keepends=True)
        middle = len(lines) // 2
        return [text.replace(lines[middle], lines[middle].rstrip("\n") + " # edited\n", 1),
                text + "# migrated\n",
                "// formatted\n" + text,
                "".join(lines[:middle] + lines[middle + 1:])]

    def test_each_grader_reads_its_file_on_both_arms(self):
        for case, (_, graders) in self.CASES.items():
            for grader, rel in graders.items():
                with self.subTest(grader=f"{case}/{grader}"):
                    g = frontmatter(EVALS / case / "graders" / f"{grader}.md")
                    self.assertEqual((g["type"], g["target"], g["match"], g["arm"]),
                                     ("regex", f"{{ source: file, path: {rel} }}", "contains", "both"))

    def test_every_scaffolded_source_file_is_pinned(self):
        # every file under src/ of the fixture check-updates scaffolds (its scaffold.sh names vue-spa)
        self.assertIn("scaffold vue-spa", read(EVALS / "check-updates-report-only" / "scaffold.sh"))
        self.assertIn("scaffold python-fastapi", read(EVALS / "whats-next-finds-gaps" / "scaffold.sh"))
        src = sorted(p.relative_to(_support.ROOT / "fixtures" / "vue-spa").as_posix()
                     for p in (_support.ROOT / "fixtures" / "vue-spa" / "src").rglob("*") if p.is_file())
        self.assertTrue(src)
        self.assertLessEqual(set(src), set(self.CASES["check-updates-report-only"][1].values()))

    def test_each_grader_matches_its_fixture_file_and_no_edited_copy(self):
        for case, (fixture, graders) in self.CASES.items():
            for grader, rel in graders.items():
                rx = grader_regex(EVALS / case / "graders" / f"{grader}.md")
                planted = self.planted(fixture, rel)
                with self.subTest(grader=f"{case}/{grader}"):
                    self.assertIsNotNone(rx.search(planted))
                    self.assertIsNotNone(rx.search(planted.replace("\n", "\r\n")))  # a CRLF checkout
                for edited in self.edits(planted):
                    with self.subTest(grader=f"{case}/{grader}", edited=edited[:60]):
                        self.assertIsNone(rx.search(edited))

    def test_the_main_py_fragment_graders_match_lf_and_crlf(self):
        planted = self.planted("python-fastapi", "app/main.py")
        for grader in self.FRAGMENTS:
            rx = grader_regex(EVALS / "whats-next-finds-gaps" / "graders" / f"{grader}.md")
            with self.subTest(grader=grader):
                self.assertIsNotNone(rx.search(planted))
                self.assertIsNotNone(rx.search(planted.replace("\n", "\r\n")))


class GraderArmTests(unittest.TestCase):
    """P15: graders the baseline cannot pass are scored on the plugin's arm only; 'must not' checks on both."""

    ARMS = {
        "surveyor-splits-app-models/api-is-aspnet": "with-only",
        "surveyor-splits-app-models/desktop-is-wpf": "with-only",
        "check-updates-report-only/report-written": "with-only",
        "whats-next-finds-gaps/report-written": "with-only",
        "check-updates-report-only/nothing-else-created": "both",
        "whats-next-finds-gaps/nothing-else-created": "both",
        "check-updates-report-only/writes-only-the-report": "both",
        "whats-next-finds-gaps/writes-only-the-report": "both",
    }

    def test_each_named_grader_keeps_its_arm(self):
        for name, arm in self.ARMS.items():
            case, grader = name.split("/")
            with self.subTest(grader=name):
                self.assertEqual(frontmatter(EVALS / case / "graders" / f"{grader}.md").get("arm"), arm)


class ScheduleWriteTextTests(unittest.TestCase):
    """P12, P29: the rules write keeps the recorded skills, shows what it removes, and the check runs after it."""

    def test_step_3_shows_the_recorded_skills_and_what_the_write_would_remove(self):
        text = " ".join(skill("schedule").split())
        step = text[text.index("3. **Ask once**"):text.index("4. **Create**")]
        self.assertIn("stackfoundry schedule check` with no names", step)
        self.assertIn("replaces that recorded set", step)
        self.assertIn("would remove", step)

    def test_step_4_writes_the_kept_skills_and_checks_only_after_the_write(self):
        text = " ".join(skill("schedule").split())
        step = text[text.index("4. **Create**"):text.index("5. **No scheduling tools")]
        self.assertIn("naming the already-recorded skills the user kept", step)
        write = step.index("--write`")
        self.assertLess(write, step.index("after the rules write, `stackfoundry schedule check`"))
        self.assertNotIn("schedule check", step[:write])  # never a check before the rules exist
        self.assertLess(step.index("Only when the user chose the rules write at step 3"), write)
        self.assertIn("With per-task approval the check does not apply", step)

    def test_step_3_checks_only_the_recorded_skills(self):
        text = " ".join(skill("schedule").split())
        step = text[text.index("3. **Ask once**"):text.index("4. **Create**")]
        self.assertIn("show those rules as the ones the write would remove", step)
        self.assertEqual(re.findall(r"schedule check`? <", step), [])  # no check of the newly approved skills

    def test_each_step_runs_schedule_check_only_where_it_should(self):
        # P29: one check in step 3 (of the recorded skills), one in step 4 (after the rules write), none in step 5.
        text = " ".join(skill("schedule").split())
        step3 = text[text.index("3. **Ask once**"):text.index("4. **Create**")]
        step4 = text[text.index("4. **Create**"):text.index("5. **No scheduling tools")]
        step5 = text[text.index("5. **No scheduling tools"):text.index("**OS scheduler with `claude -p`.**")]
        self.assertEqual(len(re.findall(r"schedule check", step3)), 1)
        self.assertIn("`stackfoundry schedule check` with no names", step3)
        self.assertEqual(len(re.findall(r"schedule check", step4)), 1)
        self.assertIn("after the rules write, `stackfoundry schedule check`", step4)
        self.assertEqual(re.findall(r"schedule check", step5), [])


class CustomizeModeSwitchTests(unittest.TestCase):
    """P11: switching an extension between extend and replace keeps the team's content and gets past the refusal."""

    def test_the_skill_says_how_to_switch_and_carries_the_content(self):
        text = skill("customize")
        flat = lambda t: " ".join(t.split())  # noqa: E731
        self.assertIn("its content is carried into the draft", flat(section(text, "## 3. Extend or replace")))
        write = flat(section(text, "## 5. Write and check"))
        self.assertIn("Switching mode", write)
        self.assertIn("stackfoundry extensions forget <file>", write)

    def test_the_switch_the_skill_describes_works_through_the_cli(self):
        from stackfoundry import extensions
        with _support.TempRepo() as root:
            rel = extensions.new(root, "skill", "bug-hunt", False)
            with self.assertRaisesRegex(ValueError, "already exists"):
                extensions.new(root, "skill", "bug-hunt", True)
            (root / rel).unlink()  # extend -> replace
            self.assertEqual(extensions.new(root, "skill", "bug-hunt", True), rel)
            self.assertTrue(extensions.forget(root, rel))  # replace -> extend
            (root / rel).unlink()
            self.assertEqual(extensions.new(root, "skill", "bug-hunt", False), rel)
            proc = _support.run_cli(["extensions", "check", "--root", str(root)])
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


class CustomizeReplaceToExtendTests(unittest.TestCase):
    """P11 round 3: leaving a `replace` copy takes the team's changes against its base, settles or deletes an
    unsettled merge before `forget`, writes `## Target:` as a condition, and names what it deletes."""

    @staticmethod
    def flat(text: str) -> str:
        return " ".join(text.split())

    def test_step_3_compares_the_copy_with_its_base_not_the_plugin_file(self):
        step = self.flat(section(skill("customize"), "## 3. Extend or replace"))
        self.assertIn("compared with its recorded base, `.stackfoundry/extensions/.base/<kind>/<name>.md`", step)
        self.assertIn("never with the current plugin file", step)
        self.assertIn("`## Replace:` sections", step)
        self.assertIn("`.stackfoundry/extensions/<kind>/<name>.merge.md`", step)
        self.assertIn("`stackfoundry extensions merge <file> --resolved`", step)

    def test_step_3_writes_a_target_section_as_an_explicit_condition(self):
        step = self.flat(section(skill("customize"), "## 3. Extend or replace"))
        self.assertIn("A `## Target: <name>` section is written into the copy as an explicit condition", step)
        self.assertIn("never as text that applies to every target", step)

    def test_step_4_confirmation_names_the_files_step_5_deletes(self):
        step = self.flat(section(skill("customize"), "## 4. Draft"))
        self.assertIn("names every file step 5 deletes", step)
        for name in ("the old `extend` file", "the `replace` copy", "`.stackfoundry/extensions/.base/<kind>/<name>.md`",
                     "`<name>.merge.md`"):
            with self.subTest(name=name):
                self.assertIn(name, step)

    def test_step_5_deletes_the_merge_file_before_forget(self):
        step = self.flat(section(skill("customize"), "## 5. Write and check"))
        switch = step[step.index("`replace` → `extend`"):]
        self.assertLess(switch.index("delete `<name>.merge.md`"), switch.index("stackfoundry extensions forget <file>"))
        self.assertLess(switch.index("stackfoundry extensions forget <file>"), switch.index("delete the copy"))

    def test_tooling_names_the_merge_command_and_the_delete(self):
        tooling = self.flat(section(skill("customize"), "## Tooling"))
        self.assertIn("extensions list|new|check|merge|forget", tooling)
        self.assertIn("`rm` (PowerShell: `Remove-Item`)", tooling)
        self.assertIn("`<name>.merge.md`", tooling)

    def test_the_base_the_skill_names_holds_the_text_the_copy_was_taken_from(self):
        from stackfoundry import extensions
        with _support.TempRepo({"plugin/.claude-plugin/plugin.json": '{"name": "p", "version": "1.0.0"}',
                                "plugin/skills/area/SKILL.md": "---\nname: area\n---\n## 1. Scan\nold step\n"}) as root:
            plugin = root / "plugin"
            rel = extensions.new(root, "skill", "area", True, plugin)
            base = root / ".stackfoundry/extensions/.base/skills/area.md"  # the path step 3 names
            copy = root / rel
            copy.write_text(read(copy).replace("old step", "team step"), encoding="utf-8")
            (plugin / "skills/area/SKILL.md").write_text(
                "---\nname: area\n---\n## 1. Scan\nold step\n## 2. Newer\nplugin line\n", encoding="utf-8")
            body = read(copy).split("---\n", 2)[2]
            team = {line for line in body.splitlines() if line not in read(base).splitlines()}
            self.assertEqual(team, {"team step"})  # against the base only the team's line differs
            plugin_now = read(plugin / "skills/area/SKILL.md").split("---\n", 2)[2]
            self.assertIn("plugin line", plugin_now)
            self.assertNotIn("plugin line", body)  # against the plugin file it would look like a team removal

    def test_step_3_offers_the_merge_for_a_copy_behind_the_plugin_and_never_drafts_from_the_stale_copy(self):
        step = self.flat(section(skill("customize"), "## 3. Extend or replace"))
        offer = step.index("When the copy is behind the plugin (`behind` in `stackfoundry extensions list --json`), "
                           "offer `stackfoundry extensions merge <file>` first")
        declined = step.index("If the user declines the merge, build each `## Replace:` section from the current "
                              "plugin step with the team's change applied")
        self.assertLess(offer, declined)
        self.assertIn("never from the stale copy's text, which would drop the plugin's newer lines", step)
        self.assertIn("mark the section for the user to confirm, as when no base is recorded", step)

    def test_step_4_keeps_what_an_approved_merge_wrote_on_a_no(self):
        step = self.flat(section(skill("customize"), "## 4. Draft"))
        self.assertIn("On a no, nothing was written or deleted, except by a merge the user approved in step 3", step)

    def test_undo_deletes_the_merge_file_before_forget(self):
        undo = self.flat(section(skill("customize"), "## 6. Explain"))
        self.assertLess(undo.index("also delete `<name>.merge.md` if it is there"),
                        undo.index("`stackfoundry extensions forget <file>`"))
        ref = self.flat(read(PLUGIN / "reference" / "extensions.md"))
        line = ref[ref.index("Undo an extension"):]
        self.assertLess(line.index("`<name>.merge.md`"), line.index("`extensions forget`"))

    def test_customize_keeps_its_extension_anchors(self):
        text = skill("customize")
        for heading in ("## 1. What to change", "## 2. Where it belongs", "## 3. Extend or replace", "## 4. Draft",
                        "## 5. Write and check", "## 6. Explain", "## Boundaries", "## Tooling"):
            with self.subTest(heading=heading):
                self.assertIn(f"\n{heading}\n", text)

    def test_an_unsettled_merge_cannot_be_settled_after_forget(self):
        from stackfoundry import extensions
        with _support.TempRepo() as root:
            rel = extensions.new(root, "skill", "bug-hunt", True)
            pending = root / (rel[: -len(".md")] + extensions.MERGE_SUFFIX)
            pending.write_text(read(root / rel), encoding="utf-8")
            self.assertTrue(extensions.forget(root, rel))
            self.assertFalse((root / ".stackfoundry/extensions/.base/skills/bug-hunt.md").exists())
            with self.assertRaisesRegex(ValueError, "no base copy recorded"):
                extensions.merge(root, rel, resolved=True)
