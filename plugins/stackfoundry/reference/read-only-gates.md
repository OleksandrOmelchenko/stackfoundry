# Running a gate without changing the tree

A role or skill that runs a target's `gate` commands (build, lint, type-check, tests, visual tests) while it reads,
reviews or verifies code, and a skill that proves a gate for the profile, runs them **without changing tracked
files**. The one home of this rule: roles and skills link here instead of copying it.

## What may not run

- A fix or write flag, in any spelling: long, short, or folded into a group of short flags.
- A linter or formatter that writes by default, unless it is given its check-only or no-fix mode.
- A hook runner or task runner that writes (applies fixes, stages, formats).
- A package manager's pre- and post-script hooks, and any script a command calls at any depth, when one of them
  does any of the above.
- A visual or snapshot test outside its explicit no-update mode: a runner that writes a missing baseline on a plain
  run writes into the tree. Nor one that starts the app or builds a story catalogue.

A build writes only its build output.

## How

1. **Allowed at all?** A dispatched role runs a gate only when its brief's `concurrency:` line allows it; otherwise
   it relies on the `gate:` result the orchestrator passed.
2. **Read first.** Read each command, the script it names and what that calls, before running it. A command you
   cannot show to be write-free is skipped, never run to see, and listed under *Not covered* with the reason.
3. **Check after.** Compare `git status --porcelain` before and after. A change outside the build output is
   reported as a finding (the gate writes) and left for the user: never reverted, staged or committed.

## The profile

A `gate.lint` is recorded in its check-only form (`reference/schemas/targets.schema.json`), because every review
and verification runs it. The surveyor drafts it that way; init and sync confirm it before they prove a gate, a
gate the team's own profile already had included. A command that would write gets its no-fix or check form, agreed
with the user, or is recorded failed with that reason. It is never proven by running it as it is.
