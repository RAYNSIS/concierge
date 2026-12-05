"""Shared helpers. Standard library only; every hook fails open (a broken hook must never block the user)."""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path


def base_dir() -> Path:
    """Where raynsis-concierge keeps its config, state and logs. Override with RAYNSIS_CONCIERGE_HOME."""
    return Path(os.environ.get("RAYNSIS_CONCIERGE_HOME") or Path.home() / ".raynsis-concierge")


def claude_dir() -> Path:
    """Claude Code's config directory. Honors CLAUDE_CONFIG_DIR."""
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def read_event() -> dict:
    """The hook payload Claude Code writes to stdin. Empty dict when there is none."""
    try:
        raw = sys.stdin.read()
        data = json.loads(raw) if raw.strip() else {}
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def log(name: str, record: dict) -> None:
    """Append one JSON line to ~/.raynsis-concierge/log/<name>.jsonl. Logs are append-only so the cost of every hook can be measured later."""
    try:
        d = base_dir() / "log"
        d.mkdir(parents=True, exist_ok=True)
        record = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), **record}
        with open(d / f"{name}.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


_WORD = re.compile(r"[^\W\d_]{3,}", re.UNICODE)

# Small, language-neutral stop list; extend it in ~/.raynsis-concierge/config.json ("stopwords").
STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "have", "has", "are", "was", "will", "can", "you", "your", "our",
    "please", "need", "want", "make", "what", "when", "where", "which", "how", "about", "into", "should", "would", "could",
    "bir", "ile", "için", "ama", "gibi", "daha", "olan", "var", "yok", "bunu", "şunu", "nasıl", "neden",
}


def words(text: str, extra_stop: frozenset = frozenset()) -> list:
    """Lower-cased content words of 3+ letters, in order, without stop words."""
    return [w for w in (m.group(0).casefold() for m in _WORD.finditer(text or "")) if w not in STOPWORDS and w not in extra_stop]


def config() -> dict:
    cfg = load_json(base_dir() / "config.json", {})
    return cfg if isinstance(cfg, dict) else {}
