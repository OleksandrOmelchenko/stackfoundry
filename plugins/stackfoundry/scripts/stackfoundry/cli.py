"""stackfoundry helper CLI. Run through scripts/stackfoundry.sh, which picks Python >= 3.11 and isolates it (-I).

Every subcommand is read-only except `manifest record|forget` (they write .stackfoundry/manifest.lock.json),
`pack render --out` and `render-rule|render-agent|render-rulebook --out|--write` (each writes the one file it names), and
`extensions new|base|merge|forget` (the extension file named, its base copy and .stackfoundry/extensions/.base/),
`gate record` (.stackfoundry/gates.json), `tracker mark|sync --write` (the tracker named and its row in the README.md beside it), `schedule rules --write|--rewrite` (a settings file's allow list, and its record in the git dir), `render-target --write` (the target profile named), and `side-effects` (its state file, in the repo's git dir or ~/.stackfoundry).
None makes a network call.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

# -I leaves the script directory off sys.path; add this package's parent explicitly (our own code only).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from stackfoundry import (backlog, block, change_targets, checks, clients, config, extensions, guard,  # noqa: E402
                          manifest, pack, plumbing, product, rulebooks, select_tests, sideeffects, sizes, survey,
                          schedule, target_profile, tracker, volatile)
from stackfoundry.gitutil import GitError  # noqa: E402
from stackfoundry.profile import ProfileError  # noqa: E402


class _Parser(argparse.ArgumentParser):
    """No abbreviated options (`--ro` for `--root`), in every subcommand: a typo must fail, not pick an option."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(*args, **kwargs)


def build() -> argparse.ArgumentParser:
    p = _Parser(prog="stackfoundry", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="command", required=True, metavar="<subcommand>", parser_class=_Parser)

    s = sub.add_parser("survey", help="(read-only) repo inventory as JSON: manifests, layers, tests, CI, generated code")
    s.add_argument("path", nargs="?", default=".")
    s.add_argument("--pretty", action="store_true")
    s.set_defaults(func=survey.main)

    for name, mod, helptext in (
        ("change-targets", change_targets, "(read-only) map a change set to targets and specialist reviewers"),
        ("select-tests", select_tests, "(read-only) the test runs a change set needs, from targets.json; runs nothing"),
    ):
        c = sub.add_parser(name, help=helptext)
        c.add_argument("--base", help="compare base...HEAD (plus uncommitted); default: uncommitted + untracked")
        c.add_argument("--files", nargs="+", help="paths instead of git (space- or comma-separated)")
        c.add_argument("--range", help="a commit range (A..B or A...B) exactly, without uncommitted changes")
        c.add_argument("--root", help="repo root (default: git toplevel of the current directory)")
        c.add_argument("--json", action="store_true")
        if name == "change-targets":
            c.add_argument("--all", action="store_true",
                           help="every tracked and untracked file: checks a whole profile (shadowed, unmapped)")
        if name == "select-tests":
            c.add_argument("--mode", choices=["affected", "full"], default="affected")
        c.set_defaults(func=mod.main)

    v = sub.add_parser("volatile-facts", help="(read-only) file:line, dates, SHAs, durations (and counts) in living docs")
    v.add_argument("paths", nargs="+", help="files or folders")
    v.add_argument("--include-counts", action="store_true")
    v.add_argument("--exclude", action="append", help="glob, relative to path (repeatable)")
    v.add_argument("--strict", action="store_true", help="exit 1 when anything is found")
    v.add_argument("--json", action="store_true")
    v.set_defaults(func=volatile.main)

    b = sub.add_parser("backlog", help="(read-only) plans, spec follow-ups, open findings and test rows, TODOs")
    b.add_argument("--section", choices=["all", "plans", "bugs", "todos"], default="all")
    b.add_argument("--category")
    b.add_argument("--root")
    b.add_argument("--json", action="store_true")
    b.set_defaults(func=backlog.main)

    t = sub.add_parser("tracker", help="a bug report, threat model or test design: check|parse|next-id are read-only; "
                                       "mark|sync --write write the file and its README row")
    tsub = t.add_subparsers(dest="action", metavar="<action>", required=True, parser_class=_Parser)
    for action, text in (("check", "(read-only) banner, ids and markers agree; exit 1 when they do not"),
                         ("parse", "(read-only) the tracker's items as JSON")):
        tsub.add_parser(action, help=text).add_argument("file")
    tn = tsub.add_parser("next-id", help="(read-only) the next id no given tracker has used")
    tn.add_argument("--prefix", required=True, help="the id's letters, e.g. B or TD-")
    tn.add_argument("files", nargs="+", help="trackers, folders or globs (a glob may match nothing)")
    tm = tsub.add_parser("mark", help="set one item's marker, then the banner and index row; writes only with --write")
    tm.add_argument("file")
    tm.add_argument("id")
    tm.add_argument("status", help=f"finding: {', '.join(tracker.FINDING_STATUS)}; "
                                   f"test-design row: {', '.join(tracker.ROW_STATUS)}")
    tm.add_argument("--note", help="test-design rows only: the text after the marker")
    tm.add_argument("--write", action="store_true")
    ts = tsub.add_parser("sync", help="rebuild the banner and index row from the items; writes only with --write")
    ts.add_argument("file")
    ts.add_argument("--write", action="store_true")
    t.set_defaults(func=tracker.main)

    vp = sub.add_parser("verify-plumbing", help="(read-only) static checks of skill and agent definitions")
    vp.add_argument("dir", nargs="?", default=".")
    vp.add_argument("--json", action="store_true")
    vp.set_defaults(func=plumbing.main)

    gc = sub.add_parser("globs-check", help="(read-only) rulebook paths: globs that match no file in the repo")
    gc.add_argument("paths", nargs="*", default=[".stackfoundry/rules"], help="rulebook files or folders (default .stackfoundry/rules)")
    gc.add_argument("--root")
    gc.add_argument("--json", action="store_true")
    gc.set_defaults(func=checks.main_globs)

    mc = sub.add_parser("mutation-check", help="(read-only) judge a mutation-testing-elements JSON report (zero kills = broken)")
    mc.add_argument("report")
    mc.add_argument("--json", action="store_true")
    mc.set_defaults(func=checks.main_mutation)

    sz = sub.add_parser("size-check", help="(read-only) sizes of the generated instruction files, rulebooks, skills and "
                                           "agents against each assistant's limits; exit 1 past a hard limit")
    sz.add_argument("--root")
    sz.add_argument("--json", action="store_true")
    sz.set_defaults(func=sizes.main)

    td = sub.add_parser("today", help="(read-only) today's date (YYYY-MM-DD) in targets.json's timezone, for report names")
    td.add_argument("--root")
    td.add_argument("--verbose", action="store_true", help="also print which zone was used")
    td.set_defaults(func=checks.main_today)

    cf = sub.add_parser("config", help="(read-only) the repo's settings from .stackfoundry/config.json, defaults filled in")
    cf.add_argument("key", nargs="?", help="one setting (clients, docsRoot, researchRefreshDays, defaultEffort, "
                                           "shellWithBrowser, packRulebooks)")
    cf.add_argument("--root", help="repo root (default: the nearest folder with .stackfoundry/, else the git root)")
    cf.add_argument("--json", action="store_true")
    cf.set_defaults(func=config.main)

    op = sub.add_parser("outputs", help="(read-only) where rulebooks, instruction blocks, skills and agents go for the repo's assistants")
    op.add_argument("--clients", help="comma-separated instead of config.json's clients")
    op.add_argument("--check", action="store_true",
                    help="list the expected rulebook and team-agent copies that are missing; exit 1 when any is")
    op.add_argument("--root")
    op.add_argument("--json", action="store_true")
    op.set_defaults(func=clients.main_outputs)

    for name, kind, src_help, choices in (
        ("render-rule", "rule", "a canonical rulebook (.stackfoundry/rules/<id>.md)", list(clients.RULE_FORMATS)),
        ("render-agent", "agent", "a Claude Code agent file (.stackfoundry/agents/<name>.md)", list(clients.CLIENTS)),
    ):
        rr = sub.add_parser(name, help=f"convert {src_help} to an assistant's format: stdout, or writes --out | --write")
        rr.add_argument("source")
        rr.add_argument("--client", required=True, choices=choices)
        dest = rr.add_mutually_exclusive_group()
        dest.add_argument("--out", help="write here")
        dest.add_argument("--write", action="store_true", help="write to the assistant's standard location")
        rr.add_argument("--root", help="repo root for --write (default: the nearest folder with .stackfoundry/)")
        rr.set_defaults(func=lambda a, k=kind: clients.main_render(a, k))

    rb = sub.add_parser("render-rulebook", help="fill a shared rulebook (testing, dependency-bumps, documentation, "
                                                "benchmarking) from the profile: stdout, or writes --out | --write")
    rb.add_argument("name", choices=list(rulebooks.NAMES))
    rbd = rb.add_mutually_exclusive_group()
    rbd.add_argument("--out", help="write here")
    rbd.add_argument("--write", action="store_true", help="write the canonical .stackfoundry/rules/<name>.md")
    rb.add_argument("--root", help="repo root (default: the nearest folder with .stackfoundry/)")
    rb.set_defaults(func=rulebooks.main)

    bl = sub.add_parser("render-block", help="the stackfoundry block of an instruction file (CLAUDE.md, AGENTS.md, "
                                             "GEMINI.md) from the profile: stdout, or writes --out | --write")
    bl.add_argument("file", nargs="?", help="one instruction file (default with --write: every one the assistants read)")
    bld = bl.add_mutually_exclusive_group()
    bld.add_argument("--out", help="write the block alone here")
    bld.add_argument("--write", action="store_true", help="splice the block between the file's markers, or append it")
    bld.add_argument("--diff", action="store_true", help="show what --write would change, with each file's size before "
                                                         "and after; writes nothing")
    bl.add_argument("--root", help="repo root (default: the nearest folder with .stackfoundry/)")
    bl.set_defaults(func=block.main)

    rt = sub.add_parser("render-target", help="a target profile's Stack and Gate sections from the profile: "
                                              "stdout, or writes --write, or previews --diff")
    rt.add_argument("target")
    rtd = rt.add_mutually_exclusive_group()
    rtd.add_argument("--write", action="store_true", help="splice the sections between their markers (adding them "
                                                          "under the headings the first time); prose is never touched")
    rtd.add_argument("--diff", action="store_true", help="show what --write would change, with the size; writes nothing")
    rt.add_argument("--root", help="repo root (default: the nearest folder with .stackfoundry/)")
    rt.set_defaults(func=target_profile.main_render)

    sc = sub.add_parser("schedule", help="the permission rules a scheduled, unattended run of each skill needs, with "
                                         "a reason per rule; read-only unless --write or --rewrite")
    sc.add_argument("action", choices=["rules", "check"], help="rules: the list (and --write); check: compare it with the settings in force, read-only, exit 1 when a run would be denied")
    scw = sc.add_mutually_exclusive_group()
    scw.add_argument("--write", action="store_true", help="merge the named skills' rules into the settings file, "
                                                          "replacing the rules stackfoundry owned there")
    scw.add_argument("--rewrite", action="store_true", help="rewrite every destination written before, for the "
                                                            "skills recorded there (after a plugin update or a sync)")
    sc.add_argument("--to", choices=["local", "project"], default="local",
                    help="local: .claude/settings.local.json (default); project: the committed .claude/settings.json")
    sc.add_argument("--add", action="append", default=[], help="with --write: an extra owned rule (repeatable)")
    sc.add_argument("--remove", action="append", default=[], help="with --write: drop an extra rule added before")
    sc.add_argument("--format", choices=["text", "cmd"], default="text",
                    help="cmd: a Windows Task Scheduler .cmd file running the one skill headless with its rules")
    sc.add_argument("skills", nargs="*", help=f"default: every schedulable skill ({', '.join(schedule.SKILLS)})")
    sc.add_argument("--root", help="repo root (default: the nearest folder with .stackfoundry/)")
    sc.add_argument("--json", action="store_true")
    sc.set_defaults(func=schedule.main)

    gt = sub.add_parser("gate", help="the proof of each target's gate and suite commands: record writes "
                                     ".stackfoundry/gates.json; list is read-only")
    gt.add_argument("action", choices=["record", "list"])
    gt.add_argument("target", nargs="?", help="record: the target the command belongs to")
    gt.add_argument("--command", help="record: the command, exactly as targets.json gives it")
    gt.add_argument("--status", choices=list(target_profile.STATUSES), help="record: unproven removes the entry")
    gt.add_argument("--root", help="repo root (default: the nearest folder with .stackfoundry/)")
    gt.add_argument("--json", action="store_true")
    gt.set_defaults(func=target_profile.main_gate)

    pk = sub.add_parser("pack", help="check a researched pack (read-only), or render its rulebook (writes only --out)")
    pk.add_argument("action", choices=["check", "render"])
    pk.add_argument("pack", help="path to .stackfoundry/packs/<id>/pack.json, or its folder")
    pk.add_argument("--out", help="render: write the rulebook here instead of stdout")
    pk.add_argument("--json", action="store_true")
    pk.set_defaults(func=pack.main)

    pr = sub.add_parser("product", help="(read-only) check the product profile or a domain brief, or show their status")
    pr.add_argument("action", choices=["check", "status"])
    pr.add_argument("file", nargs="?", help="check: .stackfoundry/product.json or .stackfoundry/domain/<id>.json "
                                            "(default: the product profile and the brief its domainId names)")
    pr.add_argument("--root", help="status: repo root (default: the nearest folder with .stackfoundry/)")
    pr.set_defaults(func=product.main)

    m = sub.add_parser("manifest", help="record|forget write manifest.lock.json; diff|list are read-only")
    m.add_argument("action", choices=["record", "forget", "diff", "list"])
    m.add_argument("files", nargs="*")
    m.add_argument("--template", help="plugin-relative template path; 'research' for a pack and its rulebook; "
                                      "'profile' for profile facts (targets.json, ecosystems.json, guards.json…)")
    m.add_argument("--kind", choices=["generated", "materialized", "merged"], default="generated",
                   help="merged: the file holds the team's content too (merged by hand or kept by choice); never "
                        "replaced, always asked about")
    m.add_argument("--root", default=".")
    m.add_argument("--json", action="store_true")
    m.set_defaults(func=manifest.main)

    ex = sub.add_parser("extensions", help="repo changes to plugin skills and agents: list|check are read-only; "
                                           "new|base|merge|forget write under .stackfoundry/")
    ex.add_argument("action", choices=["list", "check", "new", "base", "merge", "forget"])
    ex.add_argument("names", nargs="*", help="new: skill|agent <name>; base|merge|forget: the file")
    ex.add_argument("--replace", action="store_true", help="new: a full copy instead of anchored additions")
    ex.add_argument("--from", dest="source", help="base: the plugin file it was copied from (agents/<role>.md)")
    ex.add_argument("--resolved", action="store_true", help="merge: take the settled <file>.merge.md")
    ex.add_argument("--plugin-root", help="the plugin to compare with (default: this one)")
    ex.add_argument("--root", help="repo root (default: the nearest folder with .stackfoundry/)")
    ex.add_argument("--json", action="store_true")
    ex.set_defaults(func=extensions.main)

    g = sub.add_parser("guard", help="pre-tool hook entry for every assistant: reads the hook event on stdin; changes nothing in the "
                                         "repo (it writes only a once-a-session warning marker in the temp folder)")
    g.add_argument("--client", choices=["auto", *clients.CLIENTS], default="auto",
                   help="the assistant sending the event (default: told by the event's shape)")
    g.add_argument("--check", action="store_true", help="validate guards.json instead of reading a hook event")
    g.add_argument("--root", help="repo root for --check (default: CLAUDE_PROJECT_DIR or the current directory)")
    g.set_defaults(func=guard.main)

    se = sub.add_parser("side-effects", help="start|end: prove an unattended run changed nothing but its report, or "
                                             "list what a run changed (writes only its state file, in the repo's git "
                                             "dir or ~/.stackfoundry)")
    se.add_argument("action", choices=["start", "end"])
    se.add_argument("--label", type=sideeffects.label, help="a named state, kept apart from every other (a loop and "
                                                             "its rounds); default: the unnamed one")
    se.add_argument("--allow", action="append", metavar="GLOB", help="end: a path the run may change (its report)")
    se.add_argument("--root", help="repo root (default: the nearest folder with .stackfoundry/)")
    se.add_argument("--json", action="store_true")
    se.set_defaults(func=sideeffects.main)
    return p


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")  # emoji markers on a Windows console
        except (AttributeError, ValueError):
            pass
    try:
        # LF even on Windows: rendered text printed here is compared with, or redirected into, LF files.
        sys.stdout.reconfigure(newline="\n")
    except (AttributeError, ValueError):
        pass
    argv = sys.argv[1:] if argv is None else argv
    try:
        args = build().parse_args(argv)
    except SystemExit as exc:
        # As a PreToolUse hook, exit 2 would block every tool call. A guard that cannot parse its command line
        # has no opinion instead.
        checking = any(a == "--check" or a.startswith("--check=") for a in argv)
        if argv[:1] == ["guard"] and not checking and exc.code not in (0, None):
            return 0
        raise
    # The guard as a hook (no --check) answers 0 whatever happens: exit 2 would block every tool call.
    hook = args.command == "guard" and not getattr(args, "check", False)
    try:
        return args.func(args)
    except (ProfileError, GitError, OSError, ValueError, RecursionError) as exc:
        # 2 = could not run (missing or malformed input). 1 means "ran and found something"; a crash must never
        # read as a verdict. ValueError covers JSON and Unicode decode errors; RecursionError, absurdly nested JSON.
        print(f"stackfoundry {args.command}: {exc}", file=sys.stderr)
        return 0 if hook else 2
    except Exception as exc:  # noqa: BLE001 - a bug in a command must not read as "found something" (exit 1)
        print(f"stackfoundry {args.command}: internal error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 0 if hook else 2


if __name__ == "__main__":
    sys.exit(main())
