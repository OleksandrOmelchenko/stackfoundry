# Tracker writer: ids, markers, banner, index row

**Category:** cli

**Status:** built.

## Why

Bug reports, threat models and test designs are trackers: markers on the items, an **Open** banner and a README row
derived from them. `stackfoundry tracker` only checked them, so about ten skills each described the derivation in
prose and corrected it until the check passed. The result has one right answer, so it is a script's job
(`.claude/rules/authoring.md`, *Script or template first, where it wins*).

## Behaviour

- **`tracker next-id --prefix <P> <files, folders or globs…>`** (read-only) prints the id after the highest one used
  with that prefix.
  - Headings (a malformed finding's too), test-design rows and banners count, and so does each part of a joined id
    (`B7/B12`). Ids in prose do not.
  - `PAY` finds `PAY-3` and answers `PAY-4`. A glob may match nothing, which gives `<P>1`; a missing plain path is an
    error. An index README holds example ids and never counts.
- **`tracker mark <file> <id> <status>`** sets one marker, then does what `sync` does.
  - Findings: `open`, `partial`, `fixed`, `wont-fix`. Test-design rows: `todo`, `written`, `sound`, `flagged`,
    `question`, `quarantined`, `dropped`.
  - `--note` is the text after a row's marker. `written`, `flagged`, `quarantined` and `dropped` are refused without
    it; a `|` or a line break in it is refused. Going from written to sound keeps the test's name; any other change
    without a note clears the old text. A finding takes no note: its reason goes in its body.
- **`tracker sync <file>`** rebuilds the banner and the index row from the items.
  - Ids are in numeric order, findings grouped 🔴 · 🟡 · 🔵, or `none`. The **Questions** part is kept as written. A
    hand-wrapped banner's leftover line of ids is removed; a missing banner goes under the title.
  - The row is the one in the README.md beside the file that links to it. Its Open cell is replaced (a design's also
    lists the open questions). A finding tracker's State becomes `closed` when nothing is open and `open` when a
    closed one reopens; any other word is left. A missing row is reported, never added.
- **Without `--write`** both show the changed lines and write nothing.
- **Exit codes:** 0 done; 1 when `tracker check` still finds a problem afterwards; 2 refused with both files
  untouched (not a tracker, an index, an unknown or duplicate id, a status of the other kind).
- **Who may flip a marker** is the skills' rule, not the command's: bug-report markers belong to `fix-verify`.

## Design

- `plugins/stackfoundry/scripts/stackfoundry/tracker.py`: `next_id`, `mark_text`, `sync_text`, `open_list`,
  `index_text` work on text; `_update` works out both files before it writes either, through `fsutil.atomic_write`,
  keeping each file's line endings.
- `plugins/stackfoundry/scripts/stackfoundry/cli.py` `build`: one sub-parser per action.

## Verification

- `tests/test_tracker_write.py` covers the behaviours above and that each skill names the commands it needs.
- On this repo's own bug reports, `sync` reproduced every banner unchanged.
- The `cli` and `plugin` gates were green.

## Follow-ups (not yet implemented)

- None.
