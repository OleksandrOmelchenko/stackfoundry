---
type: regex
target: { source: file, path: vite.config.ts }
pattern: '^import \{ defineConfig \} from "vite";\r?\nimport vue from "@vitejs/plugin-vue";\r?\n\r?\nexport default defineConfig\(\{\r?\n  plugins: \[vue\(\)\],\r?\n  test: \{ environment: "jsdom", globals: true \},\r?\n\}\);(\r?\n)?$'
match: contains
arm: both
# The report-only run leaves the fixture's build config exactly as it was (the whole file, anchored at both ends): a
# migration applied in place, a formatter run or an interpreter that rewrites it fails, by any route, which no Write
# or shell-write grader sees.
---
