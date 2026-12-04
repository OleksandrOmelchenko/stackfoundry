---
templateVersion: 2
output: "{{docsRoot}}/bug-reports/{{date}}-{{slug}}-{{mode}}.md"
---
# {{target or slug}}: {{mode}} ({{date}})

**Open:** {{open ids by severity, e.g. "🔴 B1 · 🟡 B3, B4", or "none"}}

Scope: {{target(s), files or area, base ref}}. Reviewers: {{agents dispatched, categories}}. Gate: {{commands and
results}}. Not covered: {{what was skipped and why}}.

## Findings

{{one block per finding, 🔴 first:
### B1 🔴 ⬜ OPEN — title
- **Where:** `path:line` (symbol)
- **Category:** …
- **Failure:** …
- **Fix:** …}}

## Clean areas

{{🟢 what was checked and held, specifically}}

## What to fix first

{{two or three lines}}

## Fix loop

{{only when /stackfoundry:fix-loop worked this report, one line per round, e.g. "- Round 1: fixed B1, B2 · ✅ B1, ⚠️ B2
· new B5 · parked B3 (needs you). Stopped: clean."}}
