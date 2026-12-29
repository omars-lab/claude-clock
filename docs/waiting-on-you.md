# Waiting on the owner

Each item: what to look at, what was chosen and why, how to undo it.

## Done: public since 2026-12-29

github.com/omars-lab/claude-clock: one clean commit, the noreply author. CI runs the gitleaks scan and
the tests, and GitHub secret scanning and push protection are on. The old repo is
`claude-clock-private`, archived. `check-readme.mjs --repo` finds no "must" findings.

## Camera check: what should the finder be tuned for?

- **Look at:** `docs/issues/camera-finder-thin-gaps.md`. The finder finds 0.99 of pictures with a
  dip of 20% or more between lit neighbours, but only 0.34 of those under 5%, and 59 of those 97
  are clipped to white. The real clock showed 20 to 30%, judged by eye; those pictures are not on
  this Mac.
- **Options:**
  1. **Measure the dip on more real pictures first (recommended).** Point the camera at the clock
     showing its own clock face (no push needed, so the clock can stay off the network), take a few
     snaps at the distances and light the camera will really see, and measure each with
     `make camera-dip`. Then set the made-up blur and gain so the dips match, and keep the harder
     pictures as a stress set with no target. Pros: tuned to the real clock. Cons: needs camera
     access, granted once by you, and a few minutes of pointing the camera. Leads to: the
     calibration mode, on the backlog.
  2. **Tie the made-up range to the dip now.** Drop pictures whose dip is under about 15%. Pros:
     quick. Cons: rests on one set of real pictures; could hide a failure the real camera will meet.
  3. **Make the finder work with no visible gap.** Find the screen from the outline of the lit
     areas and the solid icon, not from one peak per dot. Pros: holds up under any blur. Cons: a
     rewrite of the finder's main step, likely weeks.
- **Meanwhile:** the finder is unchanged; the measuring tool is `python -m camera.cli diagnose`.
- **Ready for the filming:** `make camera-devices`, `camera-snap`, `camera-record`, `camera-split`,
  `camera-dip` and `camera-clean` (skill: `.claude/skills/camera-capture`). The first run asks you
  for camera access once. The real camera has never been opened, so the camera numbering with an
  iPhone attached is unproven until then.

## Social preview picture for the repo

- The website link is set to the portfolio card (https://www.bytesofpurpose.com/#projects, 2026-12-29).
- **Left:** a 1280x640 social preview picture (Settings > Social preview), the last "should" finding.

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
