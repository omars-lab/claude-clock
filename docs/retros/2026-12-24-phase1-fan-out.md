---
date: 2026-12-24
repo: claude-clock
session: workspace-secret-scan (parallelize-tasks run)
branch: phase1-snapshot, PR #1
folded: no
---

## Snags
- `session-manager:parallelize-tasks` briefs: a sample shell line in a brief can carry a bug the agent copies. The hooks agent tested the sample status line line (`printf x | (cmd &)`), found it sends nothing, and fixed it. Briefs should say "test any sample command you are given".
- Briefs told agents to run `uv run ... pytest` from the worktree, but an agent's shell starts outside it. Give the `--project <worktree>` form in the brief.
- zsh does not split a variable holding several flags (`aws $P ...`), so a read-back check failed silently with "invalid choice". Use a shell function or write the flags out.

- I told the owner the status line script was a private local file because `ls -l` on the file showed no link; its parent folder `~/.claude/scripts` was the link into the public repo. Check the resolved path (`realpath`) before saying where a file lives.

## Worth copying
- Agents write modules and tests only; the session alone edits the shared `cli.py`. Four agents, no file shared, every cherry-pick clean.
- The Worker's fake D1 wraps Node's built-in SQLite and loads the real migration, so the router tests run the real SQL with no Miniflare.
