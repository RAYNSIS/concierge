"""UserPromptSubmit hook: bring the memory notes that fit the request into the context.

Claude Code keeps a memory directory per working directory. Started from the home directory, every session shares
one: ~/.claude/projects/<encoded home path>/memory/*.md. Each note has front matter with `name` and `description`.

Recall is deliberately strict, because every recalled note is paid for on every later turn:
  - a note is recalled only if it shares at least MIN_SHARED content words with the prompt
  - at most MAX_NOTES notes and MAX_CHARS characters per prompt
  - a note is recalled once per session
  - every decision is logged (recalled or skipped), so precision can be measured from the log
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from ..common import base_dir, claude_dir, config, load_json, log, read_event, save_json, words

MIN_SHARED = 2
MAX_NOTES = 2
MAX_CHARS = 700


def encode_cwd(cwd: str) -> str:
    """Claude Code names a project's directory after its path, every non-alphanumeric character replaced by a dash."""
    return re.sub(r"[^A-Za-z0-9]", "-", cwd)


def memory_dir(cwd: str) -> Path:
    override = config().get("memory_dir")
    if override:
        return Path(str(override)).expanduser()
    return claude_dir() / "projects" / encode_cwd(cwd) / "memory"


def parse_note(path: Path) -> dict:
    """name, description and body of one note. Notes without front matter use the file name and first line."""
    text = path.read_text(encoding="utf-8", errors="replace")
    name, description, body = path.stem, "", text
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", text, re.S)
    if m:
        body = m.group(2)
        for line in m.group(1).splitlines():
            key, _, value = line.partition(":")
            value = value.strip().strip("\"'")
            if key.strip() == "name" and value:
                name = value
            elif key.strip() == "description" and value:
                description = value
    if not description:
        description = next((line.strip("# ").strip() for line in body.splitlines() if line.strip()), "")
    return {"file": path.name, "name": name, "description": description, "body": body.strip()}


def rank(prompt: str, notes: list, min_shared: int = MIN_SHARED) -> list:
    """Notes sharing at least `min_shared` content words with the prompt, best first. Word prefixes count
    (invoice ~ invoices) so inflected languages still match."""
    asked = set(words(prompt))
    ranked = []
    for note in notes:
        have = set(words(note["name"].replace("-", " ").replace("_", " ") + " " + note["description"]))
        shared = {a for a in asked for h in have if a == h or (len(a) >= 5 and len(h) >= 5 and (a.startswith(h[:5]) and h.startswith(a[:5])))}
        if len(shared) >= min_shared:
            ranked.append((len(shared), note, sorted(shared)))
    ranked.sort(key=lambda r: (-r[0], r[1]["file"]))
    return [(n, s) for _, n, s in ranked]


def render(picked: list, budget: int = MAX_CHARS) -> str:
    out = ["Memory (raynsis-concierge): notes that match this request."]
    left = budget
    for note, _ in picked:
        piece = f'- {note["name"]}: {note["description"]}'
        body = " ".join(note["body"].split())
        if body and body != note["description"]:
            piece += " · " + body
        piece = piece[: max(0, left)]
        if not piece:
            break
        out.append(piece + f' ({note["file"]})')
        left -= len(piece)
    return "\n".join(out)


def main() -> int:
    try:
        event = read_event()
        prompt = str(event.get("prompt") or "")
        cwd = str(event.get("cwd") or Path.cwd())
        session = str(event.get("session_id") or "nosession")
        if not prompt.strip() or prompt.lstrip().startswith("/"):
            return 0
        d = memory_dir(cwd)
        if not d.is_dir():
            return 0
        notes = [parse_note(p) for p in sorted(d.glob("*.md")) if p.name != "MEMORY.md"]
        state_file = base_dir() / "state" / f"recalled-{session}.json"
        seen = set(load_json(state_file, []))
        picked = [(n, s) for n, s in rank(prompt, notes) if n["file"] not in seen][:MAX_NOTES]
        log("recall", {"session": session, "notes": len(notes), "recalled": [n["file"] for n, _ in picked], "shared": [s for _, s in picked]})
        if picked:
            print(render(picked))
            save_json(state_file, sorted(seen | {n["file"] for n, _ in picked}))
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
