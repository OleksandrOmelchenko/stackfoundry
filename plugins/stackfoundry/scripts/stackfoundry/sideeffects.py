"""`stackfoundry side-effects start|end`: prove an unattended run changed nothing but its report.

`start` records the repo's state; `end` compares and lists every change except the paths `--allow` names (the
report). The state is the git status of every file, untracked ones included, plus the content hash of each file in
the control plane (`.stackfoundry/**`, `.claude/**`, instruction files) and of each file git already lists as
changed or untracked, so an edit to a file that was dirty or untracked before the run is caught too. Works without
git (hashes only); inside a git repo that git cannot read (it refuses the repo, or git is missing), it stops with
exit 2 rather than compare hashes alone.

Writes only its state file and removes it at `end`. The file is the user's own: inside the repo's git dir, or under
`~/.stackfoundry/` without git. Never a shared temp folder, where another user could plant it first.

`--label <name>` keeps a named state beside the unnamed one, so runs that nest (a fix loop and each of its rounds)
never end each other's record. The name is lowercase kebab-case and becomes part of the file name.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path

from .fsutil import atomic_write, walk_files
from .gitutil import GitError, run
from .globs import match
from .profile import find_root
from .roles import CONTROL_PLANE

WATCHED = (*CONTROL_PLANE, ".claude/**")
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "bin", "obj", "dist", "build", "target"}


LABEL = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def label(value: str) -> str:
    """argparse type for `--label`: a usage error (exit 2) unless it is a short kebab-case name, since it becomes
    part of a file name."""
    if len(value) > 64 or not LABEL.fullmatch(value):
        raise argparse.ArgumentTypeError(f"{value!r} is not a lowercase kebab-case name of at most 64 characters")
    return value


def _state_file(root: Path, name: str | None = None) -> Path:
    suffix = f"-{name}" if name else ""
    try:
        git_dir = Path(run(["rev-parse", "--absolute-git-dir"], root).strip())
        return git_dir / "stackfoundry" / f"side-effects{suffix}.json"
    except GitError:
        key = hashlib.sha256(os.path.normcase(str(root.resolve())).encode("utf-8")).hexdigest()[:16]
        return Path.home() / ".stackfoundry" / "side-effects" / f"{key}{suffix}.json"


def _status(root: Path) -> dict[str, str]:
    try:
        out = run(["status", "--porcelain=v1", "-z", "--untracked-files=all"], root)
    except GitError:
        if any(os.path.lexists(d / ".git") for d in (root.resolve(), *root.resolve().parents)):
            # Inside a git repo (the profile may sit in a subfolder) that git refuses to read (dubious ownership, a
            # broken index, git missing): hashes alone would miss an edit to any clean tracked file, so say so (exit 2)
            # instead of reporting no changes.
            raise
        return {}
    status, parts, i = {}, out.split("\0"), 0
    while i < len(parts):
        entry = parts[i]
        i += 1
        if len(entry) < 4:
            continue
        code, path = entry[:2], entry[3:]
        status[path] = code
        if code[0] in "RC":  # a rename names its source next
            i += 1
    return status


def _hash(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _watched(root: Path) -> list[str]:
    # Never through a link or junction: a junction to a folder outside the repo would hash foreign files.
    return [rel for rel in walk_files(root, prune=lambda d: d in SKIP_DIRS) if any(match(rel, g) for g in WATCHED)]


def snapshot(root: Path) -> dict:
    status = _status(root)
    paths = set(_watched(root)) | {p for p in status if not p.endswith("/")}
    return {"status": status, "hashes": {p: _hash(root / p) for p in sorted(paths)}}


def compare(before: dict, after: dict, allow: list[str]) -> list[str]:
    changes = []
    for path in sorted(set(before["hashes"]) | set(after["hashes"]) | set(before["status"]) | set(after["status"])):
        if any(match(path, g) for g in allow):
            continue
        b_hash, a_hash = before["hashes"].get(path), after["hashes"].get(path)
        b_code, a_code = before["status"].get(path), after["status"].get(path)
        if path not in before["hashes"] and path not in before["status"]:
            # unseen before: new, unless git tracks it (a clean tracked file only shows once it changes)
            new = a_code is None or a_code == "??" or a_code.startswith("A")
            changes.append(f"{'added' if new else 'removed' if 'D' in a_code else 'changed'}: {path}")
        elif b_hash and not a_hash:
            changes.append(f"removed: {path}")
        elif b_hash != a_hash or b_code != a_code:
            changes.append(f"changed: {path}")
    return changes


def main(args) -> int:
    root = Path(args.root).resolve() if getattr(args, "root", None) else find_root(Path.cwd())
    name = getattr(args, "label", None)
    state = _state_file(root, name)
    if args.action == "start":
        atomic_write(state, json.dumps(snapshot(root)))
        print(f"side-effects: recorded {root}")
        return 0
    if not state.is_file():
        start = f"stackfoundry side-effects start{f' --label {name}' if name else ''}"
        raise ValueError(f"no recorded state: run `{start}` at the beginning of the run")
    before = json.loads(state.read_text(encoding="utf-8"))
    changes = compare(before, snapshot(root), args.allow or [])
    state.unlink(missing_ok=True)
    if args.json:
        print(json.dumps({"changes": changes}, indent=2))
    else:
        for c in changes:
            print(c)
        print("side-effects: none besides the allowed paths" if not changes
              else f"side-effects: {len(changes)} change(s) besides the allowed paths")
    return 1 if changes else 0
