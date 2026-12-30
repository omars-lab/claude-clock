---
date: 2026-12-30
repo: claude-clock
session: camera dimming and brightness sweep
branch: camera-synthetic, PR #3
folded: no
---

## Snags
- `camera/capture.py` sweep: the first real run used one set of corners for every level, but the
  camera view moved between levels, so most numbers measured the background. Corners must be
  found per run and checked before and after; the sweep now does that.
- `camera/diagnose.py` `real_dip`: loosening the lit-cell check to make a dim picture pass let
  corners on the background through. A guard loosened to fit one picture needs a test with wrong
  input first.
- `camera/find.py`: the finder needs a visible gap, so it cannot place the screen at the bright
  levels a sweep is meant to measure. Find at the dimmest level only.

## Worth copying
- A context manager that always puts the live device back and reads the state back afterwards,
  with an error that prints the exact command to fix it by hand. Tested with a fake device that
  keeps its state, including one that ignores the restore.

## Didn't work
- Judging "dimming works" from one picture by eye. The measured number (dip 0.18 to 0.26) came
  only after reading corners off the part of the screen in view.
