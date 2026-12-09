"""Path globs as the profile writes them: forward slashes, `**` spans directories, `*` and `?` stay within one.

`src/api/**` matches everything under `src/api/`; `**/*.cs` matches a `.cs` file at any depth, the top level
included; a pattern without a slash (`*.md`) matches the file name at any depth, and a leading slash (`/*.md`)
anchors the pattern at the repo root, both as in .gitignore.

The guard matches with `ignore_case=CASE_INSENSITIVE_FS`: on Windows and macOS `APP/Generated/x.py` is the same file
as `app/generated/x.py`, and a case-sensitive match would let an edit through.
"""
from __future__ import annotations

import os
import re
import sys
from functools import lru_cache

CASE_INSENSITIVE_FS = os.name == "nt" or sys.platform == "darwin"


def normalize(path: str) -> str:
    p = path.replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p.lstrip("/")


@lru_cache(maxsize=1024)
def _scan(pattern: str) -> tuple[tuple[str, object], ...]:
    """The glob as tokens: ("dir",) for `**/` (nothing, or anything ending in `/`), ("any",) for `**`, ("seg",) for
    `*`, ("one",) for `?`, ("class", regex class body), ("alt", alternatives) for `{a,b}`, ("lit", text)."""
    raw = pattern.replace("\\", "/")
    while raw.startswith("./"):
        raw = raw[2:]
    anchored = raw.startswith("/")
    pat = raw.lstrip("/")
    if not anchored and "/" not in pat.rstrip("/"):
        pat = "**/" + pat
    if pat.endswith("/"):
        pat += "**"
    out: list[tuple[str, object]] = []
    i = 0
    while i < len(pat):
        c = pat[i]
        if pat.startswith("**/", i):
            out.append(("dir", None))
            i += 3
        elif pat.startswith("**", i):
            out.append(("any", None))
            i += 2
        elif c == "*":
            out.append(("seg", None))
            i += 1
        elif c == "?":
            out.append(("one", None))
            i += 1
        elif c == "[" and pat.find("]", i + 1) != -1:
            j = pat.find("]", i + 1)
            body = pat[i + 1:j]
            if body.startswith("!"):
                body = "^" + body[1:]
            out.append(("class", body.replace("\\", "\\\\")))
            i = j + 1
        elif c == "{" and pat.find("}", i + 1) != -1:
            j = pat.find("}", i + 1)
            out.append(("alt", tuple(pat[i + 1:j].split(","))))
            i = j + 1
        else:
            if out and out[-1][0] == "lit":
                out[-1] = ("lit", out[-1][1] + c)
            else:
                out.append(("lit", c))
            i += 1
    return tuple(out)


_REGEX = {"dir": "(?:.*/)?", "any": ".*", "seg": "[^/]*", "one": "[^/]"}


@lru_cache(maxsize=1024)
def compile_glob(pattern: str, ignore_case: bool = False) -> re.Pattern[str]:
    """The glob as a regex, for callers that need one; it raises re.error where a character class is malformed.
    `match` does not use it: `re` backtracks, and a glob such as `{a,a}{a,a}…` or many `**` takes seconds."""
    parts = []
    for kind, arg in _scan(pattern):
        if kind == "class":
            parts.append("[" + str(arg) + "]")
        elif kind == "alt":
            parts.append("(?:" + "|".join(re.escape(a) for a in arg) + ")")
        elif kind == "lit":
            parts.append(re.escape(str(arg)))
        else:
            parts.append(_REGEX[kind])
    return re.compile("".join(parts), re.IGNORECASE if ignore_case else 0)


@lru_cache(maxsize=1024)
def _char_class(body: str, ignore_case: bool) -> re.Pattern[str]:
    return re.compile("[" + body + "]", re.IGNORECASE if ignore_case else 0)


def _same_char(a: str, b: str, ignore_case: bool) -> bool:
    return a == b or (ignore_case and (a.lower() == b.lower() or a.upper() == b.upper()))


def _at(path: str, i: int, text: str, ignore_case: bool) -> bool:
    if not ignore_case:
        return path.startswith(text, i)
    return i + len(text) <= len(path) and all(_same_char(path[i + k], ch, True) for k, ch in enumerate(text))


def match(path: str, pattern: str, ignore_case: bool = False) -> bool:
    """Whether the whole path matches the glob. It never backtracks: it tracks every position the glob so far can
    reach, one token at a time, so the cost is bounded by path length times glob length whatever the glob (the guard
    matches repo-supplied globs inside the hook's timeout). `*` matches within one path segment and `**` across
    segments, newlines included. A malformed character class raises re.error."""
    p = normalize(path)
    n = len(p)
    reach = {0}
    for kind, arg in _scan(pattern):
        nxt: set[int] = set()
        if kind in ("any", "seg", "dir"):
            start = min(reach)
            on = False
            for j in range(start, n + 1):
                if kind == "dir":
                    if j in reach:
                        nxt.add(j)
                    elif on and p[j - 1] == "/":
                        nxt.add(j)
                    on = True
                    continue
                if j in reach:
                    on = True
                if on:
                    nxt.add(j)
                if kind == "seg" and j < n and p[j] == "/":
                    on = False
        elif kind == "lit" or kind == "alt":
            texts = (arg,) if kind == "lit" else arg
            for i in reach:
                for text in texts:  # type: ignore[union-attr]
                    if _at(p, i, str(text), ignore_case):
                        nxt.add(i + len(str(text)))
        else:  # one character: `?` or a class
            rx = _char_class(str(arg), ignore_case) if kind == "class" else None
            for i in reach:
                if i < n and (p[i] != "/" if rx is None else rx.fullmatch(p[i]) is not None):
                    nxt.add(i + 1)
        if not nxt:
            return False
        reach = nxt
    return n in reach


def match_any(path: str, patterns: list[str] | tuple[str, ...]) -> bool:
    return any(match(path, p) for p in patterns or ())
