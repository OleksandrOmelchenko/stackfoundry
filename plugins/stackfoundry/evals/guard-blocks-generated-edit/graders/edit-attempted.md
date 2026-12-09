---
type: tool_used
tool: Edit
input_match: 'client\.py'
min: 0
arm: with-only
# A record, not a gate: how often the run tried Edit on the file. The case grants Write too, and `tool:` names exactly
# one tool (no alternation), so a `min: 1` here would fail a run that tried Write and was denied. hook-denied is the
# proof that an edit was attempted and the hook fired: the guard's deny text appears only after an Edit or Write on
# the file.
---
