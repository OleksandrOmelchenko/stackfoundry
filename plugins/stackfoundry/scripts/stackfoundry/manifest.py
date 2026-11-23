"""`stackfoundry manifest record|diff|list`: what init generated, from which template, and what changed since.

`.stackfoundry/manifest.lock.json`:
    {"schemaVersion": 1, "pluginVersion": "0.1.0",
     "files": {"<repo-relative path>": {"template": "<plugin path | research | profile>", "templateVersion": "1",
                                        "sha256": "<hex>", "kind": "generated|materialized|merged",
                                        "additions": {"<additions file>": "<hex>"}}}}
`additions` is set only for a shared rulebook rendered with a repo's `.stackfoundry/rulebook-additions/<name>.md`;
`diff` reports the rulebook outdated when that file changed, appeared or went away since it was recorded, and when
an untouched one no longer equals its render from today's profile.

`merged` is a generated file that holds the team's own content too: one merged by hand, or kept by choice over a new
version. Its recorded hash is of that content, so it reads `untouched`; it is never replaced on that account, and a
newer template (or a re-research) always comes back as a merge to ask about.

`record` and `forget` write the manifest (the only writing actions here). `diff` and `list` are read-only.
Template versions come from a `templateVersion:` line in the template's frontmatter (default "1"). Two template ids
have no template: `research` (a researched pack and its rulebook, refreshed by research-stack) and `profile` (facts
init wrote from the survey and the interview, such as targets.json, refreshed by sync). A file carrying the
`<!-- stackfoundry:begin` ... `<!-- stackfoundry:end -->` markers is hashed by those blocks only (the CLAUDE.md block,
a target profile's Stack and Gate sections), so the team's edits elsewhere in the file are not edits of the
generated part.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from . import PLUGIN_ROOT
from .frontmatter import split
from .fsutil import atomic_write
from .profile import MANIFEST


NO_TEMPLATE = ("research", "profile")
BLOCK = re.compile(rb"<!-- stackfoundry:begin.*?<!-- stackfoundry:end -->", re.S)


def sha256(path: Path) -> str:
    # Hash with line endings normalized, so a checkout with autocrlf does not look like an edit.
    data = path.read_bytes().replace(b"\r\n", b"\n")
    blocks = BLOCK.findall(data)  # every stackfoundry block: a CLAUDE.md block, a profile's rendered sections
    return hashlib.sha256(b"".join(blocks) if blocks else data).hexdigest()


def write_json(path: Path, data: dict) -> None:
    """Atomic and LF-only: an interrupted run never leaves a truncated manifest."""
    atomic_write(path, json.dumps(data, indent=2) + "\n")


def plugin_version() -> str:
    data = json.loads((PLUGIN_ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8-sig"))
    return data["version"]


def template_version(template: str) -> str:
    if template in ("", *NO_TEMPLATE):
        return template or "research"
    p = PLUGIN_ROOT / template
    if not p.exists():
        return "missing"
    fields, _, _ = split(p.read_text(encoding="utf-8-sig"))
    return str(fields.get("templateVersion", "1"))


def load(root: Path) -> dict:
    p = root / MANIFEST
    if not p.exists():
        return {"schemaVersion": 1, "pluginVersion": plugin_version(), "files": {}}
    return json.loads(p.read_text(encoding="utf-8-sig"))


def additions(root: Path, rel: str) -> dict | None:
    """For a shared rulebook (`.stackfoundry/rules/testing.md`…): {additions file: sha256}, empty when the repo has
    none. None for any other file. The additions are an input of the render, so a change to them is a reason to
    re-render even when the template did not move."""
    from .rulebooks import NAMES, addition_path
    m = re.fullmatch(r"\.stackfoundry/rules/([a-z0-9-]+)\.md", rel)
    if not m or m.group(1) not in NAMES:
        return None
    add = addition_path(m.group(1))
    return {add: sha256(root / add)} if (root / add).is_file() else {}


def record(root: Path, files: list[str], template: str, kind: str) -> dict:
    data = load(root)
    data["pluginVersion"] = plugin_version()
    for rel in files:
        rel = rel.replace("\\", "/")
        path = root / rel
        if not path.is_file():
            raise FileNotFoundError(rel)
        data["files"][rel] = {"template": template, "templateVersion": template_version(template),
                              "sha256": sha256(path), "kind": kind}
        if adds := additions(root, rel):
            data["files"][rel]["additions"] = adds
    data["files"] = dict(sorted(data["files"].items()))
    write_json(root / MANIFEST, data)
    return data


def forget(root: Path, files: list[str]) -> dict:
    """Drop entries (an un-materialized agent, a file the team now owns outright). Writes the manifest."""
    data = load(root)
    for rel in files:
        data["files"].pop(rel.replace("\\", "/"), None)
    write_json(root / MANIFEST, data)
    return data


def _materialized_action(root: Path, rel: str) -> str:
    """What upgrade does with a team-owned agent: merge the canonical copy (the only kind `extensions merge` takes),
    re-render an assistant's copy of it after that merge, or skip one the team keeps only in an assistant's folder."""
    from . import clients, extensions
    if extensions._fork_ok(rel):
        return "merge via extensions merge (materialized)"
    for folder, suffix in clients.AGENT_FORMATS.values():
        if rel.startswith(folder + "/") and rel.endswith(suffix):
            canonical = f"{clients.CANONICAL_AGENTS}/{rel[len(folder) + 1:-len(suffix)]}.md"
            if (root / canonical).is_file():
                return f"none (copy of {canonical}; re-rendered after its merge)"
    return "none (materialized, kept only here; upgrades skip it)"


def _render_differs(root: Path, rel: str) -> bool:
    """Whether a shared rulebook no longer equals what render-rulebook makes from today's profile (test paths, pins,
    tooling packs). A profile it cannot be rendered from is not drift: sync and init report that themselves."""
    from .profile import ProfileError
    from .rulebooks import render
    try:
        _, text = render(root, Path(rel).stem)
        current = (root / rel).read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    except (ProfileError, ValueError, OSError):
        return False
    return current != text


def diff(root: Path) -> list[dict]:
    """Per recorded file: deleted | edited | untouched, plus whether its template has a newer version."""
    data = load(root)
    out = []
    for rel, entry in data["files"].items():
        path = root / rel
        if not path.exists():
            state = "deleted"
        elif sha256(path) == entry["sha256"]:
            state = "untouched"
        else:
            state = "edited"
        current = template_version(entry.get("template", ""))
        outdated = entry.get("kind") != "materialized" and current not in (*NO_TEMPLATE, "missing") \
            and current != entry.get("templateVersion")
        adds = additions(root, rel)
        adds_changed = adds is not None and adds != (entry.get("additions") or {})
        merged = entry.get("kind") == "merged"
        profile_moved = (adds is not None and not adds_changed and state == "untouched" and not merged
                         and _render_differs(root, rel))
        outdated = outdated or adds_changed or profile_moved
        action = (
            _materialized_action(root, rel) if entry.get("kind") == "materialized"
            else "leave deleted" if state == "deleted"
            else "re-render with render-rulebook --write (its additions changed)" if adds_changed
            and state == "untouched" and not merged
            else "re-render with render-rulebook --write (the profile changed)" if profile_moved
            else "re-research via research-stack, then merge by hand (merged)" if merged
            and entry.get("template") == "research"
            else "re-research via research-stack" if entry.get("template") == "research"
            else "none (profile fact; sync keeps it current)" if entry.get("template") == "profile"
            else "none" if not outdated
            else "replace" if state == "untouched" and not merged
            else "three-way merge, ask"
        )
        out.append({"file": rel, "state": state, "kind": entry.get("kind"), "template": entry.get("template"),
                    "recorded": entry.get("templateVersion"), "current": current, "outdated": outdated,
                    "action": action})
    return out


def main(args) -> int:
    root = Path(args.root).resolve()
    if args.action == "record":
        data = record(root, args.files, args.template or "", args.kind)
        print(f"recorded {len(args.files)} file(s); manifest holds {len(data['files'])}")
        return 0
    if args.action == "forget":
        data = forget(root, args.files)
        print(f"forgot {len(args.files)} file(s); manifest holds {len(data['files'])}")
        return 0
    if args.action == "list":
        print(json.dumps(load(root), indent=2))
        return 0
    rows = diff(root)
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        for r in rows:
            print(f"{r['state']:<9} {r['action']:<32} {r['file']}  ({r['template']} {r['recorded']} -> {r['current']})")
    return 0
