# Smaller choices in the synthetic set and the scorer

Made 2026-12-28, while building items 1 to 8 of `docs/design/camera-check.md`. Each line says what the
design left open or said differently, what was done, and why. Code: `camera/synth.py`, `camera/score.py`.

## The generator

- **The image is saved as JPEG, not PNG.** The design's JPEG step (quality 50 to 95) is the compression
  itself, so the JPEG bytes at the drawn quality are the image. A PNG of the decoded JPEG would be the same
  pixels at four times the size.
- **N is per mode.** `N=2000` makes 2,000 find images and 2,000 read images, plus a stress set of N/5 for
  each mode. Find images all show the calibration frame and read images follow the state mix, so neither
  set can stand in for the other.
- **The screen, not the clock's body, is placed in view.** Placing the body first pushed the screen out of
  the image at the large end of the screen-width range ("the clock does not fit").
- **A stress screen that cannot fit shrinks.** The stress set can join a screen 80% of the image wide
  with a stress-band tilt, and the screen then cannot fit in the image. There only, the width shrinks
  until it fits; the truth keeps `screen_frac_drawn` beside the used `screen_frac`. An in-range image
  that cannot fit still stops the run, so the in-range set is never narrowed quietly.
- **Cut-off images** (15% of each mode) set the share of the screen out of view by bisection on the
  camera's position, from 5% to 40%.
- **The calibration text is the longest row of "8" that fits** ("8888888", 27 columns). The design says
  only "solid icon, then text". A row of 8s lights many dots out to the last columns. This is an assumption
  for the calibration step (work list item 10), which will send the real frame.
- **Supersampling is 8× for most screens, and less for a large one,** so the drawing buffer stays under
  16 million pixels. Each dot is still drawn at 12 to 64 pixels before the shrink.
- **The stand-in font gained "c" and "m".** `frames.build` makes comment and artifact counts ("12 cmt",
  "3 art"), and the design's character list left those letters out.
- **`make_one` takes overrides** (a variation, the state, the icon) for the unit tests only. The set never
  passes them, and an unknown name fails with the list of real ones.

## The scorer

- **T2 counts on or off only.** Colour is read (the icon's main colours) but not scored. The design names no
  colour target.
- **T3 counts text frames whose whole text is in view.** A scroll position that shows part of the text has
  no "exact text" to read. Those frames still count in T2.
- **T6 counts a goal image not read as a goal as a miss.** At a fill of 0 the assumed bar lights
  nothing, so such a frame looks like plain text, and the read says `text`. With the second round's
  reader, counted strictly and then with a text read with no bar as a fill of 0: seed 1 (2,000) 0.955
  and 0.977 (168 and 172 of 176); seed 11 (2,000) 0.942 and 0.962 (147 and 150 of 156). The scorer
  counts strictly; the owner may rule otherwise.
- **Read mode gives no saved "on" level** to the contrast gate. The level comes from live calibration; in
  read mode the gate uses its fixed floor and the spread of the off cells only.
- **8 workers by default.** The machine this was built on carried a load of 17 to 26 from other work, and
  more workers only fought over the cores.
- **`make camera-test` is not in `pre-push`.** Adding it is the owner's call.
