# RAYNSIS Concierge

**Open one terminal. Say what you need. No project folder, no setup per task.**

raynsis-concierge turns Claude Code into a single home-directory assistant. You start `claude` in your home directory and
state the job in plain words. Four small hooks do the rest:

| Hook | When it runs | What it does |
|---|---|---|
| `route_prompt` | every prompt | Finds the skills and agents whose trigger phrases appear in your request and puts them in front of the model. |
| `memory_recall` | every prompt | Adds the memory notes that match the request: at most 2 notes and 700 characters, once per session, every decision logged. |
| `session_topic` | every prompt | Names the session after the work (three words, no model call) so you can find and reopen it later. |
| `guard_home_glob` | before a file search | Stops a search rooted at the home directory before it walks every folder you own. |

Pure Python standard library. No database, no model calls, no network.

## Install

```
pip install raynsis-concierge
raynsis-concierge install
raynsis-concierge doctor
```

`install` backs up `~/.claude/settings.json`, adds four hook entries and leaves every other setting alone.
`raynsis-concierge undo` removes them again. `doctor` prints what it found and what is missing.

Then:

1. Edit `~/.raynsis-concierge/routing.json`: one entry per skill or agent, with the phrases that should trigger it.
2. Copy `~/.raynsis-concierge/CLAUDE.home.md` to `~/CLAUDE.md` and describe where your things live.
3. Start `claude` in your home directory.

## Daily use

```
raynsis-concierge sessions
raynsis-concierge search supplier payment
```

`sessions` lists recent sessions by topic with the command that reopens each one. `search` looks through your
memory notes with the same matcher the hook uses.

## What "no folder" means

Your work still lives in folders. The difference is that you never choose one: the router file says what lives
where, the routing table says which tool fits which request, and memory notes carry what was decided before.
The assistant navigates; you describe the job.

## Measured, not assumed

Every hook appends one JSON line per decision to `~/.raynsis-concierge/log/`. Memory recall is strict on purpose: a
recalled note costs context on every later turn. In the system this was extracted from, loosening the matcher
to one shared word made 41% of recalled notes irrelevant on 179 real prompts; requiring two brought it to 8%.
Read your own log before changing the thresholds.

## Limits

- Tested on macOS with Python 3.9. Linux should work; Windows is not tested yet.
- The memory directory name is derived from the working directory the way Claude Code does it today. If that
  changes, set `"memory_dir"` in `~/.raynsis-concierge/config.json`.
- Hooks fail open: if one breaks, your prompt still goes through.

## Tests

```
python -m unittest discover tests
```
