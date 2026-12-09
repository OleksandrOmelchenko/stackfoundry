# Bug reports

Findings from `/stackfoundry:bug-hunt`, `/stackfoundry:review-changes`, `/stackfoundry:quality-sweep`,
`/stackfoundry:fix-tests` (product defects) and `/stackfoundry:debug`. Each report is a dated snapshot whose
findings are a **tracker**: the marker on each finding is kept current by the skill that fixes or verifies it.

## Naming

`YYYY-MM-DD-<target or slug>-<mode>.md`, e.g. `2026-01-15-api-deep-sweep.md`, `2026-01-16-checkout-diff.md`.

## A finding

```markdown
### B3 🟡 ⬜ OPEN — <short title>
- **Where:** `path/to/file.ext:123` (the anchor of the moment; a symbol name too)
- **Category:** <the pack's bug category>
- **Failure:** <the concrete input, state or sequence and the wrong outcome>
- **Fix:** <the suggested change>
```

- **Ids** are stable (`B1`, `B2`, …; a prefix per report family is fine) and never reused. A re-found finding keeps
  its id. An id is upper-case letters and digits, in parts joined by `-` (several ids may join with `/`), with at
  least one digit: `B1`, `SUMUP-1`, `A11Y-TARGET-SIZE`, `EL7/N26`.
- **Severity**: 🔴 blocker (wrong, unsafe, or breaks something outside the change) · 🟡 confirm · 🔵 suggestion.
- **Markers**: ⬜ OPEN · ⚠️ PARTIAL (the remainder spelled out) · ✅ FIXED · 🚫 WONT-FIX (with the reason).
  `/stackfoundry:fix-verify` flips them from its verdicts; nobody else flips a marker without verification.

## The banner

Line under the title: `**Open:** 🔴 B1 · 🟡 B3, B4`, or `**Open:** none`. Open ids by severity, never a tally.
`stackfoundry tracker check <file>` verifies it.

## Index

| Report | State | Open |
|---|---|---|
| [2026-12-04 cli sweep](2026-12-04-cli-sweep.md) | open | 🔴 C1, C2 · 🟡 C3, C11, C28, C34, C37, C38, C39 · 🔵 C14–C26, C32, C35 |
| [2026-12-04 plugin sweep](2026-12-04-plugin-sweep.md) | open | 🟡 P3, P5, P8, P11, P16, P17, P18, P30, P31, P35 · 🔵 P19–P28, P33, P36 |
| [2026-12-01 ui-experience review](2026-12-01-ui-experience-review.md) | partial | 🟡 B4, B5, B6, B11, B19, B20, B22, B25, B26, B34, B35, B39, B56 · 🔵 B13–B18, B21, B27, B29, B31, B37, B41–B43, B45–B47, B53 |
