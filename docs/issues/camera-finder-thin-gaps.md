# The finder misses where lit pixels run together: the made-up set is harder than the clock looked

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

| First step that went wrong | Missed pictures | Median dip |
|---|---|---|
| No dot grid | 4 | 0.000 |
| Grid of the wrong size (always too coarse: 1.2 to 16 times the true pitch) | 32 | 0.000 |
| Too few lit cells with a peak | 14 | 0.016 |
| A later step | 32 | 0.042 |

| Pixel half-side | Pictures | Lit cells with no peak | Median offset of a peak | Median dip | Dip under 0.2 |
|---|---|---|---|---|---|
| 0.38 to 0.40, missed | 8 | 0.38 | 0.135 | 0.047 | 1.00 |
| 0.44 to 0.46, missed | 44 | 0.50 | 0.190 | 0.005 | 0.98 |
| 0.38 to 0.40, found | 97 | 0.07 | 0.029 | 0.373 | 0.33 |
| 0.44 to 0.46, found | 75 | 0.14 | 0.054 | 0.169 | 0.57 |

- **Flat tops are not the problem.** Almost no lit cell gets two peaks (under 1%).
- **The gap is gone.** In the missed pictures, half the lit cells have no peak, and the median dip
  is 0 to 5%. Inside a run of lit pixels the picture shows no dot grid at all, so no peak search
  can find one there.
- **These are the strongest blur, gain and thinnest gaps in the range.** The scorer's breakdown on
  the same set: found 0.54 at the top quarter of focus blur, 0.59 at the top quarter of gain
  (which clips lit pixels to white), 0.63 at half-side 0.44 to 0.46, against 0.81 overall.
- **The finder copes down to a dip of about 0.05, then falls off a cliff.** Found with close
  corners, by dip, over all 436 in-range pictures:

  | Dip between lit neighbours | Found | Lit centres clipped to white |
  |---|---|---|
  | 0 to 0.05 | 33 of 97 (0.34) | 59 of 97 |
  | 0.05 to 0.10 | 52 of 62 (0.84) | 11 of 62 |
  | 0.10 to 0.20 | 70 of 74 (0.95) | 14 of 74 |
  | 0.20 and up | 199 of 202 (0.99) | 37 of 202 |

- **Clipping is a large part of the lowest band.** In 59 of the 97 pictures with almost no dip,
  the lit centres sit at white: high gain or a bright light pushed both centre and gap to the top.
  That calls for a different fix (lower exposure, or reading the gap in a darker frame) than blur
  does.
- **Turned right misses more than turned left, mostly because it has more pictures with no dip**
  (64 against 33 under 0.05). In that band it still misses more (46 of 64 against 18 of 33); why is
  not known yet. Within a dip of 0.05 to 0.20 the two sides are alike (8 of 65 against 6 of 71).

## What it means

Nearly every miss is a picture whose dip is under 0.05, far below the 20 to 30% the real clock
showed. The
made-up range (focus blur up to 0.35 of a pitch, gain up to 2, a gap as thin as 0.08 of a pitch)
combines into pictures harder than anything seen so far. That rests on one set of real pictures,
from one distance and one light, so it does not yet prove the range is too wide. The 20 to 30% was
read by eye from pictures shared in a chat on 2026-12-28; those pictures are not on this Mac, so
they have not been measured with this tool. That is the first thing a new filming session gives.

Nothing in the finder or the made-up range was changed. What to aim the finder at is the owner's
call, in `docs/waiting-on-you.md`: measure the dip on more real pictures first, tie the made-up
range to the measured dip, or rebuild the finder to work without a visible gap.
