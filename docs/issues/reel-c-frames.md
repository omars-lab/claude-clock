# The clock's frames become the highlight reel, direction C

## What changed

The clock used to show a few short frames from the snapshot: today's tokens, comments today, the
artifact total, and a limit only from 80%. The owner then ruled that the clock is a highlight reel
of work done (CLAUDE.md, "Mental model"). Three looks were drawn in the hub preview (A calm
cards, B callouts, C ticker). On 2026-12-29 the owner picked **C, the ticker**, and the
**calendar** icon for plan used.

Now `lametric/frames.py` builds one group of frames per stat:

- a sentence that names its window ("~2.3 BILLION TOKENS IN THE PAST 30 DAYS", "TOP DAY EVER: ...");
- for some stats a second frame: a goal bar (plan used, the next artifact or comment milestone) or
  a bar chart (work tokens per day, past 12 days).

The stats come from the snapshot (today, all-time totals, plan used) and from the day-by-day
history's summary (30-day totals, top day, streak, chart, comments and artifacts over 30 days,
sessions and commits today). A stat never counted is left out; it never shows as 0.

## Choices made, and why

- **Plan used shows always**, as a sentence and a bar (owner, 2026-12-28). The old "only from
  80%" rule is gone.
- **Random order, held for a 10-minute block.** A fresh shuffle every minute would change the
  frames' hash and make the sender push every minute. The groups stay whole, so a bar always
  follows its sentence.
- **A stale snapshot no longer shows "idle".** Its numbers are left out, but the history's stats,
  which name their own days, still show. "idle" was a status word, which the mental model rules out.
- **Icons are drawn art, sent as data URIs.** The icons are drawn in the hub preview
  (`preview/art.js`, built from layers) and copied to `art/claude-*.txt` as grids. The two
  palettes must match.

## The GIF writer was rewritten

The first try sent the new 11-colour icons through the old writer, which saved RGBA frames and
let Pillow pick the palette. Two problems showed in a pixel-by-pixel decode:

- every icon carried a full 256-colour table, about 3.3 KB each, and a reel sends one per frame;
- in the walk icon Pillow made a real colour index 0, which the GIF marks as transparent, so
  the mascot and the background swapped.

Now each icon is written on a fixed palette: index 0 transparent, then only the colours it uses.
Each icon is under 1.2 KB. `tests/test_art.py` decodes every icon and checks every pixel.

## Still to check on the clock

The preview's font, scroll speed and layout are stand-ins. Only the clock can settle:

1. Whether the clock leaves a blank column between the icon and the text. The owner asked for one
   on the preview. In a frame we send only the icon and the text; the clock places them.
2. Whether its font has `~ * , $ % :`.
3. Whether a push restarts the reel at its first frame. If it does, a push every few minutes may
   keep the later frames from showing.
4. Whether it takes a reel of about 20 frames, each with a drawn icon (about 10 KB a push, measured).

## The Worker

`worker/src/frames.ts` is a second frame builder and still makes the old frames. It is not live.
Before it goes live, either the Mac sends built frames or this reel is ported (backlog).
