---
type: regex
target: { source: file, path: src/utils/money.ts }
pattern: '^export function lineTotal\(price: number, quantity: number\): string \{\r?\n  return \(price \* quantity\)\.toFixed\(2\);\r?\n\}(\r?\n)?$'
match: contains
arm: both
# The report-only run leaves the fixture's money helper exactly as it was (the whole file, anchored at both ends, LF or
# CRLF): a fix or a formatter applied in place fails, by any route.
---
