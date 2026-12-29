# Read-mode drift is bounded at every grid point, not only at the corners

Changed 2026-12-28. Code: `camera/score.py`, `_drift`.

## What the design said

Read mode "starts from the true corners, moved by up to 0.3 pitch to act like a saved calibration that
has drifted" (`docs/design/camera-check.md`, section 6).

## What went wrong

The first version moved each of the 4 corners by up to 0.3 pitch on its own. A homography through 4
corners jittered on their own bends the middle of a long, thin grid (37 by 8). With every corner within
0.3 pitch, the middle of the grid moved up to 0.8 pitch. The read then sampled the next column, and
the per-read alignment, which may move a point by at most 0.45 cell, settled one dot over. The read text
was often still right, one column off, so T2 counted 40 to 100 wrong cells on those images.

This was a fault in the test, not in the reader. A saved calibration that has drifted (the clock or the
camera nudged) moves the whole screen by about the same amount everywhere.

## What replaced it

Each corner still gets its own random move. Then all four moves are scaled down together, by bisection,
until no grid point (any cell's corner) moves more than 0.3 of its own local pitch.

## This needs the owner's ruling

The design's words are "the true corners, moved by up to 0.3 pitch", which the first version did
literally. The new version reads "0.3 pitch" as a bound on the whole grid, because that is how a nudged
clock or camera moves. It is the one change to the test harness that moved a target, so both are given
here, on the final reader and the seed-1 set of 2,000 read images:

| Drift | T2 cells | T2 images all right | T3 | T6 |
|---|---|---|---|---|
| Each corner on its own (the design's words) | 0.988 | 0.807 | 0.912 | 0.898 |
| Bounded at every grid point (now) | 0.996 | 0.851 | 0.967 | 0.932 |

If the owner rules for the literal reading, the reader needs a wider per-read shift, or a fit of the
lit dots to a full homography instead of an affine shift.
