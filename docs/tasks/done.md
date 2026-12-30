# Done

Finished work, newest first. Each line says what shipped and where the proof is. The work done
before the repo went public (2026-12-29) was built in the old private repo, now archived; it is in
this repo's first commit, `f327b7a`.

## Camera check (pull request #3, open as a draft)

- [x] Camera CLI: take pictures, record video, split video into frames, plus a skill. `make
  camera-devices`, `camera-snap`, `camera-record` (writes each frame as it comes), `camera-split`,
  `camera-dip`, `camera-sweep`, `camera-clean`, and the `camera-capture` skill. @done(2026-12-30) #pr:3
- [x] Camera check: draw square pixels, not round dots, then rescore. The made-up pictures draw the
  clock's square pixels; the finder's misses are measured by the gap between lit pixels
  (`docs/issues/camera-finder-thin-gaps.md`). @done(2026-12-30) #pr:3
- [x] Dim the clock while reading and sweep the brightness: `snap --dim`, `sweep`, the calibration
  frame, and a restore of brightness and mode that is read back from the clock. Run on the real
  clock with the owner's yes. @done(2026-12-30) #pr:3

## Going public (2026-12-29)

- [x] Write the design doc: claude-clock goes public and gets featured
  (`docs/design/going-public.md`). @done(2026-12-29) #git:f327b7a
- [x] Make claude-clock key-free and fit to be public: audit and fixes, then a one-commit public
  history. @done(2026-12-29) #git:f327b7a
- [x] Build an animated SVG of the clock: the reel on a drawn LaMetric TIME (`docs/media/clock.svg`,
  `scripts/clock-svg.mjs`). @done(2026-12-29) #git:f327b7a
- [x] Waiting list and retro after going public. @done(2026-12-29) #pr:1 #pr:2

## The reel and the stats (2026-12-28 to 2026-12-29)

- [x] Build the style C reel frames for the real clock: calendar plan icon, always-on plan bar,
  icons, chart (`docs/issues/reel-c-frames.md`). @done(2026-12-29) #git:f327b7a
- [x] Build `lametric stats`: daily history, 30-day totals, top day, streak, chart, sessions and
  commits, push when changed. @done(2026-12-28) #git:f327b7a
- [x] Pusher: resend the frames every 10 minutes even when unchanged, so a test frame never stays
  up; a dry run no longer marks frames as sent. @done(2026-12-28) #git:f327b7a
- [x] Usage-first clock: tokens without cache reads, hub comments today, the artifact total
  (replaced on 2026-12-29 by the reel, where plan used shows always). @done(2026-12-28) #git:f327b7a
- [x] Settled: no WAIT frame. The clock is a highlight reel of work done, not a status board
  (CLAUDE.md, "Mental model"). @done(2026-12-28) #git:f327b7a

## Usage on the clock (2026-12-26 to 2026-12-28)

- [x] Add My Data (DIY) on the clock (Local Push), send the first push, install the pusher. A camera
  clip showed the frames rotating. @done(2026-12-28) #git:f327b7a
- [x] Install the clock pusher as a launch agent (`make pusher-install`). @done(2026-12-28) #git:f327b7a
- [x] Push path: the old indicator app refused local pushes, so the pusher sends to My Data with
  the device key (`docs/issues/old-indicator-app-cannot-push.md`). @done(2026-12-28) #git:f327b7a
- [x] Get the LaMetric device key (the clock is found by Bonjour; the key is in the Keychain).
  @done(2026-12-26) #git:f327b7a
- [x] Helper: the copy button ("Copy for the clock" on an app's own page) and the step runner that
  lets Claude drive the setup step by step (`docs/issues/claude-drives-the-setup.md`).
  @done(2026-12-27) #git:f327b7a
- [x] Decide: a generic LaMetric companion, with claude-clock as one app. @done(2026-12-26) #git:f327b7a

## Delivery design and the Worker (2026-12-26 to 2026-12-28)

- [x] Research and write a design doc comparing ways to get usage onto the clock: serverless,
  cheap, scales (`docs/design/delivery-options.md`). @done(2026-12-26) #git:f327b7a
- [x] Build the hub page for the delivery design (private claude.ai page). @done(2026-12-26)
- [x] Add security, privacy law, setup effort and a scorecard against the requirements to the
  delivery design and its hub page. @done(2026-12-27) #git:f327b7a
- [x] Host the Worker for one person: Mac sender, deploy and setup scripts, edge lockdown, docs
  (`lametric/worker_deploy.py`, `scripts/worker-deploy.py`). Not deployed. @done(2026-12-28) #git:f327b7a

## Phase 0 (2026-12-24 to 2026-12-25)

- [x] Start the claude-clock repo and Phase 0: Claude Code usage on the LaMetric TIME over the LAN.
  @done(2026-12-28) #git:f327b7a
- [x] LAN device client: push, notify, apps, find (`lametric/device.py`). @done(2026-12-24) #git:f327b7a
- [x] Pusher cycle and launchd launcher (`lametric/pusher.py`). @done(2026-12-24) #git:f327b7a
- [x] Cloudflare Worker skeleton, not deployed (`worker/`). @done(2026-12-24) #git:f327b7a
- [x] Hooks and status line installer, dry run by default (`scripts/install-claude-hooks.py`).
  @done(2026-12-24) #git:f327b7a
- [x] Merge the first pull request after a full secret scan, then ship the free backlog leftovers
  in the second (old private repo). @done(2026-12-25) #git:f327b7a
