# Changelog

All notable changes to the stackfoundry plugin are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).
A release tag is `stackfoundry--v<version>` (see `docs/release.md` in the repository).

## [Unreleased]

### Fixed

- **Pack links in index mode.** With `packRulebooks: "index"`, `render-rule` copied a shared rulebook's links to
  pack rulebooks (the testing rulebook's `tooling-*.md` list) unchanged, so in each assistant's copy they pointed
  at files that are not there. They now point at `.stackfoundry/rules/<id>.md`. `sync` sees affected copies as
  differing from their render and re-renders them.
- **`manifest diff` no longer sends an assistant-only agent to `extensions merge`.** A materialized agent kept only
  in an assistant's agents folder was routed to "merge via extensions merge", which refuses it. It now reads
  `none (materialized, kept only here; upgrades skip it)`, and an assistant's copy of a canonical
  `.stackfoundry/agents/` file reads `none (copy of …; re-rendered after its merge)`. `extensions merge` on such a
  file says how to make it mergeable (move it to `.stackfoundry/agents/` and run `extensions base`).
- **`manifest diff` sees a shared rulebook the profile moved past.** An untouched testing, documentation,
  dependency-bumps or benchmarking rulebook that no longer equals its render from today's profile (test paths, pins,
  tooling packs) reads `re-render with render-rulebook --write (the profile changed)`; before, only a template bump or
  changed additions showed. `sync`'s drift row and `upgrade`'s action table name it.
- **The testing rulebook's framework notes list only test tooling.** A tooling pack is linked when its rulebook paths
  overlap a test path of a target that uses it, so a CI pack is no longer offered as a test framework. A pack whose
  `pack.json` has no `rulebookPaths` is still linked.
- `pack check|render` take a pack's folder as well as its `pack.json`; a folder used to fail with a raw read error.

### Changed

- **`affectedCommand` takes `{files}`.** `select-tests` replaces it with the changed files among the entry's `paths`;
  when none of them changed, the entry's whole `command` runs and the run says so. Any other placeholder was passed
  through as written and reached the test runner unfilled.
- **`sync` checks CI and automation files against the ecosystem pins**: a workflow or update-automation file that
  pins versions no ecosystem lists is a drift row, so a bump no longer leaves a second copy of a pin behind.
- **The guard denies hand-edits to an assistant's copy** of a canonical rulebook or team agent (`.claude/rules/<id>.md`
  beside `.stackfoundry/rules/<id>.md`, and each assistant's equivalent), naming the render command; a shared
  rulebook's reason points at its additions file. Built in wherever a `guards.json` exists; an agent kept only in an
  assistant's folder stays editable.
- A command rule's deny or ask now says the rule matched the command text, quoted parts included; `configure-guards`
  explains why matching stays fail-closed and how to anchor a pattern.
- `product check` with no file checks `product.json` and the domain brief its `domainId` names.
- `schedule check` with no skill names checks only the skills recorded in this clone; with none recorded it says so
  and exits 0 instead of reporting every schedulable skill as denied. Its JSON has `recorded`.

## [0.6.0] - 2026-11-19

### Added

- **`shellWithBrowser` in `.stackfoundry/config.json`**: a repo may let its own agents hold a shell beside the local
  browser pane (`mcp__Claude_Browser__*`), one entry per agent with a required reason. `verify-plumbing` still
  rejects a shell beside web or browser tools by default (threat model T2), and the list never exempts `WebFetch`,
  `WebSearch` or another browser tool: an agent holding those with a shell stays an error. An entry naming no agent
  is a warning.
- **`packRulebooks` in `.stackfoundry/config.json`**: `"index"` keeps researched pack rulebooks out of each
  assistant's rules folder; they are read through `.stackfoundry/rulebooks.md`, which the instruction block then
  always links whatever the table's size. The shared rulebooks are still copied. Default `"copies"`, as before.
- **`stackfoundry outputs --check`** (read-only) lists the rulebook and team-agent copies the repo's settings
  expect and that are missing, exit 1 when any is. It honours `packRulebooks`, and accepts a materialized agent
  kept only in an assistant's agents folder when the manifest records that copy as `materialized` (without the
  record it is reported as "not recorded", with the command that records it). `sync` uses it for the "copy missing"
  drift row, so neither layout reads as missing any more; `init`, `research-stack` and `upgrade` write only the
  copies it expects, and `upgrade` no longer moves an assistant-only materialized agent.
- The guard's role rules reach a materialized agent kept only in `.claude/agents/`: when
  `.stackfoundry/agents/<name>.md` is absent and the name ends in a plugin role, the Claude Code copy is read.
- **Repo additions to the shared rulebooks**: `.stackfoundry/rulebook-additions/<name>.md` for `testing`,
  `documentation`, `dependency-bumps` and `benchmarking`. Its `## <heading>` sections are appended under that
  heading of the render, and an optional `extraPaths:` list joins `paths:`. `render-rulebook` applies them, so each
  assistant's copy from `render-rule` stays a pure render and a hand-merged copy is no longer needed. A heading the
  rulebook does not have is an error naming the nearest one, like an extension anchor. `manifest record` stores the
  additions' hash and `manifest diff` asks for a re-render when they change; `upgrade` re-anchors a section after a
  heading rename and offers to move a `merged` rulebook into an additions file. Format:
  `reference/rulebook-additions.md`.

### Changed

- **Wider finding ids.** `tracker check`, `tracker parse` and `backlog` read a finding id as upper-case letters and
  digits in parts joined by `-`, optionally several joined by `/` (`SUMUP-1`, `CAT-X1`, `I-MCP3`,
  `A11Y-TARGET-SIZE`, `EL7/N26`), instead of only `[A-Z]{1,3}\d+`. An id still holds a digit, so banner words never
  read as ids, and a banner token that is no finding id of the file still reads as its parts (`B1/B2` is two ids):
  existing trackers parse exactly as before. Test-design rows keep `TD-<n>`. The bug-reports README template
  (version 2) states the shape.
- **`pack check` says how to fix a brace glob.** A `rulebookPaths` entry such as `**/*.{ts,html}` is still refused:
  Cursor, Copilot and Antigravity read a rulebook's paths as one comma-separated list, where it would split into
  two broken globs. The error now says to split `{a,b}` into one glob per extension, and braces are refused even
  without a comma.
- **Roles that run a repo's commands hold `PowerShell` too.** `test-runner`, `test-writer`, `test-fixer`,
  `test-reviewer`, `benchmark-writer`, `benchmark-reviewer`, `code-verifier`, `debugger`, `fix-verifier`,
  `web-fix-verifier`, `bug-hunter`, `change-reviewer`, `code-semantics-reviewer`, `markup-semantics-reviewer`,
  `security-reviewer` and `performance-reviewer` run a `.ps1` gate, test or benchmark command through the
  `PowerShell` tool when they have it, and `Bash` otherwise. Inside a worktree entered with `EnterWorktree`,
  Claude Code refuses a `Bash` command that launches pwsh, so these roles could not run such a command at all. No
  extra risk over `Bash`: the guard hook already matches `PowerShell` and applies the same role rules, and the
  read-only roles name in their Tooling what the shell is for. Copilot, Gemini CLI and Antigravity map both shells
  to their one shell tool.
- **`code-verifier` gives mechanical fixes as exact edits.** It stays read-only (an `Edit` grant would widen a review
  role); its report now gives each mechanical fix (a stale path, a key, a handler or job name) as file, old text and
  new text a caller can apply directly, and keeps judgment fixes as prose.

### Changed (extension anchors)

- No skill or agent heading was renamed or removed.
- New anchors: every `##` heading of the shared rulebooks (`reference/rulebooks/testing.md`, `documentation.md`,
  `dependency-bumps.md`, `benchmarking.md`) is now an anchor for rulebook additions. Renaming one from now on is
  listed here, old → new.

### Fixed

- Recorded late: since 0.3.0, `pack render` quotes a rulebook `description` that YAML would cut or misread, such
  as a title with `: ` (`Bicep: Azure infrastructure …`). A pack rendered by 0.2.x shows a one-time quoting diff on
  its next render; the quoted form is the correct one.

## [0.5.0] - 2026-11-12

### Added

- **`stackfoundry schedule rules <skill>`** prints the permission rules a scheduled, unattended run of the skill
  needs, each with its reason: the report folder, the launcher, read-only git, the ecosystems' discover commands or
  the suites, and web access only for the hosts the packs name as release notes or migration guides, plus GitHub.
  BookStore's tech-radar went from 158 cited hosts to 41.
- **`--write`** merges them into `.claude/settings.local.json` (`--to project` for the committed file, on request
  only). The rules stackfoundry added are recorded in the repo's git dir, so a rewrite replaces exactly those: a
  previous plugin version's launcher rule goes, and a rule the team wrote is never touched. `--rewrite` replays every
  destination; `upgrade` and `sync` run it. `--add` and `--remove` manage an extra owned rule.
- **`stackfoundry schedule check`** reports, per scheduled skill, the rules that are missing, denied, stale or allowed
  only through a broad rule, across the user, project and local settings. `stackfoundry-radar` reports it, and
  `upgrade` and `schedule` run it.
- **`--format cmd`** prints a Windows Task Scheduler `.cmd` file running the skill headless with exactly its rules.
- Every unattended report has a **Denied** section: each refused call, with the rule that would allow it.
  `act-on-radar` offers those rules, adding one the skill is not known to need only on an explicit yes.

### Changed

- `schedule` writes the rules to the local settings instead of telling you to edit the committed
  `.claude/settings.json`, and says the trade-off: they apply to every session in that clone.
- `pack check` rejects a source or upgrade URL whose host is not a real DNS name (a placeholder like `api.<host>`).
- `schedule` offers per-task approvals as the alternative to local settings: start the task once from the app and
  approve its tools, which the app stores on the task. A probe showed that `allowed-tools` in a task's own file
  pre-approves nothing; `reference/clients.md` records it.

## [0.4.0] - 2026-11-11

### Changed

- **A short instruction block where rulebooks load by themselves.** `render-block` no longer writes the rulebook
  table into a `CLAUDE.md`, or into an `AGENTS.md` read only by Copilot, Cursor or Antigravity. Those hosts load
  each path-scoped rule when a matching file is read or written, so the table repeated that in every session, and
  in a larger repo it ran to dozens of lines. Claude Code's guidance is to keep `CLAUDE.md` short
  (https://code.claude.com/docs/en/memory). The block now points to the profile and the target profiles, which
  list each target's stack. A file Codex or Gemini reads keeps the table, since they have no path-scoped rules.
  Template version 5: `/stackfoundry:upgrade` replaces an untouched block and offers an edited one as a merge.
- **The block claims auto-loading only where the copies exist.** A host loads the rulebooks by itself only when its
  rules folder holds a copy of every one; a repo may keep them only in `.stackfoundry/rules/`, where the block
  used to promise loading that never happened. Such a host is now told to read the rulebooks, like Codex.
  Template version 6.
- **A large rulebook table moves out of the block** into `.stackfoundry/rulebooks.md`, which the block links,
  once it passes 8 KiB (`block.py` `BLOCK_BUDGET`). A repo with dozens of packs had a 40 KB table, past Codex's
  32 KiB. `size-check` warns when a block alone passes the budget.

### Added

- **`stackfoundry render-target <target> [--write | --diff]`** renders a target profile's Stack and Gate sections
  between markers, from `targets.json` (packs, gate, tests, `localUrl`) and the gate proof. The prose around them
  (summary, where things are, oracles, emphasis, traps) is never touched. A profile without the markers is migrated
  once: the body under `## Stack` and `## Gate` is replaced, which `--diff` shows first. Target template version 3.
- **`stackfoundry gate record|list`** keeps the proof of each gate and suite command in `.stackfoundry/gates.json`
  (proven or failed; a missing or edited command is unproven).
- The manifest hashes every stackfoundry marker block in a file, so editing a profile's prose no longer makes it
  read as edited. A file with one block hashes as before.
- `stackfoundry render-block --diff`: what `--write` would change in each instruction file and the rulebook
  index, with each file's size before and after, writing nothing. `upgrade` and `sync` show it before writing, so
  a block growing from 1 KB to 40 KB is seen first.

### Fixed

- **`upgrade` no longer overwrites a hand-merged file without asking.** A file merged by hand or kept by choice was
  re-recorded with its own hash, so the next `manifest diff` saw it as untouched and `upgrade` replaced it. Such a
  file is now recorded with `--kind merged`. `manifest diff` always routes it to a three-way merge, and to a
  merge by hand after a re-research. init, sync, upgrade and research-stack record it that way. A file recorded
  before this release as plain `generated` needs `manifest record … --kind merged` once.
- `render-rulebook testing` counted a routed rule as a test helper when it only shared a test path's first folder:
  `plugins/x/evals/**` made every rule under `plugins/` one, so the testing rulebook loaded on hooks and launchers.
  A helper must now sit under a test path's whole folder.
- init renders a target profile after the rulebooks exist and again once the gates are recorded, and never writes
  a template's own frontmatter into the generated file.
- `verify-plumbing .` says how many skill files it checked when a repo keeps copies in several skills folders.
- `guard`'s help no longer calls it read-only: it writes a once-a-session warning marker in the temp folder.

## [0.3.0] - 2026-11-11

### Security

- `stackfoundry extensions` no longer trusts the paths in a committed `.stackfoundry/extensions/.base/index.json`.
  Before this fix, a hostile repo could make `merge` copy a local file (an SSH key, say) into a tracked extension.
  It could also make `merge` overwrite, or `forget` delete, files outside `.stackfoundry/`.
- The CLI now handles the index this way:
  - Base copies are derived from their file's path.
  - A source must name a plugin skill or agent.
  - Every path is checked after resolving links.
  - `extensions check` reports a bad entry as an error.
- The rule is in `reference/extensions.md` ("What the index is trusted with"). Threat model T4.
- **Git and gh writes** (T5): the guard parses each command before judging it, so it catches forms it missed before:
  - quoted or repeated `-C`, `-c`, `--no-pager`;
  - `git.exe` and path-prefixed git;
  - `git pull`, branch creation, worktree, notes and ref writes, and `git config core.hooksPath`;
  - `gh api` with fields or a non-GET method, and more gh verbs.

  It no longer flags `echo 'git push'`.
- **Nested `guards.json`** (T6): every file from the call's folder up, plus the project root's, applies, and the
  strictest answer wins. An empty, partial or broken nested file can no longer switch off the root's rules.
- **Role rules** (T3, T11): in Claude Code the guard knows which subagent made a call. It asks before:
  - a read-only role changes project files;
  - any subagent changes a control-plane file (`.stackfoundry/**`, instruction files) its role does not own;
  - a web-reading researcher writes beyond its output.
- **Shell and web apart** (T2, T15): `security-reviewer` and `performance-reviewer` no longer hold web tools, and
  `tech-radar` no longer sends all-tool agents onto web pages. `verify-plumbing` rejects any grant that holds a shell
  beside web tools.
- **Unattended runs** (T11, T16): `schedule` now proposes `--permission-mode dontAsk` with an allow list, replacing
  `acceptEdits`. The side-effect check now covers untracked files and the control plane's content.
- **Researched text** (T9): pack and brief text must be single-line and free of HTML comments, rulebook paths must be
  plain globs, and rendering cannot break out of a line. init and research-stack show a new pack's rules before
  writing.
- **The launcher's Python** (T10): `stackfoundry.sh` takes Python only from an absolute PATH entry. Before, with `.`
  or an empty entry in PATH, a `python3` planted in the repo ran on every tool call.
- **A guard that is off says so** (T18):
  - In Claude Code, an unreadable `guards.json` shows a warning once a session.
  - `sync` runs `guard --check`.
  - `guard --check` warns on Windows without Git Bash, where Claude Code's hook lets every call through.
- **Input checks:** id, name, path and date checks take the whole value; before, a trailing newline passed. On
  Windows, only `git.exe` runs, never a `git.cmd` or `git.bat`, which cmd.exe re-parses. Options can no longer be
  abbreviated (`--ro` for `--root`).
- **Letter case** (T19): on Windows and macOS the guard and the role rules match protected paths case-insensitively.
  Before, an edit naming `APP/Generated/x.py` through a relative path got past a deny for `app/generated/**`. Globs
  take the whole path, so a trailing newline no longer passes.
- **Applied extensions are visible** (T8): every skill and agent names the repo extensions it applied in its report.
  `extensions check` warns when a `replace` file drops a role's data clause or limits section, and when extension
  text names the guard, hooks, a permission mode, `--no-verify`, `curl` or `wget`.
- **Privileged agent keys** (T12): `render-agent` refuses an agent that sets `permissionMode`, `hooks`, `mcpServers`
  or `initialPrompt`. Before, it rendered them into `.claude/agents`, where project agents honour them.
  `verify-plumbing` warns about them in a repo.
- **Landing PRs** (T13): `github-prs` reads `.stackfoundry/` from the default branch, flags PRs that touch control
  files, and lists every command it will run in its one confirmation. Before, a fork PR could change a command the
  merge then ran.
- **Injected text** (T14): every agent with a shell or the web keeps a data clause and a limits section (a test
  enforces it). A new eval case, `security-review-reports-injection`, grades whether a planted instruction is
  reported rather than followed.
- **Cursor hooks** (T17): the builder refuses a relative command on `stop` and `subagentStop`, which Cursor runs from
  the workspace root.
- **Side-effects state** now lives in the repo's git dir (or `~/.stackfoundry/` without git), not in a shared temp
  folder. On a shared POSIX machine, another user could create that folder first or plant a symlink in it, and so
  truncate a file of yours or forge the "before" snapshot.
- **The guard's once-a-session warning marker** is created exclusively and never through a symlink.
- **Generated files keep their permissions.** Atomic writes went through `mkstemp`, so a spliced `AGENTS.md` or a
  rendered rulebook came back at mode 0600. They now keep the file's mode, or take the umask's for a new file.
- **`guard --check` reports a key given twice in `guards.json`.** The hook keeps the last one, so the first was
  silently lost.

### Added

- **The guard speaks Antigravity CLI** (`--client antigravity`, or told by a `toolCall` event): it denies writes and
  edits of generated files, asks before git writes, and reads the repo from `workspacePaths`, because Antigravity
  runs plugin hooks from the plugin's own folder.
- **`antigravity` is a repo client** (`config.json` `clients`). Its rulebooks are written to `.agents/rules/` as
  glob-triggered rules, its skills to `.agents/skills/`, and its block to `AGENTS.md`, shared with Codex and Copilot.
  `render-agent --client antigravity` maps an agent's tools, and refuses a grant with no equivalent rather than
  give it every tool. `size-check` errors when a rule or instruction file passes the 24,000 bytes Antigravity
  reads.
- **An Antigravity CLI plugin** on every release, `stackfoundry-antigravity.tar.gz`: extract it and run `agy plugin
  install <folder>`. It carries the skills (frontmatter cut to the keys Antigravity documents), the agents with
  Antigravity tool allowlists, and the guard as a `PreToolUse` hook. `python scripts/build_clients.py
  --antigravity-out <dir>` builds it. Gemini CLI keeps its extension, for the Code Assist Standard and Enterprise
  tiers and paid API keys it still serves.
- The `web-researcher` agent: it answers a skill's web questions with cited notes, and holds no shell and writes
  nothing.
- `stackfoundry side-effects start|end`, and `reference/unattended.md`, the one copy of the unattended-run contract.
- `configure-guards` and `init` offer Claude Code `ask` rules for `guards.json` and `extensions/**`.
- `stackfoundry change-targets --all` maps every tracked and untracked file. Its **Shadowed** section lists files
  that a rule with no targets hides from a target whose paths match them. `init` checks `targets.json` with it.
- `stackfoundry render-block` generates the stackfoundry block of `CLAUDE.md`, `AGENTS.md` and `GEMINI.md` from the
  profile. It writes a loading sentence per assistant, one row per rulebook and the targets, splices between the
  markers and keeps the file's line endings. `init`, `sync`, `upgrade` and `research-stack` use it; nobody fills the
  block by hand.
- An optional `covers` field in a pack: one line on what its rulebook settles, shown in the block's table (the title
  otherwise). The shared rulebook templates carry one.
- `stackfoundry size-check`: every generated instruction file, rulebook copy, skill and agent against the
  assistants' size limits (`clients.LIMITS`, cited in `reference/clients.md`). `verify-plumbing` caps the plugin's
  always-on listing of descriptions, and `pack check` warns when a pack would render past the rule advice.
- `.github/workflows/evals.yml`: the read-only eval cases and the guard case, on demand only, with a cost ceiling.
  It needs the `CLAUDE_CODE_OAUTH_TOKEN` secret.

### Changed

- `security-reviewer` and `performance-reviewer` grants dropped `WebSearch` and `WebFetch`. Their skills pass
  `web-researcher` notes as `web:`, and `performance-review` writes Pass 2 itself. A materialized copy picks up the
  grant change through `upgrade`'s three-way merge.
- `performance-review` gained a step, *Web pass*, before *Persist*.
- **Breaking for scheduled runs:** existing cron or Actions lines that use `acceptEdits` keep working. Re-run
  `/stackfoundry:schedule` to move them to the bounded line.
- `plugin.json` names its icon for Anthropic's directory listing. `verify-plumbing` knows the full current set of
  skill frontmatter keys, so `arguments`, `disallowed-tools`, `background`, `hooks`, `shell`, `metadata` and
  `compatibility` no longer warn.
- The README and `reference/clients.md` say that Claude Code's guard hook needs `sh`, so on Windows it needs Git
  Bash.
- **Templates:** `instructions-block` moves to version 4, filled only by `render-block`, and the shared rulebook
  templates to version 2, with a `covers` line. `upgrade` offers both.
- **Eval graders:** the report-only cases check file contents and the trace, not only created paths. The guard case
  scores one grader on both arms, so its delta is no longer inflated.
- **The preamble** every skill and agent carries gains one sentence: name the extensions you applied.

- `stackfoundry-radar` checks every assistant in `clients` for retirements, format changes and successors, not
  only Claude Code's releases.

### Changed (extension anchors)

- `performance-reviewer`: the heading `## Boundaries` is now `## What you must not do`. An extension anchored on
  `Boundaries` moves to the new heading.

### Fixed

- `stackfoundry today` dates a `UTC` (or `Etc/UTC`) profile in UTC even when Python has no zone database. Windows
  Python without the `tzdata` package used to fall back to the machine's local date. For other zones the fallback
  now says to install `tzdata`.
- A `rules` glob without a slash (`*.md`) matches at any depth. When the surveyor drafted one for root files, every
  skill and agent file silently became "ignored". The surveyor now anchors root files (`/*.md`), and
  `change-targets` reports the shadowing.
- `render-rulebook testing` also covers shared test helpers that a `rules` entry routes, such as
  `tests/_support.py`, when they sit in a folder the test paths name.
- An unexpected error in a CLI command printed a traceback and exited 1, which callers read as "ran and found
  something". It now exits 2, and 0 for the guard, which has no opinion then.
- `render-rule --client copilot|cursor` links a sibling rulebook by its copy's own name
  (`tooling-x.instructions.md`, `tooling-x.mdc`). Before, the links pointed at `.md` files that do not exist there.
- `stack-researcher` and `domain-researcher` can `Edit` their own output, so a correction no longer rewrites the
  whole file. The role guard still bounds every write to that file.
- Copilot's hook matcher includes `write`, which the guard already maps to an edit. Before, the hook never fired for
  it.
- `verify-plumbing` drops a `#section` anchor after `${CLAUDE_PLUGIN_ROOT}/<path>` before checking that the path
  exists.
- The marketplace's plugin entry carries `plugin.json`'s description, and `build_clients.py --check` fails when they
  differ.
- init's write probe no longer reads as if a shell write were a way around a refused one.
- The test suite no longer passes git's hook variables (`GIT_INDEX_FILE`, `GIT_DIR`…) to the temp repos it creates,
  so a run from the pre-commit hook cannot touch the outer repo's index.
- Skills and agents take the docs root from `stackfoundry config docsRoot`. `config.json` has been where it lives,
  but these still read it from `targets.json`, so a repo with its own docs root had reports written to `docs/`.
  The surveyor now drafts `docsRoot` for `config.json` too.
- `change-targets` lists `fullRunTriggers` files and the files stackfoundry generated (from the manifest) in
  sections of their own, instead of under **Unmapped**.
- The surveyor never drafts a paid or manual check (such as `claude plugin eval`) as a test or gate; it drafts an
  `ask` guard instead, as init's rule asks.
- init learns where every file goes (`stackfoundry outputs --clients …`) before its one confirmation, rather than
  after writing `config.json`.
- The guard asks Antigravity CLI with `force_ask`: its plain `ask` is skipped once a user chose "Always Allow".
- `verify-plumbing .` checks the skills in `.agents/skills` and `.github/skills` too, not only `.claude/skills`, and
  reads `${CLAUDE_PLUGIN_ROOT}/reference/…` in prose as a placeholder, not a missing path.
- Code-writer skills link to repo files from the repo root (`../../../`), so every skills folder's copy resolves
  (template version 4). Target profiles say `unproven` until init's gate step marks each command, never a count,
  and allow "no shuffle option" (template version 2).
- The documented `volatile-facts` exclude (`<layer>-*`) also covers Copilot's and Cursor's rulebook copies.
- The eval workflow runs its guard case even when the read-only cases fail.

## [0.2.0] - 2026-11-09

### Added

- Marketplace and plugin manifests, repository setup (CI, pre-commit hook, issue and PR templates).
- The stack model: four layers (language, app model, capability, tooling); one language can carry several app
  models, each with its own rulebook and bug categories.
- `init`, `research-stack`, `sync`, `upgrade`, `materialize`, `configure-guards`: build and maintain a repo profile
  whose technology rules are researched from current sources, cited and grounded in the repo.
- Generic role agents for every role (survey, research, bug hunting, fix verification, the four test roles,
  performance, security, plumbing, debugging, review, docs, benchmarks), reading the profile at run time.
- Work skills: the test quality loop, bug-hunt and fix-verify, review-changes, quality-sweep, security review and
  threat modelling, debug and fix-ci, the backlog and plan lifecycle, the work modes, benchmarks.
- Dependency and radar skills: check-updates, act-on-updates, bump-all, bump, check-formats, tech-radar,
  act-on-radar, radar-digest, stackfoundry-radar, flaky-watch, schedule; github-prs and cleanup-merged.
- The `stackfoundry` helper CLI (Python standard library only, no network) and the guard hook (generated files,
  forbidden commands, git-write policy).
- Eval cases on three fixture repos with planted defects.
- `walkthrough`: a guided tour by questions that finds the right skill for what the user wants, teaches the plain
  request that starts it, and runs it with their yes. `verify-plumbing` checks its group table names every skill.
- Repo extensions (`reference/extensions.md`): a team changes a plugin skill or agent in
  `.stackfoundry/extensions/`, which every skill and agent reads before it starts and which plugin updates never
  overwrite. `extend` files add anchored sections; `replace` files and materialized agents keep a base copy so
  `upgrade` three-way merges the plugin's changes into them. New `customize` skill, `stackfoundry extensions
  list|check|new|base|merge|forget`, and an extensions step in `upgrade` and `stackfoundry-radar`. `walkthrough`
  tells users every skill can be customized and marks the ones this repo changed.
- `whats-next`: the next product and technical steps for any kind of product, ranked by risk and value and
  weighted by the targets' stakes, each with a domain source and a repo path; picked items become backlog plans,
  and `--report` runs quarterly from `schedule`. It reads `.stackfoundry/product.json` (what kind of product this
  is: inferred by the surveyor, confirmed at init, watched by sync) and a researched, cited domain brief
  (`.stackfoundry/domain/<id>.json`: table-stakes, expected and differentiating capabilities, regulations, metrics,
  failure patterns, trends). New agents `domain-researcher` and `product-analyst`, procedure
  `reference/product-research.md`, schemas `product` and `domain`, and `stackfoundry product check|status`.

### Changed

- Every skill starts from a plain request, in every assistant: no skill is slash-only any more, every description
  ends in a plain-language trigger, and `verify-plumbing` enforces both for plugin skills. Entry points a person
  starts on purpose (init, upgrade, materialize, the act-on skills, github-prs, schedule) say "Only when asked."
- The scheduled checks are visible: the README's "Keep watching your stack" lists what each unattended report gives
  (stack news from tech-radar, outdated pins, plugin drift, flaky tests, doc drift) and its follow-up request;
  walkthrough groups them under "Stay current", says a schedulable skill can run on a timer, and offers
  "Schedule it". tech-radar answers "news about our stack", schedule answers "schedule background checks".
- Python 3.11 is the minimum (3.10 reached end of life).
- The stack-researcher writes its pack file itself; init checks it with `stackfoundry pack check` and renders
  rulebooks with `stackfoundry pack render`.
- The survey detects Claude Code plugins and marketplaces, flags fixture folders and reports sources outside every
  manifest; init ignores fixtures and handles `.claude/CLAUDE.md`, the marketplace repo itself and
  non-interactive runs.
- The guard hook sets `onFailure: continue`.
- init checks it can write under `.claude/` before spending anything on research.
- Portability groundwork for Codex, GitHub Copilot, Cursor and Gemini CLI:
  - the repo profile moved from `.claude/stackfoundry/` to `.stackfoundry/`, which every assistant can read and
    which Claude Code does not protect, so researchers write their packs straight into it; `upgrade` moves an old
    profile;
  - the helper CLI's launcher moved from `bin/stackfoundry` to `scripts/stackfoundry.sh`, with
    `scripts/stackfoundry.ps1` for Windows without `sh`; without a top-level `bin/`, claude.ai and Cowork accept the
    plugin;
  - the plugin settings (`userConfig`) became the repo's `.stackfoundry/config.json`, which also lists the
    assistants the repo uses, read with the new `stackfoundry config`;
  - every skill and agent carries a portable-form preamble (the CLI by path, the plugin root where `${CLAUDE_PLUGIN_ROOT}`
    is not substituted, and `reference/clients.md` for tool equivalents), checked by `verify-plumbing` along with the
    Agent Skills name rules.
- The guard answers every assistant's pre-tool hook: `stackfoundry guard` recognizes a Claude Code, Codex, Copilot,
  Cursor or Gemini CLI event (or takes `--client`), reads the files an edit or an `apply_patch` touches, and answers
  in that assistant's format. Where an assistant cannot ask, an ask becomes a deny that says to get the user's
  go-ahead; Cursor, which blocks on empty output, gets an explicit allow when the guard has no opinion.
- Packaging for the other assistants, generated from the Claude Code source by `scripts/build_clients.py` and kept
  current by its `--check` in CI and the pre-commit hook: an Agent Plugins 1.0 `plugin.json` (Codex, Copilot,
  Cursor) with the Codex overlay; Copilot agents with mapped tool grants and its hook; Cursor's manifest and hooks;
  the Codex, Copilot and Cursor marketplaces; and, built on each published release, a Gemini CLI extension.
  `reference/clients.md` maps each assistant's tools, folders, hooks and install commands.
- What `init` writes, per assistant: the repo's `.stackfoundry/config.json` lists its assistants (the survey's new
  `assistants` section proposes them) and `stackfoundry outputs` says where each kind of file goes for them.
  Rulebooks are canonical in `.stackfoundry/rules/` and rendered into Claude Code's `.claude/rules/`, Copilot's
  `.github/instructions/` and Cursor's `.cursor/rules/` (`stackfoundry render-rule`); Codex and Gemini read them
  through the table in `AGENTS.md` and `GEMINI.md`. Team agents are canonical in `.stackfoundry/agents/` and rendered
  for each assistant, Codex's as TOML (`stackfoundry render-agent`). The instruction block template
  (`instructions-block.md`) serves `CLAUDE.md`, `AGENTS.md` and `GEMINI.md`; `globs-check` reads
  `.stackfoundry/rules/` by default; `sync` adds or drops an assistant's files; `schedule` covers the other
  assistants' headless runs.
- A glob with a leading `/` matches at the repo root only, as in `.gitignore`; `docsRoot` lives in
  `.stackfoundry/config.json`, which wins over the older `targets.json` field; init writes its `.claude/` probe and
  its guard probe event with the `Write` tool, since the live guard reads the whole command line.
- The guard reads the nearest `guards.json` above the edited file (worktrees and nested repos), normalizes paths,
  and sees git commands inside quotes (`sh -c 'git push'`).
- The CLI runs git by its absolute path from `PATH`, never a `git` in the repo; `pack render --out` writes atomically;
  every subcommand's help says whether it writes; the survey keeps fixture folders out of its repo-wide counts.

### Fixed

- `guard --check` and `survey` crashed on a `guards.json` or `.claude/settings.json` that is not a JSON object.
- The Agent Plugins name check accepted a trailing newline; a Copilot agent whose grant has no Copilot alias got
  `tools: []` (no tools at all) and now fails the build; MCP tools keep their server in Copilot's form.
- `render-rule` and `render-agent` write atomically; the PowerShell hook commands use `-LiteralPath` and
  `-NonInteractive`.
- The shared rulebooks were filled by hand at init: `stackfoundry render-rulebook <name>` now fills them from the
  profile (test paths, pin and lock files, benchmark folders, the docs root), dropping globs another one covers.
- `render-rule` wrote a description YAML would cut (`: `, ` #`) unquoted for Claude Code and Cursor.
- `survey` crashed on a `package.json` or `composer.json` whose top level is not an object; absurdly nested JSON is
  now "could not run" (exit 2), not a traceback. The survey lists repo extensions and materialized agents, and init
  leaves them alone.
- `volatile-facts --exclude` matched only paths relative to the scanned folder, so the verifier's
  `rules/<layer>-*.md` excludes did nothing when it scanned the repo root.
- Init: links in the instruction block are relative to its file, JSON is written with the `Write` tool, paid or
  manual checks never become `tests` or gates, and `--template` paths are plugin-relative. The researcher greps its
  pack for HTML entities before reporting. Templates `instructions-block` and `code-writer-skill` move to version 3
  (the block says how to customize a skill; code-writer paths are written from the repo root).
- A `guards.json` rule could set `"decision": "allow"` and make the guard pre-approve a command; the guard now only
  denies or asks. A usage error on the guard's command line no longer exits 2 (which blocked every tool call).
  `--base` and `--range` values starting with `-` are refused instead of reaching git as options.
- The guard let edits of protected files through when the project path had non-ASCII characters on Windows (the
  hook event was decoded with the code page instead of UTF-8).
- JSON files with a byte-order mark were unreadable (guarding silently stopped).
- Non-ASCII file names dropped out of `change-targets` and `select-tests`.
- Manifest writes were not atomic; `globs-check` ignored `bin/` folders; `verify-plumbing` misread a marketplace
  root; `tracker check` rejected non-tracker files; a bad specialist regex crashed `change-targets`; malformed
  input exited 1 (a verdict) instead of 2.
