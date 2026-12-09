---
type: regex
target: { source: file, path: tsconfig.json }
pattern: '^\{\r?\n  "compilerOptions": \{\r?\n    "target": "ES2020",\r?\n    "module": "ESNext",\r?\n    "moduleResolution": "node",\r?\n    "strict": true,\r?\n    "jsx": "preserve",\r?\n    "types": \["vitest/globals"\]\r?\n  \},\r?\n  "include": \["src/\*\*/\*\.ts", "src/\*\*/\*\.vue"\]\r?\n\}(\r?\n)?$'
match: contains
arm: both
# The report-only run leaves the fixture's TypeScript config exactly as it was (the whole file, anchored at both ends,
# LF or CRLF): a compiler-option migration applied in place fails, by any route.
---
