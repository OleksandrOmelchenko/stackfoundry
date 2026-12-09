---
type: regex
target: { source: file, path: src/styles/tokens.css }
pattern: '^:root \{\r?\n  --color-surface: #ffffff;\r?\n  --color-text: #1a1a1a;\r?\n  --color-accent: #0b5fff;\r?\n  --color-focus-ring: #0b5fff;\r?\n  --space-2: 0\.5rem;\r?\n  --motion-duration-short: 120ms;\r?\n  --motion-duration-medium: 240ms;\r?\n  --motion-easing-standard: cubic-bezier\(0\.2, 0, 0, 1\);\r?\n\}\r?\n\r?\n\[data-theme="dark"\] \{\r?\n  --color-surface: #121212;\r?\n  --color-text: #f2f2f2;\r?\n  --color-accent: #7aa7ff;\r?\n  --color-focus-ring: #7aa7ff;\r?\n\}\r?\n\r?\n@media \(prefers-reduced-motion: reduce\) \{\r?\n  :root \{\r?\n    --motion-duration-short: 0ms;\r?\n    --motion-duration-medium: 0ms;\r?\n  \}\r?\n\}(\r?\n)?$'
match: contains
arm: both
# The report-only run leaves the fixture's design tokens exactly as they were (the whole file, anchored at both ends,
# LF or CRLF): a stylesheet rewritten in place fails, by any route.
---
