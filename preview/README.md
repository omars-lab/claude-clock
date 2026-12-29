# Highlight reel preview

A local page that draws the LaMetric TIME's 37 x 8 screen and plays possible "highlight reel"
frames, so a look can be picked before anything changes on the real clock. Nothing here sends
to the clock.

Open `preview/index.html` in a browser (it works as a file; no server). Pick a direction, press
Next to skip a stat, and set the speed. "Stats the snapshot lacks" hides or shows the frames the
clock cannot make yet.

For a repeatable screenshot, set the state in the address:
`index.html?dir=B&stat=artifacts_total&card=0&t=560&paused=1` (`dir` A, B or C; `stat` an id
from `stats.js`; `card` the frame within the stat, from 0; `t` milliseconds into that frame;
`speed`; `new=0` to hide stats the snapshot lacks).

The page also holds the design for counting the stats: how `lametric` gathers them today, and a
proposed `lametric stats` command that keeps a day-by-day history (open for comments).

## Files

| File | What it holds |
|---|---|
| `index.html` | The page and its styles. |
| `reel.js` | The pixel drawing, the reel player and the page wiring. Checks at load that every frame's text is in the font and every icon parses; stops with an error on the page if not. |
| `font.js` | The 5-row font the clock shows (`FONT`), and a 6-row one (`FONT_TALL`) used only by the drawn clock, `scripts/clock-svg.mjs`. |
| `stats.js` | The data (sample numbers in the shape of one snapshot and 30 days of counts) and every stat with the frames each direction makes of it. The page's stat list is drawn from it. |
| `art.js` | The 8 x 8 icons as text grids in the `art/` format, with their palette. All are built on the Claude mascot the clock shows today (gallery icon a76391). |

## The three directions

- **A Calm stat cards.** The number holds still, centred ("40.5M"), then its window slides in
  ("TODAY"). The icon says what it counts.
- **B Highlight callouts.** A short callout first ("TODAY", "30 DAYS", "1000+", "STREAK",
  "NEW RECORD"), with the fireworks icon on milestones and records, then the stat, scrolling.
- **C Ticker.** One long spelled-out sentence per stat, scrolling ("~40 MILLION TOKENS TODAY"),
  with stars round the milestones.

Every direction also has the plan-used bar (the 7-day window, always shown), a bar chart of work
tokens per day, and progress bars to the next artifact and comment milestone.

## Every stat we could show

The values below are **sample numbers**, made up for the preview (the repo never holds real
usage). Data: **snapshot** means `lametric snapshot` has it. **Counted once** meant counted by hand
from `ccusage daily`; `lametric stats` now counts these every 5 minutes. **Needs new data**
shows as "??", never as a made-up number.

| Stat | Window | Sample value | Data | How it is counted |
|---|---|---|---|---|
| Work tokens | Today | 40.0M | snapshot | `today.work_tokens` |
| Work at API prices (estimate) | Today | $210 | snapshot | `today.est_cost_usd` |
| Comments left on hub pages | Today | 20 | snapshot | `comments.mine_today` |
| Comments left on hub pages | All time | 1,040 (past 1,000) | snapshot | `comments.mine_total` |
| Artifacts made | All time | 120 (past 100) | snapshot | `artifacts.total` |
| Artifacts made | Today | 2 | snapshot | `artifacts.today`; shown only above 0 |
| Plan used, as a bar | This 7-day window | 55% | snapshot | `seven_day.pct` |
| Plan used, as a bar | This 5-hour window | absent today | snapshot | `five_hour.pct`; shown when the snapshot has it |
| Progress to the next artifact milestone, as a bar (suggestion) | All time | 120 of 150 | snapshot | `artifacts.total`, bar from 100 to 150 |
| Progress to the next comment milestone, as a bar (suggestion) | All time | 1,040 of 1,250 | snapshot | `comments.mine_total`, bar from 1,000 to 1,250 |
| Work tokens | Past 30 days | 0.9B | counted once | sum of ccusage daily since 30 days ago |
| Work tokens per day, as a bar chart | Past 12 days | 12 bars | counted once | ccusage daily, one bar a day |
| Top day for work tokens | Past 30 days | 70.0M on Jan 25 | counted once | the largest ccusage day; "NEW RECORD" with fireworks when today beats it |
| New record day for work tokens | Today against every day before | ?? | needs new data | the snapshot needs the top day so far; the "NEW RECORD" frame with fireworks plays only when today beats it |
| Days in a row with work | Ending today | 30+ days | counted once | consecutive ccusage days with tokens; the count went back only 30 days |
| Comments left on hub pages | Past 30 days | ?? | needs new data | count the comment scan's rows by date (it already reads each row's time) |
| Artifacts made | Past 30 days | ?? | needs new data | keep the date of each artifact the hook notes; the saved total has no dates |
| Top day for comments | All time | ?? | needs new data | group the comment scan's rows by day and keep the largest |
| Sessions started | Today | ?? | needs new data | count session-start hook events by day (the snapshot keeps only live sessions) |
| Commits made | Today | ?? | needs new data | `git log --since` today over the workspace repos |

Left out on purpose (CLAUDE.md, "Mental model"): `comments.open` (a to-do), `sessions.*` and
`state` (session status), and `today.tokens` (mostly cache re-reads; work tokens are shown instead).

## What is filmed and what is assumed

- **Filmed on the clock:** square pixels with a thin gap; unlit pixels invisible; a cool white;
  capitals only; text centred when it fits and scrolling right to left when not; frames sliding
  vertically. The bar frame: the value centred on rows 2 to 6 of 8 with one blank row above and below, a one-row bar on the bottom row
  across the 29-column text area, filled bright and the rest dim. The chart frame: no icon, one
  bar 3 columns wide per value from the left, the largest filling 8 rows, drawn in left to right
  over about a second.
- **Assumed:** the font (our own 5-row table), that plain text sits on the same rows as
  the bar frame's value, the scroll speed (24 pixels a second), how long a
  frame stays (4 s, from a forum post), the slide's direction (up) and length.
- **What the clock cannot do:** effects in the text area. Colour and animation live only in the
  8 x 8 icon, so the fireworks are an icon and the text never flashes.
- **Icons reach the clock as drawn:** My Data takes an icon as `data:image/png;base64,...`
  (checked on the clock), so these icons can go in any colour, not only as gallery ids.
  `lametric/art.py`'s palette is only for our own Python-side drawing.

## Icons

Tokens, sessions, commits and cost use the clock's own mascot, walking left and right, pixel for
pixel. The others shrink it to 6 x 5 so it can hold an item above it: a speech bubble (comments),
a page (artifacts), fireworks (milestones and records), a cup (top day) and a torch (streak; a second option, `claude-fireball`, tosses fireballs). Plan
used has two options for the owner to pick: a calendar page whose 8 days fill up to the used share
(`claude-plan-calendar`, in the reel for now) or a small clock held up, its hand stepping round (`claude-plan-clock`).
A battery was dropped: it read as a battery, not a plan. So was an hourglass (at 3 x 5 it did not read as one), and a 5 x 5 wall clock behind the mascot (its rim showed through the eyes). Also tried and dropped: the full mascot walking with the item shown alone between
steps; at clock size the item flashes past and no longer reads as held.

The mascot is Anthropic's character. Drawing our own variants is fine on a personal clock; a store
release would need permission or a different character.

## Comments on pixel columns

37 see-through strips lie over the clock, one per pixel column, each with its own comment id
(`clock-col-1` to `clock-col-37`) and a label such as "Column 5 (icon)" or "Column 20 (text)"
(columns 1 to 8 are the icon, 9 to 37 the text; all 37 are "chart" on a chart frame). Press C (or
the bar's Comment button) and the column under the pointer is outlined; a click opens that
column's open thread or a new comment and pauses the reel so the frame stays put. Outside comment
mode the strips do nothing: the canvas under them has no clicks of its own.

To refresh the numbers, run `uv run lametric snapshot` and copy the stat fields into
`window.SNAPSHOT` in `stats.js`.

## The drawn clock (docs/media/clock.svg)

`make clock-svg` draws the clock's body playing a short reel with sample numbers, as one animated
SVG for the README and a project card. It reads `art.js` and `font.js`, so it never drifts from
this page. Its text is one pixel taller than the clock's (the owner's call). It has no script and
no outside font, so it plays inside an `<img>` tag. The first frame works as a still, and
`prefers-reduced-motion` stops it there. `make clock-svg-check` (run before each push) fails when
the file is out of date.
