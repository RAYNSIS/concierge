"""UserPromptSubmit hook: name each session after its work, not after its folder.

When every session starts in the home directory, the folder name tells you nothing. This hook derives a topic of
up to three words from the first prompt (no model call), stores it in ~/.raynsis-concierge/sessions/<id>.json and keeps the
last prompt time fresh. `raynsis-concierge sessions` lists them with the command that reopens each one.
"""
from __future__ import annotations

import sys
import time
from collections import Counter

from ..common import base_dir, load_json, read_event, save_json, words

MAX_WORDS = 3


def topic(prompt: str) -> str:
    """Up to three content words: the most repeated first, ties in order of appearance."""
    ws = words(prompt)
    if not ws:
        return "untitled"
    count = Counter(ws)
    first = {w: i for i, w in reversed(list(enumerate(ws)))}
    chosen = sorted(count, key=lambda w: (-count[w], first[w]))[:MAX_WORDS]
    chosen.sort(key=lambda w: first[w])
    return " ".join(chosen)


def main() -> int:
    try:
        event = read_event()
        session = str(event.get("session_id") or "")
        prompt = str(event.get("prompt") or "")
        if not session or not prompt.strip():
            return 0
        path = base_dir() / "sessions" / f"{session}.json"
        record = load_json(path, {})
        if not isinstance(record, dict):
            record = {}
        if not record.get("topic") and not prompt.lstrip().startswith("/"):
            record["topic"] = topic(prompt)
            record["started"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        record.update({"session": session, "cwd": event.get("cwd"), "last": time.strftime("%Y-%m-%dT%H:%M:%S"),
                       "prompts": int(record.get("prompts") or 0) + 1})
        save_json(path, record)
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
