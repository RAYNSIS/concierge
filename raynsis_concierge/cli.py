"""raynsis-concierge command line: install, undo, doctor, sessions, search."""
from __future__ import annotations

import argparse
import shutil
import sys
import time
from pathlib import Path

from . import __version__
from .common import base_dir, claude_dir, load_json, save_json
from .hooks.memory_recall import memory_dir, parse_note, rank

MARK = "raynsis_concierge.hooks."
HOOKS = [
    ("UserPromptSubmit", None, "route_prompt"),
    ("UserPromptSubmit", None, "memory_recall"),
    ("UserPromptSubmit", None, "session_topic"),
    ("PreToolUse", "Glob", "guard_home_glob"),
]
TEMPLATES = Path(__file__).parent / "templates"


def command(module: str) -> str:
    return f'"{sys.executable}" -m {MARK}{module}'


def settings_path() -> Path:
    return claude_dir() / "settings.json"


def installed(settings: dict) -> list:
    found = []
    for event, groups in (settings.get("hooks") or {}).items():
        for group in groups or []:
            for hook in group.get("hooks") or []:
                if MARK in str(hook.get("command") or ""):
                    found.append((event, str(hook["command"]).rsplit(MARK, 1)[1]))
    return found


def strip(settings: dict) -> int:
    """Remove every raynsis-concierge hook, and any group or event left empty by that. Returns how many were removed."""
    removed = 0
    hooks = settings.get("hooks") or {}
    for event in list(hooks):
        groups = []
        for group in hooks[event] or []:
            keep = [h for h in group.get("hooks") or [] if MARK not in str(h.get("command") or "")]
            removed += len(group.get("hooks") or []) - len(keep)
            if keep:
                groups.append({**group, "hooks": keep})
        if groups:
            hooks[event] = groups
        else:
            del hooks[event]
    if "hooks" in settings and not hooks:
        del settings["hooks"]
    return removed


def do_install(_args) -> int:
    path = settings_path()
    settings = load_json(path, {})
    if not isinstance(settings, dict):
        print(f"raynsis-concierge: {path} is not a JSON object; nothing changed.")
        return 1
    if path.exists():
        backup = path.with_name(f"settings.json.raynsis-concierge-backup-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(path, backup)
        print(f"backup: {backup}")
    strip(settings)
    hooks = settings.setdefault("hooks", {})
    for event, matcher, module in HOOKS:
        group = {"hooks": [{"type": "command", "command": command(module), "timeout": 10}]}
        if matcher:
            group["matcher"] = matcher
        hooks.setdefault(event, []).append(group)
    save_json(path, settings)
    base = base_dir()
    base.mkdir(parents=True, exist_ok=True)
    for name, target in (("routing.example.json", base / "routing.json"), ("CLAUDE.home.md", base / "CLAUDE.home.md")):
        if not target.exists():
            shutil.copy2(TEMPLATES / name, target)
            print(f"created: {target}")
    print(f"installed {len(HOOKS)} hooks into {path}")
    print("next: edit ~/.raynsis-concierge/routing.json, copy ~/.raynsis-concierge/CLAUDE.home.md to ~/CLAUDE.md, then start `claude` in your home directory.")
    return 0


def do_undo(_args) -> int:
    path = settings_path()
    settings = load_json(path, None)
    if not isinstance(settings, dict):
        print("raynsis-concierge: no settings file to change.")
        return 0
    removed = strip(settings)
    if removed:
        save_json(path, settings)
    print(f"removed {removed} hooks from {path}. Your notes, routing table and logs in {base_dir()} were left in place.")
    return 0


def do_doctor(_args) -> int:
    problems = 0

    def check(ok: bool, good: str, bad: str) -> None:
        nonlocal problems
        problems += 0 if ok else 1
        print(("ok    " if ok else "check ") + (good if ok else bad))

    print(f"raynsis-concierge {__version__} · python {sys.version.split()[0]} · {sys.platform}")
    settings = load_json(settings_path(), {})
    have = {m for _, m in installed(settings if isinstance(settings, dict) else {})}
    want = {m for _, _, m in HOOKS}
    check(have >= want, f"{len(want)} hooks registered in {settings_path()}", f"missing hooks: {', '.join(sorted(want - have))} · run `raynsis-concierge install`")
    routing = load_json(base_dir() / "routing.json", None)
    check(isinstance(routing, list) and len(routing) > 0, f"routing table has {len(routing or [])} entries", f"no routing table at {base_dir() / 'routing.json'}")
    home = str(Path.home())
    mem = memory_dir(home)
    notes = list(mem.glob("*.md")) if mem.is_dir() else []
    check(mem.is_dir(), f"memory directory {mem} · {len(notes)} notes", f"no memory directory yet at {mem} (Claude Code creates it on first use from ~)")
    check((Path.home() / "CLAUDE.md").exists(), "~/CLAUDE.md router file present", "no ~/CLAUDE.md: copy ~/.raynsis-concierge/CLAUDE.home.md there and fill it in")
    index = mem / "MEMORY.md"
    if index.exists():
        size = index.stat().st_size
        check(size <= 20_000, f"MEMORY.md is {size} bytes", f"MEMORY.md is {size} bytes: it loads on every turn, trim it under 20,000")
    print("all good" if not problems else f"{problems} thing(s) to look at")
    return 0 if not problems else 1


def do_sessions(args) -> int:
    d = base_dir() / "sessions"
    records = [load_json(p, {}) for p in d.glob("*.json")] if d.is_dir() else []
    records = sorted((r for r in records if isinstance(r, dict) and r.get("session")), key=lambda r: str(r.get("last")), reverse=True)
    if not records:
        print("no sessions recorded yet")
        return 0
    for r in records[: args.limit]:
        print(f'{r.get("last", "?"):19}  {str(r.get("topic") or "untitled"):32}  claude --resume {r["session"]}')
    return 0


def do_search(args) -> int:
    d = memory_dir(str(Path.home()))
    notes = [parse_note(p) for p in sorted(d.glob("*.md")) if p.name != "MEMORY.md"] if d.is_dir() else []
    hits = rank(" ".join(args.query), notes, min_shared=1)
    if not hits:
        print(f"nothing matched in {len(notes)} notes (searched {d})")
        return 1
    for note, shared in hits[: args.limit]:
        print(f'{note["file"]}  ·  {note["description"][:100]}  ·  matched: {", ".join(shared)}')
    return 0


def main(argv=None) -> int:
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to a legacy code page
        try:
            _s.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    p = argparse.ArgumentParser(prog="raynsis-concierge", description="Run Claude Code from your home directory, with no project folder to pick.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("install", help="add the hooks to Claude Code's settings.json (a backup is taken first)").set_defaults(fn=do_install)
    sub.add_parser("undo", help="remove the hooks again").set_defaults(fn=do_undo)
    sub.add_parser("doctor", help="check the install and print what was found").set_defaults(fn=do_doctor)
    s = sub.add_parser("sessions", help="list recent sessions by topic, with the command that reopens each")
    s.add_argument("--limit", type=int, default=15)
    s.set_defaults(fn=do_sessions)
    s = sub.add_parser("search", help="search your memory notes")
    s.add_argument("query", nargs="+")
    s.add_argument("--limit", type=int, default=10)
    s.set_defaults(fn=do_search)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
