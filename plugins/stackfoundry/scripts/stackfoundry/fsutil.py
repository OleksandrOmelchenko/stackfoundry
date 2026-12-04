"""Atomic file writes that keep a file's permissions.

`tempfile.mkstemp` creates its file with mode 0600, and `os.replace` carries that mode onto the target, so a spliced
`AGENTS.md` that was 0644 came back readable by its owner only. `atomic_write` gives the temp file the target's
current mode, or the mode a plain `open()` would give a new file under the current umask, before the replace.
"""
from __future__ import annotations

import os
import stat
import tempfile
from pathlib import Path


# IO_REPARSE_TAG_MOUNT_POINT (a directory junction) and IO_REPARSE_TAG_SYMLINK. The `stat` module defines these
# names on Windows builds only, so the values are written out: a name lookup would fail on Linux and macOS.
LINK_REPARSE_TAGS = (0xA0000003, 0xA000000C)


def is_link(path: Path) -> bool:
    """A symlink, or on Windows a directory junction. `os.walk` and `Path.rglob` descend into a junction even with
    links off, so a walk would loop or leave the repo. Other reparse points (cloud-file folders) are ordinary folders.
    `os.path.isjunction` is 3.12+; this is 3.11-safe on every OS. An entry lstat cannot read counts as a link, so a
    walk never enters it."""
    try:
        st = os.lstat(path)
    except OSError:
        return True
    return stat.S_ISLNK(st.st_mode) or getattr(st, "st_reparse_tag", 0) in LINK_REPARSE_TAGS


def walk_files(root: Path, prune=lambda name: False) -> list[str]:
    """Every file under `root` as a POSIX path relative to it, never through a link or junction; `prune(name)` drops
    a folder by name as well."""
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not prune(d) and not is_link(Path(dirpath) / d)]
        rel_dir = os.path.relpath(dirpath, root).replace("\\", "/")
        found += [n if rel_dir == "." else f"{rel_dir}/{n}" for n in filenames]
    return found


def _umask() -> int:
    current = os.umask(0)  # the only portable way to read it is to set it and put it back
    os.umask(current)
    return current


def _mode_for(path: Path) -> int:
    try:
        return stat.S_IMODE(path.stat().st_mode)
    except FileNotFoundError:
        return 0o666 & ~_umask()


def atomic_write(path: Path, text: str, newline: str = "\n") -> None:
    """Write `text` to `path` with `newline` line endings, so an interrupted write never leaves a truncated file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = _mode_for(path)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline=newline) as fh:
            fh.write(text)
        if os.name != "nt":  # Windows has no POSIX mode bits; chmod there only toggles read-only
            os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
