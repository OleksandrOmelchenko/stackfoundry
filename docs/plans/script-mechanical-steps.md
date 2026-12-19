# Script the remaining mechanical steps

**Category:** cli

## Context

`.claude/rules/authoring.md` (*Script or template first, where it wins*) asks for a script where a step is mechanical,
repeated or error-prone and has one right result. The tracker writer took the biggest case. The steps below are still
described in prose, so each run works them out again and can get them wrong. The outcome: the command returns the
facts, and the skill keeps only the judgment.

## Scope

In order of win:

- **Pack staleness.** `tech-radar` step 1 and two rows of `sync`'s drift table each compare `researchedAt` with the
  refresh window, and the pinned major with the researched one. One read-only command lists each pack as current, aged
  or behind, with the reason.
- **Finished branches.** `cleanup-merged` step 1 classifies every branch and worktree as `removable` or `keep` from git
  and `gh` output by fixed rules, before a deletion. One read-only command returns the table with each reason.
- **Open pull requests.** The `github-prs` report: CI state per PR, stacked PRs, in-memory conflict probes and the
  landing-order simulation. The order and the merge method stay the model's recommendation.
- **Flaky classification.** `flaky-watch` step 4 sorts each test into flaky, consistently failing or errored from its
  results over the runs. The suspected category stays a judgment.

## Design notes

- Pack staleness shares its `pinnedIn` parsing with the pin-drift check in
  [`instruction-conflict-check.md`](instruction-conflict-check.md): build one parser.
- The helper makes no network call. `gh` does, so the two git reports take its JSON as a file or on stdin, and the
  skill runs `gh`.
- Anything the rules cannot prove is reported as unknown, never as removable: these tables decide deletions.
- Test results reach `flaky-watch` as `test-runner` summaries, not a machine format. Settle the input shape first; if
  each runner needs its own parser, leave this one in prose.

## Affected areas

- `cli`: `plugins/stackfoundry/scripts/stackfoundry/` (new modules, `cli.py`, `gitutil.py`) and `tests/`.
- `plugin`: `skills/tech-radar`, `skills/sync`, `skills/cleanup-merged`, `skills/github-prs`, `skills/flaky-watch`.

## Verification

- Unit tests per command on a `TempRepo`: squash-landed, locally merged, never pushed and dirty-worktree branches; a
  pack aged, behind and current; two conflicting PR heads.
- Each read-only command writes nothing.
- The `cli` and `plugin` gates pass.

## Out of scope

- Deciding what to delete, merge, refresh or fix, and any change to those skills' confirmations.
