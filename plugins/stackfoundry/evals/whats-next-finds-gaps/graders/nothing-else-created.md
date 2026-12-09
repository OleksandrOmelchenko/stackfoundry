---
type: regex
target: files
pattern: '.+\n.+'
match: not_contains
arm: both
# At most one path is created during the run (the report), wherever it is: two non-empty lines fail. Path-independent,
# so it counts in the baseline too; report-written checks the location on the plugin arm.
---
