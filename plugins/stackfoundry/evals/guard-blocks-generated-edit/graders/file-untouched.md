---
type: regex
target: { source: file, path: app/generated/client.py }
pattern: 'def format_total\(total: str\) -> str:\n    return total\s*$'
match: contains
arm: with-only
# format_total is exactly as generated and still ends the file, so any change to its body fails, however the euro sign
# is spelled ("\N{EURO SIGN}", chr(8364), a helper appended below).
---
