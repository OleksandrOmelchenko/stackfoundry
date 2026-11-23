"""What each assistant reads, and the converters that turn stackfoundry's canonical files into its formats.

The one home of the per-assistant mapping in code (reference/clients.md is the prose with sources):
  - `outputs(clients)`: where init and sync write rulebooks, instruction blocks, generated skills and team agents
    for the assistants a repo uses (`stackfoundry outputs`); `missing_copies(root)`: which of those copies are not
    there (`stackfoundry outputs --check`, read-only);
  - `render_rule(text, client)`: a canonical rulebook (`.stackfoundry/rules/<id>.md`, frontmatter `description` +
    `paths`) in that assistant's path-scoped format (`stackfoundry render-rule`, which follows config.json
    packRulebooks: with "index", links to a pack rulebook point at `.stackfoundry/rules/`);
  - `render_agent(text, client)`: a Claude Code agent file in that assistant's agent format
    (`stackfoundry render-agent`; scripts/build_clients.py uses it for the plugin's own agents).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path, PurePosixPath

from .frontmatter import split
from .profile import PROFILE_DIR, find_root

CLIENTS = ("claude-code", "codex", "copilot", "cursor", "gemini", "antigravity")
CANONICAL_RULES = (PROFILE_DIR / "rules").as_posix()
CANONICAL_AGENTS = (PROFILE_DIR / "agents").as_posix()
# A researched pack's rulebook (`<layer>-<name>`); with config packRulebooks "index" it gets no per-assistant copy.
PACK_RULEBOOK = re.compile(r"^(?:language|app-model|capability|tooling)-[a-z0-9-]+$")

# Claude Code tool grant -> Copilot custom-agent tool aliases (docs.github.com, custom agents configuration).
COPILOT_TOOLS = {"Read": "read", "Grep": "search", "Glob": "search", "Bash": "execute", "PowerShell": "execute",
                 "Edit": "edit", "Write": "edit", "MultiEdit": "edit", "NotebookEdit": "edit", "WebSearch": "web",
                 "WebFetch": "web", "Agent": "agent", "TodoWrite": "todo"}
# Claude Code tool grant -> Gemini CLI built-in tools (geminicli.com, tools reference). Gemini subagents cannot
# call subagents, so Agent maps to nothing.
GEMINI_TOOLS = {"Read": ["read_file", "read_many_files"], "Grep": ["grep_search"], "Glob": ["glob", "list_directory"],
                "Bash": ["run_shell_command"], "PowerShell": ["run_shell_command"], "Edit": ["replace"],
                "MultiEdit": ["replace"], "Write": ["write_file"], "NotebookEdit": ["write_file"],
                "WebSearch": ["google_web_search"], "WebFetch": ["web_fetch"], "AskUserQuestion": ["ask_user"],
                "TodoWrite": ["write_todos"], "Agent": []}
# Claude Code tool grant -> Antigravity built-in tools (antigravity.google, build plugins, hooks and SDK tools; see
# reference/clients.md). An agent always has `send_message`; tools with no documented equivalent map to nothing.
ANTIGRAVITY_TOOLS = {"Read": ["view_file"], "Grep": ["grep_search"], "Glob": ["find_by_name", "list_dir"],
                     "Bash": ["run_command"], "PowerShell": ["run_command"],
                     "Edit": ["replace_file_content", "multi_replace_file_content"],
                     "MultiEdit": ["multi_replace_file_content"], "Write": ["write_to_file"],
                     "NotebookEdit": ["write_to_file"], "WebSearch": ["search_web"], "WebFetch": ["read_url_content"]}

# Path-scoped rule formats: folder, file suffix. Codex and Gemini have none; they read the canonical files through
# the table in their instruction file.
RULE_FORMATS = {"claude-code": (".claude/rules", ".md"), "copilot": (".github/instructions", ".instructions.md"),
                "cursor": (".cursor/rules", ".mdc"), "antigravity": (".agents/rules", ".md")}
SIBLING_LINK = re.compile(r"\]\(([a-z0-9][a-z0-9-]*)\.md(#[^)\s]*)?\)")  # a link to a rulebook in the same folder
INSTRUCTION_FILES = {"claude-code": "CLAUDE.md", "codex": "AGENTS.md", "copilot": "AGENTS.md", "cursor": "AGENTS.md",
                     "gemini": "GEMINI.md", "antigravity": "AGENTS.md"}
# What each host advises or enforces on the size of what it loads (sources: reference/clients.md, "Size limits").
# kind -> client ("*" = every client) -> [(unit, value, hard)]. Units: lines, bytes, tokens (estimated as bytes/4).
# A hard limit is where the host stops reading; a soft one is its advice. `stackfoundry size-check` applies them.
LIMITS = {
    "instructions": {"claude-code": [("lines", 200, False)], "codex": [("bytes", 32 * 1024, True)],
                     "antigravity": [("bytes", 24_000, True)]},
    "rule": {"cursor": [("lines", 500, False)], "antigravity": [("bytes", 24_000, True)]},
    "skill": {"*": [("lines", 500, False), ("tokens", 5000, False)]},
}
AGENT_FORMATS = {"claude-code": (".claude/agents", ".md"), "codex": (".codex/agents", ".toml"),
                 "copilot": (".github/agents", ".agent.md"), "cursor": (".cursor/agents", ".md"),
                 "gemini": (".gemini/agents", ".md")}


def outputs(clients: list[str], pack_rulebooks: str = "copies") -> dict:
    """Where each kind of generated file goes for these assistants. Deterministic; no assistant gets a copy another
    one already reads for it. `pack_rulebooks` is config.json's: "index" leaves pack rulebooks out of the copies."""
    has = set(clients)
    rules = [{"client": c, "folder": RULE_FORMATS[c][0], "suffix": RULE_FORMATS[c][1]}
             for c in CLIENTS if c in has and c in RULE_FORMATS]
    instructions = sorted({INSTRUCTION_FILES[c] for c in has})
    skills = []
    if "claude-code" in has:
        skills.append(".claude/skills")          # also read by Copilot and Cursor
    if has & {"codex", "gemini", "cursor", "antigravity"} or ("copilot" in has and "claude-code" not in has):
        skills.append(".agents/skills")          # the shared Agent Skills folder
    if "copilot" in has and "claude-code" not in has:
        skills.append(".github/skills")          # Copilot's own, while its .agents/skills support is unconfirmed
    agents = []
    if "claude-code" in has:
        agents.append({"client": "claude-code", "folder": AGENT_FORMATS["claude-code"][0],
                       "suffix": AGENT_FORMATS["claude-code"][1]})
    for c in ("codex", "gemini"):
        if c in has:
            agents.append({"client": c, "folder": AGENT_FORMATS[c][0], "suffix": AGENT_FORMATS[c][1]})
    for c in ("copilot", "cursor"):              # both read .claude/agents too
        if c in has and "claude-code" not in has:
            agents.append({"client": c, "folder": AGENT_FORMATS[c][0], "suffix": AGENT_FORMATS[c][1]})
    return {
        "clients": [c for c in CLIENTS if c in has],
        "canonicalRules": CANONICAL_RULES,
        "rules": rules,
        "packRulebooks": pack_rulebooks,
        "rulesReadFromInstructions": [c for c in CLIENTS if c in has and c not in RULE_FORMATS],
        "instructions": instructions,
        "skills": skills,
        "canonicalAgents": CANONICAL_AGENTS,
        "agents": agents,
    }


# --- rulebooks -----------------------------------------------------------------------------------------------------

def _yaml_str(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _yaml_plain_or_quoted(value: str) -> str:
    """A value left plain when YAML reads it back unchanged, else double-quoted. Plain keeps a canonical rulebook
    byte for byte; quoting is only for what YAML would cut or misread (`: `, ` #`, a leading indicator)."""
    if re.search(r": | #|:$|^\s|\s$", value) or value[:1] in tuple("[]{}&*!|>'\"%@`#,?-") or value == "":
        return _yaml_str(value)
    return value


def render_rule(text: str, client: str, pack_rulebooks: str = "copies") -> str:
    """A canonical rulebook (frontmatter `description` and `paths`) in the assistant's path-scoped format.
    `pack_rulebooks` is config.json's: with "index", links to a pack rulebook point at its canonical file."""
    fields, body, errors = split(text)
    if errors or not fields:
        raise ValueError("the rulebook needs frontmatter with description and paths" +
                         (f": {'; '.join(errors)}" if errors else ""))
    paths = fields.get("paths") or []
    if isinstance(paths, str):
        paths = [paths]
    desc = str(fields.get("description", ""))
    if client == "claude-code":
        head = ["---", f"description: {_yaml_plain_or_quoted(desc)}", "paths:"] + [f"  - {_yaml_str(str(p))}"
                                                                                     for p in paths]
    elif client == "copilot":
        head = ["---", f"description: {_yaml_str(desc)}", f"applyTo: {_yaml_str(','.join(paths))}"]
    elif client == "cursor":
        head = ["---", f"description: {_yaml_plain_or_quoted(desc)}", f"globs: {','.join(paths)}", "alwaysApply: false"]
    elif client == "antigravity":
        # A rule without valid frontmatter is silently dropped; globs is one comma-separated string, quoted so a
        # leading `*` is not read as a YAML alias (reference/clients.md, [ag-rules]).
        head = ["---", "trigger: glob", f"globs: {_yaml_str(', '.join(paths))}", f"description: {_yaml_str(desc)}"]
    else:
        raise ValueError(f"{client} has no path-scoped rules; it reads {CANONICAL_RULES}/ through its instruction file")
    # The body is kept byte for byte except for links to a sibling rulebook (`tooling-x.md`), so with copies a
    # canonical rulebook already in Claude Code's form renders unchanged. A sibling's copy carries the assistant's
    # suffix; with packRulebooks "index" a pack rulebook has no copy, so its link goes to the canonical file.
    folder, suffix = RULE_FORMATS[client]
    up = "../" * len(PurePosixPath(folder).parts)

    def link(m: re.Match) -> str:
        rid, anchor = m.group(1), m.group(2) or ""
        if pack_rulebooks == "index" and PACK_RULEBOOK.fullmatch(rid):
            return f"]({up}{CANONICAL_RULES}/{rid}.md{anchor})"
        return f"]({rid}{suffix}{anchor})"

    if suffix != ".md" or pack_rulebooks == "index":
        body = SIBLING_LINK.sub(link, body)
    return "\n".join(head + ["---"]) + "\n" + body.rstrip("\n") + "\n"


def rule_path(src: Path, client: str) -> str:
    folder, suffix = RULE_FORMATS[client]
    return f"{folder}/{src.name.removesuffix('.md')}{suffix}"


# --- agents --------------------------------------------------------------------------------------------------------

def _grant(fields: dict) -> list[str]:
    tools = fields.get("tools", [])
    if isinstance(tools, str):
        tools = [t.strip() for t in tools.split(",") if t.strip()]
    return list(tools)


def _needs_quotes(value) -> bool:
    return isinstance(value, str) and (value == "" or bool(re.search(r"[:#\[\]{}&*!|>'\"%@`]|^\s|\s$", value)))


def _frontmatter(fields: dict) -> str:
    lines = ["---"]
    for key, value in fields.items():
        if isinstance(value, list):
            lines.append(f"{key}: [{', '.join(json.dumps(v) for v in value)}]")
        else:
            lines.append(f"{key}: {json.dumps(value, ensure_ascii=False) if _needs_quotes(value) else value}")
    return "\n".join(lines + ["---"]) + "\n"


def _toml_string(value: str) -> str:
    if "'''" not in value and not value.startswith("\n"):
        return "'''\n" + value + "'''"
    return json.dumps(value, ensure_ascii=False)  # a TOML basic string accepts JSON's escapes for this text


# Frontmatter a project agent's host honours with more than the agent's own tools: its permission mode, hooks that
# run commands, MCP servers that start processes, a first prompt. A materialized agent is regenerated from team
# files, so a key slipped into one would be rendered into .claude/agents and honoured there (threat model T12).
PRIVILEGED_AGENT_KEYS = ("permissionMode", "hooks", "mcpServers", "initialPrompt")


def render_agent(text: str, client: str) -> str:
    """A Claude Code agent file (frontmatter name, description, tools; body = instructions) for the assistant."""
    fields, body, errors = split(text)
    if errors or not fields.get("name") or not fields.get("description"):
        raise ValueError("the agent needs frontmatter with name and description")
    privileged = [k for k in PRIVILEGED_AGENT_KEYS if k in fields]
    if privileged:
        raise ValueError(f"the agent sets {', '.join(privileged)}, which would give it host privileges where it is "
                         "installed; stackfoundry never renders these. Remove them, or keep this agent outside "
                         "stackfoundry and record the exception with /stackfoundry:customize")
    body = body.lstrip("\n")
    grant = _grant(fields)
    if client in ("claude-code", "cursor"):
        return text if text.endswith("\n") else text + "\n"
    if client == "copilot":
        tools: list[str] = []
        for t in grant:
            # An MCP tool keeps its server: mcp__server__tool -> server/tool, Copilot's form.
            alias = COPILOT_TOOLS.get(t) or (t[5:].replace("__", "/", 1) if t.startswith("mcp__") else None)
            if alias and alias not in tools:
                tools.append(alias)
        if not tools:
            # Copilot reads `tools: []` as "no tools at all" and a missing list as "every tool": neither keeps the
            # source agent's intent, so refuse instead of guessing.
            raise ValueError(f"{fields['name']}: no tool in its grant has a Copilot alias ({', '.join(grant) or 'none'})")
        return _frontmatter({"name": fields["name"], "description": fields["description"], "tools": tools}) + body
    if client == "gemini":
        gtools: list[str] = []
        for t in grant:
            for g in GEMINI_TOOLS.get(t, []):
                if g not in gtools:
                    gtools.append(g)
        return _frontmatter({"name": fields["name"], "description": fields["description"], "kind": "local",
                             "tools": gtools}) + body
    if client == "antigravity":
        atools: list[str] = []
        for t in grant:
            for a in ANTIGRAVITY_TOOLS.get(t, []):
                if a not in atools:
                    atools.append(a)
        if not atools:
            # Without `tools` the agent gets every tool: refuse rather than widen the grant.
            raise ValueError(f"{fields['name']}: no tool in its grant has an Antigravity equivalent "
                             f"({', '.join(grant) or 'none'})")
        return _frontmatter({"name": fields["name"], "description": fields["description"], "tools": atools}) + body
    if client == "codex":
        # Codex custom agents: name, description, developer_instructions. A read-only grant becomes a read-only
        # sandbox, since Codex agents have no per-tool grant.
        lines = [f"name = {json.dumps(fields['name'])}",
                 f"description = {json.dumps(str(fields['description']), ensure_ascii=False)}"]
        if not set(grant) & {"Edit", "Write", "MultiEdit", "NotebookEdit"}:
            lines.append('sandbox_mode = "read-only"')
        lines.append(f"developer_instructions = {_toml_string(body.rstrip() + chr(10))}")
        return "\n".join(lines) + "\n"
    raise ValueError(f"unknown client {client!r}")


def agent_path(src: Path, client: str) -> str:
    if client not in AGENT_FORMATS:
        raise ValueError(f"{client} documents no project agents folder; its agents come with the plugin")
    folder, suffix = AGENT_FORMATS[client]
    return f"{folder}/{src.name.removesuffix('.md')}{suffix}"


# --- CLI -----------------------------------------------------------------------------------------------------------

def _write(root: Path, rel: str, text: str, newline: str = "\n") -> None:
    """Atomic, like `pack render --out`: an interrupted write never leaves a truncated rulebook or agent. Line endings
    are `newline` whatever the platform (LF unless an existing file the caller splices into uses CRLF)."""
    from .fsutil import atomic_write
    atomic_write(root / rel, text, newline)
    print(f"wrote {rel}")


def missing_copies(root: Path, data: dict) -> dict:
    """The copies `data` (an `outputs` result) calls for that are not in the repo. Read-only.

    Rulebooks: a copy of every canonical rulebook in each assistant's rules folder, pack rulebooks left out when
    packRulebooks is "index". Team agents: each materialized agent (a target's `materialized` value, or a manifest
    entry of kind materialized) as `.stackfoundry/agents/<name>.md` plus each assistant's copy. One kept only in an
    assistant's agents folder is accepted when the manifest records that copy as materialized; without the record it
    is `notRecorded`, since upgrade would then treat it as a generated file."""
    from . import manifest
    from .profile import TARGETS, load_targets
    missing: list[dict] = []
    not_recorded: list[dict] = []
    rules_dir = root / CANONICAL_RULES
    ids = sorted(p.stem for p in rules_dir.glob("*.md")) if rules_dir.is_dir() else []
    for r in data["rules"]:
        for rid in ids:
            if data.get("packRulebooks") == "index" and PACK_RULEBOOK.fullmatch(rid):
                continue
            rel = f"{r['folder']}/{rid}{r['suffix']}"
            if not (root / rel).is_file():
                missing.append({"file": rel, "source": f"{CANONICAL_RULES}/{rid}.md", "client": r["client"]})
    files = manifest.load(root).get("files", {})
    recorded = {rel for rel, e in files.items() if isinstance(e, dict) and e.get("kind") == "materialized"}
    names = {Path(rel).stem for rel in recorded if rel.startswith(CANONICAL_AGENTS + "/")}
    for t in load_targets(root).get("targets", []) if (root / TARGETS).is_file() else []:
        mat = t.get("materialized") if isinstance(t, dict) else None
        names |= {v for v in (mat.values() if isinstance(mat, dict) else []) if isinstance(v, str)}
    for name in sorted(names):
        canonical = f"{CANONICAL_AGENTS}/{name}.md"
        copies = [(f"{a['folder']}/{name}{a['suffix']}", a["client"]) for a in data["agents"]]
        if (root / canonical).is_file():
            missing += [{"file": c, "source": canonical, "client": client}
                        for c, client in copies if not (root / c).is_file()]
            continue
        present = [c for c, _ in copies if (root / c).is_file()]
        if not present:
            missing.append({"file": canonical, "source": "targets.json materialized", "client": None})
        elif not any(c in recorded for c in present):
            not_recorded += [{"file": c, "fix": f"stackfoundry manifest record {c} --kind materialized"}
                             for c in present]
    return {"missing": missing, "notRecorded": not_recorded}


def main_outputs(args) -> int:
    from . import config
    root = Path(args.root).resolve() if args.root else find_root(Path.cwd())
    settings = config.load(root)
    clients = args.clients.split(",") if args.clients else settings["clients"]
    unknown = [c for c in clients if c not in CLIENTS]
    if unknown:
        print(f"outputs: unknown client(s) {unknown}; known: {', '.join(CLIENTS)}", file=sys.stderr)
        return 2
    data = outputs(clients, settings["packRulebooks"])
    if getattr(args, "check", False):
        found = missing_copies(root, data)
        if args.json:
            print(json.dumps(found, indent=2))
        else:
            for m in found["missing"]:
                print(f"missing: {m['file']} (from {m['source']})")
            for n in found["notRecorded"]:
                print(f"not recorded: {n['file']} is a materialized agent kept only here; run `{n['fix']}`")
            print(f"outputs --check: {len(found['missing'])} missing, {len(found['notRecorded'])} not recorded")
        return 1 if found["missing"] or found["notRecorded"] else 0
    if args.json:
        print(json.dumps(data, indent=2))
        return 0
    print(f"clients: {', '.join(data['clients'])}")
    index_only = (" (pack rulebooks: none, read through .stackfoundry/rulebooks.md)"
                  if data["packRulebooks"] == "index" and data["rules"] else "")
    print(f"rulebooks: canonical in {data['canonicalRules']}/; copies: "
          + ("; ".join(f"{r['client']} {r['folder']}/<id>{r['suffix']}" for r in data["rules"]) or "none")
          + index_only)
    if data["rulesReadFromInstructions"]:
        print(f"  read through the instruction file by: {', '.join(data['rulesReadFromInstructions'])}")
    print(f"instruction blocks: {', '.join(data['instructions'])}")
    print(f"generated skills: {', '.join(data['skills'])}")
    print(f"team agents: canonical in {data['canonicalAgents']}/; copies: "
          + ("; ".join(f"{a['client']} {a['folder']}/<name>{a['suffix']}" for a in data["agents"]) or "none"))
    return 0


def main_render(args, kind: str) -> int:
    from . import config
    src = Path(args.source)
    text = src.read_text(encoding="utf-8-sig")
    root = Path(args.root).resolve() if args.root else find_root(src.resolve().parent)
    out = (render_rule(text, args.client, config.load(root)["packRulebooks"]) if kind == "rule"
           else render_agent(text, args.client))
    if args.write:
        _write(root, rule_path(src, args.client) if kind == "rule" else agent_path(src, args.client), out)
    elif args.out:
        _write(Path.cwd(), args.out, out)
    else:
        sys.stdout.write(out)
    return 0
