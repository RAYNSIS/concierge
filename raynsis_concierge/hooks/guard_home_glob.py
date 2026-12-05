"""PreToolUse hook for the Glob tool: never let a file search start at the home directory or above it.

Working from the home directory has one real cost. A glob rooted at ~ walks everything under it, including
~/Library on macOS (which raises "access data from other apps" permission prompts) and every cache and dependency
tree on any system. The search is slow, noisy and almost never what was meant.

Rule: if the search root is the home directory or one of its ancestors, the call is denied with a hint that names
a narrower root. A path that points inside the home directory is always allowed.
"""
from __future__ import annotations

import os
import sys

from ..common import log, read_event

WILDCARDS = set("*?[{")


def resolve(path: str, cwd: str) -> str:
    path = os.path.expandvars(os.path.expanduser(path))
    if not os.path.isabs(path):
        path = os.path.join(cwd, path)
    return os.path.realpath(path)


def search_root(tool_input: dict, cwd: str) -> tuple:
    """(root, pattern relative to root). For an absolute pattern the fixed prefix is the root."""
    pattern = str(tool_input.get("pattern") or "")
    root = resolve(str(tool_input.get("path") or "") or cwd, cwd)
    if pattern.startswith(("/", "~")) or os.path.isabs(pattern):
        parts = os.path.expanduser(pattern).replace("\\", "/").split("/")
        fixed = []
        for part in parts:
            if WILDCARDS & set(part):
                break
            fixed.append(part)
        if len(fixed) < len(parts):
            root = resolve("/".join(fixed) or "/", cwd)
            pattern = "/".join(parts[len(fixed):])
    return root, pattern


def too_wide(root: str, home: str) -> bool:
    r, h = os.path.normcase(os.path.normpath(root)), os.path.normcase(os.path.normpath(home))
    if r == h or os.path.dirname(r) == r:  # the home directory itself, or a filesystem root (/ or C:\\)
        return True
    try:
        return os.path.commonpath([r, h]) == r  # an ancestor of the home directory
    except ValueError:  # different drives on Windows
        return False


def hint(root: str, pattern: str, home: str) -> str:
    head, _, rest = pattern.partition("/")
    if root == home and head and not (WILDCARDS & set(head)) and os.path.isdir(os.path.join(home, head)):
        return f'Search inside that folder instead: path="{os.path.join(home, head)}", pattern="{rest or "*"}".'
    return "Name the folder to search (path=...), or use a content search limited to a folder."


def main() -> int:
    try:
        event = read_event()
        if event.get("tool_name") != "Glob":
            return 0
        home = os.path.realpath(os.path.expanduser("~"))
        cwd = str(event.get("cwd") or os.getcwd())
        root, pattern = search_root(event.get("tool_input") or {}, cwd)
        if not too_wide(root, home):
            return 0
        log("guard_glob", {"session": event.get("session_id"), "root": root, "pattern": pattern})
        sys.stderr.write(f"raynsis-concierge: a file search rooted at {root} would walk the whole home directory. {hint(root, pattern, home)}\n")
        return 2
    except Exception:
        return 0


if __name__ == "__main__":
    sys.exit(main())
