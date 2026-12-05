"""UserPromptSubmit hook: suggest the skills and agents that fit the request.

The user never picks a folder or names a tool. A routing table (~/.raynsis-concierge/routing.json) maps phrases to skills
and agents; when a phrase appears in the prompt the match is written into the context, so the model sees it before
it answers. At most three suggestions, each logged with the phrase that triggered it.

Routing table entry: {"name": "invoice-chaser", "kind": "skill", "phrases": ["overdue invoice", "chase payment"]}
"""
from __future__ import annotations

import sys

from ..common import base_dir, load_json, log, read_event

MAX_SUGGESTIONS = 3


def match(prompt: str, table: list) -> list:
    """Entries whose phrase occurs in the prompt, longest matching phrase first (a longer phrase is a more specific hit)."""
    text = " " + " ".join((prompt or "").casefold().split()) + " "
    hits = []
    for entry in table:
        if not isinstance(entry, dict) or not entry.get("name"):
            continue
        best = ""
        for phrase in entry.get("phrases") or []:
            p = " ".join(str(phrase).casefold().split())
            if p and p in text and len(p) > len(best):
                best = p
        if best:
            hits.append((len(best), entry, best))
    hits.sort(key=lambda h: -h[0])
    return [(e, p) for _, e, p in hits[:MAX_SUGGESTIONS]]


def render(hits: list) -> str:
    lines = ["Routing (raynsis-concierge): this request matches the following tools."]
    for entry, phrase in hits:
        kind = "agent" if entry.get("kind") == "agent" else "skill"
        lines.append(f'- `{entry["name"]}` ({kind}) · matched phrase: "{phrase}"')
    lines.append("Use them if they fit the job. Not using one is your call; no need to explain it.")
    return "\n".join(lines)


def main() -> int:
    try:
        event = read_event()
        prompt = str(event.get("prompt") or "")
        if not prompt.strip() or prompt.lstrip().startswith("/"):
            return 0
        table = load_json(base_dir() / "routing.json", [])
        hits = match(prompt, table if isinstance(table, list) else [])
        if hits:
            print(render(hits))
            log("route", {"session": event.get("session_id"), "suggested": [e["name"] for e, _ in hits], "phrases": [p for _, p in hits]})
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
