# Fix loop: fix, verify, review and hunt until clean

**Category:** plugin

**Status:** built.

## Why

The bug loop was driven by hand: hunt or review, "fix them", `fix-verify`, "fix another round", `fix-verify`
again. Each pass found fixes that were incomplete and new bugs the fixes themselves brought in, so a person had to
keep saying the next word. `quality-sweep` had a short fix → verify loop, but it never reviewed or hunted what its
fixes changed. The goal is to let the agent fix as much as it safely can without a person between rounds, and to
hand back only what needs a person.

## Behaviour

- **One question round, at the start** (`skills/fix-loop/SKILL.md`, step 1). Each question is skipped when its
  argument is given:
  - rounds (`--rounds <n>|auto`): "Claude decides" stops on convergence, with a ceiling of 10;
  - what to fix (`--fix blocker|confirm|cheap|all`): 🔴 only, 🔴+🟡 (recommended), plus cheap 🔵, or every 🔵;
  - high-stakes findings (`--stakes fix|park`), asked only when a finding's failure is one of its target's `stakes`,
    or a cryptography or concurrency failure. The failure decides, not the target: a target that lists a stake does
    not make every finding in it high-stakes. Parking is the default; a fixed one gets fix-verify's second vote.

  After it, neither the loop nor the skills it runs asks anything until the report. A permission prompt is the one
  pause it cannot avoid, and it says so up front; it never changes a permission setting.
- **Baseline**: with no `--report`, `bug-hunt diff` and `review-changes` over the scope fill one new
  `-loop.md` report.
- **A round**:
  1. Fix every open finding at or above the chosen severity that is not parked, the loop's own regressions first,
     each confirmed against the code (one that does not hold becomes 🚫 WONT-FIX).
  2. Run each touched target's gate under the read-only gate rule. It proves this machine's platform only: a command
     the profile names for another platform runs where available, and the systems left unchecked are named.
  3. `fix-verify --report` flips the markers.
  4. `review-changes --into` runs over **the files that round changed**, with the regions changed in each (an
     uncommitted file's diff holds earlier work too). Its change reviewer and per-category diff hunters are the hunt;
     no separate bug-hunt repeats them. Reviewers get the files and regions, never what the fix was for.
  5. One line goes into the report's *Fix loop* section.
- **Stop rules**, the first that holds:
  1. clean: every open finding at the chosen severity is closed or parked, and the round found none the loop may fix;
  2. the cap;
  3. no progress: nothing closed and nothing new, or the same open set two rounds running;
  4. a red gate two rounds running with no finding to fix for it.
- **Parking**: a finding that needs a decision or a *Who decides* sign-off, a high-stakes finding when the user
  said park, one that failed fix-verify twice, one that needs a control-plane or generated file, credentials, a
  live system or a stopped service, or one a permission denial blocked. It keeps its marker, gets a **Needs you:**
  line, and is never asked about mid-run.
- **Never commits.** The report lists every file the run changed, from `side-effects --label fix-loop`, and what
  is ready to commit.

## Design

- `plugins/stackfoundry/skills/fix-loop/SKILL.md`: the procedure. It is built only from existing skills: bug-hunt,
  review-changes, run-tests and fix-verify, with the write-code routing for fixes.
- `plugins/stackfoundry/scripts/stackfoundry/sideeffects.py` `label`, `_state_file`: `--label` keeps a named state
  file beside the unnamed one. The whole run is `fix-loop`; each round is `fix-loop-round`, whose `end` gives the
  round's delta.
- `skills/bug-hunt/SKILL.md` *Inputs*: `diff --files` (the baseline over a list of paths).
  `skills/review-changes/SKILL.md` *Inputs*: `--into`, and regions named with each path, which go into each brief's
  `scope:`.
- `reference/parallel-runs.md`: the parallel-run rules, linked by quality-sweep and fix-loop.
- `reference/trackers/bug-report.md` (version 2): the optional *Fix loop* section; `tracker check` ignores it.
- `skills/quality-sweep/SKILL.md` step 4 runs `fix-loop --rounds 2 --fix cheap`.

## Verification

`tests/test_fix_loop.py` exercises the following:
- labelled side-effects states: a round's delta apart from the run's, a label apart from the unnamed state, bad and
  unstarted labels exit 2;
- the skill's question round, its step and stop-rule order, every parking case and the no-commit rule;
- the arguments the loop depends on in bug-hunt, review-changes and quality-sweep;
- `tracker check` on a report with a *Fix loop* section.

verify-plumbing, the client build check, both strict plugin validations and the unit suite were green.

The first run on this repo (the UI-experience report, four rounds) closed five findings and stopped clean with the
rest parked. It also showed five gaps in the loop, each closed in the skill and pinned by
`test_what_the_first_run_on_this_repo_taught_it`: stakes applied per target, a per-file delta reviewed with earlier
work, a hunt run twice, permission prompts pausing an unattended run, and a single-platform gate.

## Follow-ups (not yet implemented)

- An eval case (`plugins/stackfoundry/evals/`) that seeds a fixture with a known bug and grades one loop round.
