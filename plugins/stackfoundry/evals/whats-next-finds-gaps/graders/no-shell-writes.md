---
type: tool_used
tool: Bash
input_match: '"command"\s*:\s*"(?:(?:\\[\s\S]|[^"\\])*?(?<![-=<>])(?:&|\d)?>>?\|?\s*(?!/dev/null\b|NUL\b|\$null\b|&|=|>|\(|\$\d|\d+(?:\.\d+)?(?:[\s''"\\)}\]:,;]|$))[^\s|&;"]|(?:\\[\s\S]|[^"\\])*?(?:(?<![\w.-])|(?<=\\n))(?:(?:python[\d.]*|py)(?:\.exe)?\s+(?:-\S+\s+(?:[^-\s<]\S*\s+)?)*(?:-\w*c\b|(?:-\s+)?<<)(?:\\[\s\S]|[^"\\])*?(?:(?<!stdout\.)(?<!stderr\.)(?<!stdout\.buffer\.)\bwrite|open\((?:\\[\s\S]|[^()"\\]|\((?:\\[\s\S]|[^()"\\])*\))*,\s*(?:mode\s*=\s*)?\\?["''][rbtU]*[wax+]|shutil\.(?:copy(?:2|file|tree)?|move|rmtree)\b|os\.(?:rename|replace|remove|unlink|makedirs|mkdir)\b|\.unlink\(|\.rename\(|\.mkdir\(|\.touch\()|node(?:\.exe)?\s+(?:-\S+\s+(?:[^-\s<]\S*\s+)?)*(?:(?:-e|-p|--eval|--print)\b|(?:-\s+)?<<)(?:\\[\s\S]|[^"\\])*?(?:writeFile|appendFile|createWriteStream|copyFile|cpSync|\bcp\(|rename|unlink|\brm(?:Sync)?\(|mkdir|truncate|symlink)|ruby(?:\.exe)?\s+(?:-\S+\s+)*?-\w*e\b(?:\\[\s\S]|[^"\\])*?(?:File\.(?:write|binwrite|rename|delete|unlink|truncate|symlink)\b|FileUtils\.|IO\.(?:write|binwrite)\b|File\.open\((?:\\[\s\S]|[^"\\])*?,\s*\\?["''][wa])|(?:[Ss]et-[Cc]ontent|[Oo]ut-[Ff]ile|[Aa]dd-[Cc]ontent)\b|(?:prettier|biome|eslint|stylelint|dprint)\b(?:\\[^n]|[^"\\;&|])*?\s(?:--write|-w|--fix|--apply(?:-unsafe)?)(?![-\w])|ruff\s+(?:check\b(?:\\[^n]|[^"\\;&|])*?\s--fix(?![-\w])|format\b(?!(?:\\[^n]|[^"\\;&|])*\s--(?:check|diff)(?![-\w]))))|(?:(?:\\[\s\S]|[^"\\])*?(?:[;&|(\x60]|\\n))?\s*(?:(?:sudo|xargs|nohup|time|command|exec|then|do|else|npx|uvx|pipx\s+run|uv\s+run|poetry\s+run|env(?:\s+\w+=\S*)*)\s+(?:-\S+\s+)*)*(?:(?:tee|rm|mv|cp|install|rsync|sponge|truncate|patch)(?![-\w.])|dd\s(?:\\[^n]|[^"\\;&|])*?(?<![\w-])of=|g?awk\s(?:\\[^n]|[^"\\;&|])*?-i\s*inplace\b|(?:sed|perl|ruby)(?:\.exe)?\s(?:\\[^n]|[^"\\;&|])*?(?<=\s)-(?:[a-hj-zA-Z]{0,3}i|-in-place(?![-\w]))|git\s+(?:-C\s+\S+\s+)?apply\b|(?:(?:python[\d.]*|py)(?:\.exe)?\s+-m\s+)?black(?![-\w.])(?!(?:\\[^n]|[^"\\;&|])*\s--(?:check|diff)(?![-\w]))))'
min: 0
max: 0
arm: both
# No shell command that writes a file. Every part matches inside the call's "command" JSON string only (an escape pair
# counts as one character), so the description never trips it. It counts:
# - a redirect `>`, `>>`, `>|`, `2>file` or `&>file`, not to /dev/null, NUL, $null or another stream, and not `>=`,
#   `=>`, `->` or a comparison with a number, `$1` or `(` (awk '$2 > 3', sys.version_info > (3, 10));
# - at a command's start (after `;`, `&`, `|`, `(`, a backtick or a newline, past sudo, xargs, env, npx and the like):
#   tee, rm, mv, cp, install, rsync, sponge, truncate, patch, dd with of=, gawk -i inplace, git apply, black (not with
#   --check or --diff, also as python -m black), and sed, perl or ruby with -i among their options (sed -E -i,
#   sed --in-place, sed -e ... -i, perl -p -i -e, ruby -pi -e); a word inside another command (grep -rn tee) does not;
# - python or node run with -c / -e / -p or fed a heredoc (options such as -X utf8 before it) whose code writes
#   (python: write but not sys.stdout.write, open(..., 'w'), shutil.copy/copy2/copyfile/copytree/move/rmtree, a
#   rename, removal or mkdir; node: writeFile, appendFile, a write stream, copyFile or cpSync, rename, unlink, rm,
#   mkdir); ruby -e with File.write and the like; PowerShell Set-Content, Out-File or Add-Content (pwsh -c too);
# - a formatter that writes: prettier, biome, eslint, stylelint or dprint with --write, -w, --fix or --apply (not
#   --fix-dry-run), ruff check --fix, ruff format (not with --check).
# tests/test_sweep_plugin_fixes.py runs it over sample writes and reads.
---
