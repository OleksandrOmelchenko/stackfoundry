"""Load and check the repo profile under `.stackfoundry/` (schemas: reference/schemas/*.schema.json)."""
from __future__ import annotations

import json
import re
from pathlib import Path

PROFILE_DIR = Path(".stackfoundry")
LEGACY_DIR = Path(".claude") / "stackfoundry"  # the first location; /stackfoundry:upgrade moves it
CONFIG = PROFILE_DIR / "config.json"
TARGETS = PROFILE_DIR / "targets.json"
GUARDS = PROFILE_DIR / "guards.json"
ECOSYSTEMS = PROFILE_DIR / "ecosystems.json"
MANIFEST = PROFILE_DIR / "manifest.lock.json"

EXPOSURES = {"public", "authenticated", "staff", "internal", "offline"}
LAYERS = {"language", "app-model", "capability", "tooling"}


class ProfileError(ValueError):
    pass


def load_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise
    except (OSError, ValueError) as exc:
        raise ProfileError(f"{path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ProfileError(f"{path}: the top level must be an object")
    return data


def load_targets(root: Path) -> dict:
    path = root / TARGETS
    if not path.exists():
        if (root / LEGACY_DIR / "targets.json").exists():
            raise ProfileError(
                f"the profile is in the old location {LEGACY_DIR.as_posix()}/: run /stackfoundry:upgrade to move it to "
                f"{PROFILE_DIR.as_posix()}/"
            )
        raise ProfileError(
            f"{TARGETS.as_posix()} not found under {root}: run /stackfoundry:init (or /stackfoundry:sync) first"
        )
    data = load_json(path)
    errors = check_targets(data)
    if errors:
        raise ProfileError(f"{TARGETS.as_posix()}:\n  " + "\n  ".join(errors))
    return data


def check_targets(data: dict) -> list[str]:
    errors: list[str] = []
    targets = data.get("targets")
    if not isinstance(targets, list) or not targets:
        return ["'targets' must be a non-empty list"]
    names = set()
    for i, t in enumerate(targets):
        where = f"targets[{i}]"
        if not isinstance(t, dict):
            errors.append(f"{where}: must be an object")
            continue
        name = t.get("name")
        if not isinstance(name, str) or not name:
            errors.append(f"{where}: 'name' is required")
        elif name in names:
            errors.append(f"{where}: duplicate target name {name!r}")
        else:
            names.add(name)
            where = f"target {name!r}"
        if not _str_list(t.get("paths")) or not t.get("paths"):
            errors.append(f"{where}: 'paths' must be a non-empty list of globs")
        for key in ("testPaths", "packs", "stakes", "roles"):
            if key in t and not _str_list(t[key]):
                errors.append(f"{where}: '{key}' must be a list of strings")
        if "exposure" in t and t["exposure"] not in EXPOSURES:
            errors.append(f"{where}: 'exposure' must be one of {sorted(EXPOSURES)}")
        errors += [f"{where}: {e}" for e in _check_design(t.get("designSystem"))]
        for j, test in enumerate(t.get("tests", []) or []):
            if not isinstance(test, dict) or not isinstance(test.get("command"), str):
                errors.append(f"{where}: tests[{j}] needs a 'command' string")
    for i, rule in enumerate(data.get("rules", []) or []):
        if not isinstance(rule, dict) or not isinstance(rule.get("glob"), str):
            errors.append(f"rules[{i}]: needs a 'glob' string")
            continue
        unknown = [n for n in rule.get("targets", []) if n not in names]
        if unknown:
            errors.append(f"rules[{i}] ({rule['glob']}): unknown target(s) {unknown}")
    for i, spec in enumerate(data.get("specialists", []) or []):
        if not isinstance(spec, dict) or not isinstance(spec.get("agent"), str):
            errors.append(f"specialists[{i}]: needs an 'agent' string")
            continue
        for rx in spec.get("contains", []) or []:
            try:
                re.compile(rx)
            except (re.error, TypeError) as exc:
                errors.append(f"specialists[{i}] ({spec['agent']}): 'contains' regex {rx!r} does not compile ({exc})")
    for key in ("generated", "ignored"):
        if key in data and not _str_list(data[key]):
            errors.append(f"'{key}' must be a list of globs")
    return errors


DESIGN_LISTS = ("docs", "tokens", "themes", "viewports", "visualTests")
DESIGN_STRINGS = ("designSkill", "notes")
DESIGN_PATHS = ("docs", "tokens", "designSkill")  # the keys whose values are paths in the repo


def _check_design(design) -> list[str]:
    """A target's designSystem (reference/schemas/targets.schema.json): string lists and strings only, no other keys,
    since ui-implement and ui-craft-reviewer read each one as a path or a name."""
    if design is None:
        return []
    if not isinstance(design, dict):
        return ["'designSystem' must be an object"]
    errors = [f"'designSystem.{k}' is not a designSystem key ({', '.join(DESIGN_LISTS + DESIGN_STRINGS)})"
              for k in design if k not in DESIGN_LISTS + DESIGN_STRINGS]
    errors += [f"'designSystem.{k}' must be a list of strings" for k in DESIGN_LISTS
               if k in design and not _str_list(design[k])]
    errors += [f"'designSystem.{k}' must be a string" for k in DESIGN_STRINGS
               if k in design and not isinstance(design[k], str)]
    # Paths are repo-relative with forward slashes: an absolute, `..` or backslash path names a dead file on every
    # other machine once the profile is committed.
    for k in DESIGN_PATHS:
        values = design.get(k) if _str_list(design.get(k)) else [design[k]] if isinstance(design.get(k), str) else []
        errors += [f"'designSystem.{k}' value {v!r} must be a repo-relative path with forward slashes"
                   for v in values if not _repo_relative(v)]
    return errors


def _repo_relative(path: str) -> bool:
    """A path inside the repo, written the same on every machine. Rejected: empty or padded, absolute (`/x`), a drive
    or any scheme (`C:x`, `file://`, `https://`), a backslash, a `..` segment, a home (`~/`) or an environment
    variable (`$HOME`, `%USERPROFILE%`). A package name (`@acme/tokens`, `~@acme/tokens/vars.css`) passes."""
    return bool(path) and path == path.strip() and not (
        "\\" in path or path.startswith("/") or ".." in path.split("/")
        or re.match(r"[A-Za-z][A-Za-z0-9+.-]*:", path)  # a drive letter or a URL scheme
        or path == "~" or path.startswith("~/") or path.startswith(("$", "%")))


def _str_list(value) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def find_root(start: Path) -> Path:
    """The nearest ancestor holding `.stackfoundry/` (or the old `.claude/stackfoundry/`), else the nearest with `.git`, else `start`."""
    start = start.resolve()
    for d in (start, *start.parents):
        if (d / PROFILE_DIR).is_dir() or (d / LEGACY_DIR).is_dir():
            return d
    for d in (start, *start.parents):
        if (d / ".git").exists():
            return d
    return start
