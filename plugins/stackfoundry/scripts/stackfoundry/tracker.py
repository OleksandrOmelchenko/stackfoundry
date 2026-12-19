"""Tracker parsing and `stackfoundry tracker check|parse|next-id|mark|sync`.

`check`, `parse` and `next-id` are read-only. `mark` and `sync` show their change, and write only with `--write`: the
tracker named, and its existing row in the README.md beside it. They do the bookkeeping that has one right result
(the next free id, a marker, the banner, the index row); severity, findings, verdicts and reasons are the caller's.

Formats (reference/trackers/):

Bug report
    **Open:** 🔴 B1 · 🟡 B3, B4          (or **Open:** none)
    ### B1 🔴 ⬜ OPEN — short title
  Markers: ⬜ OPEN · ⚠️ PARTIAL (both open) · ✅ FIXED · 🚫 WONT-FIX. Severity: 🔴 · 🟡 · 🔵.

Test design
    **Open:** TD-1, TD-3 · **Questions:** Q1
    | TD-1 | behaviour | technique | layer | oracle | ⬜ |
  Status (last cell): ⬜ to write · ✍️ written · ✅ reviewed sound · ⚠️ flagged · ❓ question · ⏸ quarantined ·
  🚫 dropped. Open = anything but ✅ and 🚫.

A finding id is upper-case letters and digits in parts joined by `-`, optionally several joined by `/` (`B1`,
`PAY-1`, `UI-FOCUS-2`, `B7/B12`), and holds at least one digit, so banner words (`OPEN`, `PARTIAL`) never
read as ids. In a banner, a token that is no finding id of the file reads as its `-`/`/` parts (`B1/B2` is two ids).

The banner lists open ids, never tallies: a count goes stale the moment one finding moves.
"""
from __future__ import annotations

import difflib
import glob
import json
import re
from pathlib import Path

from .fsutil import atomic_write

SEVERITIES = ("🔴", "🟡", "🔵")
OPEN_MARKERS = ("⬜", "⚠️", "⚠")
CLOSED_MARKERS = ("✅", "🚫")
_PART = r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*"
ID_TOKEN = rf"{_PART}(?:/{_PART})*"
FINDING = re.compile(rf"^#{{2,4}}\s+({ID_TOKEN})\s+(🔴|🟡|🔵)\s+(⬜|⚠️|⚠|✅|🚫)")
TD_ROW = re.compile(r"^\|\s*(TD-\d+)\s*\|(.*)\|\s*$")
TD_STATUS = ("⬜", "✍️", "✍", "✅", "⚠️", "⚠", "❓", "⏸️", "⏸", "🚫")
BANNER = re.compile(r"^\*\*Open:\*\*\s*(.*)$")
TALLY = re.compile(r"\b\d+\s+(?:open|fixed|closed|findings?|rows?|partial)\b", re.I)
ID = re.compile(rf"\b{ID_TOKEN}\b")
DIGIT = re.compile(r"\d")
HEADING_ID = re.compile(rf"^#{{2,6}}\s+({ID_TOKEN})(?=\s|$)")  # looser than FINDING: a malformed finding's id is used too
PREFIX = re.compile(r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)*-?")
MARKER_WORD = re.compile(r"(⬜|⚠️|⚠|✅|🚫)(?:\s*(?:OPEN|PARTIAL|FIXED|WONT-FIX)\b)?")
UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")
# A banner wrapped by hand: a line of nothing but severities, ids and separators. Its ids must not survive a rebuild.
BANNER_REST = re.compile(r"^(?=.*\d)[🔴🟡🔵·,/A-Z0-9\s-]+$")

# Statuses are words on the command line, so no emoji has to pass through a shell.
FINDING_STATUS = {"open": "⬜ OPEN", "partial": "⚠️ PARTIAL", "fixed": "✅ FIXED", "wont-fix": "🚫 WONT-FIX"}
ROW_STATUS = {"todo": "⬜", "written": "✍️", "sound": "✅", "flagged": "⚠️", "question": "❓", "quarantined": "⏸",
              "dropped": "🚫"}
NEEDS_NOTE = {"written": "`path::TestName`", "flagged": "the verdict and a reason",
              "quarantined": "owner, issue and expiry", "dropped": "the reason"}
STATE_WORDS = {"open", "partial", "closed"}


def kind_of(text: str) -> str:
    if any(TD_ROW.match(line) for line in text.splitlines()):
        return "test-design"
    return "bug-report"


def parse_bug_report(text: str) -> dict:
    findings = []
    banner = None
    for n, line in enumerate(text.splitlines(), start=1):
        if banner is None and (b := BANNER.match(line)):
            banner = {"line": n, "text": b.group(1)}
        if (m := FINDING.match(line)) and DIGIT.search(m.group(1)):
            marker = m.group(3)
            findings.append({"id": m.group(1), "severity": m.group(2), "marker": marker, "line": n,
                             "open": marker in OPEN_MARKERS})
    return {"kind": "bug-report", "banner": banner, "items": findings}


def parse_test_design(text: str) -> dict:
    rows = []
    banner = None
    for n, line in enumerate(text.splitlines(), start=1):
        if banner is None and (b := BANNER.match(line)):
            banner = {"line": n, "text": b.group(1)}
        if m := TD_ROW.match(line):
            cells = [c.strip() for c in m.group(2).split("|")]
            last = cells[-1] if cells else ""
            status = next((s for s in TD_STATUS if last.startswith(s)), None)
            rows.append({"id": m.group(1), "status": status, "line": n,
                         "open": status not in ("✅", "🚫")})
    return {"kind": "test-design", "banner": banner, "items": rows}


def parse(text: str) -> dict:
    return parse_test_design(text) if kind_of(text) == "test-design" else parse_bug_report(text)


def is_tracker(text: str) -> bool:
    """A file with findings, test-design rows or an Open banner. Index READMEs, templates and ledgers such as
    deferred-upgrades.md are not trackers and have nothing to check."""
    doc = parse(text)
    return bool(doc["items"]) or doc["banner"] is not None


def banner_ids(text: str, known: set[str]) -> list[str]:
    """The ids a banner segment names: a token that is a finding id of the file as is, any other split into its
    `-`/`/` parts, keeping only those with a digit (so `B1/B2` and `B1-B3` read as before ids could hold `-`)."""
    out: list[str] = []
    for token in ID.findall(text):
        if token in known:
            out.append(token)
        else:
            out += [p for p in re.split(r"[-/]", token) if DIGIT.search(p) and re.fullmatch(_PART, p)]
    return out


def check(text: str) -> list[str]:
    doc = parse(text)
    problems: list[str] = []
    items = doc["items"]
    if not items and doc["banner"] is None:
        return problems
    ids = [i["id"] for i in items]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        problems.append(f"duplicate ids: {', '.join(dupes)}")
    if doc["kind"] == "test-design":
        bad = [i["id"] for i in items if i["status"] is None]
        if bad:
            problems.append(f"rows without a status marker in the last cell: {', '.join(bad)}")
    open_ids = {i["id"] for i in items if i["open"]}
    banner = doc["banner"]
    if banner is None:
        problems.append("no '**Open:**' banner")
        return problems
    btext = banner["text"]
    if TALLY.search(btext):
        problems.append(f"line {banner['line']}: the banner carries a tally ({TALLY.search(btext).group(0)!r}); list open ids")
    open_part = btext.split("**Questions:**")[0]
    known = set(ids)
    listed = set(banner_ids(open_part, known))
    if open_part.strip().lower().startswith("none"):
        listed = set()
    if listed - open_ids:
        problems.append(f"banner lists ids that are not open: {', '.join(sorted(listed - open_ids))}")
    if open_ids - listed:
        problems.append(f"open ids missing from the banner: {', '.join(sorted(open_ids - listed))}")
    if doc["kind"] == "bug-report":
        for item in items:
            if not item["open"]:
                continue
            seg = re.search(re.escape(item["severity"]) + r"([^🔴🟡🔵]*)", open_part)
            if item["id"] in listed and (seg is None or item["id"] not in banner_ids(seg.group(1), known)):
                problems.append(f"{item['id']} is listed under the wrong severity in the banner")
    return problems


def _natural(item_id: str) -> list:
    return [(1, int(p), "") if p.isdecimal() else (0, 0, p) for p in re.split(r"(\d+)", item_id) if p]


def open_list(doc: dict) -> str:
    """The open ids as a banner lists them: by severity for findings, plain for test-design rows, or `none`."""
    items = sorted((i for i in doc["items"] if i["open"]), key=lambda i: _natural(i["id"]))
    if doc["kind"] == "test-design":
        return ", ".join(i["id"] for i in items) or "none"
    groups = [(s, [i["id"] for i in items if i["severity"] == s]) for s in SEVERITIES]
    return " · ".join(f"{s} {', '.join(ids)}" for s, ids in groups if ids) or "none"


def _questions(doc: dict) -> str:
    """The banner's `**Questions:**` text, which only the author can derive, or an empty string."""
    return doc["banner"]["text"].partition("**Questions:**")[2].strip() if doc["banner"] else ""


def _require_tracker(text: str) -> dict:
    if not is_tracker(text):
        raise ValueError("not a tracker (no findings, test-design rows or Open banner)")
    doc = parse(text)
    ids = [i["id"] for i in doc["items"]]
    if dupes := sorted({i for i in ids if ids.count(i) > 1}, key=_natural):
        raise ValueError(f"duplicate ids: {', '.join(dupes)}; give each item its own id first")
    return doc


def sync_text(text: str) -> str:
    """`text` with its Open banner rebuilt from the items' markers, or added under the title when it has none."""
    doc = _require_tracker(text)
    lines = text.splitlines(keepends=True)
    questions = _questions(doc)
    banner = f"**Open:** {open_list(doc)}" + (f" · **Questions:** {questions}" if questions else "")
    if doc["banner"] is None:
        title = next((n for n, line in enumerate(lines) if line.startswith("# ")), None)
        if title is None:
            raise ValueError("no '**Open:**' banner, and no '# ' title to put one under")
        lines[title] = lines[title].rstrip("\n") + "\n"
        lines.insert(title + 1, f"\n{banner}\n")
        return "".join(lines)
    at = doc["banner"]["line"] - 1
    end = at + 1
    while not questions and end < len(lines) and BANNER_REST.match(lines[end]):
        end += 1
    lines[at:end] = [banner + ("\n" if lines[end - 1].endswith("\n") else "")]
    return "".join(lines)


def mark_text(text: str, item_id: str, status: str, note: str | None = None) -> str:
    """`text` with one item's marker set. The banner is not touched: follow with `sync_text`."""
    doc = _require_tracker(text)
    item = next((i for i in doc["items"] if i["id"] == item_id), None)
    if item is None:
        raise ValueError(f"no item {item_id}; ids here: {', '.join(i['id'] for i in doc['items']) or 'none'}")
    findings = doc["kind"] == "bug-report"
    allowed = FINDING_STATUS if findings else ROW_STATUS
    if status not in allowed:
        raise ValueError(f"{status!r} is not a status of a {'finding' if findings else 'test-design row'}: "
                         f"{', '.join(allowed)}")
    lines = text.splitlines(keepends=True)
    line = lines[item["line"] - 1]
    if findings:
        if note is not None:
            raise ValueError("--note is for test-design rows; write a finding's remainder or reason in its body")
        lines[item["line"] - 1] = MARKER_WORD.sub(lambda _: allowed[status], line, count=1)
        return "".join(lines)
    note = None if note is None else note.strip()
    if status in NEEDS_NOTE and not note:
        raise ValueError(f"{status} needs --note: {NEEDS_NOTE[status]}")
    if note and ("|" in note or len(note.splitlines()) > 1):
        raise ValueError("--note goes into a table cell: no '|' and no line break")
    pipes = [m.start() for m in UNESCAPED_PIPE.finditer(line)]
    start, end = pipes[-2] + 1, pipes[-1]
    if note is None and status == "sound" and item["status"] in ("✍️", "✍"):
        note = line[start:end].strip()[len(item["status"]):].strip()  # a reviewed row keeps naming its test
    lines[item["line"] - 1] = f"{line[:start]} {allowed[status]}{' ' + note if note else ''} {line[end:]}"
    return "".join(lines)


def _cells(line: str) -> list[str]:
    return [c.strip() for c in UNESCAPED_PIPE.split(line.strip())[1:-1]]


def index_text(readme: str, name: str, tracker_text: str) -> str | None:
    """`readme` with the Open cell (and a finding tracker's State word) of `name`'s row current; None with no row."""
    doc = parse(tracker_text)
    lines = readme.splitlines(keepends=True)
    link = re.compile(rf"\]\(<?(?:\./)?{re.escape(name)}>?(?:#[^)]*)?\)")
    header: list[str] = []
    for n, line in enumerate(lines):
        if not line.lstrip().startswith("|"):
            header = []
            continue
        cells = _cells(line)
        if not header:
            header = cells
            continue
        if "Open" not in header or len(cells) != len(header) or not link.search(line):
            continue
        questions = _questions(doc)
        cells[header.index("Open")] = open_list(doc) + (
            f" · {questions}" if questions and questions.lower() != "none" else "")
        if doc["kind"] == "bug-report" and "State" in header:
            state = header.index("State")
            if cells[state] in STATE_WORDS:  # open or partial is the author's word; only closed is derived
                anything_open = any(i["open"] for i in doc["items"])
                cells[state] = ("open" if cells[state] == "closed" else cells[state]) if anything_open else "closed"
        new = f"| {' | '.join(cells)} |" + ("\n" if line.endswith("\n") else "")
        if _cells(new) != _cells(line):
            lines[n] = new
        return "".join(lines)
    return None


def next_id(prefix: str, texts: list[str]) -> str:
    """The id after the highest one any heading, row or banner of `texts` uses with this prefix. `PAY` also finds
    `PAY-3` and answers in that form."""
    if not PREFIX.fullmatch(prefix):
        raise ValueError(f"{prefix!r} is not an id prefix: upper-case letters and digits, in parts joined by '-'")
    used: set[str] = set()
    for text in texts:
        for line in text.splitlines():
            if m := HEADING_ID.match(line):
                used.update(m.group(1).split("/"))
            elif m := TD_ROW.match(line):
                used.add(m.group(1))
            elif m := BANNER.match(line):
                used.update(p for token in ID.findall(m.group(1)) for p in token.split("/"))
    numbered = re.compile(rf"({re.escape(prefix)}-?)(\d+)")
    hits = [(int(m.group(2)), m.group(1)) for i in used if (m := numbered.fullmatch(i))]
    number, stem = max(hits, default=(0, prefix))
    return f"{stem}{number + 1}"


def _files(patterns: list[str]) -> list[Path]:
    """The trackers named: files, folders, or globs (PowerShell and cmd pass a glob on unexpanded). An index README
    holds example ids, so it never counts. A glob may match nothing; a plain path must exist."""
    out: set[Path] = set()
    for pattern in patterns:
        path = Path(pattern)
        if path.is_dir():
            out.update(path.glob("*.md"))
        elif path.exists():
            out.add(path)
        elif glob.has_magic(pattern):
            out.update(p for p in map(Path, glob.glob(pattern)) if p.is_file())
        else:
            raise ValueError(f"{pattern}: no such file or folder")
    return sorted(p for p in out if p.name.lower() != "readme.md")


def _load(path: Path) -> tuple[str, str]:
    """A file's text with LF endings, and the line ending to write it back with."""
    raw = path.read_bytes()
    crlf = raw.count(b"\r\n") > raw.count(b"\n") // 2
    return raw.decode("utf-8-sig").replace("\r\n", "\n"), "\r\n" if crlf else "\n"


def _update(args) -> int:
    """`mark` and `sync`: work out both files first, so a refusal leaves both untouched."""
    path = Path(args.file)
    if path.name.lower() == "readme.md":
        raise ValueError(f"{args.file}: an index, not a tracker; name the report, and its row here follows")
    before, newline = _load(path)
    try:
        after = mark_text(before, args.id, args.status, args.note) if args.action == "mark" else before
        after = sync_text(after)
    except ValueError as exc:
        raise ValueError(f"{args.file}: {exc}") from exc
    changes = [(path, before, after, newline)]
    readme = path.parent / "README.md"
    row = None
    if readme.is_file():
        index, index_newline = _load(readme)
        row = index_text(index, path.name, after)
        if row is not None:
            changes.append((readme, index, row, index_newline))
    for target, old, new, eol in changes:
        if old == new:
            print(f"{target.as_posix()}: already current")
            continue
        if args.write:
            atomic_write(target, new, eol)
        print(f"{'wrote' if args.write else 'would write'} {target.as_posix()}")
        for d in list(difflib.unified_diff(old.splitlines(), new.splitlines(), n=0, lineterm=""))[2:]:
            if not d.startswith("@@"):
                print(f"  {d}")
    if row is None:
        print(f"{readme.as_posix()}: no index row for {path.name}; add one")
    problems = check(after)
    for p in problems:
        print(f"{args.file}: {p}")
    return 1 if problems else 0


def main(args) -> int:
    if args.action in ("mark", "sync"):
        return _update(args)
    if args.action == "next-id":
        print(next_id(args.prefix, [_load(p)[0] for p in _files(args.files)]))
        return 0
    text = Path(args.file).read_text(encoding="utf-8")
    if args.action == "parse":
        print(json.dumps(parse(text), indent=2, ensure_ascii=False))
        return 0
    if not is_tracker(text):
        print(f"{args.file}: not a tracker (no findings, test-design rows or Open banner); nothing to check")
        return 0
    problems = check(text)
    for p in problems:
        print(f"{args.file}: {p}")
    if not problems:
        print(f"{args.file}: ok")
    return 1 if problems else 0
