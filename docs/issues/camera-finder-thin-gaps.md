# The finder misses where lit pixels run together, and the real clock looks just like that

## The question

Once the made-up pictures drew square pixels, the share of pictures where the finder places the
screen with close corners fell from 0.960 to 0.853 on the held-out set. The guess was that the
finder's peak search needs dots that stand clear of each other. This note measures that before
anything in the finder changes.

## How it was measured

`python -m camera.cli diagnose --n 500 --seed 5` reads a set that `synth` already made and scored.
Seed 5 is a tuning set; the held-out seed 11 and the gate's seed 1 were not used. For every
in-range find picture it reports:

- the first finder step that went wrong: no dot grid, a grid of the wrong size, too few lit cells
  with a peak, or a later step (the icon search, the box fit, the final fit);
- the peaks found at the true pitch for each lit cell: none, one, or two or more, and how far the
  nearest sits from the cell's centre;
- the **dip**: how much dimmer the gap between two lit side-by-side neighbours is than their
  centres, on the raw picture. The real clock showed 20 to 30% (pictures of 2026-12-28).

## What it showed (seed 5, 436 in-range pictures, 82 missed)

The dip here is the darkest point across the gap (see the real pictures below for why).

| First step that went wrong | Missed pictures | Median dip |
|---|---|---|
| No dot grid | 4 | 0.009 |
| Grid of the wrong size (always too coarse: 1.2 to 16 times the true pitch) | 32 | 0.010 |
| Too few lit cells with a peak | 14 | 0.037 |
| A later step | 32 | 0.055 |

| Pixel half-side | Pictures | Lit cells with no peak | Median offset of a peak | Median dip | Dip under 0.2 |
|---|---|---|---|---|---|
| 0.38 to 0.40, missed | 8 | 0.38 | 0.135 | 0.057 | 1.00 |
| 0.44 to 0.46, missed | 44 | 0.50 | 0.190 | 0.019 | 0.98 |
| 0.38 to 0.40, found | 97 | 0.07 | 0.029 | 0.373 | 0.33 |
| 0.44 to 0.46, found | 75 | 0.14 | 0.054 | 0.181 | 0.56 |

- **Flat tops are not the problem.** Almost no lit cell gets two peaks (under 1%).
- **The gap is gone.** In the missed pictures, half the lit cells have no peak, and the median dip
  is 1 to 6%. Inside a run of lit pixels the picture shows no dot grid at all, so no peak search
  can find one there.
- **These are the strongest blur, gain and thinnest gaps in the range.** The scorer's breakdown on
  the same set: found 0.54 at the top quarter of focus blur, 0.59 at the top quarter of gain
  (which clips lit pixels to white), 0.63 at half-side 0.44 to 0.46, against 0.81 overall.
- **The finder copes down to a dip of about 0.10, then falls off fast.** Found with close
  corners, by dip, over all 436 in-range pictures:

  | Dip between lit neighbours | Found | Lit centres clipped to white |
  |---|---|---|
  | 0 to 0.05 | 27 of 78 (0.35) | 59 of 78 |
  | 0.05 to 0.10 | 50 of 71 (0.70) | 11 of 71 |
  | 0.10 to 0.20 | 76 of 83 (0.92) | 14 of 83 |
  | 0.20 and up | 201 of 204 (0.99) | 37 of 204 |

- **Clipping is a large part of the lowest band.** In 59 of the 78 pictures with almost no dip,
  the lit centres sit at white: high gain or a bright light pushed both centre and gap to the top.
  That calls for a different fix (lower exposure, or reading the gap in a darker frame) than blur
  does.
- **Turned right misses more than turned left** (57 of 230 against 25 of 206). Part of it is that
  it has more pictures with almost no dip (50 against 28 under 0.05), but it misses more within
  each band too (under 0.05: 36 of 50 against 15 of 28; 0.05 to 0.20: 19 of 79 against 9 of 75).
  Why is not known yet; the solid icon sits at the left, so a right turn foreshortens it, which is
  the first thing to check.

## The first real pictures (2026-12-30)

A Logitech StreamCam, about face-on to the clock at desk distance, the clock at brightness 75 on
automatic (the most its automatic setting allows), three snaps with `make camera-snap`. The corners
were read off the picture by eye. The pictures stay in the state folder; none is in the repo.

- **The real clock is clipped, with almost no dip.** `make camera-dip` gives 2 to 3% on all three
  snaps, with the lit centres at white. Along one row of lit text the brightness reads 255 on the
  pixels and 234 to 252 in the gaps. Seen whole, the picture shows clear gaps; the camera's numbers
  say they are nearly as bright as the pixels.
- **The first measure missed the gap.** It read one pixel at the gap's expected place, and on a
  real picture the gap is a few pixels wide, so it read 0. It now takes the darkest point on a line
  across the gap. The made-up numbers above were measured again the same way.
- **The camera's exposure cannot be set from OpenCV on macOS.** Every `set` call for exposure, auto
  exposure, gain and brightness returned False on this camera.
- **The grid reader still reads the shape from good corners:** "70%" came out as the right lit
  cells. Two things fail: the text is not named (the letter table is still a stand-in, to be
  learned from real pictures), and clipping turns the red icon pixels white.
- **The finder fails on the real picture:** it says the grid runs off the image.

**The brightness sweep (2026-12-30, `camera.cli sweep`, owner's yes to dim the clock).** Brightness
5, 10, 20, 40 and 75, three snaps each; the clock went back to automatic after (logged).

- **The view moved during the sweep.** At brightness 5 the clock sat at the far left and partly out
  of the picture; at 40 it was centred. So one set of corners does not fit the whole sweep, and the
  numbers from fixed corners are not usable. Whether the camera was moved or reframes itself (some
  Logitech cameras crop to follow what they see) is not known yet.
- **Dimming brings the gap back, roughly measured.** At brightness 5 only the left 8 columns
  of the screen were in the picture. Measured as an 8-column grid with corners read by hand, two
  of the three snaps give a dip of 0.18 and 0.26; in the third the text had scrolled away. That
  is the band where the finder found 92 to 99% of the made-up pictures. The pixel centres still
  clip, so it is the gap that darkens, not the pixels that dim. Corners read off the centred view
  give brightness 10 and 20 a dip under 2% and 40 and 75 a dip of 0, but those corners may not
  fit those pictures, since the view moved. The reel was scrolling too, so smear is a second
  unknown.
- **The finder needs the calibration frame to place the screen.** On ordinary frames it stops (no
  solid 8x8 icon, or the grid runs off the picture), so the sweep can only find corners itself
  while the calibration frame is showing.

**The calibration frame on the real clock (2026-12-30, the owner's yes).**

- **The finder places the screen on the real clock** when it shows the calibration frame: two
  pictures, both `found`, corners within about 8 px of each other (pixel step about 29 px), at
  automatic brightness. The gaps between lit pixels show clearly on the solid icon and the 8s.
- **A base64 PNG icon is dropped.** The My Data (DIY) app answers "ok" to it and keeps showing the
  old frames. A base64 GIF, as the usage icons use, works.
- **Three sweeps photographed usage frames, not the calibration frame.** The clock's other
  developer app ("Motivational Bytes", the 2021 quote app fed from Dropbox) shows quotes, so the
  usage frames came from My Data itself. The likely cause: the clock updates My Data frame by frame
  (each frame carries an index), so a one-frame push replaced only the first of the 20 usage frames,
  and the one test that worked caught that frame. The sweep now sends the calibration frame at all
  20 places, brings My Data to the front, and shows it after the camera is warm (opening and warming
  take about 25 seconds). Not yet run.
- **Auto mode keeps a brightness too.** Restoring only the mode left the stored value at 5 (the
  clock was put back to 75 by hand, read back). The restore now sets both.

**What changed in the sweep after this run.** The finder fails where the dip is small, which is
every level above the dimmest. So the sweep now finds the corners once at the dimmest level
before the levels and once after, and measures every level on those corners. If the two finds
differ by more than half a pixel step, the view moved and the run stops as void. `--calibrate`
shows the calibration frame again before each burst, since the background pusher may have sent
the usage frames in between. The restore of the brightness is read back from the clock.

So the made-up range is not harder than the clock. At this brightness and the camera's own
exposure, the real clock sits in the very band where the finder fails.

## What it meant before the real pictures

Nearly every miss is a picture whose dip is under 0.10, far below the 20 to 30% the real clock
showed. The
made-up range (focus blur up to 0.35 of a pitch, gain up to 2, a gap as thin as 0.08 of a pitch)
combines into pictures harder than anything seen so far. That rests on one set of real pictures,
from one distance and one light, so it does not yet prove the range is too wide. The 20 to 30% was
read by eye from pictures shared in a chat on 2026-12-28; those pictures are not on this Mac, so
they have not been measured with this tool. That is the first thing a new filming session gives.

That guess was wrong (above). Nothing in the finder or the made-up range was changed. The choice
now is how to get a visible gap (a dimmer clock while the camera reads, or a camera whose exposure
can be set), or a finder that works without one; it is the owner's call, in
`docs/waiting-on-you.md`.
