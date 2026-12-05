# Pitfalls of working from the home directory

**File search from `~` walks everything.** On macOS it reaches `~/Library` and raises "access data from other
apps" prompts; everywhere it crawls caches and dependency trees. `guard_home_glob` denies a Glob whose root is
the home directory or above and suggests the narrower call.

**Everything loaded at start is paid for on every turn.** `~/CLAUDE.md` and the memory index load with each
message. Keep the router file short and move detail into notes that are recalled only when they match.

**Recall that is too eager is worse than none.** Irrelevant notes push the request further from the answer.
The default requires two shared content words and never repeats a note inside a session.

**A session named after a folder is unfindable.** From `~` every session has the same folder. `session_topic`
keeps a three-word topic per session; `raynsis-concierge sessions` prints the resume command.
