# Backlog

Open work, highest value for the effort first. Each line says what it waits on. Finished work
moves to `docs/tasks/done.md`.

Order: the camera sweep (one run settles how the camera reads the clock), the camera pull
request's open choices, the reel's checks on the real clock, then setup and the Worker, then
later work.

## Now

- **Camera: one more calibrated brightness sweep.** Waits on the owner's yes (it shows the
  calibration frame on the clock for about 45 seconds, then puts the usage frames and automatic
  brightness back). Built on pull request #3: the calibration frame (a solid 8x8 GIF icon and 8s to
  the edge), sent at all 20 frame places, My Data brought to the front, shown after the camera is
  warm; corners found at the dimmest level before and after, void if the view moved. On
  2026-12-30 the finder placed the screen on the real clock from the calibration frame, but three
  sweeps photographed usage frames (`docs/issues/camera-finder-thin-gaps.md`). Run:
  `make camera-sweep CAMERA=Logitech CALIBRATE=1`. Hold the camera still; turn off any
  auto-framing in Logi Tune.
- **Camera pull request #3 (draft): the owner's open choices.** How far made-up pictures may shift
  the screen; whether a text read with no bar counts as a goal bar at 0%. Five of eight scoring
  targets are short on square pixels; the sweep above decides which brightness the real reads use.
- **Calibration mode beyond the sweep:** show known pixel patterns, colours and brightness on the
  clock and film them, to measure the real font, colour response and part-bright pixels. After the
  sweep works.
- **Highlight reel, direction C, on the real clock** (`docs/issues/reel-c-frames.md`). Built and
  live. Left, only the clock can tell: whether it leaves a blank column between icon and text,
  whether its font has `~ * , $ % :`, whether a push restarts the reel at its first frame, and
  whether it takes about 20 frames with drawn icons. The camera can answer these once it reads the
  clock.

## Setup and reliability

- **The clock dropped off the home network at 15:40 UTC on 2026-12-28**, before that day's
  changes, and came back. A DHCP reservation in the router would keep its address fixed; the
  pusher finds it by Bonjour meanwhile. Waits on the owner (router settings).
- **Studio setup:** the workspace settings call `lametric`; on the Mac Studio, run
  `uv tool install --editable` in a claude-clock clone, or its hooks fail quietly. Waits on the
  owner's hands on the Studio. Re-clone claude-clock there too: a clone on another Mac still has `origin` pointing at what is
  now the public repo.
- **Memory notes in a public repo:** `.claude/memories/` is tracked, so a note a session writes
  would be committed. Read each new note before committing, or ignore the notes and keep only
  `MEMORY.md`.
- **Move the `clock.bytesofpurpose.com` host into `.env`**, as endpoints should be.
- **Apply the hooks installer.** Waits on the owner: `~/.claude/settings.json` is a link into the
  public workspace repo, so where the hooks live is his call.
- **No 5-hour window from the status line (checked 2026-12-25):** Claude Code's status line sends
  only `seven_day` on this account, so the 5-hour frames don't show. Recheck when a 5-hour window is
  open.

## The helper (Tampermonkey, developer.lametric.com)

- **Rename the helper to LaMetric companion;** `save-push` keeps one URL and token per app. The
  push path no longer needs the copy button (My Data takes the device key), so keep it only for an
  app with its own push URL (`docs/issues/old-indicator-app-cannot-push.md`).
- **First live plan run.** The step runner is in (`docs/issues/claude-drives-the-setup.md`),
  checked on a made-up copy of the site only. On the real site, first
  `make userscript-plan PLAN=fill_name_test DATA='{"name":"..."}'` on the empty Indicator app form:
  the returned `value-len` must equal the name's length. Then `PLAN=indicator_app`. Every Save or
  Publish stops for the owner to approve on the page. Waits on the owner pressing Run.
- **The learn kit and the companion live in script-manager** (branches
  `script-manager/userscript-learn` and `script-manager/userscript-companion`, stacked on the
  unmerged `script-manager/userscript-kit`). Until all three merge (each on the owner's yes), run
  `make userscript SCRIPT_MANAGER=~/Workspace/git/oeid-claude-plugin-marketplace-learn/plugins/script-manager`.

## The Worker and later

- **The Worker's frame builder (`worker/src/frames.ts`) is a second copy, still making the old
  limit-first frames.** Before the Worker goes live, have the Mac send built frames (one home for
  the reel) or port the reel to it. Its test "the Python snap() gives the same frames as
  frames.build" then needs reworking.
- **Deploy the Worker.** Waits on the Cloudflare token setup (private-site) and a D1 database. At
  deploy, check that wrangler bundles the `.ts` imports.
- **Delivery design follow-ups** (`docs/design/delivery-options.md`): resend every minute while a
  reset countdown is live; the Worker is one user deep (no per-user filter, shared cache key,
  global config). The checks only the clock or the portal can settle are ranked at the end of that
  doc.
- **Per-window timestamps in the snapshot**, so "newest wins" compares the age of each limit
  reading, not the Mac's snapshot time (review leftover, 2026-12-24).
- **Quotes app frames** from a quotes table; the Worker returns one placeholder frame today.
- **Artifacts and comments the counters can't see:** artifacts made outside Claude Code, and
  comments on claude.ai artifacts. Reset the artifact total now and then from a session
  (`lametric stats artifacts --set`).
- **Store release (later):** the LaMetric Market release and the multi-user Worker it needs, in
  GitHub issue #19. The one-person setup goes first (decided 2026-12-28).
- **Review nit (2026-12-24):** the installer rewrites hand-formatted JSON into 2-space indent
  whenever it changes the file (cosmetic; the settings file is machine-written).
