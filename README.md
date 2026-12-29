# claude-clock

[![checks](https://github.com/omars-lab/claude-clock/actions/workflows/checks.yml/badge.svg)](https://github.com/omars-lab/claude-clock/actions/workflows/checks.yml)
[![licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

A highlight reel of your Claude Code work, on a LaMetric TIME pixel clock.

<p align="center">
  <img src="docs/media/clock.svg" width="720" alt="A drawn pixel clock: a walking Claude icon beside scrolling stats such as tokens today, comments all time, plan used and a bar chart of tokens per day (sample numbers)">
</p>

The clock shows what got done, not a to-do list. Each stat is one scrolling sentence that names
its time window ("~40 MILLION TOKENS TODAY", "* 12 DAYS IN A ROW WITH CLAUDE *"), with its own
8 x 8 icon. Stats come in random order, and records and milestones get fireworks. The numbers in
the drawing are samples.

- **Runs on your Mac and your home network.** A small background job builds the frames and pushes
  them to the clock's local API. No cloud account is needed.
- **Reads what Claude Code already writes.** Tokens and cost from `ccusage`, sessions from a hook,
  commits from `git log`, plan used from the status line.
- **Keeps secrets out of the repo.** The clock's key lives in the macOS Keychain. Every commit and
  push is scanned with gitleaks.

Unofficial: not made by or affiliated with Anthropic or LaMetric. The Claude icon is a fan-made
pixel drawing.

## Quick start

You need a LaMetric TIME on the same network, macOS, [uv](https://docs.astral.sh/uv/) and
[ccusage](https://github.com/ryoppippi/ccusage).

```sh
uv tool install --editable .     # puts `lametric` on PATH
lametric device find             # finds the clock and saves its address
lametric device save-key         # checks the device key on the clipboard, saves it to the Keychain
lametric frames --preview        # what the clock would show, in the terminal
make pusher-install              # the background job that keeps the clock current
```

A second copy of each secret is optional: point `CLAUDE_CLOCK_BACKUP` at your own password
manager's command (see `lametric/backup.py`).

## How it works

```
Claude Code hooks + status line --> snapshot --> frames --> clock's local API (every 60 s)
ccusage, git log, hub comments  --> day-by-day history --> 30-day totals, top day, streak, chart
```

- `lametric/frames.py` turns the numbers into the reel; `art/` holds the icons as text grids.
- `preview/` is the page the reel's look was chosen on (`make comments`), and
  `make clock-svg` draws the clock above from the same icons and font.
- `worker/` is an optional Cloudflare Worker, so the clock can poll from anywhere and add up
  more than one Mac. It is not needed for the home setup.
- The design notes are in `docs/design/`.

## Pages

The published pages for this repo are listed in [artifact.md](artifact.md).

## Setup

```sh
brew install gitleaks
make install-hooks
make help
```

Every commit is scanned for secrets. Checks live in the `Makefile`.

## Feed it from Claude Code (once per Mac)

```sh
uv tool install --editable .              # puts `lametric` on PATH (~/.local/bin)
python3 scripts/install-claude-hooks.py   # dry run: shows the hooks and the status line line
python3 scripts/install-claude-hooks.py --apply
lametric frames --preview                 # what the clock would show
```

The hooks and the status line call the bare `lametric` command, so the settings file holds no
path. `--uninstall --apply` takes them out again.

## Stats: `lametric stats`

The clock is a highlight reel of the work done. Its stats come from a day-by-day history kept in
the state folder (`~/.local/state/claude-clock/history/days.json`), never in the repo. Each row is
one local calendar day, with facts only: work tokens (input, output and cache creation; no cache
reads), estimated cost, comments left on hub pages, artifacts made, sessions started and git
commits. Totals, the top day, the streak, a new record and the chart are worked out from the rows
each time they are read.

```sh
lametric stats refresh          # bring the history up to date (the first run backfills)
lametric stats show             # every stat with its window, e.g. "1.2M work tokens, past 30 days"
lametric stats show --json      # the same, for scripts
lametric stats push --dry-run   # the frames the clock would get; sends nothing
lametric stats push [--force]   # send when the frames changed or the last send is 10+ minutes old
```

- **Tokens and cost:** `ccusage daily --json --offline`. The first run takes every day ccusage
  knows; later runs start from the last day counted (at the latest yesterday). The same run keeps
  today's tokens for the clock, so ccusage runs once per refresh.
- **Comments:** the owner's comments in `.page-comments/threads/` under `CLAUDE_CLOCK_COMMENT_ROOTS`,
  by the day each was left.
- **Artifacts:** the creations the artifact hook notes, from when the count was first set.
- **Sessions started:** the SessionStart hook appends to `history/session_starts.jsonl`; a session
  counts once, on startup or `/clear` (not on resume or compaction). Counting begins once the hook
  runs this code.
- **Commits:** one `git log --branches --remotes HEAD --author=<git config --global user.email>` per
  repo directly under `CLAUDE_CLOCK_COMMIT_ROOTS` (default: the comment roots), 30 days back on the
  first run. A commit counts once across worktrees and clones (by hash) and across rebased copies
  (by author time and subject). Merges made on github.com are left out. A repo whose `git log`
  fails is logged (`ev=commits_repo_failed`) and skipped.

The background pusher refreshes the history at most every 5 minutes, after it sends, so a slow
refresh never delays the clock. `lametric push` and `lametric stats push` share one send path.
