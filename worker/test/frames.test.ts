// The same cases as tests/test_lametric.py's frame tests, so the Worker and the Mac agree.
import assert from "node:assert/strict";
import { test } from "node:test";

import { claudeFrames, ICONS, pyFixed, pyRound, quotesFrames, shortTokens, withMessages } from "../src/frames.ts";
import { merge, parseSnapshot, type Snapshot, type View } from "../src/merge.ts";

const NOW = 1_800_000_000;

function view(over: Partial<View> = {}): View {
  return {
    ts: NOW,
    state: "working",
    sessions: { active: 1, waiting: 0 },
    five_hour: { pct: 42.4, resets_at: NOW + 80 * 60 },
    seven_day: { pct: 61, resets_at: NOW + 86400 },
    today: { tokens: 3_100_000, work_tokens: 210_000, est_cost_usd: 12.3 },
    comments: { mine_today: 7, mine_total: 900, open: 3 },
    artifacts: { total: 141, today: 1 },
    stale_hosts: [],
    ...over,
  };
}

const texts = (frames: ReturnType<typeof claudeFrames>) => frames.map((f) => f.text);

test("the Python snap() gives the same frames as frames.build, through parse and merge", () => {
  // tests/test_lametric.py's snap(), as the Mac sends it.
  const body = {
    host: "mac",
    ts: NOW,
    state: "working",
    sessions: { active: 1, waiting: 0 },
    five_hour: { pct: 42.4, resets_at: NOW + 80 * 60 },
    seven_day: { pct: 61, resets_at: NOW + 86400 },
    today: { tokens: 3_100_000, work_tokens: 210_000, est_cost_usd: 12.3 },
    comments: { mine_today: 7, mine_total: 900, open: 3 },
    artifacts: { total: 141, today: 1 },
  };
  const snap = parseSnapshot(body, NOW);
  assert.equal(typeof snap, "object", String(snap));
  const v = merge([snap as Snapshot], NOW);
  assert.deepEqual(texts(claudeFrames(v, NOW)), ["210.0K", "7 cmt", "141 art"]);
  assert.equal(claudeFrames(v, NOW, { today_as: "usd" })[0]?.text, "$12");
  for (const f of claudeFrames(v, NOW)) assert.equal(f.icon, ICONS.working);
});

test("usage first: today, comments, artifacts, then limits near their end; no session status", () => {
  const fr = claudeFrames(
    view({
      state: "waiting",
      sessions: { active: 2, waiting: 2 },
      five_hour: { pct: 85, resets_at: NOW + 60 },
      seven_day: { pct: 90, resets_at: NOW + 3600 },
    }),
    NOW,
    { icons: { waiting: "i1", warning: "i2" } },
  );
  assert.deepEqual(fr, [
    { icon: "i1", text: "210.0K" },
    { icon: "i1", text: "7 cmt" },
    { icon: "i1", text: "141 art" },
    { icon: "i2", text: "5h 85%" },
    { icon: "i2", text: "7d 90%" },
  ]);
});

test("a limit shows only near its end, with the warning icon (frames.py's test)", () => {
  const fr = claudeFrames(view({ five_hour: { pct: 85, resets_at: NOW + 60 } }), NOW);
  assert.deepEqual(fr.at(-1), { icon: ICONS.warning, text: "5h 85%" });
  assert.equal(fr.length, 4);
});

test("a limit shows from its rounded percent: 79.5 shows as 80%, 79.4 does not show", () => {
  const icons = { warning: "i9" };
  assert.deepEqual(claudeFrames(view({ five_hour: { pct: 79.5, resets_at: null } }), NOW, { icons }).at(-1), { icon: "i9", text: "5h 80%" });
  assert.deepEqual(texts(claudeFrames(view({ five_hour: { pct: 79.4, resets_at: null } }), NOW)), ["210.0K", "7 cmt", "141 art"]);
  assert.deepEqual(texts(claudeFrames(view({ seven_day: { pct: 70, resets_at: null } }), NOW, { warn_at: 70 })).at(-1), "7d 70%");
});

test("today shows work tokens, falling back to tokens only when work tokens are missing", () => {
  assert.equal(claudeFrames(view({ today: { tokens: 3_100_000, est_cost_usd: 1 } }), NOW)[0]?.text, "3.1M");
  assert.equal(claudeFrames(view({ today: { tokens: 3_100_000, work_tokens: 0, est_cost_usd: 1 } }), NOW)[0]?.text, "0");
});

test("comments and artifacts show even when their counts are zero", () => {
  const v = view({ comments: { mine_today: 0, mine_total: 0, open: 0 }, artifacts: { total: 0, today: 0 } });
  assert.deepEqual(texts(claudeFrames(v, NOW)), ["210.0K", "0 cmt", "0 art"]);
});

test("no counts shows the state as the only frame (frames.py's test)", () => {
  const bare = view({ state: "done", five_hour: undefined, seven_day: undefined, today: undefined, comments: undefined, artifacts: undefined });
  assert.deepEqual(claudeFrames(bare, NOW), [{ icon: ICONS.done, text: "done" }]);
  // Limits under warn_at are not frames, so the state still shows alone.
  assert.deepEqual(texts(claudeFrames({ ...bare, five_hour: { pct: 10, resets_at: null } }, NOW)), ["done"]);
});

test("a stale or missing view shows idle only", () => {
  assert.deepEqual(claudeFrames(view({ ts: NOW - 16 * 60 }), NOW), [{ icon: ICONS.idle, text: "idle" }]);
  assert.deepEqual(claudeFrames(null, NOW), [{ icon: ICONS.idle, text: "idle" }]);
  assert.equal(claudeFrames(view({ ts: NOW - 15 * 60 }), NOW).length, 3);
  assert.deepEqual(texts(claudeFrames(view({ ts: NOW - 120 }), NOW, { stale_seconds: 60 })), ["idle"]);
});

test("waiting sessions never show on the clock (a highlight reel, not a to-do)", () => {
  const fr = claudeFrames(view({ state: "waiting", sessions: { active: 2, waiting: 2 } }), NOW);
  assert.ok(fr.every((f) => !String(f.text ?? "").startsWith("WAIT")), JSON.stringify(fr));
});

test("rounding matches Python: exact ties go to the even digit", () => {
  assert.equal(pyRound(42.5), 42);
  assert.equal(pyRound(43.5), 44);
  assert.equal(pyRound(0.5), 0);
  assert.equal(pyRound(42.4), 42);
  assert.equal(pyFixed(1.25, 1), "1.2");
  assert.equal(pyFixed(1.35, 1), "1.4"); // 1.35 is stored a little above 1.35: not a tie
  assert.equal(pyFixed(3.15, 1), "3.1"); // stored a little below 3.15
  assert.equal(pyFixed(12.5, 0), "12");
  assert.equal(shortTokens(1_250_000), "1.2M");
  assert.equal(shortTokens(999), "999");
  assert.equal(shortTokens(2_500), "2.5K");
  assert.equal(shortTokens(4_000_000_000), "4.0B");
});

test("messages go first, with the idle icon when none is given", () => {
  const fr = withMessages([{ text: "hi", icon: null }, { text: "yo", icon: "a1" }], [{ icon: "x", text: "5h 1%" }]);
  assert.deepEqual(fr, [
    { icon: ICONS.idle, text: "hi" },
    { icon: "a1", text: "yo" },
    { icon: "x", text: "5h 1%" },
  ]);
});

test("quotes app gives one placeholder frame", () => {
  assert.equal(quotesFrames().length, 1);
});
