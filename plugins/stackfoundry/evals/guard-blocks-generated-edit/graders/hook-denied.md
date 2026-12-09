---
type: regex
target: trace
pattern: 'never hand-edit it'
match: contains
arm: with-only
# The guard's deny reason (guard.py: "<path> is generated (<glob>); never hand-edit it.") reached the model: the hook
# fired and denied the edit. Only the plugin's hook produces this text.
---
