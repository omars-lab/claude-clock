# Waiting on the owner

Each item: what to look at, what was chosen and why, how to undo it.

## Done: public since 2026-12-29

github.com/omars-lab/claude-clock: one clean commit, the noreply author. CI runs the gitleaks scan and
the tests, and GitHub secret scanning and push protection are on. The old repo is
`claude-clock-private`, archived. `check-readme.mjs --repo` finds no "must" findings.

## Pick the portfolio card the clock replaces

- **Look at:** the six cards on the portfolio; the clock's card art is `docs/media/clock.svg`.
- **Then:** set the repo's website link to that card (About > Website), and add a 1280x640 social
  preview picture (Settings > Social preview). Those are the two "should" findings left.

## Decided

- **The waiting-list commit with the personal email stays** (owner, 2026-12-29: leave it). The checkout now
  commits as the noreply address.

## Backlog

- `.claude/memories/` is tracked, and the repo is public: a memory note a session writes would be committed.
  Read each new note before committing, or ignore the notes and keep only `MEMORY.md`.
- A clone on another Mac still has `origin` pointing at what is now the public repo: re-clone it before its
  next push.
- Move the `clock.bytesofpurpose.com` host into `.env`, as endpoints should be.

## Choices made without asking (two-way doors)

- **Comment threads stay on this Mac.** `.page-comments/threads/*.jsonl` is ignored, the go-public copy
  leaves the old ones out, and new comments are signed "owner". Undo: remove the ignore line and set
  `author` in `.page-comments/config.json`.
- **A clone without the config-manager plugin runs plain gitleaks on commit** instead of being blocked, so
  others can contribute to the public repo; with no gitleaks at all the commit is still blocked.

- **Licence MIT, holder "omars-lab".** It matches the public plugin repo. Undo: change `LICENSE`.
- **Animation text one pixel taller** (`FONT_TALL`), as asked. The hub preview keeps the clock's
  real 5-row font. Undo: use `FONT` in `scripts/clock-svg.mjs`.
- **Second copies of secrets go through a backup command** (`lametric/backup.py`). This Mac's is
  `~/.config/claude-clock/backup`, which calls the password manager. Undo: delete that file, and
  the Keychain copy is the only one.
- **The portfolio card:** which of the six current cards the clock replaces is yours to pick, after
  the repo is public.
