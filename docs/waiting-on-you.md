# Waiting on the owner

Each item: what to look at, what was chosen and why, how to undo it.

## Done: public since 2026-12-29

github.com/omars-lab/claude-clock: one clean commit, the noreply author. CI runs the gitleaks scan and
the tests, and GitHub secret scanning and push protection are on. The old repo is
`claude-clock-private`, archived. `check-readme.mjs --repo` finds no "must" findings.

## Camera check: how do we get a visible gap between lit pixels?

- **Look at:** `docs/issues/camera-finder-thin-gaps.md`. The first real pictures (Logitech StreamCam,
  2026-12-30) show the clock clipped to white with a 2 to 3% dip between lit pixels: the band where
  the finder finds only about a third of made-up pictures (0.35). On those pictures the finder fails, and
  the grid reader gets the shape right only when it is given the corners. OpenCV cannot set this
  camera's exposure on macOS.
- **Options:**
  1. **Dim the clock while the camera reads (recommended).** The camera command sets the clock's
     brightness to manual and low (for example 20 of 100) for the few seconds it reads, then puts
     it back to automatic. Pros: the standard device setting (`PUT /api/v2/device/display`), no
     install, works with any camera. Cons: it changes the live clock for a moment each read, and
     needs your yes, since nothing changes the clock without you seeing it first. Leads to: a
     measured dip at a few brightness levels, then the made-up range tied to it.
  2. **Set the camera's exposure with a UVC tool** (`uvc-util`, open source, or Logitech's own
     Logi Tune app). Pros: the clock is untouched. Cons: an install, and it ties the check to
     cameras with those controls.
  3. **Make the finder work with no visible gap.** Find the screen from the outline of the lit
     areas and the solid icon. Pros: holds under any exposure. Cons: a rewrite of the finder's main
     step, likely weeks, and the reader would still lose colours to clipping.
- **Done since:** dimming is built (`snap --dim`, `sweep`), and the clock always goes back. You allowed
  one sweep (2026-12-30): at brightness 5 the gap measures 0.18 to 0.26 on the part of the screen in
  view (rough: corners by hand); above 10 the gap is under 2%. The view moved during the sweep, so
  the sweep now finds corners before and after and stops if they differ.
- **Done since (2026-12-30, your yes):** the calibration frame shows on the clock as drawn, and
  the finder places the screen from it. Three sweeps still caught the usage reel, because the clock
  rotated to its next app while the camera warmed up; the sweep now shows the frame after the
  camera is warm. One more run is needed. Also: what is the "Motivational Bytes" app on the clock?
  If it shows the same usage reel, the clock shows it twice in each rotation.
- **Next, for a sweep with numbers:** the camera held still with the whole clock in view, and the
  calibration frame on the clock while it runs (`make camera-sweep CAMERA=Logitech CALIBRATE=1`).
  Showing that frame is a push to the clock and needs your yes. The first run is one short burst
  that I look at, to check the clock shows the frame as drawn. Another way, not built: show the
  frame as a notification, which sits on top of the usage frames and needs nothing sent back.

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
