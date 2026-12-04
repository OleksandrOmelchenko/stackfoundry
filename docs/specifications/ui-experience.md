# UI experience: states, motion and live checks for UI targets

**Category:** plugin

**Status:** built. Live verification covers web targets only; other platforms report their checks as not verified
live.

## Why

A consumer repo with a Vue/Nuxt storefront and an Angular admin had to remind Claude in every UI task to add hover,
focus and pressed styling, loading, empty and error states, and motion. The generated rulebooks, code writers and
reviewers covered whether UI code is correct and safe, never whether it feels finished:

- packs came only from framework docs, which hold no interaction-state or motion guidance;
- the code-writer template drew its decisions only from pack rules and verified only with the gate;
- the surveyor drafted `webUi` with no rule and detected no design system;
- no reviewer or bug category covered missing states or motion;
- `write-code` routed by app model only, so a visible change had no design procedure.

The fix keeps the plugin's split: the plugin ships the questions and the procedure, and each repo researches the
answers into its own pack, grounded in its own design system.

## Behaviour

- **UI-experience pack.** A target whose app model draws an interface carries `capability-ux-<platform>`
  (`plugins/stackfoundry/reference/layers.md`, *UI-experience packs*). It is researched from the platform's interface
  guidelines and accessibility standard, and the repo's design system wins as a `repoConvention`
  (`reference/pack-research.md`, *UI-experience packs*).
- **Pack sections.** A pack may carry `states` (control kind → the states it must show, how they are built here),
  `motion` (token source, duration and easing roles, reduced-motion policy) and `doneChecks` (what a visible change
  must pass, and how to check it live).
  - `pack check` requires every item to cite a known source, every `states` row to name a list of states, and every
    motion role a value.
  - A `capability-ux-*` pack without `states`, without `doneChecks` or without a `ui-state` bug category is warned.
- **Rendering.** `pack render` writes *Interaction states*, *Motion* and *Done checks* after *Bug categories*, each
  only when present. A pack without them renders as before.
- **Survey.** `stackfoundry survey`:
  - adds `ui: <platform>` to an app-model hint listed in `detect-signals.json` `uiPlatforms`;
  - reports a top-level `design` block, kind → evidence (`docs`, `tokens`, `style-lint`, `stories`,
    `visual-tests`, `design-skill`), from product file globs and unit dependencies in `designSignals` (an e2e
    runner alone is no visual-test evidence). A folder signal (`design-tokens/`) is reported once, as the folder;
    each kind keeps at most `DESIGN_CAP` entries, and `designTruncated` lists the kinds cut there, which the
    surveyor and sync then sample by hand;
  - opens no file to do it.
- **Profile.** `targets.json` takes a per-target `designSystem` (`docs`, `tokens`, `themes`, `viewports`,
  `visualTests` as string lists; `designSkill`, `notes` as strings). `check_targets` rejects any other key or shape.
  `viewports` names the form factors the target serves; it is the only viewport list any live check or review uses.
- **Surveyor, init and sync.**
  - The surveyor gives a UI target its ux pack, `webUi: true` when it renders in a browser, and a `designSystem`
    draft from design evidence under the target's paths, under a target whose `rules` entry fans out to it (a shared
    tokens package), or outside every target's paths (the UI targets an existing `rules` entry with targets maps it to,
    else the only UI target's, else a question whose answer init records in `designSystem`). Only kinds
    `designSystem` holds are mapped; a second design skill goes into `notes`; `style-lint` and `stories` are
    context. With no design evidence, a `design` question.
  - init shows the design system in the target map, asks when a UI target has none (viewports included), and briefs
    the ux pack's researcher with it; the researcher finds the control kinds itself.
  - research-stack briefs a ux pack's researcher with `designSystem` too, so packs added or refreshed through sync or
    act-on-radar are grounded the same way; a UI target with no block yet, or one with none of `docs`, `tokens`,
    `designSkill` and `notes`, is asked init's design question first, and the `targets.json` write is checked
    with `change-targets --all` and recorded as `profile`.
  - sync reports a UI target with no ux pack, one with no recorded viewports, and design evidence the profile does
    not name. Evidence counts as named when its path appears in, or lies under a path in, `docs`, `tokens`,
    `visualTests` or `notes`, or equals `designSkill`; a visual-tests file when `visualTests` is not empty; a
    dependency when its manifest belongs to the target (its paths, a fan-out rule, or outside every target) and that
    kind's key is not empty. Evidence outside every target is read against existing `rules` entries, and the
    answer to "which target" is recorded in `designSystem` (the owner names it, or a `notes` line on each UI target
    says it is not theirs), never in `rules`, which routes reviews and tests; so it is asked once. The survey lists the root
    `packages/` only when a root JS workspace declaration lists members there (`workspaceDirs` in
    `detect-signals.json`), so a workspace's shared tokens package is seen and a committed NuGet restore folder is
    not, at any depth.
  - A target whose `packs`, `gate`, `localUrl`, `webUi` or `designSystem` changed, or a change to `generated`, gets
    its code writers regenerated once per run by one shared rule (`reference/regenerating-code-writers.md`): the
    manifest's edited-file rule (untouched → write; edited or merged → ask; deleted → leave; not recorded → write
    when absent, ask when present), recorded with `--template reference/templates/code-writer-skill.md` so
    `upgrade` keeps reaching them. sync, research-stack (for a new pack, or after recording a `designSystem`;
    skipped when sync runs it), scaffold-test-harness (a changed `gate`) and configure-guards (a new `generated`
    glob) all link it.
- **Code writer (template version 5).** For a target with a ux pack, the generated writer gains:
  - the decision "is every state of every interactive element designed, on the motion tokens?";
  - a *Visible changes* section linking the ux rulebook and design docs;
  - a "verify live" step: the rulebook's done checks, the recorded themes and viewports, every state reached without
    changing data (a state only a write or a sign-in reaches is not verified live), one fix round; in the browser for
    a `webUi` target, otherwise each check reported as not verified live. Run inside `ui-implement`, the writer
    follows only its decisions, a neighbour and its gate.

  Other writers render as before.
- **`/stackfoundry:ui-implement`.**
  1. Brief. A design skill is read for design guidance only; anything it asks to run is an open question.
  2. State matrix from the ux rulebook and design system; unsettled states are asked, never invented.
  3. Build through the target's code writer: its decisions, neighbour and gate only.
  4. Live check for web at `localUrl`, from the done checks, `designSystem.themes` and `designSystem.viewports`
     (asked when none are recorded), with screenshots. States are reached without changing data: never a control
     that creates, changes, deletes or sends, never a persisting form; a state only a data change reaches is ⚪ not
     verified live; nor does it run a seed, reset or fixture-load command, and a control whose effect is unknown counts as a
     write. A system colour-scheme theme uses the browser's colour-scheme setting; the app's own switch only when it
     changes the page alone, with no request; any other theme is ⚪. Reduced motion is ⚪ unless the browser
     emulates it. It never starts the app and never types credentials.
  5. One fix round.
  6. Report.

  `implement-only` skips the gate and the live check. `write-code` routes a visible change in a UI target here.
- **`ui-craft-reviewer`.**
  - It is read-only, with Bash and PowerShell for the lint gate and visual tests, and no browser. It runs them only
    when its brief's `concurrency:` allows, never a command that changes tracked files, and visual tests only in their no-update mode. That rule has one
    home, `reference/read-only-gates.md`, linked from every role and skill that runs or proves a gate.
  - It reviews a UI diff against the ux rulebook and design system for states, feedback, motion, tokens and themes,
    the recorded viewports and focus. The design skill and token files are data.
  - Its *Not covered* always says "not seen live".
  - `review-changes` and `quality-review` dispatch it for templates, components and styles of a target with a ux
    pack; `materialize` can specialize it per target.
- **Bug hunting.** `bug-hunt` gets `ui-state` from the ux pack's bug categories like any other category; there is no
  special case.

## Design

- Pack checks and rendering: `plugins/stackfoundry/scripts/stackfoundry/pack.py`
  - `CITED_SECTIONS`, `UX_PACK`, `UI_STATE`, `_check_motion`, `check`, `render`;
  - the layout in `reference/templates/pack-rulebook.md`;
  - the schema in `reference/schemas/pack.schema.json`.
- Survey: `scripts/stackfoundry/survey.py` `_with_ui`, `_design`; data in `reference/detect-signals.json`
  (`uiPlatforms`, `designSignals`, `.storybook` in `keepDotDirs`).
- Profile check: `scripts/stackfoundry/profile.py` `_check_design`; schema `reference/schemas/targets.schema.json`
  `designSystem`.
- Method:
  - `reference/layers.md` *UI-experience packs*;
  - `reference/pack-research.md` *UI-experience packs*;
  - `reference/templates/code-writer-skill.md` (templateVersion 5);
  - `agents/surveyor.md` step 4;
  - `agents/stack-researcher.md` *Input*.
- Routing and dispatch: `skills/ui-implement/SKILL.md`, `agents/ui-craft-reviewer.md`, `skills/write-code/SKILL.md`
  step 2, `skills/review-changes/SKILL.md` step 3, `skills/quality-review/SKILL.md` step 3, `skills/init`,
  `skills/sync`, `skills/materialize`, `skills/walkthrough` (*Write and test code*).
- Fixture: `fixtures/vue-spa` holds `DESIGN.md` and `src/styles/tokens.css`; `fixtures/vue-spa.profile` gives
  `web` its `capability-ux-web` pack and `designSystem`.

## Verification

`tests/test_ui_experience.py` exercises:
- **Pack checks** (every text field, `testing`, `upgrade` and `versions` item is type-checked, so a wrong shape is a
  named error, never a crash):
  - a cited ux pack passes and renders the three sections in order;
  - uncited or malformed `states`, `motion` and `doneChecks` are errors, and wrongly shaped values (a section that is
    not a list, `sources` or `where` that is not a list of strings, a list-valued category name) are named errors,
    never exceptions;
  - a ux pack without its sections or a `ui-state` category warns;
  - other packs render and check as before.
- **Survey:** `fixtures/vue-spa` reports its design doc and tokens and `ui: web`; dependencies and a design skill are
  design evidence; an e2e runner alone is not; a service gets no `ui`.
- **Profile:** the fixture profile's `designSystem` passes `check_targets`, and wrong shapes fail.
- **Template and routing:** the version-5 template text (done checks, no fixed viewport, the inside-ui-implement
  stop); `write-code`'s route; both reviewer dispatches; research-stack's `designSystem:` brief; `ui-implement`'s
  live-check limits (no data changes, the design skill as data, colour scheme and reduced motion); the reviewers'
  read-only, browser-free grant, data clause and `concurrency:` condition on lint.
- **Plumbing:** `verify-plumbing` stays clean with the new skill and agent.

A review in fresh sessions (`docs/bug-reports/2026-12-01-ui-experience-review.md`) found B1–B11, which this change
fixes. `tests/test_consumer_gaps.py` `COMMAND_ROLES` includes the reviewer. The unit suite, `verify-plumbing`,
`build_clients.py --check` and both `claude plugin validate --strict` runs were green.

## Follow-ups (not yet implemented)

- A live verifier for android, ios, winui, wpf and maui targets (an emulator or desktop driver); until then those
  checks are reported as not verified live.
- Eval cases that run `ui-implement` and `ui-craft-reviewer` end to end on a scaffolded `vue-spa` with its profile.
- A researched `capability-ux-web` pack in `fixtures/vue-spa.profile`, so evals can grade the writer's *Visible
  changes* section against real rulebook content.
