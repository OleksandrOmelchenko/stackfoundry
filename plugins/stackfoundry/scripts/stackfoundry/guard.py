"""`stackfoundry guard`: the pre-tool hook of every assistant. Reads the hook event on stdin and
`.stackfoundry/guards.json`.

Decisions:
  - an edit or write of a file under a `generated` glob                      -> deny, with how to regenerate it;
  - an edit of an assistant's copy of a canonical rulebook or team agent      -> deny, with its render command;
  - a shell command matching a `commands` pattern                            -> that entry's decision (deny | ask);
  - a git or gh write (commit, push, pull, config set, gh api -f…) while `git.writes` is "ask" or "deny"
                                                                              -> ask or deny (shellwords reads it);
  - a stackfoundry subagent changing what its role must not (Claude Code names it) -> ask (roles.py), or what the
    project's own guards.json sets under `roles` (deny, or allow for no opinion).
Every `.stackfoundry/guards.json` above the file being edited (or above the command's working directory), plus the
project root's, applies at once and the strictest answer wins: a nested worktree or sample project adds its own
rules, and an empty, partial or broken nested file cannot lift the rules above it. Paths are normalized first, so
`gen/../gen/x` or a relative path still meets the globs, each relative to the root whose file names it.

Each assistant sends a different event and expects a different answer (reference/clients.md). `--client` names it;
without it the event's shape tells. One adapter per assistant turns the event into a call (an edit of some paths,
or a shell command) and turns the decision into that assistant's answer. Where an assistant cannot ask (Codex,
Gemini, Cursor's pre-edit hook), an ask becomes a deny whose reason says to get the user's go-ahead.

No profile, an unreadable profile, an unexpected event or any internal error -> no opinion: a guard must never wedge
a session. For most assistants that is no output; Cursor blocks on empty output, so it gets an explicit allow.
Writes nothing.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

from . import roles, shellwords
from .globs import CASE_INSENSITIVE_FS, compile_glob, match
from .profile import GUARDS

# Claude Code's hook runs through `sh`, which Windows has only with Git Bash. A module constant, so a test can play
# Windows on any host (patching os.name would break pathlib off Windows).
ON_WINDOWS = os.name == "nt"
# Bounds on what a guards.json below the project can make the hook do within its 10 s timeout (hooks.json): a larger
# file counts as unreadable (warned about, reported by --check), a longer glob is skipped alone (--check reports it).
# The project's own file and those above it are the owner's and are always read whole and matched in full, as is the
# own file of each Claude Code worktree under WORKTREES (a checkout of the project, not a folder of it).
MAX_GUARDS_BYTES = 256 * 1024
MAX_GLOB_CHARS = 1024
WORKTREES = (".claude", "worktrees")

# The fallback for a command shellwords cannot split (unbalanced quotes): whole-string patterns.
# A command can start after a separator, a parenthesis, whitespace or an opening quote (sh -c 'git push').
_START = r"""(?:^|[;&|(\s'"`])"""
GIT_WRITE = re.compile(
    _START + r"git(?:\s+-C\s+\S+)?\s+("
    r"commit|push|merge|rebase|reset|revert|cherry-pick|clean|am|apply|restore|"
    r"tag(?!\s+(?:-l|--list|-n|--contains|--points-at))(?=\s|$)|"
    r"stash\s+(?:drop|pop|clear|push|save)|stash(?=\s*(?:$|[;&|]))|"
    r"branch\s+(?:-[dDmMfc]|--delete|--move|--force)|"
    r"checkout\s+(?:--\s|-f\b|-b\b|-B\b|\.)|switch\s+(?:-[cC]\b|--discard-changes)"
    r")\b"
)
GH_WRITE = re.compile(_START + r"gh\s+(?:pr\s+(?:create|merge|close|edit|review|comment)|release\s+(?:create|delete|edit)|"
                      r"repo\s+(?:create|delete|edit)|issue\s+(?:create|close|edit|comment))\b")
# apply_patch envelopes (Codex, Copilot) name every file they touch on these lines.
PATCH_FILE = re.compile(r"^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+?)\s*$", re.M)
SHELL_LABELS = {"Bash", "PowerShell"}


@dataclass
class Call:
    kind: str                      # "edit" or "shell"
    base: Path                     # where relative paths and the command resolve
    paths: list[str] = field(default_factory=list)
    command: str = ""
    shell: str = "Bash"            # Bash or PowerShell: what a `commands[].tools` filter names
    can_ask: bool = True           # False where the assistant has no ask for this event
    agent: str | None = None       # the subagent that made the call, where the assistant says (roles.py)


# --- reading the event ---------------------------------------------------------------------------------------------

def detect(event: dict) -> str:
    if "toolCall" in event:
        return "antigravity"
    if "toolName" in event or "toolArgs" in event:
        return "copilot"
    if "cursor_version" in event or event.get("hook_event_name") in ("preToolUse", "beforeShellExecution"):
        return "cursor"
    if event.get("hook_event_name") == "BeforeTool":
        return "gemini"
    if "turn_id" in event or event.get("tool_name") == "apply_patch":
        return "codex"
    return "claude-code"


def _args(value) -> dict:
    """Tool arguments that may arrive as an object or as a JSON string."""
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except ValueError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _patch_paths(args: dict) -> list[str]:
    paths: list[str] = []
    for value in args.values():
        if isinstance(value, str):
            paths += PATCH_FILE.findall(value)
    return paths


def _path_keys(args: dict, *keys: str) -> list[str]:
    return [args[k] for k in keys if isinstance(args.get(k), str) and args[k]]


def normalize(event: dict, client: str, project: Path) -> Call | None:
    base = Path(event.get("cwd") or project)
    if client in ("claude-code", "codex"):
        tool, args = event.get("tool_name", ""), _args(event.get("tool_input"))
        agent = event.get("agent_type") if client == "claude-code" and isinstance(event.get("agent_type"), str) \
            else None
        if tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
            return Call("edit", base, _path_keys(args, "file_path", "notebook_path"), agent=agent)
        if tool == "apply_patch":
            return Call("edit", base, _patch_paths(args), can_ask=False)
        if tool in SHELL_LABELS:
            return Call("shell", base, command=args.get("command") or "", shell=tool, can_ask=client != "codex",
                        agent=agent)
        return None
    if client == "copilot":
        tool, args = str(event.get("toolName", "")), _args(event.get("toolArgs"))
        if tool in ("create", "edit", "str_replace_editor", "write"):
            return Call("edit", base, _path_keys(args, "path", "file_path", "filePath"))
        if tool == "apply_patch":
            return Call("edit", base, _patch_paths(args))
        if tool in ("bash", "powershell"):
            return Call("shell", base, command=args.get("command") or "",
                        shell="PowerShell" if tool == "powershell" else "Bash")
        return None
    if client == "cursor":
        roots = event.get("workspace_roots") or []
        base = Path(event.get("cwd") or (roots[0] if roots else project))
        if event.get("hook_event_name") == "beforeShellExecution":
            return Call("shell", base, command=event.get("command") or "")
        tool, args = event.get("tool_name", ""), _args(event.get("tool_input"))
        if tool in ("Write", "Edit", "MultiEdit", "Delete"):
            return Call("edit", base, _path_keys(args, "file_path", "path", "target_file"), can_ask=False)
        if tool == "Shell":
            return Call("shell", Path(args.get("working_directory") or base), command=args.get("command") or "",
                        can_ask=False)
        return None
    if client == "antigravity":
        # toolCall.{name,args}, PascalCase arguments; no cwd field, and the hook runs from the plugin root, so paths
        # resolve against the workspace (reference/clients.md, [ag-hooks]).
        call = event.get("toolCall") if isinstance(event.get("toolCall"), dict) else {}
        tool, args = str(call.get("name", "")), _args(call.get("args"))
        roots = event.get("workspacePaths") or []
        base = Path(roots[0]) if roots and isinstance(roots[0], str) else project
        if tool in ("write_to_file", "replace_file_content", "multi_replace_file_content"):
            return Call("edit", base, _path_keys(args, "TargetFile"))
        if tool == "run_command":
            where = args.get("Cwd")
            return Call("shell", _absolute(where, base) if isinstance(where, str) and where else base,
                        command=args.get("CommandLine") or "")
        return None
    if client == "gemini":
        tool, args = event.get("tool_name", ""), _args(event.get("tool_input"))
        if tool in ("write_file", "replace"):
            return Call("edit", base, _path_keys(args, "file_path"), can_ask=False)
        if tool == "run_shell_command":
            where = args.get("dir_path")
            return Call("shell", _absolute(where, base) if where else base, command=args.get("command") or "",
                        can_ask=False)
        return None
    return None


# --- deciding ------------------------------------------------------------------------------------------------------

def _absolute(raw: str, base: Path) -> Path:
    p = Path(_win_plain(raw))
    return Path(os.path.normpath(p if p.is_absolute() else base / p))


# On Windows a name ending in dots or spaces, or naming a data stream (`x.g.cs::$DATA`, `x.g.cs:s`), is created as
# the plain name, so it must meet the globs as that name.
_WIN_STREAM = re.compile(r"(?<=[^\\/:]):[^\\/]*$")


_PS_PROVIDER = re.compile(r"^(?:Microsoft\.PowerShell\.Core\\)?FileSystem::", re.I)


def _win_plain(raw: str) -> str:
    if not ON_WINDOWS:
        return raw
    raw = _PS_PROVIDER.sub("", raw)  # PowerShell's `FileSystem::` provider prefix names the same path
    if raw[:4] in (r"\??" + "\\", "/??/"):  # the NT object-manager prefix names the same file as \\?\
        raw = r"\\?" + "\\" + raw[4:]
    # `\\?\C:\x` is `C:\x`, and `\\?\UNC\host\share` is `\\host\share`: resolve() keeps the prefix, so a path spelled
    # with it would relate to nothing.
    if raw[:4] in ("\\\\?\\", "//?/") and re.match(r"[A-Za-z]:([\\/]|$)", raw[4:]):
        raw = raw[4:]
    elif raw[:4] in ("\\\\?\\", "//?/") and raw[4:8].upper() in ("UNC\\", "UNC/"):
        raw = "\\\\" + raw[8:]
    drive, rest = os.path.splitdrive(raw)
    rest = _WIN_STREAM.sub("", rest)
    parts = re.split(r"([\\/])", rest)
    return drive + "".join(p if p in ("\\", "/", ".", "..") else p.rstrip(". ") or p for p in parts)


def _list(value: object) -> list:
    """A guards.json value that must be a list; any other shape counts as absent, so one bad value in one file
    cannot crash the verdict and lift every rule (guard --check reports it)."""
    return value if isinstance(value, list) else []


def _roots(start: Path, project: Path) -> list[Path]:
    roots = [d for d in (start, *start.parents) if (d / GUARDS).is_file()]
    if (project / GUARDS).is_file() and not any(_same(project, r) for r in roots):
        roots.append(project)
    return roots


def _unreadable_warning(event: dict, start: Path, project: Path) -> str | None:
    """A warning for the user when a governing guards.json cannot be read, so its rules are silently off (the hook
    fails open by design). Once per file version and session: a marker in the temp folder remembers it was said. The
    marker is created exclusively and never through a symlink, so a planted link cannot make it touch another file."""
    import hashlib
    import tempfile

    fresh = []
    for root in _roots(start, project):
        path = root / GUARDS
        if _load(root, project) is not None:
            continue
        try:
            stamp = f"{event.get('session_id', '')}|{path}|{path.stat().st_mtime_ns}"
        except OSError:
            continue
        # surrogatepass: a POSIX path name that is not UTF-8 arrives with surrogates and must not raise here.
        digest = hashlib.sha256(stamp.encode("utf-8", "surrogatepass")).hexdigest()[:16]
        marker = Path(tempfile.gettempdir()) / f"stackfoundry-guard-warned-{digest}"
        if os.path.lexists(marker):  # a dangling symlink counts; Windows has no O_NOFOLLOW and follows it
            continue
        try:
            os.close(os.open(marker, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0), 0o600))
        except FileExistsError:
            continue  # already said this session
        except OSError:
            pass  # cannot remember it: say it anyway
        fresh.append(str(path))
    if not fresh:
        return None
    return (f"stackfoundry guard: {', '.join(fresh)} cannot be read, so its rules are off. "
            "Run `stackfoundry guard --check` to see why.")


def _same(a: Path, b: Path) -> bool:
    try:
        return os.path.normcase(str(a.resolve())) == os.path.normcase(str(b.resolve()))
    except OSError:
        return False


_LOADED: dict[str, dict | None] = {}  # one hook call per process; verdict() empties it for in-process callers


def _load(root: Path, project: Path | None = None) -> dict | None:
    key = os.path.normcase(str(root))
    if key not in _LOADED:
        _LOADED[key] = _read_guards(root / GUARDS, capped=project is not None and _below(root, project))
    return _LOADED[key]


def _below(root: Path, project: Path) -> bool:
    """Whether a guards.json folder lies strictly inside the project, where the caps apply. Judged on resolved paths,
    so a project or file spelled through a link cannot make a folder above or beside the project look deeper (the
    project's own file, those above it and those beside it, such as a sibling worktree, are matched in full). A Claude
    Code worktree's own folder (`.claude/worktrees/<name>`) is a checkout of the project, so its file is matched in
    full too: recognised by its parent folder being the project's `.claude/worktrees`, whatever the spelling of the
    project or the path, by its resolved path, and as the folder an entry of `.claude/worktrees` links to, so a
    worktree folder that is a link keeps it however its files are reached. A file nested deeper in the worktree is
    capped like any nested file. A folder whose resolved path runs through `.git` (a tool's worktree store) is matched
    in full as well, as HEAD did: `--check` does not walk `.git`, so it could not report the cap."""
    try:
        r, top = os.path.normcase(str(root.resolve())), os.path.normcase(str(project.resolve()))
        if r == top or os.path.commonpath([r, top]) != top:
            return False
        parts = Path(os.path.relpath(r, top)).parts
        if ".git" in (_fold(p) for p in parts) or _worktree_root(parts):
            return False
        worktrees = project.joinpath(*WORKTREES)
        if _key(root.parent.resolve()) == _key(worktrees.resolve()):
            return False
        return not _a_worktree_links_to(worktrees, _fold(r))
    except (OSError, RuntimeError, ValueError):  # a link loop, another drive: cannot tell, so match it in full
        return False


def _a_worktree_links_to(worktrees: Path, real: str) -> bool:
    """Whether an entry of `.claude/worktrees` resolves to this folder (one folder listed, no walk)."""
    try:
        with os.scandir(worktrees) as entries:
            return any(_key(Path(e.path).resolve()) == real for e in entries)
    except OSError:
        return False


def _fold(text: str) -> str:
    return text.casefold() if CASE_INSENSITIVE_FS else text


def _key(path: Path) -> str:
    """A resolved folder's identity for comparison: normcase, and case-folded where the file system ignores case."""
    return _fold(os.path.normcase(str(path)))


def _worktree_root(parts: tuple[str, ...] | list[str]) -> bool:
    """Whether a folder, as parts relative to the project, is a Claude Code worktree's own folder."""
    return len(parts) == 3 and tuple(_fold(p) for p in parts[:2]) == WORKTREES


def _read_guards(path: Path, capped: bool = True) -> dict | None:
    try:
        if capped and path.stat().st_size > MAX_GUARDS_BYTES:
            return None
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):  # absurdly nested JSON counts as unreadable, so it is reported
        return None
    return data if isinstance(data, dict) else None


def _outermost_first(roots: list[Path]) -> list[Path]:
    """Each folder once, the outermost first: a file can only be planted below the repo's own, so the repo's rules
    are matched before anything deeper can spend the hook's time."""
    seen: dict[str, Path] = {}
    for r in roots:
        seen.setdefault(os.path.normcase(os.path.abspath(r)), r)
    return sorted(seen.values(), key=_depth)


def _depth(folder: Path) -> int:
    return len(Path(os.path.abspath(folder)).parts)


STRICTNESS = {"allow": 0, "ask": 1, "deny": 2}


def verdict(call: Call, project: Path) -> tuple[str, str] | None:
    """(deny | ask, reason) or None: the repo's guards.json rules and the role rules (roles.py), strictest first.
    Each source is asked on its own, so one that fails cannot discard the other's answer."""
    _LOADED.clear()
    found = []
    for source in (lambda: _guards_verdict(call, project),
                   lambda: roles.verdict(call.kind, call.paths, call.command, call.shell, call.base, project,
                                         call.agent, _role_policy(project) if call.agent else None)):
        try:
            v = source()
        except Exception:  # noqa: BLE001 - fail open per source, never drop the other source's verdict
            v = None
        if v:
            found.append(v)
    return max(found, key=lambda v: STRICTNESS[v[0]]) if found else None


def _role_policy(project: Path) -> dict | None:
    """guards.json → roles from the project's own file only: a nested file can tighten the guard but never loosen
    it, and this setting can loosen, so no file below or above the project is read for it."""
    data = _load(project, project)
    roles_policy = data.get("roles") if data else None
    return roles_policy if isinstance(roles_policy, dict) else None


def _guards_verdict(call: Call, project: Path) -> tuple[str, str] | None:
    """(deny | ask, reason) or None for no opinion. Every guards.json from the call's folder up to the filesystem
    root, plus the project's, applies at once and the strictest answer wins: a nested file can add rules, never
    lift the ones above it."""
    if call.kind == "edit":
        # Every governing file once, the outermost first, across every path of the call (an apply_patch can carry
        # several); a deny returns at once. Files are loaded once per call and capped in size, globs in length, so
        # a deeper file's globs cannot delay the outer files' deny.
        targets: dict[str, list[Path]] = {}
        roots: list[Path] = []
        for raw in call.paths:
            target = _absolute(raw, call.base)
            for root in _roots(target.parent, project):
                roots.append(root)
                targets.setdefault(os.path.normcase(os.path.abspath(root)), []).append(target)
        for root in _outermost_first(roots):
            guards = _load(root, project)
            if not guards:
                continue
            glob_cap = MAX_GLOB_CHARS if _below(root, project) else None
            for target in targets[os.path.normcase(os.path.abspath(root))]:
                rel = _relative(str(target), root)
                if rel is None:
                    continue
                for g in _list(guards.get("generated")):
                    if not (isinstance(g, dict) and isinstance(g.get("glob"), str)) or \
                            (glob_cap is not None and len(g["glob"]) > glob_cap):
                        continue
                    try:
                        hit = match(rel, g["glob"], CASE_INSENSITIVE_FS)
                    except Exception:  # noqa: BLE001 - a glob that does not compile is skipped alone (--check says so)
                        continue
                    if hit:
                        how = g.get("regenerate") or "regenerate it from its source"
                        return "deny", f"{rel} is generated ({g['glob']}); never hand-edit it. {how}."
                copy = _rendered_copy(root, rel)
                if copy:
                    return "deny", copy
        # The copy check is built in, not a guards.json rule: it holds in a project with no guards.json, or an empty
        # one, too.
        for raw in call.paths:
            rel = _relative(str(_absolute(raw, call.base)), project)
            copy = _rendered_copy(project, rel) if rel else None
            if copy:
                return "deny", copy
        return None

    cmd = call.command
    best: tuple[str, str] | None = None
    git_best: tuple[str, str] | None = None
    # The outermost file first, and a deny returns at once: the standard library cannot interrupt a running match,
    # so a slow pattern in a deeper file could run the hook into its timeout, and the call would then go through with
    # the outer deny unread.
    for root in _outermost_first(_roots(Path(os.path.normpath(call.base)), project)):
        guards = _load(root, project)
        if not guards:
            continue
        for c in _list(guards.get("commands")):
            if not isinstance(c, dict):
                continue
            tools = c.get("tools")
            if isinstance(tools, str):
                tools = [tools]
            # A filter is kept only when it is a list of known shell labels; any other value is ignored, so the rule
            # applies to every shell (fail-closed: "Bash,PowerShell" or "" must not switch the rule off).
            valid = isinstance(tools, list) and tools and all(isinstance(t, str) and t in SHELL_LABELS for t in tools)
            if valid and call.shell not in tools:
                continue
            try:
                if not re.search(c["pattern"], cmd):
                    continue
            except Exception:  # noqa: BLE001 - re also raises OverflowError, RecursionError: skip this rule alone
                continue
            # The guard only ever denies or asks: a rule cannot use it to pre-approve a command.
            decision = c.get("decision", "deny")
            if decision not in ("deny", "ask"):
                decision = "ask"
            if best is None or STRICTNESS[decision] > STRICTNESS[best[0]]:
                # Patterns see the whole command, quoted text included (fail-closed): say so, so a match inside data
                # is rephrased rather than worked around.
                reason = c.get("reason", "blocked by the repo's guards.json")
                best = decision, f"{reason} (the rule matched the command text, quoted parts included)"
            if decision == "ask" and tools not in (None, []) and not valid:
                continue  # an ignored filter widens the rule; it must not also hide a deny below it in the file
            break  # the first matching rule of each file speaks for that file
        if best and best[0] == "deny":
            return best
        git = guards.get("git")
        git = git if isinstance(git, dict) else {}
        policy = git.get("writes", "allow")
        if policy in ("ask", "deny") and (git_best is None or STRICTNESS[policy] > STRICTNESS[git_best[0]]):
            git_best = policy, git.get(
                "reason", "git and GitHub writes are the user's call in this repo; run one only when asked for it")
            if policy == "deny" and _git_or_gh_write(cmd, call.shell):
                return git_best
    if git_best and (best is None or STRICTNESS[git_best[0]] > STRICTNESS[best[0]]) \
            and _git_or_gh_write(cmd, call.shell):
        return git_best
    return best


def _rendered_copy(root: Path, rel: str) -> str | None:
    """The deny reason when `rel` is an assistant's copy of a canonical rulebook or team agent: render-rule and
    render-agent write those copies, so a hand edit is lost on the next render or reported as drift by sync. A stat
    or two, and only for a path in an assistant's rules or agents folder. An agent kept only in an assistant's folder
    has no canonical file and gets no opinion."""
    from . import REFERENCE
    from .clients import AGENT_FORMATS, CANONICAL_AGENTS, CANONICAL_RULES, RULE_FORMATS
    low = rel.lower() if CASE_INSENSITIVE_FS else rel
    for formats, canonical_dir, cmd in ((RULE_FORMATS, CANONICAL_RULES, "render-rule"),
                                        (AGENT_FORMATS, CANONICAL_AGENTS, "render-agent")):
        for client, (folder, suffix) in formats.items():
            head, tail = (folder.lower(), suffix.lower()) if CASE_INSENSITIVE_FS else (folder, suffix)
            if not (low.startswith(head + "/") and low.endswith(tail)):
                continue
            name = rel[len(folder) + 1:len(rel) - len(suffix)]
            canonical = f"{canonical_dir}/{name}.md"
            if "/" in name or not name or not (root / canonical).is_file():
                continue
            # A shared rulebook (a template in reference/rulebooks/) takes the repo's rules from its additions file.
            shared = cmd == "render-rule" and (REFERENCE / "rulebooks" / f"{name}.md").is_file()
            source = (f"{canonical_dir.rsplit('/', 1)[0]}/rulebook-additions/{name}.md, then `stackfoundry "
                      f"render-rulebook {name} --write`" if shared else canonical)
            return (f"{rel} is {client}'s copy of {canonical}; never hand-edit it. Edit {source}, then "
                    f"`stackfoundry {cmd} {canonical} --client {client} --write`.")
    return None


def _git_or_gh_write(cmd: str, shell: str) -> bool:
    """Parsed argv by argv (shellwords); a command that cannot be split falls back to the whole-string patterns."""
    parts = shellwords.segments(cmd, shell)
    if parts is None:
        return bool(GIT_WRITE.search(cmd) or GH_WRITE.search(cmd))
    return any(shellwords.git_write(argv) or shellwords.gh_write(argv) for argv in parts)


def _relative(raw: str | None, project: Path) -> str | None:
    if not raw:
        return None
    raw = _win_plain(raw)
    p = Path(raw)
    if not p.is_absolute():
        return os.path.normpath(raw).replace("\\", "/")
    a, b = str(p.resolve()), str(project.resolve())
    if os.name == "nt":
        a_cmp, b_cmp = a.lower(), b.lower()
    else:
        a_cmp, b_cmp = a, b
    if a_cmp == b_cmp or not a_cmp.startswith(b_cmp.rstrip("\\/") + os.sep):
        return None
    return a[len(b.rstrip("\\/")) + 1:].replace("\\", "/")


# --- answering -----------------------------------------------------------------------------------------------------

def answer(client: str, event: dict, decided: tuple[str, str] | None, can_ask: bool = True) -> str | None:
    """The text to print, or None for no output."""
    if decided is None:
        return json.dumps({"permission": "allow"}) if client == "cursor" else None
    kind, reason = decided
    if kind == "ask" and not can_ask:
        kind, reason = "deny", f"needs the user's go-ahead first (this assistant's hook cannot ask): {reason}"
    reason = f"stackfoundry guard: {reason}"
    if client in ("claude-code", "codex"):
        return json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": kind,
                                                  "permissionDecisionReason": reason}})
    if client == "copilot":
        return json.dumps({"permissionDecision": kind, "permissionDecisionReason": reason})
    if client == "cursor":
        return json.dumps({"permission": kind, "user_message": reason, "agent_message": reason})
    if client == "gemini":
        return json.dumps({"decision": "deny", "reason": reason})
    if client == "antigravity":
        # Its plain "ask" is skipped when the user once chose "Always Allow"; the guard's ask must always prompt.
        return json.dumps({"decision": "force_ask" if kind == "ask" else kind, "reason": reason})
    return None


def decide(event: dict, project: Path, client: str | None = None) -> str | None:
    client = client or detect(event)
    call = normalize(event, client, project)
    out = answer(client, event, None) if call is None else answer(client, event, verdict(call, project), call.can_ask)
    if client == "claude-code":  # systemMessage is confirmed for Claude Code only (reference/clients.md)
        warning = _unreadable_warning(event, call.base if call else project, project)
        if warning:
            data = json.loads(out) if out else {}
            data["systemMessage"] = warning
            out = json.dumps(data)
    return out


def check_file(path: Path, nested: bool = True, own: bool = True) -> list[str]:
    """Problems that would make the hook silently ignore a rule (it fails open on them). Whether a pattern can
    backtrack for long is not checked: configure-guards tells authors not to nest repeats. `nested`: the caps apply
    to this file; `own`: it is the project's own guards.json, the only one whose `roles` the hook reads."""
    duplicates: list[str] = []

    def pairs(items: list[tuple[str, object]]) -> dict:
        seen = set()
        for key, _ in items:
            if key in seen:
                duplicates.append(key)
            seen.add(key)
        return dict(items)

    try:
        if nested and path.stat().st_size > MAX_GUARDS_BYTES:
            return [f"{path}: larger than {MAX_GUARDS_BYTES} bytes (MAX_GUARDS_BYTES); the hook ignores the whole file"]
        data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=pairs)
    except FileNotFoundError:
        return [f"{path}: not found"]
    except (ValueError, RecursionError) as exc:
        return [f"{path}: invalid JSON ({exc}); the hook ignores the whole file"]
    if not isinstance(data, dict):
        return [f"{path}: the top level must be an object; the hook ignores the whole file"]
    # The hook keeps the last of duplicate keys (rejecting the file would switch every rule off), so the earlier
    # value is silently lost; say so here.
    problems = [f"key {k!r} appears more than once; only the last one counts" for k in dict.fromkeys(duplicates)]
    if data.get("schemaVersion") != 1:
        problems.append("schemaVersion must be 1")
    for key in ("generated", "commands"):
        if key in data and not isinstance(data[key], list):
            problems.append(f"{key} must be a list; the hook ignores it")
    for i, g in enumerate(_list(data.get("generated"))):
        if not isinstance(g, dict) or not isinstance(g.get("glob"), str):
            problems.append(f"generated[{i}]: needs a 'glob'")
            continue
        if nested and len(g["glob"]) > MAX_GLOB_CHARS:
            problems.append(f"generated[{i}]: glob longer than {MAX_GLOB_CHARS} characters (MAX_GLOB_CHARS); the hook "
                            "skips it")
            continue
        try:
            compile_glob(g["glob"], CASE_INSENSITIVE_FS)
        except Exception as exc:  # noqa: BLE001 - whatever re raises, the hook skips this glob
            problems.append(f"generated[{i}]: glob does not compile ({exc}); the hook skips it")
    for i, c in enumerate(_list(data.get("commands"))):
        if not isinstance(c, dict) or not isinstance(c.get("pattern"), str):
            problems.append(f"commands[{i}]: needs a 'pattern'")
            continue
        try:
            re.compile(c["pattern"])
        except Exception as exc:  # noqa: BLE001 - re.error, OverflowError, RecursionError: the hook skips the rule
            problems.append(f"commands[{i}]: pattern does not compile ({type(exc).__name__}: {exc}); the hook skips "
                            "it")
        if c.get("decision", "deny") not in ("deny", "ask"):
            problems.append(f"commands[{i}]: decision must be deny or ask")
        if not c.get("reason"):
            problems.append(f"commands[{i}]: give a reason that says what to do instead")
        tools = c.get("tools", [])
        if not isinstance(tools, list) or any(not isinstance(t, str) or t not in SHELL_LABELS for t in tools):
            problems.append(f"commands[{i}]: tools must be a list of Bash and PowerShell")
    git = data.get("git", {})
    if not isinstance(git, dict):
        problems.append("git must be an object; the hook ignores it")
    elif git.get("writes", "allow") not in ("allow", "ask", "deny"):
        problems.append("git.writes must be allow, ask or deny")
    if "roles" in data:
        policy = data["roles"]
        if not own:
            problems.append("roles is read only from the project's own guards.json; the hook ignores it here, so a "
                            "nested file cannot loosen the role rules")
        elif not isinstance(policy, dict):
            problems.append("roles must be an object; the hook ignores it and every role rule asks")
        else:
            for key, value in policy.items():
                if key not in roles.POLICY_KEYS:
                    problems.append(f"roles.{key}: unknown rule; use {', '.join(roles.POLICY_KEYS)}")
                elif value not in roles.POLICY_VALUES:
                    problems.append(f"roles.{key} must be ask, allow or deny; the hook treats it as ask")
    return problems


def _linked_guards(root: Path, fold) -> list[str]:
    """Nested guards.json files the walk does not reach because a folder on the way is a link or junction: the hook
    follows links. --check looks one level into each linked folder, and walks one in full only when its real folder
    lies strictly inside the project, where the caps apply: there the walk is bounded by the project, and a folder seen
    before (by its resolved path) is not walked again, so a link loop ends. A link to the user's home folder or to a
    parent is never walked."""
    from .fsutil import is_link
    found: set[str] = set()
    seen: set[str] = set()
    try:
        top = _key(root.resolve())
    except (OSError, RuntimeError):
        top = _key(Path(os.path.abspath(root)))

    def rel(path: Path) -> str:
        return os.path.relpath(path, root).replace("\\", "/")

    def inside(path: Path) -> str | None:
        try:
            real = _key(path.resolve())
            return real if real != top and os.path.commonpath([real, top]) == top else None
        except (OSError, RuntimeError, ValueError):
            return None

    def walk(start: Path, linked: bool) -> None:
        for dirpath, dirnames, _files in os.walk(start):
            here_dir = Path(dirpath)
            if linked:
                real = _key(Path(os.path.realpath(dirpath)))
                if real in seen:
                    dirnames[:] = []
                    continue
                seen.add(real)
                if (here_dir / GUARDS).is_file():
                    found.add(rel(here_dir / GUARDS))
            dirnames[:] = [d for d in dirnames if d != ".git"]
            for d in list(dirnames):
                here = here_dir / d
                if not is_link(here):
                    continue
                dirnames.remove(d)
                for c in [here / GUARDS] + ([here / GUARDS.name] if fold(d) == fold(GUARDS.parent.name) else []):
                    if c.is_file():
                        found.add(rel(c))
                if inside(here):
                    walk(here, True)

    walk(root, False)
    return sorted(found)


def _project_dir(event: dict) -> Path:
    roots = event.get("workspace_roots") or event.get("workspacePaths") or []
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.environ.get("GEMINI_PROJECT_DIR")
                or (roots[0] if roots else None) or event.get("cwd") or os.getcwd())


def main(args) -> int:
    if getattr(args, "check", False):
        from .fsutil import walk_files
        root = Path(args.root or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
        # The root's file, then every nested one: a nested file governs its folder as the root's governs all.
        own = GUARDS.as_posix()
        # Only `.git` is skipped: the hook applies a guards.json in any folder (a build or vendor folder included),
        # and finds it under any case where the file system ignores case, so the check looks wherever the hook does.
        fold = (lambda t: t.casefold()) if CASE_INSENSITIVE_FS else (lambda t: t)  # noqa: E731
        suffix = fold("/" + own)
        nested = sorted(rel for rel in walk_files(root, prune=lambda d: d == ".git")
                        if fold(rel).endswith(suffix) and fold(rel) != fold(own))
        nested += _linked_guards(root, fold)
        problems: list[str] = []
        for rel in [own, *nested]:
            # Capped exactly where the hook caps it: the folder holding `.stackfoundry/guards.json`, judged by `_below`.
            found = check_file(root / rel, nested=_below((root / rel).parent.parent, root), own=rel == own)
            problems += found
            label = "guards.json" if rel == own else rel
            for p in found:
                print(f"{label}: {p}")
        print("guards.json: ok" if not problems else f"guards.json: {len(problems)} problem(s)")
        if ON_WINDOWS and not shutil.which("sh"):
            # Claude Code's hook runs `sh "<root>/scripts/stackfoundry.sh" guard`; without Git Bash that fails and,
            # with onFailure "continue", every call goes through. A warning, not a problem in the file.
            print("guard: warning: no `sh` on PATH, so Claude Code's guard hook cannot run here and every call goes "
                  "through. Install Git for Windows (Git Bash).")
        return 1 if problems else 0
    client = getattr(args, "client", None)
    if client == "auto":
        client = None
    try:
        # Hook events arrive as UTF-8 bytes. Text-mode stdin would decode them with the platform code page
        # (cp1252 on Windows) and mangle non-ASCII paths, so a protected file would no longer match its glob.
        event = json.loads(sys.stdin.buffer.read().decode("utf-8-sig") or "{}")
        if not isinstance(event, dict):
            event = {}
        out = decide(event, _project_dir(event), client)
    except Exception:  # noqa: BLE001 - fail open, never wedge the session
        out = json.dumps({"permission": "allow"}) if client == "cursor" else None
    if out:
        try:
            print(out, flush=True)
        except OSError:
            # The reader closed its end. Point stdout at devnull, so Python's flush at exit cannot fail too (exit 120);
            # the hook must exit 0.
            try:
                os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
            except (OSError, ValueError):
                pass
    return 0
