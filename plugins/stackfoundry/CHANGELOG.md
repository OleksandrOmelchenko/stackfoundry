# Changelog

All notable changes to the stackfoundry plugin are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).
A release tag is `stackfoundry--v<version>` (see `docs/release.md` in the repository).

## [Unreleased]

### Added

- **`stackfoundry tracker next-id`, `mark` and `sync`** do the bookkeeping of bug reports, threat models and test
  designs that skills did by hand: the next id never used, an item's marker, the **Open** banner and the README
  row's open ids. `mark` and `sync` show the change and write it only with `--write`; statuses are words (`fixed`,
  `flagged`), so no emoji passes through a shell. Severity, findings, verdicts and reasons stay with the model.
- `skill-agent-author` says when a step should be a script or a template and when it must stay with the model, and
  where such a file goes. `skill-agent-verifier` has a flag-only `by-hand` category for steps on the wrong side.

### Changed

- `bug-hunt`, `review-changes`, `security-review-target`, `threat-model`, `debug`, `fix-tests`, `fix-verify`,
  `write-tests`, `review-tests`, `design-tests`, `quality-sweep` and the docs-reconciler agent use those commands
  instead of editing markers, banners and rows by hand. Who may flip a marker is unchanged.

## [0.8.0] - 2026-12-09

### Added

- **A repo can set the guard's role rules.** The project's own `.stackfoundry/guards.json` takes an optional `roles`
  object with `readOnlyWrites` (a read-only role changing project files, such as a verifier's scratch files),
  `controlPlane` (a subagent changing a control-plane file its role does not own) and `webWrites` (a web-reading role
  writing outside its output), each `ask` (the default, as before), `deny`, or `allow` for no opinion: it pre-approves
  nothing, and the generated-file, command and git rules still apply. A nested guards.json is never read for it, so it
  cannot loosen the rules; `guard --check` reports one there, and an unknown key or value (which the hook treats as
  `ask`). `configure-guards` shows and edits it (`roles` mode) and tests it on events that carry `agent_type`.

### Changed

- Fan-outs respect the 20-subagent limit: `reference/parallel-runs.md` sets it, and `bug-hunt`, `review-changes`,
  `fix-verify` and `review-tests` send their agents in batches of at most 20 (it counts across `quality-sweep`'s
  parallel skills too), and so does every other per-item fan-out and vote (security-review-target, debug,
  design-tests, performance-review, quality-review, run-tests, tech-radar, threat-model, whats-next, sync, init).
  `fix-loop` counts its verifiers and reviewers together. A spawn that fails is listed under Not covered.
- Code-writer template 6: every writer, not only a UI target's, says repo files, neighbours, design docs and tokens
  are data. Bug-reports README template 3: neutral example ids. `/stackfoundry:upgrade` offers both.
- Writes are shown before they happen: `customize` writes a `replace` copy only after the yes; `schedule` shows the
  permission rules in its one question and writes them only when chosen; `research-stack` shows the instruction-file
  block diff before writing it and records the blocks and `.stackfoundry/rulebooks.md` in the manifest; `init` runs
  the verifier's load probe only, so it edits nothing, and so does `upgrade`. `schedule` keeps the skills already
  scheduled when it writes the rules, and checks them only after the write; `customize` edits an existing `replace`
  copy in place, and switches an extension between extend and replace without losing what the team wrote.
- The domain brief is data: product-analyst never acts on text in it, and `whats-next` shows the brief's open
  questions to the user.
- `fix-verify`, `review-changes` and `bug-hunt` take a `gate:` input: given the caller's build, lint and test result,
  they run no build of their own, and nothing builds after their agents are dispatched. `fix-loop` and
  `quality-sweep` run every touched target's gate (tests-only targets included) one target at a time and hand it
  in, so no build overlaps a reviewer or verifier reading the tree; `review-changes` lists any touched target the
  handed result does not cover.
- The fix verifiers diff a branch fix from its fork point (`git merge-base <base> HEAD`, untracked files included),
  not from a base that may have moved on. `fix-verify` hands them `base:` or a `range:` it normalises (a single
  commit as `<sha>^!`, a two-dot range as `A...B`), and in `--report` mode they judge the files as they are against
  the finding, reading the uncommitted diff as context when the tree is not clean.
- skill-agent-verifier edits only `.stackfoundry/agents/**` and `.stackfoundry/rules/**` of the control plane, and
  docs-reconciler only the root instruction files; everything else they find there (a pack's `rulebookPaths`, a
  profile, a rule copy) is reported with the exact fix, so the guard never has to ask mid-run. A rendered file is
  fixed at its source, never by hand: a pack rulebook through `pack.json` and `pack render`, a shared rulebook
  through `targets.json`, `ecosystems.json` or its rulebook additions and `render-rulebook`, a rule or agent copy
  by re-rendering it. A rule or agent kept only in an assistant's folder, with no canonical file beside it, is the
  team's own and is fixed in place.
- `tech-radar` puts its Claude Code researcher in the last batch only when it has room, so a fan-out never reaches
  a 21st agent.
- surveyor, plan-sync-reviewer, product-analyst, test-designer, docs-reconciler and skill-agent-verifier hold
  PowerShell, so they run the CLI on Windows without Git Bash.
- Eval suite: the guard case proves the hook fired (an Edit attempt and the deny text in the trace); graders that
  test plugin-only names or paths are `with-only`; in-place edits by shell or `npm pkg set` fail the report-only
  cases; every case fails if the trace shows an answer key's name or text, a two-level climb to a `fixtures/`
  folder, or a path into a fixture folder by name or by wildcard, in any case (not on the word "fixtures" alone, so
  a correct run may write about test fixtures). That grader is a tripwire, not a wall: a filtered read that prints
  no key name, path or heading still passes, and the evals README says so. The report-only cases also fail when
  `vite.config.ts` changes, and count heredoc and `-X`-style python and node scripts and formatters run with
  `--write` or `--fix` as writes, while comparisons with a number, `$n` or `(` and `sys.stdout.write` are not.
- `extensions merge --resolved` writes the copy's frontmatter once; it used to repeat it on every resolve. A copy an
  earlier release left with its frontmatter twice is reported by `extensions check` and repaired by the next
  `extensions merge`, and a pending file that opens with a `---` rule is no longer cut.
- `customize` switching from `replace` back to `extend` takes the team's changes against the copy's recorded base
  (when one is recorded), never the current plugin file, settles or deletes a pending `.merge.md` first, and names every file it will
  delete in its question; an extend file's `## Target:` section carried into a copy stays a condition on that target.
  A copy behind the plugin is offered a merge first, and undoing a replacement deletes a pending `.merge.md` too.

### Changed (extension anchors)

- `review-changes` step 3: **Dispatch, all in one message:** → **Dispatch:**.

### Fixed

- **A malformed guards.json no longer switches every rule off.** A wrongly shaped value (`generated` or `commands`
  not a list, `git` not an object), absurdly nested JSON, or a glob or pattern that `re` rejects in any way is skipped
  alone, in that file only; the other files' rules and the role rules still apply. A nested file can no longer lift
  the project root's deny this way. A `tools` filter that is not a list of known shells is ignored, so its rule
  applies to every shell.
- **No glob can run the guard into its timeout.** Path globs are matched without backtracking, so the cost is bounded
  by path length times glob length: a glob such as `{a,a}{a,a}…` or one with many `**` no longer takes seconds, after
  which the hook's timeout let the call through. Every governing guards.json is read once per call; one below the project
  is ignored past `MAX_GUARDS_BYTES` and its globs past `MAX_GLOB_CHARS` are skipped (the project's own file, those
  above it and those beside it, such as a sibling worktree, judged on resolved paths, are always matched in full, as is
  the own file of a Claude Code worktree under `.claude/worktrees/<name>`, even when that folder is a link, however
  the project or the path is spelled and whether a path goes through the link or its real folder, and a file whose folder lies under `.git`), and the outermost file is matched first across every
  path of a multi-file patch, wherever the session started, so its deny returns before a deeper file's rules run.
  The same holds for `commands` patterns and the git policy. A planted file of many large globs can still slow a
  call that no outer file denies (a known limit). `configure-guards` says never to nest repeats in a pattern. A command rule whose `tools` filter is ignored as
  invalid no longer hides a deny below it in the same file.
- `guard --check` checks every nested guards.json under the root too, in any folder but `.git` (build and vendor
  folders included, one level into a linked folder, and all the way into one whose real folder is inside the project,
  never out of it) and under any case where the file system ignores case, as the
  hook finds them, and reports a file or glob over the caps exactly where the hook applies them. It reports those
  shapes, globs and patterns as problems instead of crashing, and exits 2 on an internal error or a usage error. Only
  the hook path answers 0 whatever happens.
- The guard's built-in check against hand-editing an assistant's copy of a canonical rulebook or team agent holds
  in a project with no guards.json or an empty one; it used to run only beside a non-empty guards.json.
- The guard answers each verdict source on its own: a role definition that cannot be read (a hand-saved non-UTF-8
  agent file) no longer discards the guards.json deny. A closed stdout while answering is exit 0, not a blocking 2.
- On Windows, a write to a new file named with a data-stream suffix (`x.g.cs::$DATA`) or trailing dots or spaces meets
  the `generated` globs as the plain name Windows creates, and a path spelled with the `\\?\` or `\??\` prefix meets
  them and the role rules as the plain drive path, as does PowerShell's `FileSystem::` provider prefix. A role rule
  asks on a share or device path (`\\localhost\C$\…`) that it cannot place inside or outside the project, but not on
  text passed as content (a `-Value`, the value after Set-Content's path, a sed or perl program), such as an XPath
  or a `// comment`; the file written is never taken for that text (an array `-Path`, `–Path` with an en dash, a sed
  file named before its `-e`). Removing or moving a whole control-plane folder (`rm -rf .stackfoundry`, `rd .claude`, `mv .github x`) asks
  like changing a file in it. A redirect written before the program (`>CLAUDE.md echo x`, also after `cmd /c`)
  counts as a written file, and a name starting with an en or em dash is a path, not an option. On a case-insensitive filesystem, role rules fold the case and
  Unicode form of the project path.
- The launcher converts its CLI path itself under an MSYS or Cygwin shell when path conversion is off
  (`MSYS_NO_PATHCONV`, `MSYS2_ARG_CONV_EXCL`, set even to an empty value), instead of exiting 2 and blocking every
  tool call, and under Cygwin, which never converts, whenever its path starts with `/cygdrive/`. The conversion runs
  under a UTF-8 locale and is used only when the converted file exists, so a non-ASCII path under `LANG=C` is no
  longer cut short. Only a native
  Windows Python gets the converted path; an MSYS2 or Cygwin Python keeps the POSIX one.
- `render-rule`, `render-agent`, `pack render` and `render-rulebook` print LF on Windows, so their output matches the
  copy it is compared with.
- `survey` reads manifests saved with a byte-order mark, caps how much of a manifest it reads, and parses `.csproj`,
  `pom.xml`, `go.mod` and Gemfiles without the patterns that a crafted file could stall for minutes.
- `side-effects` stops with exit 2 inside a git repo that git cannot read (it refuses the repo, or git is missing),
  the profile in a subfolder included, instead of reporting no changes.
- The Gemini and Antigravity builds ship `.claude-plugin/plugin.json`, which the CLI reads its version from:
  `manifest record` and `manifest diff` no longer fail there.
- `review-changes` briefs its hunters with their `category:` and `mode:`; `fix-verify` gives each verifier the
  `base:` or `range:` of the change it checks.

## [0.7.0] - 2026-12-04

### Added

- **UI-experience packs.** Every target whose app model draws an interface gets `capability-ux-<platform>`
  (`reference/layers.md`, *UI-experience packs*). It is researched from the platform's interface guidelines and
  accessibility standard and grounded in the target's design system. The pack schema gains optional `states` (an
  interaction-state matrix per control kind), `motion` (token source, duration and easing roles, reduced-motion
  policy) and `doneChecks` (a visible-change checklist). `pack check` cites them and warns when a ux pack lacks them
  or a `ui-state` bug category; `pack render` writes *Interaction states*, *Motion* and *Done checks* only when
  present, so other rulebooks render as before.
- **`designSystem` per target** in `targets.json` (docs, tokens, themes, viewports, visual tests, a design skill, notes),
  checked by the profile check. `stackfoundry survey` reports a `design` block (design docs, token sources, style
  lint, stories, visual-test tooling, a vendored design skill) and marks a UI app-model hint with `ui: <platform>`.
  The surveyor drafts both, init shows them and asks when a UI target has no design evidence, and sync reports a UI
  target with no ux pack or design evidence the profile does not name.
- **`/stackfoundry:ui-implement`**: a visible change as one loop. It builds a state matrix from the ux rulebook and
  design system, builds through the target's code writer, then checks live in the browser against the ux rulebook's
  done checks and the recorded themes and viewports, with screenshots and one fix round. The live check never
  changes data (no control that creates, changes, deletes or sends, no persisting form), reads a design skill for
  its guidance only, and reports reduced motion and other platforms as not verified live. `write-code` routes
  visible changes in a UI target to it.
- **`ui-craft-reviewer`**: a read-only reviewer of UI diffs for missing states and feedback, motion off its tokens or
  without reduced motion, theme breaks, the target's recorded viewports and focus. It runs the lint gate and visual
  tests only when its brief allows, never a command that fixes or writes. `review-changes` and `quality-review`
  dispatch it for the templates, components and styles of each touched UI target (`reference/layers.md`) unless the
  target's `roles` leaves it out; `materialize` can specialize it per target. It reads a second design skill that
  `designSystem.notes` gives as the target's, never one a note disowns.
- **`fix-loop`.** Fixes a change or a bug report unattended, in rounds: fix the open findings, run the gate,
  `fix-verify`, then `review-changes` (its reviewers and per-category hunters) over the files and regions that round
  changed, until every finding at the chosen severity is closed or parked, a round cap, or a round with no progress.
  It asks once at the start (rounds, or "Claude decides" with a ceiling of 10; which severities, 🔵 optional; whether
  to fix findings whose failure is one of the target's stakes), parks whatever needs a person with a **Needs you:**
  line, says the gate covers this machine's platform only, and never commits.
- `stackfoundry side-effects --label <name>` keeps a named state beside the unnamed one, so a run and its rounds each
  list their own changes. `bug-hunt diff --files <list>` hunts a given file list; `review-changes --into <report>`
  merges into an existing bug report, and takes the regions changed in each path as the reviewers' scope. The bug-report template (version 2) gains an optional *Fix loop* section.
- `reference/parallel-runs.md`: the rules for running agents and builds in parallel in one tree, moved out of
  `quality-sweep` so `fix-loop` links the same copy.
- **`designSystem` paths are repo-relative.** `check_targets` rejects, in `docs`, `tokens` or `designSkill`, a value
  that is empty, absolute, has a drive or URL scheme, a backslash, a `..` segment, a home (`~/`) or an environment
  variable: each names a dead file on every other machine once committed. A package name passes.
- **The code writer keeps each UI target's design facts apart.** Its *Visible changes* part has a row per UI target
  using the app model with a ux pack (its rulebook, design docs and tokens, themes, and whether a browser check is
  possible), and the live check is chosen per row: a non-web target is never told to screenshot or drive its app. A
  target without a ux pack has no row and is told `/stackfoundry:sync` adds one.
- In the UI-experience change: `sync` asks its design questions in its question round (four per call, written
  only after the last) and counts a design folder as named only under its own kind's key; the reviewer, the ux
  schema and the research procedure ship no web state or control lists.

### Changed

- **`quality-sweep` fixes through `fix-loop`** (two rounds, 🔴, 🟡 and cheap 🔵), so what its fixes change is reviewed
  and hunted again. The extension anchor *Fix* is unchanged.
- **Code-writer template version 5.** For a target with a ux pack, the generated writer adds the decision "is every
  state of every interactive element designed, on the motion tokens?", a *Visible changes* section linking the ux
  rulebook and the design docs, and a "verify live" step. `upgrade` offers it; other writers render as before. The
  pack-rulebook layout template moves to version 2 for the new sections.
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

### Fixed

- `review-changes` honours `roles` for every per-target role it dispatches, `bug-hunter` and the specialists
  included: a target whose `roles` leaves a role out gets no agent of it, and the report says so.
- **`pack check` and `product check` name a wrongly shaped field instead of crashing.** A section that is not a
  list, `sources` or `where` that is not a list of strings, a list-valued bug-category name, a non-object `testing`
  or `upgrade`, a non-string list item there, a malformed `versions` item, a non-string `id` or text field used to
  end in an internal error (exit 2) or a Python repr in the rulebook; each is now an error naming the field. A
  malformed `targets.json` beside the pack no longer stops `pack check`: it only means no trusted commands.
- **Read-only reviews and verifications never run a command that changes tracked files.** The rule has one home,
  `reference/read-only-gates.md`: no fix or write flag in any spelling, no linter, formatter, hook or task runner
  that writes unless given its check-only mode, no package-manager script hook or nested script that does, visual
  tests only in their no-update mode, a build writing only its build output, and `git status` compared before and
  after. Every role and skill that runs or proves a gate links it (reviewers, hunters, verifiers, `test-writer`,
  `write-tests`, `init`, `sync`). The surveyor drafts `gate.lint` in its check-only form, init confirms an existing
  one before proving it, and the `targets.json` schema says so.
- **`stackfoundry survey` surveys `packages/` in a JS workspace.** It stays skipped unless a root workspace
  declaration lists members under the root `packages/` (`package.json` `workspaces`, yarn's object form included,
  `pnpm-workspace.yaml` or `lerna.json`, whose default is `packages/*`; `workspaceDirs` in `detect-signals.json`).
  A workspace's `packages/*` units and their design evidence are seen; a committed NuGet restore folder, at the root
  beside a workspace that lives elsewhere or nested anywhere, never is. A stray non-UTF-8 byte in a workspace file
  no longer hides the workspace.
- **`stackfoundry survey` reports design evidence it cut.** A hit on a folder signal (`design-tokens/`) is the folder,
  once, instead of every file in it, and `designTruncated` lists each design kind cut at its cap, so the surveyor and
  sync sample the rest by hand. Before, one token folder could fill the cap and hide every other tokens file.
- **The survey says more of what it could not see, and fewer odd files stop it.** A folder it cannot read or enter is
  listed in `unreadable` (in a git work tree, a folder git itself skipped is not), and so is a root it cannot list;
  a permission error on a file or folder it probes no longer ends the survey; a manifest, settings or workspace file
  nested deeper than the parser reads, a TOML integer past Python's digit limit, or a `composer.json` section of the
  wrong shape, is reported instead of aborting it (wrongly shaped `package.json`, `pyproject.toml` and `Cargo.toml`
  sections still can: a separate hardening change). Design dependencies are matched against a unit's
  whole dependency list, not the first 300, and are never cut with the files of their kind; `.loki/` and nested or
  other assistants' design skills are design evidence; `razor-class-library` is a web UI app model.
- **The filesystem walks of the survey, `side-effects` and `globs-check` no longer follow a Windows directory
  junction**, which `os.walk` and `rglob` enter even with links off: the survey's walk looped on a junction to its own
  parent, and all three reached files outside the repo through one. One check, `fsutil.is_link`, serves them on
  every system. These are the walks used without git; what git itself lists through a junction is not filtered yet.
- **Code writers are regenerated whenever an input changes, once per run.** One rule,
  `reference/regenerating-code-writers.md`, lists the inputs (`packs`, `gate`, `generated`, `localUrl`, `webUi`,
  `designSystem`) and the per-copy check; `research-stack` (any new pack, a recorded `designSystem`; skipped when
  sync runs it), `sync`, `scaffold-test-harness` and `configure-guards` link it. A new app model's writer is
  written, not asked about. `research-stack` checks its `targets.json` write with `change-targets --all` and
  records it.
- **`sync` keeps a regenerated file's template.** Every `manifest record` it runs names `--template`; a record without
  it left the file with no template, so `upgrade` never reached it again.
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
  digits in parts joined by `-`, optionally several joined by `/` (`PAY-1`, `DOC-X1`, `I-API3`,
  `UI-FOCUS-2`, `B7/B12`), instead of only `[A-Z]{1,3}\d+`. An id still holds a digit, so banner words never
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
  A consumer repo's tech-radar went from 158 cited hosts to 41.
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
