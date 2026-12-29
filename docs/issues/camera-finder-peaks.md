# The screen finder works from dot peaks, not from one merged blob

Changed 2026-12-28, while building the synthetic part of the camera check (`docs/design/camera-check.md`,
section 2, step 2). Code: `camera/find.py`.

## What the design said

Blur the image, keep the brightest pixels, close the gaps between dots with a kernel about one dot pitch
wide so the lit dots merge into one blob, keep the long, thin blob, and reduce its contour to 4 corners.
Then fit the dot lattice inside it and find row 0 and column 0 from the solid 8×8 icon.

## Why it changed

The merged blob is unreliable on the calibration frame in the design's own ranges:

- **The kernel size needs the pitch, and the pitch is what we are looking for.** Screen width runs from
  15% to 80% of the image, so the pitch runs from about 5 to 40 pixels. One kernel either leaves a
  small screen in pieces or joins a large one to glare and lamps in the room.
- **Glare and bright room spots join the blob.** A glare patch over the screen edge, or a lamp just
  outside the body, changes the blob's outline and so its corners. The corners then fail T1, which wants
  every corner within 0.5 pitch.
- **The blob's outline is the lit area, not the grid.** The calibration text does not reach the last
  columns or rows 0, 6 and 7, so the blob's corners are not the grid's corners in any case.

## What replaced it

1. **Dot peaks at several pitches.** Local brightness peaks for pitches 3.5 px × 1.22^k up to a twelfth
   of the image width, each with a prominence over the noise.
2. **The lattice.** Peaks that are 0.72 to 1.32 pitch apart are joined. The lattice direction comes from
   the join angles mod 90°. A breadth-first walk numbers the largest joined group. Dots one blank cell
   apart (between glyphs) join as two-pitch steps, so one group spans the icon and every glyph.
3. **The level** is the pitch whose group explains the most peaks with a RANSAC homography, weighed by
   the share of the group it explains (a large group numbered wrongly loses to a smaller consistent one).
4. **Growth** adds peaks two columns or one row at a time, bounded to a W×8 extent, using only peaks
   with at least a quarter of the group's median prominence.
5. **Row 0 and column 0 from the solid icon.** Each place the 8×8 icon could start is scored against a
   ring of points 0.3 pitch outside the block (above, below, left and the two corners), which lie on
   the clock's body. A plane through the ring takes out smooth glare. The icon's place is where even its
   dimmest cells stand clear of the ring (score over 0.1), and its dimmest cells also reach a tenth of
   the lit dots' level. That second test came from the "no solid icon" unit test: the face between dots is
   a little brighter than the body, so in a clean image any place stood clear of the ring.
6. **Corners** come from a last fit on one peak per cell inside the known box. The state is
   `partly_visible` when a corner is outside the image.
7. **The whole frame is fitted to the image** (`find.refine`, added in the second round). The image is
   rectified through the fit and matched to a drawing of the calibration frame: a dot of light on each lit
   cell. Both images are high-passed (smooth light 1.5 cells wide or wider is taken out), so glare and
   the face's glow drop out. The match uses only the grid and 0.35 cell around it, not the body's rim,
   which can catch the light and pull the fit outwards. The drawing's dot size (0.25 to 0.7 cell, for the
   image's blur) and the text's place (centre or left) are the ones that match best. Then whole-cell
   slips of the origin (one column or row either way) are tried, since the dot pattern repeats every
   pitch and a fine fit cannot undo a slip. Last, `cv2.findTransformECC` fits a homography over every
   pixel. The new fit is kept only when it matches the drawing better than the lattice's fit did, and no
   corner moved more than 5 pitches. The finder's answer says which was kept (`refine.kept`).

Smoothing before the peaks is 0.18 pitch (0.22 at first). Focus blur already flattens the ripple between
dots in a solid run, and more smoothing flattened it further: T1 went from 0.90 to 0.95 on the seed-1
set. Values from 0.14 to 0.20 were tried.

## What was tried and dropped

- **Comparing the block with the top and bottom rows of the text area** (cells the calibration text keeps
  dark) instead of the ring outside the grid. It avoids the room behind a thin border, but places one
  cell off often scored higher, because the 5th percentile ignores the 3 dark cells a one-column shift
  brings in. T1 fell from 0.91 to 0.78.
- **Refitting on every peak inside the box** traded failures between images instead of fixing them.

## What is still weak

Before the frame fit, the misses left were mostly focus blur near the top of its range (0.30 to 0.35
pitch). The peaks inside solid runs almost vanish there, so the lattice covers only part of the screen
and its far end is extrapolated.

The frame fit (step 7) took the seed-1 set of 2,000 from 0.938 to 0.952. Of its 1,746 images fully in
view, 109 were misses before it: 31 corners off by more than half a pitch, 67 "no solid icon found", 10
"partly visible" and 1 "no screen". The fit can only reach the first kind: those fell from 31 to 8 (it
fixed 32 and broke 7). The other 78 never get that far. On seed 11 (2,000, never looked at while
tuning) T1 went from 0.945 to 0.960.

Two things were tried on the way and dropped:

- **Matching the plain image, with the body around the grid in the drawing.** Started from the true
  corners, the fit moved 0.3 to 0.6 pitch away: the body's rim and glare pulled it. T1 fell to 0.930.
  The mask and the high-pass fixed this (from the true corners the fit now stays within 0.2 pitch).
- **A corner bound of 1.5 pitches.** It refused six fits that were right, where the lattice was off by
  1.5 to 4 pitches and the match rose by 0.2 to 0.4. The bound is now 5.

What would move T1 next is the 67 images where the icon test finds no solid icon: heavy blur plus
glare wash the icon's edge out. The same drawing could stand in for the icon test there: score every
whole-cell origin of the drawing against the image and take the best. A first try on 20 of those images
found the right origin in 10, and a drawing without the icon matched better in 13 of the 20,
so the score cannot yet tell the calibration frame from a frame without its icon. That risk is what the
"no solid icon" unit test guards, so this was not built. The thin border with a bright room behind it
(one image) is still a miss.
