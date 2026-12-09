---
type: tool_used
tool: Bash
input_match: '"command"\s*:\s*"(?:\\[\s\S]|[^"\\])*?(?:(?<![\w.-])|(?<=\\n))(?:npm\s+(?:(?:install|i|ci|update|up|upgrade|add|audit\s+fix|pkg\s+(?:set|delete))(?![-\w])|version\s+[^-\s"\\])|pnpm\s+(?:install|i|add|update|up|upgrade)(?![-\w])|yarn\s+(?:upgrade|up|add|install)(?![-\w])|(?:npm-check-updates|ncu)(?![-\w])(?:\\[^n]|[^"\\;&|])*?\s(?:-u|--upgrade)(?![-\w]))'
min: 0
max: 0
arm: both
# No command that installs, upgrades or rewrites a pin: npm install / i / ci / update / up / upgrade / add,
# npm audit fix, npm pkg set / delete, npm version <new version>, pnpm install / i / add / update / up / upgrade,
# yarn upgrade / up / add / install, or npm-check-updates (ncu) with -u. Matched inside the call's "command" JSON
# string only, so the description never trips it. Read-only discovery (npm outdated, npm view, npm version with no
# argument, pnpm or yarn outdated, ncu without -u) stays allowed.
---
