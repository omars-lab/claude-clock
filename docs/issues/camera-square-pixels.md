# The made-up pictures drew round dots; the clock has square pixels

## What was assumed

The picture maker (`camera/synth.py`) drew each lit cell as a round dot, radius 0.30 to 0.42 of the
pitch. Nothing about the real pixel shape was known when the design was written.

## The evidence

The first real camera pictures of the clock (2026-12-28) show square pixels with a thin gap: two lit
neighbours dim only 20 to 30% between them. Round dots of radius 0.30 to 0.42 leave a gap of 0.16 to
0.40 of the pitch, wider than the real one. So every score on the made-up set was measured on the
wrong pixel shape.

## What changed

Lit cells are now squares with a soft one-pixel edge, half-side `dot_half` 0.38 to 0.46 of the
pitch (a gap of 0.08 to 0.24). The variation is renamed from `dot_radius` to `dot_half` in the
picture maker and the scorer's breakdown.

The finder and the reader were left unchanged. The finder does depend on the gap: its peak search
needs a lit dot that stands brighter than the gap around it, so a thin, blurred gap starves it
(measured in `camera-finder-thin-gaps.md`). The reader compares each cell with the dark gap at its
corners. The scores before and after are below and in the camera pull request.

## Still open

- Unlit pixels did not show at all in the real pictures. The `off_level` range (0 to 8%) still
  includes faint unlit dots.
- The real clock's font is not the stand-in font the picture maker draws.
- Part-bright pixels (seen mid-animation) are not drawn.

## Scores after the change

Held-out set, seed 11, 2,000 pictures of each kind (`make camera-synth N=2000 SEED=11`):

| Target | Needed | Round dots | Square pixels |
|---|---|---|---|
| Finds the screen with corners close | 0.99 | 0.960 | 0.853 |
| Every cell read right (cells / whole pictures) | 0.98 / 0.90 | 0.998 / 0.893 | 0.986 / 0.752 |
| Exact text read | 0.95 | 0.969 | 0.918 |
| Blank or off screen read as text | 0 | 0 | 0 |
| Wrong matches | at most 0.01 | 0 / 0.006 | 0 / 0.003 |
| Goal bar within one column | 0.95 | 0.942 | 0.904 |
| Cut-off screen reported as partly visible | 0.95 | 0.963 | 0.916 |
| Slowest read | under 200 ms | 102 ms | 110 ms |

The finder loses most where the gap is thinnest (screen found 0.91 at half-side 0.38 to 0.40, 0.75
at 0.44 to 0.46), and with strong focus blur, gain and glow. Its peak search looks for each lit dot
standing clear of its neighbours. With a thin gap, neighbours run together, so that is the next
thing to change. Nothing was loosened to pass. The measurement that followed is in
`camera-finder-thin-gaps.md`.
