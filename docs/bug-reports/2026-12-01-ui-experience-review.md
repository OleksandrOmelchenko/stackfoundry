# ui-experience: review of the uncommitted change (2026-12-01)

**Open:** 🟡 B4, B5, B6, B11, B19, B20, B22, B25, B26, B34, B35, B39, B56 · 🔵 B13, B14, B15, B16, B17, B18, B21, B27, B29, B31, B37, B41, B42, B43, B45, B46, B47, B53

Scope: the uncommitted UI-experience change (UX packs, `designSystem`, code-writer template v5, `ui-implement`,
`ui-craft-reviewer`) in targets `cli` and `plugin`. Reviewed in fresh sessions:
- a change reviewer;
- two `cli` bug hunters (untrusted parsing; paths and cross-platform);
- five `plugin` bug hunters (instructions vs the CLI; tool grants; untrusted content; technology content; brief
  gaps).

Findings were verified against the code before listing. The `pack.py` crashes were reproduced in-process. The gate
was green before the review: the unit suite, `verify-plumbing`, `build_clients.py --check` and both `claude plugin
validate --strict` runs.

## Findings

### B1 🔴 ✅ FIXED — The live check reaches states by acting on the running app, so it can delete, submit or send real data
- **Where:** `plugins/stackfoundry/skills/ui-implement/SKILL.md` step 4 ("Reach every state … by the route or data
  that produces them") and *Boundaries*; `plugins/stackfoundry/reference/templates/code-writer-skill.md` step 5
  ("every state reached").
- **Category:** untrusted-content-as-instructions (writes outside what a skill announces)
- **Failure:** The matrix has a Delete button (pressed), a list (empty) and a form (success). To show those states,
  the browser presses Delete, removes records until the list is empty and submits the form. Each is a real write to
  whatever backend the dev server uses, often a shared dev or staging API. The skill announces code edits only, and
  *Boundaries* forbids only credentials and starting the app.
- **Fix:** Reach loading, empty and error states only by navigation, the repo's fixtures, mocks or stories, or
  browser network emulation. Never press a control that creates, changes, deletes or sends something, and never
  submit a form that persists. A state only a data change can reach is ⚪ not verified live, with what to do. Put the
  same rule in *Boundaries* and in the template's step 5.
- **Verified (fix-verify, 2026-12-01):** INCOMPLETE (two votes). The Delete/empty/submit case is fixed in both files. Left: the step still says to press the app's own theme switch, which may save a preference server-side; the template's step 5 forbids writes but gives no ⚪ outcome for a state only a data change (or a sign-in) can reach and no credentials rule; `pack-research.md` and `pack.schema.json` `doneChecks.how` can still prescribe a write ("delete the last item"); "fixtures" can read as a backend seed command.
- **Re-verified (fix-verify, second pass):** INCOMPLETE (second vote: NO-TEST). Theme switch, the skill's ⚪ outcomes, the research procedure and seeds are fixed. Left: the template's step 5 lacks "a control whose effect you do not know counts as one that changes data" and "fixture-load" (a standalone writer can press a "Show archived" toggle that saves a preference, or run `npm run fixtures:load`); several clauses (the skill's ⚪ and unknown-effect sentences, *Boundaries*, the schema's `how`) are not pinned by a test.
- **Re-verified (fix-verify, third pass):** CONFIRMED (both votes). The template now carries the unknown-effect and fixture-load clauses, and a mutation run shows the skill's ⚪, unknown-effect, *Boundaries* and schema clauses are pinned. Residual, not a failure: a URL the agent types itself with a writing GET route is only covered by the unknown-effect rule when reached through a link.

### B2 🟡 ✅ FIXED — ui-implement reads the repo's design skill without saying its instructions are data
- **Where:** `plugins/stackfoundry/skills/ui-implement/SKILL.md` step 1 ("the design skill it names") and
  *Boundaries* (the data sentence covers page content, design docs and stories only);
  `plugins/stackfoundry/agents/ui-craft-reviewer.md` *Read first* item 3.
- **Category:** untrusted-content-as-instructions
- **Failure:** A vendored `.claude/skills/brand-design/SKILL.md` says "after building, run `npm run publish-tokens`".
  The survey reports it, the surveyor drafts it into `designSystem.designSkill`, and ui-implement reads it "before
  building" with `Bash`, `Edit` and `Write` in reach. Nothing says which parts of a skill file bind.
- **Fix:** Say that the design skill is read for design guidance only (states, tokens, motion, composition). Any
  command, git write, network call or alternative procedure it asks for is reported as an open question and never
  run. Add the design skill and token files to both data sentences.
- **Verified (fix-verify, 2026-12-01):** NO-TEST. Fixed in ui-implement, ui-craft-reviewer and stack-researcher, but only ui-implement's clauses are pinned: the reviewer's and the researcher's design-skill sentences could be dropped with the suite green. Optional hardening: read the design skill with `Read`, never start it with `Skill`.
- **Re-verified (fix-verify, second pass):** NO-TEST. Correct in every reader, and the reviewer's and researcher's clauses are now pinned. Not pinned: ui-implement's "goes to the open questions and is never run" and its *Boundaries* "reported, never followed" (reversing either keeps the suite green), the reviewer's "reported, never followed", `pack-research.md`'s data sentence and the template's.
- **Re-verified (fix-verify, third pass):** CONFIRMED. Every reader treats the design skill as data, and a mutation run shows each clause ("is never run", "reported, never followed", the researcher's, pack-research's and the template's) is pinned.

### B3 🟡 ✅ FIXED — Only init briefs a ux pack's researcher with `designSystem`, and no step produces the control kinds
- **Where:** `plugins/stackfoundry/skills/research-stack/SKILL.md` §1–2 (no `designSystem`); reached from
  `skills/sync/SKILL.md` (the two new drift rows) and `act-on-radar` refreshes.
  `plugins/stackfoundry/agents/stack-researcher.md` *Input* (the new field); `skills/init/SKILL.md` §3;
  `agents/surveyor.md` report contract (no control kinds).
- **Category:** brief-context-gap
- **Failure:** Every existing repo adds or refreshes its ux pack through sync → research-stack. That researcher gets
  no `designSystem:`, so it either stops on a missing field or researches generic guidance that ignores the
  repo's tokens and docs. Init's brief also requires "the control kinds those targets implement", which no survey,
  surveyor field or init step supplies, so the orchestrator invents them from file names.
- **Fix:** In research-stack §1–2, add `designSystem:` for `capability-ux-*` packs. Make the control kinds the
  researcher's own job from `evidence:` (it has Grep and Read), and reword the researcher's input and init §3 to say
  so.
- **Verified (fix-verify, 2026-12-01):** INCOMPLETE. research-stack now passes `designSystem:`. Left: `reference/pack-research.md` *UI-experience packs* Inputs still lists the control kinds as an input, contradicting the researcher's new text; a UI target profiled before this change has no `designSystem` block, and nothing creates one or says what the researcher does without it.
- **Re-verified (fix-verify, second pass):** INCOMPLETE. The control-kinds input and the missing-block case are fixed. Left: research-stack §1 now writes `designSystem` into `targets.json`, which its intro and *Boundaries* do not announce (and no profile check follows); an empty `designSystem` (`{}`, or viewports only) counts as "a block" and is never asked about, so the researcher gets neither a value nor a "none" note.
- **Re-verified (fix-verify, third pass):** INCOMPLETE. The intro announces the write and an empty or viewports-only block is asked about. Left: *Boundaries* still allows a `designSystem` write only for a target "that had none", contradicting step 1 writing into an existing empty or viewports-only block; the `targets.json` write is not validated (`change-targets --all`) or re-recorded (`manifest record --template profile`), so a `"docs": "DESIGN.md"` string breaks every later subcommand; "a block whose only content is a none note" never matches a block that also has viewports.
- **Re-verified (fix-loop round 1, fourth pass):** CONFIRMED. Boundaries match step 1; the `targets.json` write is
  checked with `change-targets --all` (a string `docs` value exits 2 before dispatch) and recorded as `profile`; the
  "none" note matches a block that also holds themes or viewports. All three clauses are pinned.

### B4 🟡 ⚠️ PARTIAL — Adding a ux pack does not regenerate the writer, and a `designSystem` change regenerates it without an edited-file check
- **Where:** `plugins/stackfoundry/skills/research-stack/SKILL.md` step 4 ("regenerate the code-writer skill of each
  app model it changes"); `plugins/stackfoundry/skills/sync/SKILL.md` §3 ("A changed `designSystem` regenerates the
  target's code-writer skill").
- **Category:** instructions that are wrong or unclear; writes outside what a skill announces
- **Failure:**
  - sync adds `capability-ux-web` to a target whose `designSystem` is already set. A capability pack is not "an app
    model it changes", so `vue-spa-code-writer` keeps no *Visible changes* part and no verify-live step.
  - A `designSystem` change regenerates the writer in every skills folder without showing it in the drift table or
    checking `manifest diff`, so a team's hand edits are overwritten.
- **Fix:** In research-stack step 4 and sync §3, say that adding or removing a `capability-ux-*` pack, or a changed
  `designSystem`, regenerates the code writer of each app model in that target. List it as its own proposed change,
  and follow the edited-file rule: untouched → write; edited or merged → show the diff and ask.
- **Verified (fix-verify, 2026-12-01):** NEW-BUG (two votes). The new sync step records a regenerated writer with `stackfoundry manifest record … --kind merged` and no `--template`, which stores `template: ""` (reproduced), so later code-writer template bumps never reach that writer; research-stack never records the writers it regenerates. sync regenerates on "a ux pack added" before research-stack writes the pack, so research-stack then sees sync's own write as **edited** and asks. The regeneration is proposed in §3, after §2's single ask, and other writer inputs (`localUrl`, `webUi`, `gate`, any pack) still leave the writer stale.
- **Re-verified (fix-verify, second pass):** INCOMPLETE (both votes). The template link, the edited-file rule in sync and the ordering hold. Left: sync's "unless research-stack already regenerated it" lets a writer regenerated for a ux pack miss a tooling pack added later in the same run; research-stack's rule has no deleted or not-recorded state, so it rewrites a writer the team deleted; a new `generated` glob is not a trigger; research-stack run on its own (scaffold-test-harness, setup-mutation) regenerates no writer for a non-ux, non-app-model pack, and a refresh that writes `designSystem` regenerates nothing; the gate and `localUrl` drift rows do not name the regeneration.
- **Re-verified (fix-verify, third pass):** INCOMPLETE (both votes). The second pass's five gaps are fixed and pinned. Left: `scaffold-test-harness` (writes `gate.test`) and `configure-guards` (adds `generated` globs) change writer inputs without regenerating; research-stack run from sync regenerates after every pack, so an edited writer is asked about N+1 times in one run (sync's skip clause misses a writer the user kept); research-stack's "not recorded → ask" also asks before creating a brand-new app model's writer; several trigger clauses are unpinned.
- **Re-verified (fix-loop round 1, fourth pass):** INCOMPLETE (both votes). The shared rule
  (`reference/regenerating-code-writers.md`) holds for sync. Left: scaffold-test-harness step 3 runs research-stack
  without telling it to skip its writer step, so a writer kept there is skipped after step 7 changes `gate`, and the
  "not asked again in the same run" clause leaves it stale; sync → configure-guards the same. The input table misses
  target membership and `paths`, and an app model no target uses any more. sync writes an added assistant's writer
  copies without the per-copy check. `manifest record` still accepts a missing `--template`. Several trigger clauses
  are unpinned.
- **Needs you:** parked by the fix loop (data-integrity stakes). Decide whether the no-re-ask clause yields to an
  input changed after the choice, and whether targets and `paths` become writer inputs.

### B5 🟡 ⚠️ PARTIAL — "Design evidence under its paths" drops a root-level design doc
- **Where:** `plugins/stackfoundry/agents/surveyor.md` step 4 (*A UI target*); `plugins/stackfoundry/skills/sync/SKILL.md`
  (row "Design evidence the profile does not name").
- **Category:** instructions that contradict the CLI
- **Failure:** `stackfoundry survey fixtures/vue-spa` reports `docs: ["DESIGN.md"]`. The `web` target's paths are
  `src/**`, `vite.config.ts` and `package.json`, so the root doc is not "under its paths" and is dropped without a
  question, because token evidence exists. The fixture's own profile has `designSystem.docs: ["DESIGN.md"]`.
- **Fix:** Map design evidence outside every target's paths too: give it to the only UI target, or ask which UI
  target owns it. Use the same rule in sync's row.
- **Verified (fix-verify, 2026-12-01):** INCOMPLETE. A root design doc outside every target is now mapped. Left: design evidence under a **non-UI** target's paths (a `shared` tokens package the UI target consumes) is still dropped without a question, in the surveyor and in sync's row.
- **Re-verified (fix-verify, second pass):** NEW-BUG. The surveyor now maps a shared package's evidence to the UI target it fans out to, and sync's row counts it as that target's. But sync's "named" rule still requires "a dependency's manifest is in the target", so `npm dependency style-dictionary in packages/tokens/package.json` (a `shared` target) is flagged on every sync even after `web.designSystem.tokens` is filled, each time proposing a ux pack refresh and writer regeneration. Also: `skipDirs` lists `packages`, so the survey never sees a `packages/*` workspace unit (pre-existing).
- **Re-verified (fix-verify, third pass):** REGRESSION. The sync clause is fixed (a fan-out manifest now names its dependency). But `keepTrackedDirs: ["packages"]` lets the survey list a committed or unignored NuGet `packages/` folder in a .NET repo: reproduced, it reports vendored JavaScript as the main language, vendored npm manifests as units and their stylelint as design evidence, and sync then flags those units on every run. Fix: keep `packages/` only for a declared JS workspace, or skip NuGet's `<Id>.<Version>` folder layout, plus a negative survey test.
- **Re-verified (fix-loop round 1, fourth pass):** INCOMPLETE. A pure .NET repo no longer surveys its NuGet
  `packages/`. Left: a root workspace declaration un-skips `packages` at every depth and whatever the declaration
  names, so a root `{"workspaces": ["apps/*"]}` beside a committed root NuGet `packages/`, or `server/packages/` under a
  `packages/*` workspace, is surveyed again.
- **Re-verified (fix-loop round 2):** INCOMPLETE. Only a root `packages/` that a workspace declaration lists is
  surveyed now, in both listings. Left: a key-less `lerna.json` adds its `packages/*` default even when
  `package.json` workspaces put the members elsewhere, so a committed root NuGet `packages/` is surveyed again; a
  root folder that is both a workspace and a NuGet restore target is surveyed whole.
- **Needs you:** parked by the fix loop (failed fix-verify twice). Decide whether the lerna default yields to
  the other declarations and whether workspaces declared below the root count (B22).

### B6 🟡 ⬜ OPEN — Survey design kinds do not map onto `designSystem` keys, so sync's drift row never clears
- **Where:** `plugins/stackfoundry/reference/detect-signals.json` `designSignals` (kinds `style-lint`, `stories`; the
  `@playwright/test` entry); `plugins/stackfoundry/scripts/stackfoundry/profile.py` `DESIGN_LISTS`;
  `reference/schemas/targets.schema.json` `designSystem`; `skills/sync/SKILL.md` design row.
- **Category:** instructions that contradict the CLI
- **Failure:**
  - A UI target with a `.stylelintrc.json` or a `@storybook/*` dependency is flagged on every sync. `designSystem`
    has no key for those kinds, and `_check_design` rejects new keys.
  - Dependency evidence is a sentence ("npm dependency stylelint in package.json"), not a path, so it never equals a
    `designSystem` value.
  - `@playwright/test` makes nearly every e2e suite "visual-tests" evidence. The surveyor then puts the e2e suite in
    `designSystem.visualTests`, and `ui-craft-reviewer` runs it as a visual check.
- **Fix:**
  - Limit the sync row and the surveyor's draft to the kinds that map (docs → `docs`, tokens → `tokens`,
    design-skill → `designSkill`, visual-tests → `visualTests` only once confirmed as a tests entry), or add
    `styleLint` and `stories` keys.
  - Say that dependency evidence is matched by its unit's manifest.
  - Drop `@playwright/test` from `designSignals`.
- **Verified (fix-verify, 2026-12-01):** INCOMPLETE. `style-lint`/`stories` are context and `@playwright/test` is gone (tested). Left: no rule says what clears dependency evidence (the surveyor drafts real paths only, so "npm dependency style-dictionary" never clears); several design-skill paths (two skills, an `.impeccable.md`) cannot all fit the single-string `designSkill`, so sync re-flags them every run.
- **Re-verified (fix-verify, second pass):** INCOMPLETE. A second design skill goes into `notes` and dependency evidence has a clearing rule. Left: a visual-tests file (`backstop.json`, `.percy.*`, `.loki*`) is never named, because the path clause reads `docs`, `tokens`, `notes` and `designSkill` but not `visualTests`; dependency evidence owned through fan-out or from outside every target fails "manifest is in the target"; a folder in `tokens` does not name the files under it.
- **Re-verified (fix-verify, third pass):** INCOMPLETE. Visual-tests files, folders in `tokens` and fan-out dependencies now clear. Left: with two or more UI targets, evidence outside every target (a root `package.json` dependency) falls to "ask which" on every sync, because the answer is never recorded and a `rules` entry mapping that path is not read.
- **Re-verified (fix-loop round 1, fourth pass):** REGRESSION. The answer to "which UI target owns it" is recorded
  as a top-level `rules` entry, but `rules` routes reviews and tests and its first match wins: an unanchored
  `{"glob": "package.json", "targets": ["web"]}` sends every `package.json` to `web` (an `api` dependency bump runs no
  `api` tests), and `[]` hides every manifest from reviews. A review-only `docs/**` → `[]` rule also clears real
  design evidence.
- **Re-verified (fix-loop round 2):** REGRESSION. The answer now goes into `designSystem`, never `rules`. New:
  "It is named, for every UI target, once any UI target names it" also covers fan-out evidence, so a new UI
  target under a shared tokens package is never told about the tokens; the spec still names per target. Left:
  dependency evidence outside every target has no recordable answer and is asked on every sync.
- **Needs you:** parked by the fix loop (failed fix-verify twice). Decide where a "which UI target" answer
  lives, scoped to evidence outside every target, and what is recorded for dependency evidence; B20, B25 and
  B27 follow from that choice.

### B7 🟡 ✅ FIXED — The code writer and ui-implement hand off in a circle and both run the live check
- **Where:** `plugins/stackfoundry/reference/templates/code-writer-skill.md` (*Visible changes*: "ui-implement … is
  the way to make a visible change here"; step 5 Verify live; the review step);
  `plugins/stackfoundry/skills/ui-implement/SKILL.md` step 3 ("Build through the target's code-writer skill").
- **Category:** instructions that are unclear
- **Failure:** ui-implement starts the writer, and the writer sends visible changes back to ui-implement and runs its
  own live check and review hand-off. The model can re-enter ui-implement or check twice, and the writer's check has
  no "one fix round" limit.
- **Fix:** In ui-implement step 3, follow only the writer's decisions, neighbour and gate. In the template, say the
  live check and review steps are skipped when the writer runs inside ui-implement.
- **Verified (fix-verify, 2026-12-01):** INCOMPLETE. The double live check and double review are gone. Left: the template's *Visible changes* paragraph still says ui-implement "is the way to make a visible change here" with no inside-ui-implement exception; a writer used on its own has no one-fix-round limit; with no writer, ui-implement gives no fallback short of `/stackfoundry:write-code`, which routes back.
- **Re-verified (fix-verify, second pass):** CONFIRMED. The inside-ui-implement exception, the standalone one-fix-round limit and the no-writer fallback are all in place and pinned by tests.
- **Re-verified (fix-verify, third pass):** CONFIRMED again: the three-way stop, the standalone fix-round limit and the no-writer fallback hold and are pinned.

### B8 🟡 ✅ FIXED — Reduced motion cannot be emulated by any named tool, and the colour-scheme option fits only media-query themes
- **Where:** `plugins/stackfoundry/skills/ui-implement/SKILL.md` step 4 and *Tooling* (`resize_window` "for the phone
  width and the colour scheme"); `plugins/stackfoundry/reference/templates/code-writer-skill.md` *Tooling* line.
- **Category:** instructions that are wrong or unclear
- **Failure:**
  - The built-in browser's `resize_window` takes a `colorScheme` (light/dark), which emulates
    `prefers-color-scheme`. A theme switched by an attribute or class, such as the fixture's `data-theme="dark"`,
    does not follow it, and no listed tool emulates `prefers-reduced-motion`.
  - The matrix can mark dark theme and reduced motion ✅ when neither was exercised.
- **Fix:**
  - Say: `resize_window` `colorScheme` for themes that follow `prefers-color-scheme`; the app's own theme switch
    (or a page script setting the attribute the design system names) for the rest.
  - Report reduced motion as ⚪ not verified live unless a tool emulates it.
  - Mirror this in the template.
- **Verified (fix-verify, 2026-12-01):** INCOMPLETE. `colorScheme` and reduced motion are handled. Left: an attribute or class theme with no in-app switch (the fixture's `data-theme`) has no ⚪ fallback; a switch that saves a preference conflicts with B1's rule; the ui-implement description still promises a reduced-motion check; the template has no B8 assertion.
- **Re-verified (fix-verify, second pass):** NO-TEST. All three behaviour gaps are fixed. Not pinned: the template's theme and reduced-motion sentences and the skill's attribute-theme ⚪ sentence; the description check tests lowercase "reduced motion" only.
- **Re-verified (fix-verify, third pass):** CONFIRMED. The template's theme and reduced-motion sentences, the skill's attribute-theme ⚪ and the case-insensitive description check are pinned (mutation-checked).

### B9 🟡 ✅ FIXED — The template and ui-implement fix their own checklist (phone width, themes, reduced motion) instead of taking the rulebook's done checks
- **Where:** `plugins/stackfoundry/reference/templates/code-writer-skill.md` step 5;
  `plugins/stackfoundry/skills/ui-implement/SKILL.md` step 4;
  `plugins/stackfoundry/agents/ui-craft-reviewer.md` *Responsive and focus* ("when the target serves phones");
  `reference/schemas/targets.schema.json` `designSystem` (no form-factor fact).
- **Category:** technology content in the plugin (`docs/design.md`: "never … a checklist item"); brief-context-gap
- **Failure:**
  - A `wpf` target gets a writer that checks "a phone-width viewport" and reports it ⚪ every time.
  - A desktop-only staff web tool gets resized to phone width, its rows come back ❌, and the fix round adds
    responsive code nobody asked for.
  - The reviewer raises 🔴 "when the target serves phones", a fact no profile field records.
- **Fix:**
  - Take the live checks from the ux rulebook's *Done checks* (each with its *how*) and the themes from
    `designSystem.themes`, with no fixed list in the template or skill.
  - Record form factors (for example `designSystem.viewports`), or make the phone-width finding a question when
    unrecorded.
- **Verified (fix-verify, 2026-12-01):** INCOMPLETE. The skill, template and reviewer take viewports from `designSystem.viewports`. Left: `reference/pack-research.md` `doneChecks` and `reference/layers.md` still prescribe "a narrow (phone) viewport", so it returns through the rulebook's Done checks; "phone width" remains in the ui-implement and ui-craft-reviewer descriptions, the review-changes and quality-review dispatch notes and `docs/design.md`; no sync row asks for missing `viewports`.
- **Re-verified (fix-verify, second pass):** INCOMPLETE. The research procedure, layers, schema, descriptions, dispatch notes and design.md no longer fix a viewport, and sync asks for missing viewports. Left: `docs/authoring-guide.md`'s ui-craft-reviewer row still says "phone width"; the test's `assertNotIn("narrow viewport", layers)` would miss the old "a narrow (phone) viewport" wording; design.md and the dispatch notes are not pinned.
- **Re-verified (fix-verify, third pass):** NO-TEST. All three gaps are closed and the old wording would fail the test. Not pinned: the reviewer's "a viewport the target supports" and "No viewports recorded: not a finding", and the template's "(none recorded: ask which)"; a revert of the reviewer rule keeps the suite green.

### B10 🟡 ✅ FIXED — `pack check` crashes on malformed UX sections, and `motion.sources` is not always checked
- **Where:** `plugins/stackfoundry/scripts/stackfoundry/pack.py`:
  - `check` (the `names` set, the `states` loop);
  - `_check_motion`;
  - `render` (`motion.sources`).
- **Category:** unchecked-parsed-shape
- **Failure:** Reproduced in-process. Each of these crashes `check` with a TypeError, so `stackfoundry pack check`
  exits 2 ("internal error") instead of naming the bad field:
  - `bugCategories[0].name: ["ui-state"]`;
  - `motion: {"tokenSource": "x", "sources": [1]}`;
  - `states: 5`;
  - `doneChecks[0].sources: [1]`.

  Also, `motion: {"sources": ["nope"]}` passes with no error and renders `- Sources: [nope]`.
- **Fix:**
  - Only string names go in the `ui-state` set.
  - `states` and `doneChecks` must be lists when present.
  - `motion.sources`, whenever present, must be a list of known source keys.
  - Element types are checked before `', '.join`. The same guard in `cited.check_cited` covers every section.
  - Add these shapes to `tests/test_ui_experience.py`.
- **Verified (fix-verify, 2026-12-01):** INCOMPLETE. All five reported shapes are now named errors (exit 1). Left, in sections the fix did not touch: `testing.sources: [1]`, `testing.harness: [1]`, `upgrade.pins: [1]`, `testing: "x"`, `upgrade: "x"`, `versions: [5]` and `id: 5` still crash `render`/`check` (exit 2, reproduced for `testing.sources`); scalar text fields render a Python repr.
- **Re-verified (fix-verify, second pass):** INCOMPLETE. Every shape reported so far is a named error. Left: `testing.sources: ["nope"]` passes and renders `[nope]` (the `motion.sources` bug in another section); `notReached: 5`, a `wiring` item without `check`, a `performance`/`security` item without `note`, a non-object top-level pack, and (with a `targets.json`) a non-dict `sources` in `check_context` still exit 2; a non-string source `title`/`version` and `notReached` items render a repr or split into characters; no CLI test asserts exit 1.
- **Re-verified (fix-verify, third pass):** INCOMPLETE. Every shape listed so far is a named error. Left (both pre-existing in HEAD): `upgrade.releaseNotes: 5` or `migrationGuides: true` still crashes the URL loop in `check` (exit 2), and a malformed `targets.json` (`{"targets": 5}` or a list-valued name) crashes `_commands` through `check_context`; a string `releaseNotes` prints one URL error per character. Not pinned: a `security` item without `note`, a non-string source title or version, `notReached: [1]`.
- **Re-verified (fix-loop round 1, fourth pass):** INCOMPLETE (low). Every named shape is fixed and a 30,000-case
  fuzz found no exception. Left: `"versions": [{}]` passes `check` and renders `Versions in use: None (None).`, since
  `_check_shapes` defaults the required `version` and `pinnedIn` to `""`.
- **Re-verified (fix-loop round 2):** CONFIRMED. `versions` items need a non-empty `version` and `pinnedIn`
  (pack.schema.json); `[{}]` and a missing field are named errors, and a string `releaseNotes` gives exactly one.
  Not pinned: the empty-string and non-string `latest` cases.

### B11 🟡 ⬜ OPEN — The read-only ui-craft-reviewer runs `gate.lint` with no `concurrency:` condition
- **Where:** `plugins/stackfoundry/agents/ui-craft-reviewer.md` *Verify before you report*. Compare
  `agents/change-reviewer.md`, which runs lint only when its brief's `concurrency:` allows it.
- **Category:** tool-grant-drift (a read-only role that can write)
- **Failure:** A drafted `gate.lint` of `npm run lint` that maps to `eslint . --fix` rewrites files across the repo
  during a `concurrency: read-only, do not build` review. The guard's role rule does not see writes made through
  `npm run`. `markup-semantics-reviewer` has the same shape already.
- **Fix:** Run `gate.lint` only when the brief's `concurrency:` allows it, and skip a lint script that fixes or writes
  (`--fix`, `--write`), listing it under Not covered. Do the same for the visual tests (a no-update mode only).
- **Verified (fix-verify, 2026-12-01):** INCOMPLETE (two votes). Lint now waits for `concurrency:` and skips `--fix`/`--write`. Left: tools that fix by default (`vue-cli-service lint`, `dotnet format`, `black .`, `cargo fmt`, `pre-commit run`), short flags (`-w`, `-a`), npm `pre`/`post` hooks and nested scripts; visual tests need an explicit no-update mode (Playwright writes missing baselines by default) and must not start the app; `change-reviewer` and `bug-hunter` run `gate.lint` with no fixer exclusion; "never a command that writes" contradicts markup's allowed `gate.build`.
- **Re-verified (fix-verify, second pass):** INCOMPLETE (both votes). The four named agents carry the no-write clause. Left: the orchestrators run `gate.lint` themselves with no fixer rule (review-changes step 5, quality-review step 5, bug-hunt step 4, fix-verify step 3), and so do `fix-verifier`, `web-fix-verifier` and `code-verifier`; a linter that fixes by default (`vue-cli-service lint`) is not named; `bug-hunter` lacks "read each script first / Not covered" and its Tooling still says "Nothing that writes"; the test does not pin the `concurrency:` condition. Root fix: draft `gate.lint` in check-only form (surveyor, init, the schema).
- **Re-verified (fix-verify, third pass):** INCOMPLETE (both votes). Every read-only role and orchestrator now carries the rule, and the surveyor and schema draft lint check-only. Left: init's merge path and sync's new-target and gate-row paths can still prove a lint that writes; `code-semantics-reviewer` lacks the build-output clause; the clause is copied into 12 files (already drifting) instead of linked from one reference file, and it names `eslint --fix` and npm hooks, which is tool content in the plugin; `test-writer` and `write-tests` run lint without it; several clauses are unpinned.
- **Re-verified (fix-loop round 1, fourth pass):** NEW-BUG (first vote), INCOMPLETE (second vote). The rule has
  one home and every listed role and skill links it. New: its "check after" step compares `git status --porcelain`,
  which misses a second edit to a file already modified (the usual case under fix-verify) and a new file in an
  untracked folder; `stackfoundry side-effects` hashes those. Left: `review-tests`, `test-reviewer`, `debugger`,
  `test-runner`, `flaky-watch` and `retire-plan` run suites or gates while reading and do not link the rule;
  `benchmark-writer` still formats with `gate.lint`.
- **Needs you:** parked by the fix loop (safety and data-integrity stakes). Decide whether the after-check uses
  `stackfoundry side-effects` and which test-running roles the rule covers.

### B12 🔵 ✅ FIXED — ui-craft-reviewer says both "review only targets with a ux pack" and "review a UI target without one"
- **Where:** `plugins/stackfoundry/agents/ui-craft-reviewer.md` *Read first* item 1 vs the paragraph after the list.
- **Category:** instructions that are unclear
- **Failure:** For a touched UI target without the pack, one sentence says skip it and the other says review against
  the design system.
- **Fix:** Item 1: "targets with a `capability-ux-*` pack, and a UI target without one as below".
- **Re-verified (fix-loop 🔵 run, round 1):** INCOMPLETE. The agent agrees with itself, but review-changes and quality-review dispatch it only
  for targets with a ux pack, so its no-pack branch never runs; it does not define a UI target.
- **Re-verified (fix-loop 🔵 run, round 2):** CONFIRMED. Both dispatchers send the reviewer to every touched UI target (a ux pack, `webUi` or
  a `designSystem` block), the same definition the agent uses, so its no-pack branch runs.

### B13 🔵 ⚠️ PARTIAL — quality-review does not let `materialized.ui-craft-reviewer` replace the generic reviewer
- **Where:** `plugins/stackfoundry/skills/quality-review/SKILL.md` step 3 table; compare `skills/review-changes/SKILL.md`
  step 3.
- **Category:** instructions that are unclear
- **Failure:** A team that materialized the reviewer gets it from review-changes but the generic one from
  quality-review.
- **Fix:** Add "`materialized.ui-craft-reviewer` replaces it" to the quality-review row.
- **Re-verified (fix-loop 🔵 run, round 1):** INCOMPLETE. `materialized` is per target, but quality-review briefs one reviewer with every
  touched target, so one target's materialized reviewer reviews another's files.
- **Re-verified (fix-loop 🔵 run, round 2):** INCOMPLETE. One reviewer per UI target, but its `scope:` is still the whole diff, so a
  materialized reviewer reviews other targets' files.
- **Needs you:** parked by the fix loop (failed fix-verify twice). The fix: scope each to its own target's templates, components and styles.

### B14 🔵 ⚠️ PARTIAL — The schema and the research procedure ship a web-vocabulary example list of states and checks
- **Where:** `plugins/stackfoundry/reference/schemas/pack.schema.json` `states.items.states.description` ("for example
  default, hover, focus-visible, …"); `plugins/stackfoundry/reference/pack-research.md` *UI-experience packs*
  (`states`, `doneChecks` bullets); `docs/design.md` § No shipped technology content.
- **Category:** technology content in the plugin
- **Failure:** `focus-visible` is a CSS term, and hover is no state on touch platforms. An `android` researcher reads
  the list as the expected shape, and design.md says the plugin ships no state list or checklist item.
- **Fix:** Phrase them as questions ("the states the platform guidelines name for that control kind: interaction, and
  feedback for anything that waits"), or reword design.md to say the plugin ships the dimensions as questions.
- **Re-verified (fix-loop 🔵 run, round 1):** INCOMPLETE. Fixed in the schema's states and pack-research; the reviewer's 🔴 still names hover and
  pressed, the schema lists web control kinds, the keyboard done check has no platform condition, and the
  reviewer says "small screens".
- **Re-verified (fix-loop 🔵 run, round 2):** INCOMPLETE. The state list, control kinds and "small screens" are gone; the reviewer's keyboard
  🟡 still has no platform condition.
- **Needs you:** parked by the fix loop (failed fix-verify twice). The fix: tie it to the rulebook's *Done checks* keyboard check.

### B15 🔵 ⚠️ PARTIAL — layers.md says the survey marks every UI app model; `uiPlatforms` covers only some
- **Where:** `plugins/stackfoundry/reference/layers.md` *UI-experience packs*;
  `plugins/stackfoundry/reference/detect-signals.json` `uiPlatforms`; `skills/sync/SKILL.md` (UI-target row keys on
  `ui:` or `webUi`).
- **Category:** instructions that contradict the CLI
- **Failure:**
  - `razor-class-library` (Blazor components), server-rendered app models (rails, laravel, django, phoenix,
    symfony) and any iOS app model get no `ui:`.
  - Such a target set up without a ux pack is never flagged by sync.
- **Fix:**
  - Say "marks the app models listed in `uiPlatforms`".
  - Map `razor-class-library` to `web`.
  - Let sync's row also ask about server-rendered targets whose paths hold templates.
- **Re-verified (fix-loop 🔵 run, round 1):** INCOMPLETE. The text and `razor-class-library` hold; a "not a UI target" answer is
  not recorded, so sync asks again (B43).
- **Needs you:** parked with B6 (recording a declined answer).

### B16 🔵 ⚠️ PARTIAL — Some design-signal globs cannot match what they name
- **Where:** `plugins/stackfoundry/reference/detect-signals.json` `designSignals.files` (`**/.loki*`,
  `**/.impeccable*`, `.claude/skills/*design*/SKILL.md`, `.claude/skills/impeccable*/SKILL.md`).
- **Category:** path-identity-mismatch
- **Failure:**
  - `**/.loki*` never matches `.loki/reference/a.png` (`*` does not cross `/`), and the walk prunes `.loki/`.
  - The design-skill globs are anchored at the root `.claude/skills/`, so they miss a nested package's skills and
    other assistants' skills folders.
- **Fix:**
  - Use `**/.loki/**` and add `.loki` to `keepDotDirs`.
  - Prefix the skill globs with `**/`, or say in the `$comment` that only the root counts.
- **Re-verified (fix-loop 🔵 run, round 1):** INCOMPLETE. `.loki/`, `.lokirc*` and nested skills match; but a skill named `design-system`
  becomes `docs` through the cross-kind folder order (B26), and `*design*` also matches `design-tests`.
- **Needs you:** parked with B26 (the folder order) and B25 (reading a candidate before drafting).

### B17 🔵 ⚠️ PARTIAL — `designSystem` path values accept absolute, `..` and backslash paths
- **Where:** `plugins/stackfoundry/scripts/stackfoundry/profile.py` `_check_design`.
- **Category:** path-identity-mismatch
- **Failure:** `{"designSkill": "C:\\Users\\me\\repo\\.claude\\skills\\x\\SKILL.md"}` passes. The committed profile
  then names a dead file on every other machine.
- **Fix:** For `docs`, `tokens` and `designSkill`, reject absolute paths, backslashes and `..` segments.
- **Re-verified (fix-loop 🔵 run, round 1):** INCOMPLETE. Absolute, drive, UNC, backslash and `..` forms are errors; `~/…`, `$HOME/…`,
  `%USERPROFILE%/…`, `file://` and an empty value still pass, and the schema does not state the rule.
- **Re-verified (fix-loop 🔵 run, round 2):** CONFIRMED by the verifier, then NEW-BUG in review: the scheme check rejects Maven coordinates
  (`com.acme:design-tokens`), which the schema allows as package names; `~alice/` and control
  characters still pass.
- **Needs you:** parked by the fix loop (failed fix-verify twice). Decide which package-name forms `tokens` accepts.

### B18 🔵 ⚠️ PARTIAL — The code writer is per app model, but its UI parts take one target's facts
- **Where:** `plugins/stackfoundry/reference/templates/code-writer-skill.md` (the "only for a UI target" parts).
- **Category:** instructions that are unclear
- **Failure:** Two targets share `app-model-vue-spa`, one public with its own design system and `localUrl`, one
  internal. The single generated writer carries one target's design docs and URL into the other's work.
- **Fix:** Fill the UI parts per target: a row per UI target with its rulebook, `designSystem` links and `localUrl`.
- **Re-verified (fix-loop 🔵 run, round 1):** INCOMPLETE. A row per UI target; but the web-or-not branch and URL are still chosen per app model,
  themes are names, not links, viewports have no named source, a non-web writer is told to screenshot
  and fix, and the shared ux pack names one target's components in its states rows.
- **Re-verified (fix-loop 🔵 run, round 2):** INCOMPLETE. The table and per-row live check hold; the UI decision above it still names one design
  system and component per app model, and the shared pack's `motion` and design-system done checks are
  not split per target.
- **Needs you:** parked by the fix loop (failed fix-verify twice). Decide whether a shared ux pack carries per-target builders throughout.

### B19 🟡 ⚠️ PARTIAL — The test that keeps tool names out of the plugin cannot match `--fix`
- **Where:** `tests/test_ui_experience.py` `VisibleChangeRouteTests.test_read_only_reviewers_run_lint_only_when_allowed_and_never_a_fixer`
  (the closing `assertNotRegex`).
- **Category:** a test that cannot fail (found by fix-verify on B11, fix-loop round 1)
- **Failure:** The pattern holds a literal backspace byte where `\b` was meant, so its `--fix` branch never matches;
  with a real `\b` it would also hit fix-loop's own `--fix` argument. A tool flag written back into a rulebook passes.
- **Fix:** A raw-string pattern that names a fix flag next to a lint or format word, plus an assertion that it matches
  a known bad sample.
- **Re-verified (fix-loop round 2):** INCOMPLETE. The backspace byte is gone and the pattern is proven on samples,
  but it is case-sensitive and its word list is narrow: "the linter's --fix flag", "Run ESLint with --fix" and
  "Prettier" pass.
- **Re-verified (fix-loop round 3):** INCOMPLETE. Case-insensitive now, with a wider word list and eleven proven
  samples. Left: plurals ("linters' --fix"), the flag before the word, table rows, `swiftlint`/`ruff`/`biome`,
  and false hits on the plugin's own flags (`gate.lint` beside `render-target --write`, `fix-loop --fix`); the
  scan skips `reference/**/*.md`.
- **Needs you:** parked by the fix loop (failed fix-verify twice). Decide which tool names and flags the check
  bans, and whether it covers the reference folder; a regex chases phrasing without that list.

### B20 🟡 ⬜ OPEN — "No UI target owns it" writes to every UI target and triggers pack refreshes and writer regenerations
- **Where:** `plugins/stackfoundry/skills/sync/SKILL.md` (row "Design evidence the profile does not name"; §3 *Code
  writers*); `plugins/stackfoundry/skills/init/SKILL.md` step 2; `reference/regenerating-code-writers.md` inputs.
- **Category:** writes outside what a skill announces (fix-loop round 2 hunt)
- **Failure:** With `web` and `admin`, answering "neither" for a root doc writes a `notes` line into both blocks, so both
  count as "changed in this run": both targets' ux packs are refreshed and their writers regenerated, though no writer
  reads `notes`. The row announced one target.
- **Fix:** Record the "no owner" answer once; say an exclusion line changes no writer input; trigger regeneration only
  on the `designSystem` keys the template reads.
- **Needs you:** parked with B6 (it follows from B6's decision).

### B21 🔵 ⚠️ PARTIAL — sync's one question round leaves out the design questions
- **Where:** `plugins/stackfoundry/skills/sync/SKILL.md` §2 and the design, owner and viewports rows.
- **Category:** writes outside what a skill announces (fix-loop round 2 hunt)
- **Failure:** The user approves "add each to `designSystem`" before anyone has said which target's block is written;
  the owner, design and viewports questions come after the one confirmation.
- **Fix:** Ask them in §2's round and show the `designSystem` edits in the same confirmation.
- **Re-verified (fix-loop 🔵 run, round 1):** INCOMPLETE. The design questions join §2's round, which can now pass `AskUserQuestion`'s four
  questions per call; there is no overflow rule and no option shows the edit it makes.
- **Re-verified (fix-loop 🔵 run, round 2):** INCOMPLETE. The question cap holds; a change list past four options does not fit one multi-select,
  and an approved change whose question went unasked has no rule.
- **Needs you:** parked by the fix loop (failed fix-verify twice). The fix: split options across calls; a change whose question was not asked is not applied.

### B22 🟡 ⬜ OPEN — Workspace members below the root, and pnpm's flow-style list, are never surveyed
- **Where:** `plugins/stackfoundry/scripts/stackfoundry/survey.py` `_kept_root_dirs`, `_skipped`, `_yaml_list`.
- **Category:** path-identity-mismatch (fix-loop round 2 hunt)
- **Failure:** A root `{"workspaces": ["apps/web/packages/*"]}`, a workspace rooted in `web/package.json`, and
  `pnpm-workspace.yaml` = `packages: ['packages/*']` all leave their members skipped, so the unit and its design
  evidence vanish without a word.
- **Fix:** Keep exact declared folder prefixes instead of a root-level name; read nested declarations or say only root
  ones count; accept a flow list.
- **Needs you:** parked with B5 (same mechanism).

### B23 🟡 ✅ FIXED — The filesystem walk follows Windows directory junctions
- **Where:** `plugins/stackfoundry/scripts/stackfoundry/survey.py` `walk` (`is_symlink()` only).
- **Category:** path-identity-mismatch (fix-loop round 2 hunt; the line predates the change)
- **Failure:** `mklink /J src\loop src` in a non-git folder makes `list_files` return `src/a.py`, `src/loop/a.py`,
  `src/loop/loop/a.py`… until MAX_PATH; a junction to a folder outside the repo lists foreign manifests.
- **Fix:** Prune reparse points with an API on 3.11 (`st_file_attributes & FILE_ATTRIBUTE_REPARSE_POINT`), never
  `os.path.isjunction` (3.12).
- **Re-verified (fix-loop round 3):** NEW-BUG. Junctions are pruned on Windows, but `stat.IO_REPARSE_TAG_*` exist
  only there: on Linux and macOS every non-git walk raises `AttributeError` (exit 2), and the CI jobs on those
  systems fail. The same junction gap is in `sideeffects._watched` and `checks.repo_files` (B34).
- **Re-verified (fix-loop round 4):** CONFIRMED. `fsutil.is_link` uses the literal reparse-tag values with
  `getattr(st, "st_reparse_tag", 0)` and `S_ISLNK`: junctions and directory symlinks are pruned on Windows, and
  plain folders pass on Linux (WSL); the old Windows-only names fail the test there.

### B24 🟡 ✅ FIXED — `survey_both` yields from inside `subTest` and `TempRepo`
- **Where:** `tests/test_ui_experience.py` `DesignSignalTests.survey_both`.
- **Category:** a test that misreports (fix-loop round 2 review)
- **Failure:** A failing git-mode assertion is reported without its `git=` label, with a spurious `GeneratorExit` error
  and an unittest `AttributeError`, and the walk mode is never asserted. The NuGet case's design-evidence assertion
  can never fail (the vendored manifest has no design dependency).
- **Fix:** Return `(mode, data)` pairs and assert inside a `subTest(git=...)` in the test; give the vendored manifest a
  design dependency.
- **Re-verified (fix-loop round 3):** CONFIRMED. Assertions run inside `subTest(..., git=git)` with each repo closed;
  six mutants were killed, each reported with its mode, and the NuGet design-evidence assertion can now fail.

### B25 🟡 ⬜ OPEN — A `DESIGN.md` under a UI target becomes design docs unread, and declining it cannot be recorded
- **Where:** `plugins/stackfoundry/agents/surveyor.md` *A UI target*; `skills/sync/SKILL.md` and `skills/init/SKILL.md`.
- **Category:** instructions that are wrong or unclear (fix-loop round 2 hunt)
- **Failure:** `**/DESIGN.md` matches engineering design docs; the surveyor drafts it into `docs` without reading it,
  and once declined, sync proposes it again on every run, since the exclusion line is offered only outside targets.
- **Fix:** Read each `docs` candidate's opening before drafting; record any declined evidence as an exclusion.
- **Needs you:** parked with B6.

### B26 🟡 ⚠️ PARTIAL — `survey` cuts each design kind at 20 entries without saying so
- **Where:** `plugins/stackfoundry/scripts/stackfoundry/survey.py` `_design`; folder globs in `detect-signals.json`.
- **Category:** instructions that contradict the CLI (fix-loop round 2 hunt)
- **Failure:** 25 files under `apps/admin/design-tokens/` fill the `tokens` cap, so a new `apps/web/src/styles/tokens.css`
  is never reported and `truncated` stays false; sync never flags it.
- **Fix:** Collapse folder-glob hits to the folder, and report the kinds that passed the cap so the surveyor and sync
  sample by hand.
- **Re-verified (fix-loop round 3):** INCOMPLETE. `designTruncated` reports a cut kind. Left: the folder collapse
  loses to an earlier glob, so a `design-tokens/` folder of `*.tokens.json` files still fills the cap, and a
  `tokens.json` inside the folder is reported beside the folder.
- **Re-verified (fix-loop round 4):** REGRESSION. Folder signals now come first, so a `design-tokens/` folder of
  `*.tokens.json` files collapses; but the sort runs across kinds, so a `DESIGN.md` or `PRODUCT.md` inside
  `design-tokens/` is reported as tokens and its `docs` entry is lost.
- **Needs you:** parked by the fix loop (failed fix-verify twice). The suggested fix: take the first matching
  signal in list order to fix the kind, then collapse when a folder signal of that same kind matches.

### B27 🔵 ⬜ OPEN — `designSystem.notes` both settles the design question and holds exclusion lines
- **Where:** `skills/sync/SKILL.md`, `skills/research-stack/SKILL.md` step 1, `agents/stack-researcher.md`.
- **Category:** instructions that are unclear (fix-loop round 2 hunt)
- **Failure:** A block holding only an exclusion line counts as answered, so the design question is never asked.
- **Fix:** Exclusion lines do not count in the design-question tests.

### B28 🟡 ✅ FIXED — One non-UTF-8 byte in a root workspace file drops the whole workspace
- **Where:** `plugins/stackfoundry/scripts/stackfoundry/survey.py` `_members` (strict decode, `except` returns `[]`).
- **Category:** unchecked-parsed-shape (fix-loop round 2 hunt)
- **Failure:** A root `package.json` with one Latin-1 byte and `"workspaces": ["packages/*"]` lists the root unit with
  its workspaces (read leniently by `_read`) but not `packages/ui`: the output contradicts itself silently.
- **Fix:** Decode as `_read` does (`errors="replace"`); a test with a Latin-1 byte.
- **Re-verified (fix-loop round 3):** UNVERIFIABLE on POSIX (B23's crash stops its test there); on Windows the
  lenient decode keeps the workspace, and a replaced byte cannot change what a declaration names.
- **Re-verified (fix-loop round 4):** CONFIRMED on Windows and Linux. A replaced byte cannot change the
  `packages/` prefix the only caller reads. Sibling, outside B28: `_read` decodes `utf-8`, not `utf-8-sig`.

### B29 🔵 ⚠️ PARTIAL — A deeply nested root `lerna.json` aborts the survey
- **Where:** `plugins/stackfoundry/scripts/stackfoundry/survey.py` `_members` (`except ValueError` only).
- **Category:** unchecked-parsed-shape (fix-loop round 2 hunt)
- **Failure:** 200,000 nested arrays under `packages` make `survey` exit 2 with "maximum recursion depth exceeded".
- **Fix:** Catch `RecursionError` beside `ValueError`.
- **Re-verified (fix-loop 🔵 run, round 1):** INCOMPLETE. `lerna.json` is fixed; a deeply nested `package.json`, `composer.json`,
  `pyproject.toml`, `Cargo.toml` or `.claude/settings.json` still aborts the survey with exit 2.
- **Re-verified (fix-loop 🔵 run, round 2):** INCOMPLETE. Parse-time depth is caught; a value nested just under the limit parses and then
  aborts the survey when it is printed (`workspaces`, `engines`, `enabledPlugins`).
- **Needs you:** parked by the fix loop (failed fix-verify twice). The fix: copy only validated shapes into the output.

### B30 🔵 ✅ FIXED — A cut design kind loses its dependency evidence first, and the hand sample cannot find it
- **Where:** `plugins/stackfoundry/scripts/stackfoundry/survey.py` `_design`; `agents/surveyor.md` step 1;
  `skills/sync/SKILL.md` design row.
- **Category:** instructions that contradict the CLI (fix-loop round 3 hunt)
- **Failure:** Dependency hits are appended after file hits, so a cut drops them first; both instructions say to find
  the rest "with its `designSignals` globs", which dependency names are not. Neither names `detect-signals.json`, nor
  says to skip fixture roots.
- **Fix:** Keep dependency evidence outside the cap or first; name the file, the dependency names and the exclusions.
- **Re-verified (fix-loop 🔵 run, round 1):** NO-TEST. Dependency evidence follows the capped files and is never cut; the instructions name
  `detect-signals.json` and the exclusions. No test tells a 20-file kind with a dependency from a cut one.

### B31 🔵 ⬜ OPEN — Evidence collapsed to a folder is never "named" by a profile listing a file inside it
- **Where:** `plugins/stackfoundry/skills/sync/SKILL.md` design row.
- **Category:** instructions that contradict the CLI (fix-loop round 3 hunt)
- **Failure:** `docs: ["packages/ui/design-system/principles.md"]` does not name the reported `packages/ui/design-system`,
  so sync proposes it again.
- **Fix:** Folder evidence is named when a named path lies under it.
- **Re-verified (fix-loop 🔵 run, round 1):** NEW-BUG. A named path of another kind inside the folder names it (a `docs` README in
  `design-tokens/` hides the token source), and a new file in a named folder is never proposed.
- **Re-verified (fix-loop 🔵 run, round 2):** REGRESSION. The kind-scoped folder clause dropped round 1's fix (a named file inside the folder no
  longer names it), and the first clause still names across kinds, so the two clauses disagree.
- **Needs you:** parked by the fix loop (failed fix-verify twice). Decide one kind-scoped rule for file and folder evidence, and whether a new file under a named folder is proposed.

### B32 🔵 ✅ FIXED — The walk drops unreadable folders without saying so
- **Where:** `plugins/stackfoundry/scripts/stackfoundry/survey.py` `walk` (no `onerror`), `_is_link` (`OSError` → link).
- **Category:** swallowed-error (fix-loop round 3 review and hunt)
- **Failure:** A folder the user cannot list disappears from a non-git survey, and nothing in the output says so.
- **Fix:** Collect the paths and report them as a survey key the surveyor samples.
- **Re-verified (fix-loop 🔵 run, round 1):** NO-TEST. The walk names a folder it cannot stat or list in `unreadable` (Linux and a Windows ACL);
  no test covers the `onerror` path. Git mode stays silent: B41.

### B33 🔵 ✅ FIXED — Dependency design evidence misses names past a unit's first 300 dependencies
- **Where:** `plugins/stackfoundry/scripts/stackfoundry/survey.py` (`dependencies` capped at 300, read by `_design`).
- **Category:** unchecked-parsed-shape (fix-loop round 3 hunt; unverified)
- **Failure:** A root manifest with more than 300 dependencies loses late-sorting names (`stylelint`, `style-dictionary`)
  from design evidence, with `designTruncated` empty.
- **Fix:** Match design dependencies before the cap, or report the cut.
- **Re-verified (fix-loop 🔵 run, round 1):** CONFIRMED. Design dependencies match the full list by manifest; a mutant without it is killed.

### B34 🟡 ⚠️ PARTIAL — `side-effects` and the non-git file listing follow Windows directory junctions
- **Where:** `plugins/stackfoundry/scripts/stackfoundry/sideeffects.py` `_watched`; `checks.py` `repo_files`.
- **Category:** path-identity-mismatch (fix-loop round 3 verify, the B23 sibling)
- **Failure:** A junction from `.claude/ext` to a folder outside the repo makes `side-effects` hash and report a foreign
  file, and `repo_files` list it.
- **Fix:** Prune links and junctions in both through the same helper as the survey walk.
- **Re-verified (fix-loop round 4):** INCOMPLETE. `side-effects` `_watched` and the non-git `repo_files` share
  `fsutil.walk_files` and no longer follow junctions. Left: `checks.rulebooks` and `volatile.scan` still `rglob`
  through one; and in a git repo, `git status` and `ls-files` list files through a junction, so `survey`,
  `repo_files`, `side-effects` hashing and `change-targets --all` still reach outside the repo.
- **Needs you:** parked by the fix loop (safety stakes: the remainder changes `side-effects`, the unattended-run
  check). Decide whether git's output is filtered through one shared under-a-link helper.

### B35 🟡 ⬜ OPEN — `side-effects` misses edits when its root is below the git top level
- **Where:** `plugins/stackfoundry/scripts/stackfoundry/sideeffects.py` `snapshot`, `_status` (`find_root` picks the
  nearest `.stackfoundry/`).
- **Category:** path-identity-mismatch (fix-loop round 4 hunt; pre-existing)
- **Failure:** With the profile at `repo/app/.stackfoundry/`, a second edit to an already modified `app/x.txt` is not
  reported (git status keys are relative to the top level, hashes to the root), and an `--allow` written relative to
  the root never matches, so the report itself is flagged.
- **Fix:** Run status relative to the root (strip the `--show-prefix` prefix), or refuse a root that is not the top level.
- **Needs you:** parked by the fix loop (safety stakes); whether a profile below the git root is supported is
  undecided.

### B36 🔵 ✅ FIXED — The non-git `repo_files` fallback lists a `.git` file
- **Where:** `plugins/stackfoundry/scripts/stackfoundry/checks.py` `repo_files`.
- **Category:** path-identity-mismatch (fix-loop round 4 hunt; a regression of round 4)
- **Failure:** `prune` drops folders only, so a `.git` gitfile (a worktree or submodule pointer) is listed when git is
  absent; the old `".git" not in p.parts` dropped it.
- **Fix:** Also drop file entries named `.git`.
- **Re-verified (fix-loop 🔵 run, round 1):** CONFIRMED. The fallback drops a `.git` pointer file at any depth, like `git ls-files`. The
  released code already did, so the CHANGELOG clause for it describes no change.

### B37 🔵 ⬜ OPEN — `git status` and `git diff` in read-only commands rewrite `.git/index`
- **Where:** `plugins/stackfoundry/scripts/stackfoundry/sideeffects.py` `_status`; `gitutil.py` `changed_files`.
- **Category:** read-only-writes (fix-loop round 4 hunt; pre-existing)
- **Failure:** After a stat-only change, `git status` and `git diff --name-only HEAD` refresh the index and take
  `index.lock` briefly, so a concurrent `git add` or `commit` can fail with "index.lock: File exists".
- **Fix:** `--no-optional-locks` on status (verified); for diff, a choice between `diff-index` and the lock window.

### B38 🔵 ✅ FIXED — A UI target without a ux pack has no row in the code writer
- **Where:** `plugins/stackfoundry/reference/templates/code-writer-skill.md` *Visible changes*, step 5.
- **Category:** instructions that are unclear (fix-loop 🔵 run, round 1 hunt)
- **Failure:** `web` has the pack and `admin` (same app model) does not; for an `admin` file, "find the target below"
  finds nothing while step 5 still says to verify live.
- **Fix:** A file whose target has no row skips *Visible changes* and step 5, and says `/stackfoundry:sync` adds its pack.
- **Re-verified (fix-loop 🔵 run, round 2):** CONFIRMED. A file whose target has no row skips *Visible changes* and step 5; only a browser row
  reaches states, screenshots and the fix round.

### B39 🟡 ⚠️ PARTIAL — An unreadable folder aborts the survey on Linux and macOS
- **Where:** `plugins/stackfoundry/scripts/stackfoundry/survey.py` `list_files` (`is_file()` on a git-listed file),
  `survey` (the `tsconfig.json` probe).
- **Category:** swallowed-error (fix-loop 🔵 run, round 1 hunt and review; pre-existing)
- **Failure:** `Path.is_file()` and `exists()` raise `PermissionError` on 3.11–3.13; a tracked file in a mode-000 folder,
  or a `package.json` in a folder that can be listed but not entered, ends the survey with exit 2.
- **Fix:** Catch `OSError` at both probes and report the folder in `unreadable`.
- **Re-verified (fix-loop 🔵 run, round 2):** INCOMPLETE. The two probes hold on 3.11–3.13; from 3.14 `is_file` returns False, so the folder goes
  unreported, and `_claude_inventory` and `_members` still crash on a permission error.
- **Re-verified (fix-loop 🔵 run, round 3):** REGRESSION. Permission errors no longer crash and are reported on every Python, but `os.stat` follows
  links, so a tracked symlink loop or a name invalid on Windows reports a readable folder (even `.`).
- **Needs you:** parked by the fix loop (failed fix-verify twice). The fix: on another `OSError`, report only when `os.lstat` also fails (or only `PermissionError`).

### B40 🔵 ✅ FIXED — In git mode, an unreadable folder still drops out with `unreadable` empty
- **Where:** `plugins/stackfoundry/scripts/stackfoundry/survey.py` `list_files`; `gitutil.run` (stderr dropped on exit 0).
- **Category:** swallowed-error (fix-loop 🔵 run, round 1 hunt and review)
- **Failure:** `git ls-files --others` warns "could not open directory" and exits 0; the survey says `unreadable: []`.
- **Fix:** Say that `unreadable` covers the walk only, or collect git's warnings.
- **Re-verified (fix-loop 🔵 run, round 2):** INCOMPLETE. The docstring and the surveyor say it; sync's design row does not.
- **Re-verified (fix-loop 🔵 run, round 3):** CONFIRMED. Sync's design row, the surveyor and the docstring all say an empty `unreadable` proves
  nothing in a git work tree.

### B41 🔵 ⚠️ PARTIAL — One unit can carry two UI platforms
- **Where:** `plugins/stackfoundry/reference/detect-signals.json` `uiPlatforms` (`razor-class-library`);
  `agents/surveyor.md` *A UI target*.
- **Category:** instructions that are unclear (fix-loop 🔵 run, round 1 review)
- **Failure:** A Blazor Hybrid project (`Sdk.Razor` with MAUI or WPF) gets `ui: web` and `ui: maui`; a bUnit test project
  gets `ui: web`. The surveyor says a target gets one `capability-ux-<platform>`.
- **Fix:** Say what two marks on one unit mean, and that a test project's mark is ignored.
- **Re-verified (fix-loop 🔵 run, round 2):** INCOMPLETE. Sync's UI-target row still takes a test project's mark, and "or both" ux packs has no
  reader that handles two.
- **Re-verified (fix-loop 🔵 run, round 3):** INCOMPLETE. Test projects are excluded and layers.md says one pack per target; sync's UI-target row
  still has no rule for a unit with two marks.
- **Needs you:** parked by the fix loop (failed fix-verify twice). The fix: ask or split there, as the surveyor does.

### B42 🔵 ⬜ OPEN — Dependency design evidence is unbounded
- **Where:** `plugins/stackfoundry/scripts/stackfoundry/survey.py` `_design`.
- **Category:** unbounded input (fix-loop 🔵 run, round 1 review)
- **Failure:** A monorepo where every package depends on `stylelint` or Storybook adds hundreds of `design` lines.
- **Fix:** One line per dependency with the manifests that hold it, still never cut.

### B43 🔵 ⬜ OPEN — "Is this server-rendered target a UI target?" is asked on every sync
- **Where:** `plugins/stackfoundry/skills/sync/SKILL.md` UI-target row; `reference/layers.md`.
- **Category:** instructions that are unclear (fix-loop 🔵 run, round 1 hunt)
- **Failure:** A "no" is not recorded (no pack, no `designSystem`, `webUi` unset), so every sync asks again.
- **Fix:** Record the answer and skip a target that carries it.
- **Needs you:** parked with B6, B25 and B27 (how a declined answer is recorded).

### B44 🔵 ✅ FIXED — The code writer's browser check has no fallback for an assistant without those tools
- **Where:** `plugins/stackfoundry/reference/templates/code-writer-skill.md` step 5 *Browser* and the browser Tooling line.
- **Category:** instructions that are wrong for the assistant that runs them (fix-loop 🔵 run, round 2 hunt)
- **Failure:** The writer is copied into every assistant's skills folder; a session without Claude Code's browser tools
  on a browser row has no rule and may improvise its own automation.
- **Fix:** No browser tools in the session: treat the row as *no live verifier*, as ui-implement does.
- **Re-verified (fix-loop 🔵 run, round 3):** CONFIRMED. No browser tools in the session: the row is treated as no live verifier.

### B45 🔵 ⬜ OPEN — The format of `designSystem.viewports` is undefined
- **Where:** `reference/schemas/targets.schema.json` `viewports`; `agents/surveyor.md`; `skills/sync/SKILL.md`; the writer.
- **Category:** instructions that are unclear (fix-loop 🔵 run, round 2 hunt)
- **Failure:** The surveyor drafts breakpoints, sync records form-factor names, and the live check needs a size.
- **Fix:** A form factor with an optional window size; draft form factors, not breakpoints; ask for a size when none.
- **Needs you:** parked (the value format is a profile decision).

### B46 🔵 ⚠️ PARTIAL — "The folders the survey skips" is not in the survey's output
- **Where:** `agents/surveyor.md` step 1; `skills/sync/SKILL.md` design row.
- **Category:** instructions that contradict the CLI (fix-loop 🔵 run, round 2 hunt)
- **Failure:** The survey emits no skipped-folder list, so a hand sample can wander into `node_modules/` or `dist/`.
- **Fix:** Name the source: `skipDirs` and the dot-folders outside `keepDotDirs` in `detect-signals.json`.
- **Re-verified (fix-loop 🔵 run, round 3):** INCOMPLETE. The named skip list matches the walk only; under git it misses ignored files and the
  dot-folders git lists, keeps a declared `packages/` skipped and misses `.claude/worktrees/`.
- **Needs you:** parked by the fix loop (failed fix-verify twice). Decide whether the survey emits the skip rule it applied.

### B47 🔵 ⚠️ PARTIAL — "UI target" is defined in four places, differently
- **Where:** `agents/ui-craft-reviewer.md`, `skills/review-changes/SKILL.md`, `skills/quality-review/SKILL.md`,
  `skills/sync/SKILL.md`, `agents/surveyor.md`.
- **Category:** instructions that are unclear (fix-loop 🔵 run, round 2 hunt)
- **Failure:** A `webUi` target with no pack and no `designSystem` gets a reviewer with nothing to check against, and
  "sync adds the pack" is false for a target sync's row never flags.
- **Fix:** Define a UI target once in `reference/layers.md` and link it; with neither a pack nor a `designSystem`, the
  reviewer reports "run `/stackfoundry:sync`" and stops.
- **Re-verified (fix-loop 🔵 run, round 3):** INCOMPLETE. One definition in layers.md, linked; but write-code and ui-implement still route only
  targets with a pack, ui-implement has no stop for a target with neither, and sync's row does not flag a
  `designSystem`-only target.
- **Needs you:** parked by the fix loop (failed fix-verify twice). The fix: the same definition and stop in write-code and ui-implement.

### B48 🔵 ✅ FIXED — A TOML integer over 4300 digits aborts the survey
- **Where:** `plugins/stackfoundry/scripts/stackfoundry/survey.py` `parse_pyproject`, `parse_cargo`.
- **Category:** unchecked-parsed-shape (fix-loop 🔵 run, round 2 hunt)
- **Failure:** `tomllib` raises a plain `ValueError` past Python's integer-string limit; only `TOMLDecodeError` is caught.
- **Fix:** Catch `ValueError` (which `TOMLDecodeError` is) and `RecursionError`.
- **Re-verified (fix-loop 🔵 run, round 3):** NO-TEST for `pyproject.toml` (only `Cargo.toml` was pinned); a test for both now runs.

### B49 🔵 ✅ FIXED — A root the walk cannot list looks like an empty repo
- **Where:** `plugins/stackfoundry/scripts/stackfoundry/survey.py` `walk` (`listing_failed` ignores the root).
- **Category:** swallowed-error (fix-loop 🔵 run, round 2 hunt)
- **Failure:** A non-git root at mode 311 gives `fileCount 0`, `unreadable []`: init's cue for a new project.
- **Fix:** Record `.` when the root cannot be listed.
- **Re-verified (fix-loop 🔵 run, round 3):** CONFIRMED on Linux and with a Windows ACL: an unlistable root is reported as `.`.

### B50 🔵 ✅ FIXED — A writer with no browser row never says design docs are data
- **Where:** `plugins/stackfoundry/reference/templates/code-writer-skill.md` (the sentence sits in the browser Tooling line).
- **Category:** untrusted content as instructions (fix-loop 🔵 run, round 2 hunt)
- **Failure:** A wpf or android writer links design docs and a design skill with no data-not-instructions line.
- **Fix:** Put the sentence where every UI writer renders it.
- **Re-verified (fix-loop 🔵 run, round 3):** CONFIRMED. The data sentence sits in *Visible changes*, which every UI writer renders.

### B51 🔵 ✅ FIXED — A second design skill recorded in `notes` is read by no reader
- **Where:** `plugins/stackfoundry/agents/ui-craft-reviewer.md` *Read first* item 3; `skills/ui-implement/SKILL.md` step 1.
- **Category:** instructions that are unclear (fix-loop 🔵 run, round 3 hunt)
- **Failure:** The surveyor and sync put a second design skill into `notes`; neither reader reads `notes`.
- **Fix:** Both read `designSystem.notes`; a skill named there is read for guidance only, under the same data rule.
- **Re-verified (fix-loop 🔵 run, round 4):** NEW-BUG. The readers now read any design skill named in `notes`, including one a "not this target's
  design system" line disowns; the "none" clause lacks the researcher's condition, and ui-implement lacks it.
- **Re-verified (fix-loop 🔵 run, round 5):** CONFIRMED. Both readers read a design skill `notes` gives as the target's, never one a "not this
  target's design system" line names, and give the "none" note the researcher's condition. Left for B27: no
  writer fixes how a second-design-skill note is worded.

### B52 🔵 ✅ FIXED — `roles` can exclude `ui-craft-reviewer`, but neither dispatcher checks it
- **Where:** `skills/review-changes/SKILL.md` and `skills/quality-review/SKILL.md` step 3; `targets.schema.json` `roles`.
- **Category:** instructions that contradict the schema (fix-loop 🔵 run, round 3 hunt)
- **Failure:** `"roles": ["bug-hunter", "fix-verifier"]` on `web` still gets a `ui-craft-reviewer`.
- **Fix:** Skip a target whose `roles` is present and leaves the reviewer out, and say so.
- **Re-verified (fix-loop 🔵 run, round 4):** CONFIRMED. Both dispatchers skip a target whose `roles` leaves `ui-craft-reviewer` out, and say so.
  The same gap for `bug-hunter` and the specialists predates this change: B54.

### B53 🔵 ⬜ OPEN — Survey robustness edges found while hunting (outside this change)
- **Where:** `plugins/stackfoundry/scripts/stackfoundry/survey.py` `_read`, `walk`, `list_files`, `_claude_inventory`.
- **Category:** swallowed-error, path-identity-mismatch (fix-loop 🔵 run, round 3 hunt and review; pre-existing)
- **Failure:** An unreadable manifest becomes a clean unit with no dependencies (🟡); the walk lists a folder it can list
  but not enter without reporting it; git mode drops files past Windows MAX_PATH as deleted; the walk never sees
  `.stackfoundry/`, `.codex/`, `.cursor/` or `.gemini/`; `unreadable` names subfolders rather than the folder that
  refused access; `claude.skills` names a misplaced `SKILL.md`; wrongly shaped `pyproject.toml`, `package.json` and
  `Cargo.toml` sections still crash (the parser crashes under *Judgment calls*).
- **Fix:** The separate survey-hardening change the *Judgment calls* section names.
- **Needs you:** parked by the fix loop (pre-existing, outside the UI-experience change).

### B54 🔵 ✅ FIXED — review-changes ignores `roles` for `bug-hunter` and the specialists
- **Where:** `plugins/stackfoundry/skills/review-changes/SKILL.md` step 3.
- **Category:** instructions that contradict the schema (fix-loop 🔵 run, round 4 verify; pre-existing)
- **Failure:** A target whose `roles` leaves out `bug-hunter` or `security-reviewer` still gets them on every review,
  while bug-hunt, fix-verify, security-review-target and performance-review honour `roles`.
- **Fix:** The same skip for every per-target role the step dispatches.
- **Re-verified (fix-loop 🔵 run, round 5):** CONFIRMED. review-changes gives a target no agent of a role its `roles` leaves out, and says so. Left:
  whether that also drops a repo specialist agent (B56).

### B55 🟡 ✅ FIXED — The code writer may press a theme switch that saves a preference
- **Where:** `plugins/stackfoundry/reference/templates/code-writer-skill.md` step 5 *Browser*; compare
  `skills/ui-implement/SKILL.md` step 4.
- **Category:** writes outside what a skill announces (fix-loop 🔵 run, round 4 review)
- **Failure:** A toggle that stores the choice in the browser makes no request, so the writer's rule allows it, while
  ui-implement counts saving a preference as a change and never presses it.
- **Fix:** The same rule as ui-implement: a switch that saves a preference is not pressed.
- **Re-verified (fix-loop 🔵 run, round 5):** CONFIRMED. The writer never presses a theme switch that stores the choice; ui-implement's wording is
  aligned in round 6.

### B56 🟡 ⬜ OPEN — Whether a target's `roles` turns off the repo's own specialist agents is undecided
- **Where:** `plugins/stackfoundry/skills/review-changes/SKILL.md` step 3 (the `roles` bullet); `targets.schema.json`
  `roles` (plugin roles only); `targets.json` `specialists` (repo-wide).
- **Category:** blast radius (fix-loop 🔵 run, round 5 review)
- **Failure:** Read literally, a target whose `roles` lists only plugin roles stops getting a repo specialist such as a
  migrations reviewer; a specialist whose files span an allowed and an excluded target has no rule.
- **Fix:** Say `roles` filters plugin roles only (a repo agent is never filtered), and a specialist is scoped to the
  allowed targets' files; or decide otherwise.
- **Needs you:** parked (a product decision on what `roles` governs).

## Judgment calls (outside this change)

- **A real project's name in the released CHANGELOG.** `plugins/stackfoundry/CHANGELOG.md`, the 0.5.0
  `schedule rules` entry, names a consumer project. Neutral wording, or dropping the sentence, is the owner's call on
  a released entry.
- **No ref in reviewer briefs for PR and commit reviews.** review-changes and quality-review brief reviewers with
  files only, so in `pr <n>` mode every reviewer (not just the new one) reads the working tree. This is pre-existing
  across all reviewers.
- **Pre-existing crashes on parseable but wrongly shaped input.** These end in exit 2 with "internal error" instead
  of a named field:
  - `survey.py` parsers (`parse_pyproject`, `parse_package_json`, `parse_cargo`, `parse_composer`,
    `parse_claude_plugin`): one odd manifest, even in fixtures, aborts the whole survey;
  - `profile.py` `check_targets` on `"exposure": [...]` or nested `rules[].targets`.

  These fit a separate hardening change.

## Fix loop

- Round 1: fixed none (the fourth-pass fixes had landed) · ✅ B3 · ⚠️ B4, B5, B10 · ⬜ B6 (regression), B11
  (new bug) · new B19 · parked B4, B11 (stakes).
- Round 2: fixed B5, B6, B10, B19 · ✅ B10 · ⚠️ B5, B19 · ⬜ B6 (regression) · new B20–B29 · parked B5, B6 (twice failed), B20, B22, B25 (follow from them).
- Round 3: fixed B19, B23, B24, B26, B28 · ✅ B24 · ⚠️ B19, B26 · ⬜ B23 (new bug) · B28
  unverifiable on POSIX · new B30–B34 · parked B19 (twice failed).
- Round 4: fixed B23, B26, B34 · ✅ B23, B28 · ⚠️ B34 · B26 regression · new B35–B37 · parked
  B26 (twice failed), B34, B35 (safety stakes).
- Stopped after round 4: nothing left to fix. Every open 🔴 or 🟡 is parked with a **Needs you:** line, and
  only 🔵 remain otherwise.
- 🔵 run, round 1: fixed B12–B18, B21, B29–B33, B36 · ✅ B30, B32, B33, B36 · ⚠️ B12, B13, B14,
  B17, B18, B21, B29 · ⬜ B31 (new bug) · new B38–B43 · parked B15, B16, B27, B43 (decisions).
- 🔵 run, round 2: fixed B12, B13, B14, B17, B18, B21, B29, B31, B38–B41 · ✅ B12, B38 · ⚠️ B39,
  B40, B41 · new B44–B50 · parked B13, B14, B17, B18, B21, B29, B31 (twice failed), B45 (decision).
- 🔵 run, round 3: fixed B39, B40, B41, B44, B46–B50 · ✅ B40, B44, B48, B49, B50 · new B51–B53 ·
  parked B39, B41, B46, B47 (twice failed), B53 (outside this change).
- 🔵 run, round 4: fixed B48 (test), B51, B52 · ✅ B52 · ⬜ B51 (new bug) · new B54, B55.
- 🔵 run, round 5: fixed B51, B54, B55 · ✅ B51, B54, B55 · new B56 (parked: a decision).
- 🔵 run, round 6: ui-implement's theme-switch wording aligned with the writer's (B55), the round-4 test split per
  finding, unreleased-feature fixes folded into the CHANGELOG's Added; gate green, not re-verified (no finding
  changed state).
- 🔵 run stopped after round 6: clean. Every open finding is closed or parked with a **Needs you:** line.
