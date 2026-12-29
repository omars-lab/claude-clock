# How each cell is read: two backgrounds, a dimmer group, and a per-read shift

Changed 2026-12-28. Code: `camera/grid.py`.

## What the design said

Warp the screen to a straight grid and sample each cell in a disc of 0.3 pitch. Run the contrast gate.
Split the cell values with Otsu's method, after subtracting "a smooth background worked out from the off
cells" where glare makes one side brighter (`docs/design/camera-check.md`, section 2, steps 4 and 5).

## What changed, and why

- **The sample is a Gaussian weight (0.18 cell), not a flat disc.** A flat disc of 0.3 pitch takes in the
  dot's blurred edge as much as its centre.
- **The background comes from the gaps between dots, not from the off cells.** A background fitted to
  the off cells had to be smooth over many cells, and a glare patch on a blank screen then read as lit
  cells. The gaps (the grid's corner points) are dark on every screen and sit between every pair of
  cells, so the background can follow glare closely.
- **Two backgrounds.** A gap next to a lit dot is lifted by its glow and blur. The "opened" background
  (a 3×3 grey opening over the gap points) takes a lower envelope against that, but it also shaves the top
  off a small glare spot, and the spot then reads as lit. The "raw" background (each cell's own 4 corners)
  follows glare, which lights the gaps as much as the dots, but sinks under glow in solid runs. So a cell
  is lit when it is over the opened background and also over its own corners by a quarter of the raw
  separation. When the raw separation is under 0.65 of the opened one, the contrast is glare, and the
  raw read alone is used. Lit blank screens went from 8 to 3 on the seed-1 set.
- **A dimmer lit group.** Otsu splits the brightest group from the rest, so a green icon beside white text,
  or a row in a flicker band, read as off. The threshold now moves down while the cells under it hold a
  dimmer group that passes the contrast gate on its own and is at least a fifth of the separation. One dim
  cell is enough; the gap below it is the test.
- **A per-read shift.** A saved calibration that has drifted by a fraction of a dot would sample the dots'
  edges. After the first warp, the read measures the lit dots' centroids and fits an affine shift, by at
  most 0.45 cell. The shift is for this read only; the saved corners never move (design section 5).
- **A read needs only the dots in the image**, not the grid's outer corners, which lie half a pitch
  further out. A drift of 0.3 pitch could push an outer corner out of a fully visible image.

On the seed-1 set of 200, images with every cell right went from 0.74 to 0.875 with these changes.
These rules were tuned on that set. On 2,000 images they give 0.851 (seed 1) and 0.842 (seed 11, never
looked at while tuning).

## The blur model (second round)

On the seed-1 set of 2,000, 254 of 1,707 images had a wrong cell. 221 of them had lit cells read as off,
mostly under focus blur of 0.2 pitch or more. Two steps dropped those cells:

- **The dot test.** A cell inside a solid run barely stands over its own corners, because its
  neighbours' glow lifts them. About a quarter of the images with a missed cell lost them here.
- **The threshold.** A lit cell beside a dark area is dimmer than one inside a run, and the one
  threshold misses it. Most of the images with a missed cell lost them here.

So fixing the dot test alone could reach at most about 0.88. The model (`grid.blur_model`) covers
both. It is measured on each read, on the cells the dot test kept: how a lit cell's standing over its
corners (its contrast over the raw background, as a share of its contrast over the opened one), and
its contrast, change with each lit neighbour, as two straight lines. A dropped or missed cell with a
lit neighbour comes back when it stands over its corners by 0.65 of what the line says a lit cell with
as many neighbours does. A missed one must also reach 0.25 of such a cell's contrast. A cell with no
lit neighbour gets nothing back, so a lone glare spot stays off.

Tuned on seed 1 only (shares of 0.35 to 0.8 and 0.15 to 0.5 were tried), images with every cell right
went from 0.851 to 0.898, and cells right from 0.9964 to 0.9972. Images with a missed cell fell from 221
to 137, and images with an extra cell rose from 43 to 46. On seed 11 (2,000, never looked at while tuning) images
with every cell right went from 0.842 to 0.893, and cells right from 0.9969 to 0.9976.

Two models were tried first and dropped:

- **The corners' expected lift given back to every cell.** The lift a cell's corners get from its lit
  neighbours (fitted on the off cells beside lit ones) was added back before the dot test. It brought
  back glare cells next to text as well: images with an extra cell went from 43 to 81, and the net was
  0.857.
- **The spill one cell over.** Each cell's contrast was fitted as its own level plus a share for each
  lit neighbour. The fitted share was close to 0, because the opened background already takes the
  neighbours' glow out, so it could not tell a glare cell from a lit one. The net was 0.838.

## What is still weak

The misses left are focus blur at the top of its range together with glare (seed 1: 0.75 of those
images all right, against 0.99 with neither) and cells right at the threshold. Glare spots about one
cell across still read as 1 to 5 lit cells on a blank screen (always as `other`, never as `text`, so T4
holds).
