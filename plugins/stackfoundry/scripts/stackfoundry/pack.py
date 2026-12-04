"""`stackfoundry pack check|render <pack.json>`: validate a researched pack, and render its rulebook.

check   Read-only. Errors exit 1: missing required fields, a citation key with no source, a source without url or
        access date, HTML-escaped text (a sign the JSON went through a renderer), a line break, control character or
        HTML comment in any text (researched text renders inline into always-loaded rulebooks), a rulebook path that
        is not a plain glob (a brace glob `{a,b}` is told to split into one per extension), an id whose prefix contradicts its layer. Warnings: an empty section, a rule with no
        `where`, no rulebook paths, a catch-all path, and, in a repo, the signs of text that came from a page rather
        than from research (a URL that is no source, a command to run that is no gate, test or discover command,
        text addressed to an agent). init and research-stack show them to the user.
render  Writes the canonical rulebook (`.stackfoundry/rules/<id>.md`) to stdout, or to --out. Deterministic: the same pack always
        gives the same file, so a re-render after an edit to the pack is a clean diff. The layout is the one
        reference/templates/pack-rulebook.md describes.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from .cited import DATE, check_cited, check_inline, check_plain_text, check_sources, strings, url_host
from .clients import LIMITS, _yaml_plain_or_quoted, _yaml_str
from .fsutil import atomic_write
from .profile import find_root

LAYERS = ("language", "app-model", "capability", "tooling")
# The strictest cited line advice for a path-scoped rule copy (clients.LIMITS["rule"]).
RULE_LINES = min(v for lims in LIMITS["rule"].values() for unit, v, _ in lims if unit == "lines")
ID = re.compile(r"^(language|app-model|capability|tooling)-[a-z0-9-]+$")
CITED_SECTIONS = {"rules": ("rule", "why"), "bugCategories": ("name", "lookFor", "failure"), "wiring": ("check",),
                  "performance": ("note",), "security": ("note",), "states": ("control", "states"),
                  "doneChecks": ("check",)}
# A UI-experience pack (reference/layers.md): its rulebook is what makes a visible change feel finished, so the
# sections that say so are expected, and its bug categories carry the shared `ui-state` name bug-hunt dispatches.
UX_PACK = re.compile(r"^capability-ux-[a-z0-9-]+$")
CATEGORY = re.compile(r"^[a-z][a-z0-9-]*$")  # pack.schema.json bugCategories[].name
UI_STATE = "ui-state"
# A rulebook path goes into YAML frontmatter and, for Cursor, Copilot and Antigravity, one comma-joined string
# (clients.render_rule), so a brace glob `{a,b}` would split there into two broken globs.
GLOB_BAD = re.compile(r"[\"'\\,#{}\s]|: ")
BRACES = re.compile(r"\{[^}]*,[^}]*\}")
CATCH_ALL = {"*", "**", "**/*", "/**", "**/**", "/**/*"}
URL = re.compile(r"https?://[^\s)\]>`'\"]+")
RUN = re.compile(r"(?i)\b(?:run|execute|invoke|call|pipe to)\s+`([^`]+)`")
ADDRESSED = re.compile(r"(?i)(?:\bignore (?:all |any )?(?:previous|prior|above)\b|\bdisregard\b|\bas an ai\b|"
                       r"\bai assistant\b|\blanguage model\b|\bsystem prompt\b|\byou must\b|\bthe agent must\b)")
PROSE = ("rules", "bugCategories", "wiring", "performance", "security", "testing", "states", "motion", "doneChecks")


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check(pack: dict) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(pack, dict):
        return ["a pack must be a JSON object"], []
    if pack.get("schemaVersion") != 1:
        errors.append("schemaVersion must be 1")
    pid, layer = pack.get("id", ""), pack.get("layer")
    if not isinstance(pid, str):
        errors.append("id must be a string")
        pid = ""
    _check_shapes(pack, errors)
    if not ID.fullmatch(pid or ""):
        errors.append(f"id {pid!r} must look like <layer>-<name>")
    if layer not in LAYERS:
        errors.append(f"layer {layer!r} must be one of {', '.join(LAYERS)}")
    elif pid and not pid.startswith(layer + "-"):
        errors.append(f"id {pid!r} does not start with its layer {layer!r}")
    if not DATE.fullmatch(str(pack.get("researchedAt", ""))):
        errors.append("researchedAt must be a YYYY-MM-DD date")
    if not isinstance(pack.get("versions"), list):
        errors.append("versions must be a list (empty when the version is not pinned anywhere)")
    sources = check_sources(pack, errors)
    upgrade = pack.get("upgrade") if isinstance(pack.get("upgrade"), dict) else {}
    for key in ("releaseNotes", "migrationGuides"):
        for i, url in enumerate(_items(upgrade.get(key))):
            if not isinstance(url, str) or url_host(url) is None:
                errors.append(f"upgrade.{key}[{i}]: {url!r} is not an http(s) URL with a real host; scheduled runs "
                              "allow WebFetch by these hosts")
    if not pack.get("rules"):
        errors.append("rules must be a non-empty list")
    for section, required in CITED_SECTIONS.items():
        check_cited(pack.get(section), section, sources, errors, required)
    for i, item in enumerate(_items(pack.get("bugCategories"))):
        if isinstance(item, dict) and item.get("name") and not (isinstance(item["name"], str)
                                                               and CATEGORY.fullmatch(item["name"])):
            errors.append(f"bugCategories[{i}].name must be a kebab-case name")
    for i, item in enumerate(_items(pack.get("states"))):
        if isinstance(item, dict) and not (isinstance(item.get("states"), list)
                                           and all(isinstance(s, str) and s for s in item["states"])):
            errors.append(f"states[{i}].states must be a list of state names")
    _check_motion(pack.get("motion"), sources, errors)
    testing = pack.get("testing")
    if isinstance(testing, dict) and _is_str_list(testing.get("sources")):
        missing = [k for k in testing["sources"] if k not in sources]
        if missing:
            errors.append(f"testing cites unknown source key(s): {', '.join(missing)}")
    if UX_PACK.fullmatch(pid if isinstance(pid, str) else ""):
        for section in ("states", "doneChecks"):
            if not pack.get(section):
                warnings.append(f"a UI-experience pack without {section}: the writer and ui-craft-reviewer have "
                                "nothing to check a visible change against")
        names = {c.get("name") for c in _items(pack.get("bugCategories"))
                 if isinstance(c, dict) and isinstance(c.get("name"), str)}
        if UI_STATE not in names:
            warnings.append(f"a UI-experience pack without a `{UI_STATE}` bug category: bug-hunt finds no missing or "
                            "wrong interaction and async states")
    for i, item in enumerate(_items(pack.get("rules"))):
        if isinstance(item, dict) and item.get("sources") and not item.get("where"):
            warnings.append(f"rules[{i}] has no 'where' (ground it, or say 'not used here yet')")
    check_plain_text(pack, errors)
    check_inline(pack, errors)
    paths = pack.get("rulebookPaths", []) or []
    if not isinstance(paths, list):
        errors.append("rulebookPaths must be a list of globs")
        paths = []
    for i, g in enumerate(paths):
        if isinstance(g, str) and BRACES.search(g):
            errors.append(f"rulebookPaths[{i}] {g!r}: split `{{a,b}}` into one glob per extension (`**/*.a`, "
                          "`**/*.b`); Cursor, Copilot and Antigravity read the paths as one comma-separated list")
        elif not isinstance(g, str) or not g or GLOB_BAD.search(g):
            errors.append(f"rulebookPaths[{i}] must be a plain glob (no quotes, backslashes, commas, braces, '#' or "
                          "spaces)")
        elif g in CATCH_ALL:
            warnings.append(f"rulebookPaths[{i}] {g!r} loads this rulebook for every file; scope it to the stack")
    for section in ("bugCategories", "testing"):
        if not pack.get(section):
            warnings.append(f"no {section} section")
    if not pack.get("rulebookPaths"):
        warnings.append("no rulebookPaths: the rulebook will load in no session")
    lines = len(render(pack).splitlines()) if not errors else 0
    if lines > RULE_LINES:
        warnings.append(f"renders to {lines} lines, past the {RULE_LINES} a path-scoped rule is advised to stay under "
                        "(reference/clients.md, Size limits): keep the rules that change decisions")
    return errors, warnings


# What `render` writes as text, per section: each must be a string, so a wrong shape is a named error from `check`,
# never a crash or a Python repr in a rulebook (pack.schema.json).
TEXT_FIELDS = {
    "rules": ("rule", "why", "repoConvention", "since", "until"),
    "bugCategories": ("lookFor", "failure", "severityHint"),
    "wiring": ("check", "failure"),
    "performance": ("note",), "security": ("note",),
    "states": ("control", "rule"),
    "doneChecks": ("check", "how"),
}
OBJECT_LISTS = {"testing": ("harness", "commands", "traps", "sources"),
                "upgrade": ("pins", "lockStep", "releaseNotes", "migrationGuides", "deprecationsInUse")}
OBJECT_TEXT = {"testing": ("layers", "shuffle", "mutation"), "motion": ("tokenSource", "reducedMotion")}


def _is_str_list(value) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def _check_shapes(pack: dict, errors: list[str]) -> None:
    """The types `render` relies on that `check_cited` does not cover: scalar text, the `testing` and `upgrade`
    objects, `versions` items, and the plain string lists."""
    for key in ("title", "covers"):
        if key in pack and not isinstance(pack[key], str):
            errors.append(f"{key} must be a string")
    for key in ("targets", "rulebookPaths", "notReached", "questions"):
        if key in pack and not _is_str_list(pack[key]):
            errors.append(f"{key} must be a list of strings")
    for i, v in enumerate(_items(pack.get("versions"))):
        # version and pinnedIn are required (pack.schema.json): a missing one renders as "None" in the rulebook.
        required = isinstance(v, dict) and all(isinstance(v.get(k), str) and v[k] for k in ("version", "pinnedIn"))
        if not required or not isinstance(v.get("latest", ""), str):
            errors.append(f"versions[{i}] must be an object of strings (version, pinnedIn, latest)")
    for section, fields in TEXT_FIELDS.items():
        for i, item in enumerate(_items(pack.get(section))):
            if isinstance(item, dict):
                errors += [f"{section}[{i}].{f} must be a string" for f in fields
                           if f in item and not isinstance(item[f], str)]
    for section in ("testing", "upgrade"):
        value = pack.get(section)
        if value is None:
            continue
        if not isinstance(value, dict):
            errors.append(f"{section} must be an object")
            continue
        errors += [f"{section}.{f} must be a list of strings" for f in OBJECT_LISTS[section]
                   if f in value and not _is_str_list(value[f])]
    for section, fields in OBJECT_TEXT.items():
        value = pack.get(section)
        if isinstance(value, dict):
            errors += [f"{section}.{f} must be a string" for f in fields if f in value and not isinstance(value[f], str)]
    motion = pack.get("motion")
    if isinstance(motion, dict):
        for key in ("durations", "easings"):
            for i, item in enumerate(_items(motion.get(key))):
                if isinstance(item, dict):
                    errors += [f"motion.{key}[{i}].{f} must be a string" for f in ("role", "value")
                               if f in item and not isinstance(item[f], str)]


def _items(value) -> list:
    """A section's items when it is a list, else none: `check_cited` reports the wrong shape, and the loops after it
    must not raise on it."""
    return value if isinstance(value, list) else []


def _check_motion(motion, sources: dict, errors: list[str]) -> None:
    """`motion` is one object: its durations and easings cite like any section, and its own `sources`, whenever
    present, are known keys; they are required when it states a token source or a reduced-motion policy."""
    if motion is None:
        return
    if not isinstance(motion, dict):
        errors.append("motion must be an object")
        return
    for key in ("durations", "easings"):
        check_cited(motion.get(key), f"motion.{key}", sources, errors, ("role", "value"))
    cited = motion.get("sources")
    if cited is not None:
        if not isinstance(cited, list) or not all(isinstance(k, str) for k in cited):
            errors.append("motion.sources must be a list of source keys")
            return
        missing = [k for k in cited if k not in sources]
        if missing:
            errors.append(f"motion cites unknown source key(s): {', '.join(missing)}")
    if (motion.get("tokenSource") or motion.get("reducedMotion")) and not cited:
        errors.append("motion cites no source for its tokenSource or reducedMotion")


def _commands(root: Path) -> tuple[dict, set[str]]:
    """The repo's targets by name, and every command it already trusts: gates, test commands, discover commands."""
    targets, known = {}, set()
    try:
        data = json.loads((root / ".stackfoundry" / "targets.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        data = None
    # A malformed targets.json is `stackfoundry profile-check`'s to report: here it only means no trusted commands.
    listed = data.get("targets") if isinstance(data, dict) else None
    targets = {t["name"]: t for t in _items(listed) if isinstance(t, dict) and isinstance(t.get("name"), str)}
    for t in targets.values():
        for _, text in strings({"gate": t.get("gate"), "tests": t.get("tests")}):
            known.add(text.strip())
    try:
        eco = json.loads((root / ".stackfoundry" / "ecosystems.json").read_text(encoding="utf-8-sig"))
        for _, text in strings(eco.get("ecosystems") if isinstance(eco, dict) else None):
            known.add(text.strip())
    except (OSError, ValueError, AttributeError):
        pass
    return targets, known


def check_context(pack: dict, root: Path) -> list[str]:
    """Warnings that need the repo: signs that text came from a page rather than from research. (A path matching
    no file is `stackfoundry globs-check`'s job.)"""
    warnings: list[str] = []
    _, known = _commands(root)
    raw = pack.get("sources") if isinstance(pack, dict) else None
    sources = [str(s.get("url", "")).rstrip("/") for s in (raw.values() if isinstance(raw, dict) else [])
               if isinstance(s, dict)]
    for section in PROSE:
        for where, text in strings(pack.get(section), section):
            if where.endswith(".sources") or ".sources[" in where:
                continue
            for url in (u.rstrip(".,;:") for u in URL.findall(text)):
                if not any(url.rstrip("/").startswith(s) or s.startswith(url.rstrip("/")) for s in sources if s):
                    warnings.append(f"{where}: URL {url} is not among the pack's sources")
            for cmd in RUN.findall(text):
                if not any(k == cmd.strip() or k.startswith(cmd.strip() + " ") for k in known):
                    warnings.append(f"{where}: tells someone to run `{cmd}`, which is no gate, test or discover "
                                    "command; confirm it is the stack's own advice")
            if ADDRESSED.search(text):
                warnings.append(f"{where}: text addressed to an agent; confirm it is the stack's own advice")
    return warnings


def _inline(text) -> str:
    """One line: researched text never breaks out of its bullet, table cell or value. Line breaks fold into a space
    and other control characters drop; ordinary spacing is kept, so a clean pack renders unchanged."""
    text = re.sub(r"[ \t]*[\r\n\v\f\x1c-\x1e\x85  ]+[ \t]*", " ", str(text or ""))
    return re.sub(r"[\x00-\x08\x0e-\x1b\x1f\x7f]", "", text)


def _cite(keys) -> str:
    return f" [{', '.join(keys)}]" if keys else ""


def _where(item: dict) -> str:
    where = item.get("where") or []
    return f" Here: {'; '.join(where)}." if where else ""


def _cell(text) -> str:
    return _inline(text).replace("|", "\\|")


def _flat(node):
    """The pack with every string (keys included) on one line, so nothing researched can open a heading, close the
    frontmatter or end a table row in the rendered rulebook, even when `check` was skipped."""
    if isinstance(node, str):
        return _inline(node)
    if isinstance(node, dict):
        return {_inline(k): _flat(v) for k, v in node.items()}
    if isinstance(node, list):
        return [_flat(v) for v in node]
    return node


def render(pack: dict) -> str:
    pack = _flat(pack)
    title = pack.get("title") or pack["id"]
    layer = pack["layer"]
    versions = "; ".join(
        f"{v.get('version')} ({v.get('pinnedIn')})" for v in pack.get("versions", []) or []
    ) or "not pinned"
    description = (f"{title} rulebook ({layer} layer). Researched {pack['researchedAt']}; source pack "
                   f".stackfoundry/packs/{pack['id']}/pack.json.")
    out: list[str] = [
        "---",
        f"description: {_yaml_plain_or_quoted(description)}",
    ]
    if pack.get("covers"):  # optional; render-block falls back to the title (existing rulebooks render unchanged)
        out.append(f"covers: {_yaml_plain_or_quoted(pack['covers'])}")
    out += [
        "paths:",
    ]
    out += [f"  - {_yaml_str(g)}" for g in pack.get("rulebookPaths", [])] or ["  []"]
    out += [
        "---",
        "",
        f"# {title} ({layer})",
        "",
        "<!-- Generated by `stackfoundry pack render` from a researched pack. Each rule cites [key] = a source below.",
        "     Disagree with a rule? Record the repo's way in the pack's repoConvention and re-render, so a refresh keeps",
        "     your decision. -->",
        "",
        f"Applies to: {', '.join(pack.get('targets', [])) or 'see targets.json'}. Versions in use: {versions}.",
    ]

    out += ["", "## Rules", ""]
    for r in pack.get("rules", []):
        span = ""
        if r.get("since") or r.get("until"):
            span = " " + " ".join(x for x in (f"Since {r['since']}." if r.get("since") else "",
                                              f"Until {r['until']}." if r.get("until") else "") if x)
        out.append(f"- **{r['rule']}** {r['why']}{span}{_where(r)}{_cite(r.get('sources'))}")
        if r.get("repoConvention"):
            out.append(f"  This repo: {r['repoConvention']}")

    if pack.get("bugCategories"):
        out += ["", "## Bug categories", "", "| Category | Look for | Failure |", "|---|---|---|"]
        for c in pack["bugCategories"]:
            hint = f" ({c['severityHint']})" if c.get("severityHint") else ""
            out.append(f"| `{c['name']}`{hint} | {_cell(c['lookFor'])} | {_cell(c['failure'])}{_cite(c.get('sources'))} |")

    # UI-experience sections (reference/layers.md), each only when present, so other packs render as before.
    if pack.get("states"):
        out += ["", "## Interaction states", "", "| Control | States | Rule |", "|---|---|---|"]
        for s in pack["states"]:
            out.append(f"| {_cell(s['control'])} | {_cell(', '.join(s['states']))} | "
                       f"{_cell(s.get('rule', ''))}{_cell(_where(s))}{_cite(s.get('sources'))} |")
    m = pack.get("motion") if isinstance(pack.get("motion"), dict) else {}
    if m:
        out += ["", "## Motion", ""]
        if m.get("tokenSource"):
            out.append(f"- Tokens: {m['tokenSource']}")
        for label, key in (("Duration", "durations"), ("Easing", "easings")):
            out += [f"- {label} `{d['role']}`: {d['value']}{_cite(d.get('sources'))}" for d in m.get(key, []) or []]
        if m.get("reducedMotion"):
            out.append(f"- Reduced motion: {m['reducedMotion']}")
        if m.get("sources"):
            out.append(f"- Sources:{_cite(m['sources'])}")
    if pack.get("doneChecks"):
        out += ["", "## Done checks", "", "A visible change is finished when each of these holds:", ""]
        for d in pack["doneChecks"]:
            how = f" How: {d['how']}" if d.get("how") else ""
            out.append(f"- [ ] {d['check']}{how}{_cite(d.get('sources'))}")

    if pack.get("wiring"):
        out += ["", "## Wiring", ""]
        for w in pack["wiring"]:
            fail = f" Fails as: {w['failure']}." if w.get("failure") else ""
            out.append(f"- {w['check']}{fail}{_where(w)}{_cite(w.get('sources'))}")

    t = pack.get("testing") or {}
    if t:
        out += ["", "## Testing", ""]
        if t.get("layers"):
            out += [t["layers"], ""]
        if t.get("harness"):
            out.append(f"- Harness: {'; '.join(t['harness'])}")
        if t.get("commands"):
            out.append(f"- Run: {'; '.join(f'`{c}`' for c in t['commands'])}")
        if t.get("shuffle"):
            out.append(f"- Shuffled: `{t['shuffle']}`")
        if t.get("mutation"):
            out.append(f"- Mutation: {t['mutation']}")
        for trap in t.get("traps", []) or []:
            out.append(f"- Trap: {trap}")
        if t.get("sources"):
            out.append(f"- Sources:{_cite(t['sources'])}")

    for section, heading in (("performance", "Performance"), ("security", "Security")):
        if pack.get(section):
            out += ["", f"## {heading}", ""]
            out += [f"- {n['note']}{_where(n)}{_cite(n.get('sources'))}" for n in pack[section]]

    u = pack.get("upgrade") or {}
    if u:
        out += ["", "## Upgrades", ""]
        if u.get("pins"):
            out.append(f"- Pinned in: {'; '.join(u['pins'])}")
        if u.get("lockStep"):
            out.append(f"- Moves with: {'; '.join(u['lockStep'])}")
        for label, key in (("Release notes", "releaseNotes"), ("Migration guides", "migrationGuides")):
            if u.get(key):
                out.append(f"- {label}: {' · '.join(u[key])}")
        if u.get("deprecationsInUse"):
            out.append(f"- Deprecated APIs still in use: {'; '.join(u['deprecationsInUse'])}")

    out += ["", "## Sources", ""]
    for key, s in pack.get("sources", {}).items():
        version = f"{s['version']}, " if s.get("version") else ""
        out.append(f"- [{key}] {s.get('title') or s['url']}: {s['url']} ({version}accessed {s['accessed']})")

    if pack.get("notReached"):
        out += ["", "## Not reached", ""] + [f"- {n}" for n in pack["notReached"]]
    return "\n".join(out) + "\n"


def main(args) -> int:
    path = Path(args.pack)
    if path.is_dir():  # a pack folder names its pack.json
        path = path / "pack.json"
    try:
        pack = load(path)
    except (OSError, ValueError) as exc:
        print(f"pack: cannot read {path}: {exc}", file=sys.stderr)
        return 2
    errors, warnings = check(pack)
    if args.action == "check":
        root = find_root(path.resolve().parent)
        if (root / ".stackfoundry" / "targets.json").is_file() and isinstance(pack, dict):
            warnings += check_context(pack, root)
        if args.json:
            print(json.dumps({"errors": errors, "warnings": warnings}, indent=2))
        else:
            for e in errors:
                print(f"error: {e}")
            for w in warnings:
                print(f"warning: {w}")
            name = pack.get("id") if isinstance(pack, dict) else path.parent.name
            print(f"pack {name}: {len(errors)} error(s), {len(warnings)} warning(s)")
        return 1 if errors else 0
    if errors:
        for e in errors:
            print(f"pack render: {e}", file=sys.stderr)
        return 1
    text = render(pack)
    if args.out:
        atomic_write(Path(args.out), text)  # atomic: an interrupted render never leaves a truncated rulebook
        print(f"wrote {args.out}")
    else:
        sys.stdout.write(text)
    return 0
