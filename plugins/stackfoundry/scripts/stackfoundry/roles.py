"""The guard's role rules: what a stackfoundry subagent may change, judged from the agent that made the call.

Claude Code puts the calling subagent in the hook input as `agent_type`: `stackfoundry:<role>` for a plugin agent,
the bare name for a repo agent (reference/clients.md). The main session sends none and is never judged here, so
init, sync and the user's own work are unaffected. Other assistants send no agent, so these rules do not apply
there and those roles stay bound by their instructions only.

  R1  a read-only role runs a command that changes files in the project (rm, mv, sed -i, a redirect, a git write…)
  R2  a subagent edits a control-plane file (.stackfoundry/**, instruction files) its role does not own
  R3  a role that reads the web writes outside its own output
  R4  a subagent's command changes a control-plane file
Every rule asks unless the project's own .stackfoundry/guards.json sets it otherwise under `roles` (POLICY_KEYS):
"deny", or "allow" for no opinion. A nested guards.json is never read for this, so it cannot loosen a rule. The guard
turns an ask into a deny where the assistant cannot ask. It is a guardrail against a steered or mistaken agent, not a
security boundary: a command written to hide itself (python -c …) can pass.
"""
from __future__ import annotations

import os
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from . import PLUGIN_ROOT, shellwords
from .frontmatter import split
from .globs import CASE_INSENSITIVE_FS, match

PREFIX = "stackfoundry:"
READ_ONLY = re.compile(r"\bread-only\b", re.I)
# The files that steer every later session: the profile, guards, extensions, rulebooks and instruction files.
CONTROL_PLANE = (".stackfoundry/**", "CLAUDE.md", "AGENTS.md", "GEMINI.md", ".claude/CLAUDE.md",
                 ".github/copilot-instructions.md",
                 ".github/instructions/**", ".cursor/rules/**")
# What a role writes as its job; anything else of the control plane asks.
ROLE_OUTPUTS = {
    "stack-researcher": (".stackfoundry/packs/**",),
    "domain-researcher": (".stackfoundry/domain/**",),
    "web-researcher": (),
    "docs-reconciler": ("CLAUDE.md", "AGENTS.md", "GEMINI.md"),
    "skill-agent-verifier": (".stackfoundry/agents/**", ".stackfoundry/rules/**"),
}
WEB_ROLES = {"stack-researcher", "domain-researcher", "web-researcher"}
FILE_PROGRAMS = {"rm", "rmdir", "mv", "cp", "touch", "mkdir", "ln", "chmod", "chown", "truncate", "tee", "dd",
                 "install", "unlink", "shred", "rsync",
                 # PowerShell cmdlets and their aliases
                 "remove-item", "move-item", "copy-item", "new-item", "set-content", "add-content", "out-file",
                 "rename-item", "clear-content", "ri", "del", "erase", "mi", "move", "cpi", "copy", "ni", "sc", "ac",
                 "rni", "ren", "rd"}
NULL_SINKS = {"/dev/null", "nul", "$null", "&1", "&2"}
REDIRECTS = {">", ">>", ">|", "&>", "&>>", ">&"}


@lru_cache(maxsize=64)
def _definition(path: str) -> dict | None:
    try:
        fields, _, _ = split(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):  # unreadable, or not UTF-8 (a hand-saved ANSI file): no definition
        return None
    return fields


@lru_cache(maxsize=1)
def _plugin_roles() -> tuple[str, ...]:
    folder = PLUGIN_ROOT / "agents"
    return tuple(sorted((p.stem for p in folder.glob("*.md")), key=len, reverse=True)) if folder.is_dir() else ()


def resolve(agent: str | None, project: Path) -> tuple[str, str, bool] | None:
    """(the agent as named, its plugin role, read-only?) for a stackfoundry agent, else None.
    A plugin agent is `stackfoundry:<role>`; a materialized one is `.stackfoundry/agents/<name>.md`, whose role is
    the plugin role its name ends with. A materialized agent a repo keeps only in Claude Code's folder
    (`.claude/agents/<name>.md`) is read from there, so its role rules still apply."""
    if not agent:
        return None
    if agent.startswith(PREFIX):
        role = agent[len(PREFIX):]
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", role):
            return None
        fields = _definition(str(PLUGIN_ROOT / "agents" / f"{role}.md"))
    else:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", agent):
            return None
        role = next((r for r in _plugin_roles() if agent == r or agent.endswith(f"-{r}")), None)
        fields = _definition(str(project / ".stackfoundry" / "agents" / f"{agent}.md"))
        if fields is None and role is not None:
            fields = _definition(str(project / ".claude" / "agents" / f"{agent}.md"))
        role = role or agent
    if fields is None:
        return None
    return agent, role, bool(READ_ONLY.search(str(fields.get("description", ""))))


def _rel(raw: str, base: Path, project: Path) -> str | None:
    """A path argument relative to the project, or None when it lies outside or cannot be told."""
    if not raw or raw.startswith("-") or raw.startswith("~"):
        return None
    if raw.startswith("$") and not re.match(r"^\$(\{PWD\}|PWD)(/|\\|$)", raw):
        return None
    raw = re.sub(r"^\$(\{PWD\}|PWD)", lambda _: str(base), raw)
    from .guard import _win_plain  # lazy: guard imports this module. A stream suffix or trailing dots on Windows
    p = Path(_win_plain(raw))      # name the plain file Windows creates, so the role rules see that name
    p = Path(os.path.normpath(p if p.is_absolute() else base / p))
    try:
        full, root = p.resolve(), project.resolve()
    except OSError:
        return None
    # Compare part by part, folded where the filesystem is case-insensitive (Windows, the default macOS volume): a
    # project path spelled in another case or Unicode form is the same folder there.
    a, b = full.parts, root.parts
    if CASE_INSENSITIVE_FS:
        fold = lambda parts: tuple(unicodedata.normalize("NFC", x).casefold() for x in parts)  # noqa: E731
        a, b = fold(a), fold(b)
    if a == b:
        return "."
    if a[:len(b)] != b:
        return None
    return "/".join(full.parts[len(b):])


def _opaque(raw: str) -> bool:
    """A Windows path shaped like a share or a device (two separators, a host or device name, a separator) that
    still relates to nothing (a `localhost` share, a volume GUID path): it can name a file in the project, so a role
    rule asks rather than let it through. Text such as a `// comment` passed as a cmdlet's value is no such path."""
    from .guard import ON_WINDOWS, _win_plain
    return ON_WINDOWS and re.match(r"[\\/]{2}[^\\/\s]+[\\/]", _win_plain(raw)) is not None


def _control(rel: str | None) -> bool:
    """A control-plane file, or a folder that holds one (`rm -rf .stackfoundry`, `mv .github x`): removing or moving
    the folder changes every file in it. The project root itself is left to the read-only rule."""
    if rel is None:
        return False
    if any(match(rel, g, CASE_INSENSITIVE_FS) for g in CONTROL_PLANE):
        return True
    folder = rel.strip("/")
    if folder in ("", "."):
        return False
    fold = (lambda t: t.casefold()) if CASE_INSENSITIVE_FS else (lambda t: t)  # noqa: E731
    for g in CONTROL_PLANE:
        fixed = g.split("*", 1)[0].rstrip("/")
        if "/" in fixed and fold(fixed).startswith(fold(folder) + "/") or fold(fixed) == fold(folder) and "*" in g:
            return True
    return False


def _owned(role: str, rel: str) -> bool:
    return any(match(rel, g, CASE_INSENSITIVE_FS) for g in ROLE_OUTPUTS.get(role, ()))


# PowerShell parameters: those naming a path the cmdlet writes, those whose value is content, and value-taking ones
# that name neither. Any other `-Name` is read as a switch (it takes no value), so an unknown one never hides a path.
PATH_PARAMS = {"-path", "-literalpath", "-lp", "-pspath", "-destination", "-filepath", "-newname", "-name"}
VALUE_PARAMS = {"-value", "-inputobject"}
LONG_DASHES = ("–", "—", "―")  # en dash, em dash, horizontal bar: PowerShell reads each as `-`
OTHER_VALUE_PARAMS = {"-encoding", "-itemtype", "-type", "-erroraction", "-ea", "-warningaction", "-filter",
                      "-include", "-exclude", "-stream", "-delimiter", "-credential", "-target"}
# Cmdlets whose positional arguments are Path then Value.
VALUE_SECOND = {"set-content", "add-content", "sc", "ac"}
POWERSHELL_FILE = {"remove-item", "move-item", "copy-item", "new-item", "set-content", "add-content", "out-file",
                   "rename-item", "clear-content", "ri", "del", "erase", "mi", "move", "cpi", "copy", "ni", "sc", "ac",
                   "rni", "ren", "rd"}


def _operands(prog: str, args: list[str]) -> list[str]:
    """Every argument that may name a path the command writes, as HEAD read them (each non-option argument), plus the
    value of a colon-bound option (`-Path:.stackfoundry`). Erring toward a target only ever asks more."""
    out = []
    for a in args:
        if a.startswith("-"):  # only an ASCII dash marks an option; a word starting with an en dash is a name
            name, colon, value = a.partition(":")
            if colon and value and len(name) > 1:
                out.append(value)
            continue
        out.append(a)
    return out


def _content(prog: str, args: list[str]) -> set[str]:
    """Arguments that are text the command writes, not a path: a cmdlet's `-Value`/`-InputObject` (and the value
    after Set-Content's path), a sed or perl program. Only the share-shaped path check skips them: every other rule
    still reads them as possible targets, so a misread here can cost at most a share prompt."""
    if prog in ("sed", "perl"):
        return _script_program(args)
    if prog not in POWERSHELL_FILE:
        return set()
    out, positional, named_value, named_path, known, i = set(), [], False, False, True, 0
    while i < len(args):
        a = args[i]
        if a.startswith(LONG_DASHES):  # PowerShell takes `–Path` as `-Path`: whatever it names, positions are unknown
            known = False
            i += 1
            continue
        if a.startswith("-") and len(a) > 1:
            name, colon, value = a.partition(":")
            name = name.lower()
            bound = bool(colon and value)  # `-Path:x`; `-Path: x` (colon, then a space) binds the next word
            if name in VALUE_PARAMS:
                named_value = True
                if bound:
                    out.add(value)
                elif i + 1 < len(args):
                    out.add(args[i + 1])
                    i += 1
            elif name in PATH_PARAMS or name in OTHER_VALUE_PARAMS:
                named_path = named_path or name in PATH_PARAMS
                i += 0 if bound else 1
            else:
                known = False  # an abbreviation or an unlisted parameter: positions can no longer be trusted
            i += 1
            continue
        positional.append(a)
        i += 1
    # Path, then Value, only when no path was named: after `-Path a.txt, x` a positional may continue the path array.
    if prog in VALUE_SECOND and known and not named_value and not named_path and len(positional) >= 2:
        out.add(positional[-1])
    return out


def _script_program(args: list[str]) -> set[str]:
    """sed's or perl's program when it stands as its own word: after `-e`/`--expression`, after a short-flag cluster
    whose first `e` is its last letter (`-pe`), or the first operand when no `-e`/`-f` form names one anywhere: GNU
    sed reorders its arguments, so in `sed -i FILE -e PROG` the operand before `-e` is the file."""
    given = any(_names_program(a) for a in args)
    for i, a in enumerate(args):
        if a in ("-e", "--expression", "-f", "--file"):
            if i + 1 < len(args):
                return {args[i + 1]} if a in ("-e", "--expression") else set()
            return set()
        if _names_program(a):
            letters = a[1:]
            if not a.startswith("--") and letters.find("e") == len(letters) - 1 and i + 1 < len(args):
                return {args[i + 1]}  # `-pe PROG`: the cluster's first `e` is its last letter
        elif not a.startswith("-") and not given:
            return {a}
    return set()


def _names_program(a: str) -> bool:
    """Whether an argument gives sed or perl its program (`-e`, `--expression[=…]`, `-f`, `--file[=…]`, or a short
    cluster with an `e` or `f` in it, `-pe`), so no operand is the program."""
    if a in ("-e", "--expression", "-f", "--file") or a.startswith(("--expression=", "--file=")):
        return True
    return (a.startswith("-") and not a.startswith("--") and len(a) > 1 and not a[1:].startswith("i")
            and ("e" in a[1:] or "f" in a[1:]))


def _changes(argv: list[str]) -> tuple[str, list[str], set[str]] | None:
    """(what, path arguments, content arguments) when one simple command changes files, else None."""
    lead = []
    while argv and argv[0] in REDIRECTS:  # `>f echo x`, and `cmd /c >f echo x`: a redirect before the program
        target = argv[1] if len(argv) > 1 else ""
        if target and not (argv[0] == ">&" and target.isdigit()) and target.lower() not in NULL_SINKS:
            lead.append(target)
        argv = argv[2:]
    if not argv:
        return ("a redirect", lead, set()) if lead else None
    found = _program_changes(argv)
    if lead:
        return (found[0], found[1] + lead, found[2]) if found else ("a redirect", lead, set())
    return found


def _program_changes(argv: list[str]) -> tuple[str, list[str], set[str]] | None:
    prog = shellwords.program(argv[0])
    if prog == "cmd" and len(argv) > 2 and argv[1].lower() in ("/c", "/k"):
        return _changes(argv[2:])  # `cmd /c rd /s /q x` runs the inner command
    args, targets, i = [], [], 1
    while i < len(argv):  # redirects: `> f`, `>> f`, `2> f`, `&> f`; `2>&1` and null sinks write nothing
        tok = argv[i]
        if tok in REDIRECTS:
            if args and args[-1].isdigit():
                args.pop()  # the file descriptor of `2>`
            target = argv[i + 1] if i + 1 < len(argv) else ""
            if target and not (tok == ">&" and target.isdigit()) and target.lower() not in NULL_SINKS:
                targets.append(target)
            i += 2
            continue
        args.append(tok)
        i += 1
    if prog in FILE_PROGRAMS:
        return prog, _operands(prog, args) + targets, _content(prog, args)
    if prog in ("sed", "perl") and any(a.startswith("-i") or a == "--in-place" or (prog == "perl" and
                                                                                    re.match(r"^-\w*i", a))
                                       for a in args):
        return f"{prog} -i", _operands(prog, args) + targets, _content(prog, args)
    if shellwords.git_write(argv):
        return "a git write", ["."] + targets, set()
    if targets:
        return "a redirect", targets, set()
    return None


# The repo's choice per rule (guards.json → roles, read from the project's own file only): "ask" (the default),
# "deny", or "allow", which means the rule has no opinion; it never pre-approves a call. R2 and R4 share a key, and
# a device or network path the guard cannot place counts as possibly the control plane.
POLICY_KEYS = {"readOnlyWrites": "R1", "controlPlane": "R2, R4", "webWrites": "R3"}
POLICY_VALUES = ("ask", "allow", "deny")


def _decision(policy: dict | None, key: str) -> str:
    """The repo's decision for one rule. Anything but a valid value is the default ask, so a typo never loosens."""
    value = policy.get(key) if isinstance(policy, dict) else None
    return value if value in POLICY_VALUES else "ask"


def verdict(kind: str, paths: list[str], command: str, shell: str, base: Path, project: Path,
            agent: str | None, policy: dict | None = None) -> tuple[str, str] | None:
    """(ask | deny, reason) when a role rule applies, else None. `policy` is guards.json → roles: each rule asks
    unless the repo set it to deny or allow (no opinion); the strictest rule that applies wins."""
    who = resolve(agent, project)
    if who is None:
        return None
    name, role, read_only = who
    best: tuple[str, str] | None = None

    def rule(key: str, what: str, ask_tail: str) -> bool:
        """Record one rule that applies; True once a deny settles the call."""
        nonlocal best
        decision = _decision(policy, key)
        if decision == "allow":
            return False
        reason = (f"{what}; this repo's .stackfoundry/guards.json sets roles.{key} to deny" if decision == "deny"
                  else f"{what}; {ask_tail}")
        if best is None or (decision == "deny" and best[0] != "deny"):
            best = (decision, reason)
        return decision == "deny"

    if kind == "edit":
        for raw in paths:
            rel = _rel(raw, base, project)
            if rel is None:
                if _opaque(raw) and rule("controlPlane", f"{name} is writing {raw}, a device or network path the "
                                         "guard cannot place inside or outside the project",
                                         "allow it only if you asked for that file"):
                    return best
                continue
            if _control(rel) and not _owned(role, rel) and rule(
                    "controlPlane", f"{name} is changing {rel}, part of the stackfoundry control plane that steers "
                    "every later session", "allow it only if you asked this agent to change it"):
                return best
            if role in WEB_ROLES and not _owned(role, rel) and rule(
                    "webWrites", f"{name} reads the web and writes only its own output; it is writing {rel}",
                    "allow it only if you asked for that file"):
                return best
        return best
    parts = shellwords.segments(command, shell)
    if parts is None:
        if read_only:
            rule("readOnlyWrites", f"{name} is read-only and this command could not be read",
                 "allow it only if it changes nothing")
        return best
    for argv in parts:
        changed = _changes(argv) if argv else None
        if not changed:
            continue
        what, targets, content = changed
        rels = [_rel(t, base, project) for t in targets]
        if any(r is None and t not in content and _opaque(t) for r, t in zip(rels, targets)) and rule(
                "controlPlane", f"{name} is changing a device or network path with {what} that the guard cannot "
                "place inside or outside the project", "allow it only if you asked for that change"):
            return best
        if any(_control(r) and not _owned(role, r) for r in rels) and rule(
                "controlPlane", f"{name} is changing the stackfoundry control plane with {what}",
                "allow it only if you asked this agent to change it"):
            return best
        if read_only and any(r is not None for r in rels) and rule(
                "readOnlyWrites", f"{name} is read-only, and this command changes files in the project ({what})",
                "allow it only if you asked for that change"):
            return best
    return best
