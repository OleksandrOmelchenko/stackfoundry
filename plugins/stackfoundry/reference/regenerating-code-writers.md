# Regenerating the code writers

A code-writer skill is rendered from `reference/templates/code-writer-skill.md`, one per app model of a target, with
one copy per assistant that `stackfoundry outputs` lists. It is rendered from the target's profile, so a change to
any of these inputs makes it stale:

| Input in `targets.json` | What the writer takes from it |
|---|---|
| `packs` | its *Read first* rows; a `capability-ux-*` pack turns on its *Visible changes* part |
| `gate` | the gate commands it verifies with |
| `generated` | the regenerate hints in its *Non-negotiables* |
| `localUrl`, `webUi`, `designSystem` | its *Visible changes* part |

The one home of this rule: every skill that changes one of these inputs links here.

## When

A skill that changes an input of a target regenerates the writer of each app model in that target, **once**, after
its last change in the run. When it runs another skill that would also regenerate them (sync running research-stack
for several packs), it tells that skill to leave the writers alone and regenerates them itself afterwards. A writer
the user chose to keep, or merged by hand, is not asked about again in the same run.

## How, per copy

Check `stackfoundry manifest diff --json` first:

| State of the copy | Action |
|---|---|
| untouched since it was recorded | write the render |
| edited by the team, or recorded `merged` | show the diff and ask: take new · keep mine · merge by hand |
| deleted | leave it deleted |
| not recorded, and no file there (a new app model, a newly added assistant) | write it |
| not recorded, and a file is there | ask: it is the team's own file |

## Record

`stackfoundry manifest record <each copy written, kept or merged> --template reference/templates/code-writer-skill.md`,
adding `--kind merged` for a copy kept or merged by hand. A record without `--template` loses the link to the
template, and `/stackfoundry:upgrade` can no longer tell that the copy is behind a newer template.
