---
name: sync
description: Re-survey the repo and update the stackfoundry profile — new or removed projects, frameworks and tools, pinned majors that moved, new generated folders. Shows one diff, asks once, applies. Use for "resync stackfoundry" or "I added a project".
argument-hint: "[--targets a,b]"
---

# Sync

> **Portable form.** `stackfoundry <subcommand>` here means
> `sh "${CLAUDE_PLUGIN_ROOT}/scripts/stackfoundry.sh" <subcommand>` (Windows without `sh`:
> `pwsh -NoProfile -File "${CLAUDE_PLUGIN_ROOT}/scripts/stackfoundry.ps1" <subcommand>`).
> If `${CLAUDE_PLUGIN_ROOT}` is not filled in, it is the folder two levels above this skill's folder; give it to
> every agent you dispatch as `pluginRoot:` in the brief.
> Tool names are Claude Code's; in another assistant use its equivalent
> (`${CLAUDE_PLUGIN_ROOT}/reference/clients.md`).
> **Repo extensions.** Before step 1, Read `.stackfoundry/extensions/skills/<this skill's name>.md` in the repo
> if it exists. `mode: replace`: follow its body instead of this file (unless you already are). Otherwise apply
> its sections at the headings they name, and its `## Target:` sections only for that target.
> Its `## Rules` win where they conflict with this file, never over the fixed contract
> (`${CLAUDE_PLUGIN_ROOT}/reference/extensions.md`). Your report names every extension you applied.

Keeps `.stackfoundry/` true as the repo changes. `init` builds the profile once; this skill finds where it
drifted and proposes the smallest change that fixes it. Plugin template changes are `/stackfoundry:upgrade`'s job.

## 1. Compare

Run `stackfoundry survey` (`--pretty` is not needed) and compare with `targets.json`, `ecosystems.json`,
`guards.json` and the packs:

| Drift | Evidence | Proposed change |
|---|---|---|
| A unit no target's `paths` covers | survey unit outside every target | a new target, or add its paths to an existing one (ask which) |
| A target's paths match nothing | glob with no files | remove the target or fix its paths |
| A hint for a pack no target lists | a dependency or config-file hint | add the pack to the target and research it |
| A pack no target uses any more | no file or dependency left | drop it from `packs` and regenerate the code writers of that target; keep its files until the user deletes them |
| A UI target with no UI-experience pack | an app-model hint carrying `ui: <platform>` (never a test project's), or a target with `webUi`, whose `packs` has no `capability-ux-*` (a UI target: `${CLAUDE_PLUGIN_ROOT}/reference/layers.md`, *UI-experience packs*); for a target whose app model is not in `uiPlatforms` but whose code serves pages or screens (server-rendered templates), ask whether it is one | add `capability-ux-<platform>` and research it (`${CLAUDE_PLUGIN_ROOT}/reference/layers.md`, *UI-experience packs*); with no `designSystem` block yet, ask init's design question first (docs, tokens, themes, viewports, a design skill, or "none: follow the platform guidelines" into `notes`); then regenerate the code writers of that target |
| Design evidence the profile does not name | survey `design` evidence of a kind `designSystem` holds (`docs`, `tokens`, `design-skill`; `visual-tests` once it is a `tests` entry) that belongs to a UI target and is not yet named. It belongs to the target when it is under the target's paths, under a target whose `rules` entry fans out to it (a shared tokens package), or outside every target's paths: then the UI targets an existing `rules` entry with targets maps it to (`stackfoundry change-targets --files <path>`; read, never written for this), else the only UI target's, else ask which, once. The answer goes into `designSystem`, never into `rules`, which routes reviews and tests: the owner names the path, and when no UI target owns it each UI target gets a `notes` line "`<path>`: not this target's design system". It is named, for every UI target, once any UI target names it; otherwise when: a path appears in, or lies under a path in, `docs`, `tokens`, `visualTests` or `notes`, or equals `designSkill`; a folder, when it or a folder above it is named under its own kind's key (a file of another kind inside it names nothing, and a file the profile does not name under a named folder is proposed like any other); a visual-tests file, when `visualTests` is not empty; a dependency, when its manifest belongs to the target by the same three cases and that kind's key (`tokens`, `visualTests`) is not empty. `style-lint` and `stories` are context, never a row. A kind in the survey's `designTruncated` was cut, so sample its files by hand (its `designSignals.files` globs in `${CLAUDE_PLUGIN_ROOT}/reference/detect-signals.json`, skipping the survey's `fixtureRoots` and the folders it skips, `skipDirs` and the dot-folders outside `keepDotDirs` in that file; dependency evidence is never cut) before calling it clean, and a folder in the survey's `unreadable` is named in the report (in a git work tree an empty `unreadable` proves nothing: a folder git itself could not open is not listed) | add each to `designSystem` (a second design skill goes into `notes`), then refresh its ux pack and regenerate the code writers of that target |
| A UI target with no recorded viewports | a target with a `capability-ux-*` pack whose `designSystem` has no `viewports` | ask which form factors it serves (phone, tablet, desktop) and record them; with none of `docs`, `tokens`, `designSkill` and `notes` either, ask init's whole design question; then regenerate its code writers |
| A pinned major moved past the researched one | manifest vs `pack.json` `versions` | `/stackfoundry:research-stack <pack> --refresh` |
| A pack older than the refresh window | `researchedAt` vs `stackfoundry config researchRefreshDays` | refresh |
| A new generated folder | survey `generatedDirs` not in `generated` / `guards.json` | add the glob and its regenerate hint; then regenerate the code writers (they list the generated globs) |
| A `guards.json` the hook cannot read (its rules are silently off) | `stackfoundry guard --check` reports a problem | fix the file; `/stackfoundry:configure-guards` when a rule is unclear |
| A file no target or rule maps, or one a no-target rule hides | `stackfoundry change-targets --all`: **Unmapped**, **Shadowed** | a rule, a target path, or an anchored glob (`/*.md`) |
| A gate command whose script or project vanished | the command's target file is gone | fix it in `targets.json` (a new `gate.lint` in its check-only form, `${CLAUDE_PLUGIN_ROOT}/reference/read-only-gates.md`), or `stackfoundry gate record <target> --command "<command>" --status unproven`; then regenerate the target's code writers (they list its gate) |
| A new manifest or lock file | survey manifests vs `ecosystems.json` pins | add it to an ecosystem |
| A CI or automation file that pins versions no ecosystem lists | survey `infrastructure` (`ci`, `dependency-automation`) files holding a pin (`uses: …@`, a versioned install) vs every `ecosystems.json` `pins[].file` | add the file to the ecosystem that owns that pin (ask which), so a bump moves every copy |
| An assistant in use that `config.json` does not list, or one listed that is gone | survey `assistants.detected` vs `stackfoundry config clients` | add or drop it in `clients`, then write or remove its files (below) |
| A shared rulebook behind its additions or the profile | `stackfoundry manifest diff`: "re-render … (its additions changed)" or "re-render … (the profile changed)" | `stackfoundry render-rulebook <name> --write`, then its copies with `render-rule` |
| An assistant's copy missing or differing from its source | `stackfoundry outputs --check` (it expects no pack rulebook copy when `packRulebooks` is `index`, and accepts a materialized agent kept only in an assistant's agents folder that the manifest records as materialized); `stackfoundry render-rule <canonical> --client <assistant>` vs the copy | re-render it (an edited copy: ask first); a "not recorded" agent: `stackfoundry manifest record <file> --kind materialized` |
| The product grew past its profile | a new unit or dependency that names a business capability `product.json` does not reflect (payments, a mobile app, a new market's locale or currency), or no `product.json` at all | propose the edit to `product.json` (or a draft, as the surveyor writes it); a changed `category`, `audiences` or `markets` makes the domain brief stale for `/stackfoundry:whats-next` |

Confirm each candidate against the code before proposing it: a hint is evidence, not a decision.

## 2. Ask once

Present the drift table and ask with `AskUserQuestion` (a multi-select of the changes, plus a question for each
ambiguous app model or new target's exposure and stakes). The design rows' own questions go in the same round: which
UI target owns a piece of design evidence, init's design question, a UI target's viewports. Show the `designSystem`
edits they produce beside the change they belong to, so the one confirmation covers what gets written: each option
of a design question names the edit it makes. `AskUserQuestion` takes up to four questions per call: the most
consequential first, then further calls of the same round, at most three; nothing is written before the last is
answered, and a question left over goes in the report as not asked.

## 3. Apply

- Profile JSON: edit in place (show the diff). Target profiles: their prose in place; when a target's `packs`,
  `gate`, `tests` or `localUrl` changed, `stackfoundry render-target <target> --diff`, then `--write` (the Stack and
  Gate sections are never edited by hand).
- New and refreshed packs: `/stackfoundry:research-stack` for each, dispatched together when there are several, at
  most 20 per message (`${CLAUDE_PLUGIN_ROOT}/reference/parallel-runs.md`),
  each told that sync regenerates the code writers (it skips its own writer step).
- **Code writers, after the packs are written.** A target whose `packs`, `gate`, `localUrl`, `webUi` or
  `designSystem` changed in this run, or a change to `generated` (its regenerate hints), feeds the code-writer skills
  (the template's Read-first rows, gate commands, *Non-negotiables* and *Visible changes* part). Regenerate the
  writers of those targets once, after the last new or refreshed pack of this run is written, by
  `${CLAUDE_PLUGIN_ROOT}/reference/regenerating-code-writers.md`.
- New targets: their target profile and gate, as `/stackfoundry:init` steps 4–5 do for one target (prove the gate
  once, with permission, never as a command that changes tracked files: `${CLAUDE_PLUGIN_ROOT}/reference/read-only-gates.md`).
- A changed `clients` list: for each assistant added, write what `stackfoundry outputs` lists for it (rulebook
  copies with `render-rule --write`, which `outputs --check` then lists as missing no more, its instruction-file block with `render-block --write` after showing `render-block --diff` (it also writes or
  removes `.stackfoundry/rulebooks.md`), code-writer skills,
  materialized agents with `render-agent --write`, which refuses an agent setting a host-privileged key: show it and
  ask); for one removed, list its generated files (`stackfoundry manifest list`) and ask before deleting any.
- `stackfoundry manifest record <file> --template <the template it was rendered from>` (`research` for a pack and
  its rulebook, `profile` for profile JSON) for every generated file written; one merged by hand into the team's
  file gets `--kind merged`. A record without `--template` loses the link that lets `upgrade` reach the file.
- `stackfoundry size-check`: every generated file against the assistants' size limits; an error (a hard limit)
  is fixed before reporting, and each warning goes in the report.
- `stackfoundry schedule rules --rewrite` when packs, ecosystems or suites changed: the scheduled runs' allow
  rules follow them (only the rules stackfoundry wrote change).

## 4. Report

What changed, what was declined, gates proven, packs still stale. Do not commit.

## Tooling
- `Bash` for `stackfoundry survey|config|outputs|render-rule|render-agent|render-block|render-target|gate|schedule|manifest|size-check|change-targets` and gates; `Read`/`Edit`/`Write` for the profile.
- `Agent` with `subagent_type: "stackfoundry:surveyor"` when the drift is large enough to need a fresh target map.
- `Skill` → `stackfoundry:research-stack` per pack; `AskUserQuestion` once.
