import assert from "node:assert/strict";
import { test } from "node:test";

import { merge, parseSnapshot, isStale, STALE_SECONDS, type Snapshot } from "../src/merge.ts";

const NOW = 1_800_000_000;

function snap(over: Partial<Snapshot> = {}): Snapshot {
  return {
    host: "mac",
    ts: NOW,
    state: "working",
    sessions: { active: 1, waiting: 0 },
    five_hour: { pct: 42.4, resets_at: NOW + 80 * 60 },
    seven_day: { pct: 61, resets_at: NOW + 86400 },
    today: { tokens: 3_100_000, est_cost_usd: 12.3 },
    ...over,
  };
}

test("no snapshots gives no view", () => {
  assert.equal(merge([], NOW), null);
});

test("the newest report's window wins, not the max", () => {
  const old = snap({ host: "a", ts: NOW - 600, five_hour: { pct: 90, resets_at: NOW + 3600 } });
  const fresh = snap({ host: "b", ts: NOW - 60, five_hour: { pct: 5, resets_at: NOW + 3600 } });
  assert.equal(merge([old, fresh], NOW)?.five_hour?.pct, 5);
  assert.equal(merge([fresh, old], NOW)?.five_hour?.pct, 5);
});

test("each window comes from the newest report that has it", () => {
  const a = snap({ host: "a", ts: NOW - 60, seven_day: undefined, five_hour: { pct: 10, resets_at: NOW + 60 } });
  const b = snap({ host: "b", ts: NOW - 300, seven_day: { pct: 70, resets_at: NOW + 86400 } });
  const v = merge([a, b], NOW);
  assert.equal(v?.five_hour?.pct, 10);
  assert.equal(v?.seven_day?.pct, 70);
});

test("a window is dropped once its reset passed, with no fallback to an older report", () => {
  const older = snap({ host: "a", ts: NOW - 300, five_hour: { pct: 30, resets_at: NOW + 3600 } });
  const newest = snap({ host: "b", ts: NOW - 60, five_hour: { pct: 70, resets_at: NOW } });
  const v = merge([older, newest], NOW);
  assert.equal(v?.five_hour, undefined);
  assert.equal(v?.seven_day?.pct, 61);
});

test("a window with no reset time is kept", () => {
  assert.equal(merge([snap({ five_hour: { pct: 3, resets_at: null } })], NOW)?.five_hour?.pct, 3);
});

test("tokens, cost, sessions and waiting add up across Macs", () => {
  const a = snap({ host: "a", today: { tokens: 1_000_000, est_cost_usd: 1.105 }, sessions: { active: 2, waiting: 1 } });
  const b = snap({ host: "b", today: { tokens: 500_000, est_cost_usd: 2.2 }, sessions: { active: 1, waiting: 2 } });
  const v = merge([a, b], NOW);
  assert.deepEqual(v?.today, { tokens: 1_500_000, est_cost_usd: 3.31 });
  assert.deepEqual(v?.sessions, { active: 3, waiting: 3 });
  assert.equal(v?.state, "waiting");
});

test("a Mac silent for more than 15 minutes is stale and its sessions and today stop counting", () => {
  const live = snap({ host: "a", ts: NOW - 60, state: "done", today: { tokens: 100, est_cost_usd: 1 } });
  const asleep = snap({
    host: "b",
    ts: NOW - STALE_SECONDS - 1,
    state: "waiting",
    sessions: { active: 3, waiting: 2 },
    today: { tokens: 900, est_cost_usd: 9 },
  });
  const v = merge([live, asleep], NOW);
  assert.deepEqual(v?.stale_hosts, ["b"]);
  assert.deepEqual(v?.today, { tokens: 100, est_cost_usd: 1 });
  assert.deepEqual(v?.sessions, { active: 1, waiting: 0 });
  assert.equal(v?.state, "done");
  assert.equal(v?.ts, NOW - 60);
});

test("stale means strictly more than the stale time", () => {
  assert.equal(isStale(snap({ ts: NOW - STALE_SECONDS }), NOW), false);
  assert.equal(isStale(snap({ ts: NOW - STALE_SECONDS - 1 }), NOW), true);
});

test("when every Mac is stale the view keeps the newest ts and drops today", () => {
  const v = merge([snap({ host: "a", ts: NOW - 3600 }), snap({ host: "b", ts: NOW - 1800 })], NOW);
  assert.equal(v?.ts, NOW - 1800);
  assert.equal(v?.today, undefined);
  assert.equal(v?.state, "idle");
});

test("the state that needs the owner most wins", () => {
  const states = (...s: Snapshot["state"][]) =>
    merge(s.map((state, i) => snap({ host: `m${i}`, state })), NOW)?.state;
  assert.equal(states("idle", "done"), "done");
  assert.equal(states("done", "working", "idle"), "working");
});

test("parseSnapshot keeps a good snapshot and only its known fields", () => {
  const body = { ...snap(), extra: "dropped", hourly_tokens: [1, 2, 3] };
  const got = parseSnapshot(body, NOW);
  assert.equal(typeof got, "object");
  assert.equal((got as unknown as Record<string, unknown>).extra, undefined);
  assert.deepEqual((got as Snapshot).hourly_tokens, [1, 2, 3]);
});

test("parseSnapshot names what is wrong", () => {
  const bad: [unknown, RegExp][] = [
    [[], /object/],
    [{ ...snap(), host: "../evil" }, /host/],
    [{ ...snap(), ts: "now" }, /ts/],
    [{ ...snap(), ts: NOW + 3600 }, /future/],
    [{ ...snap(), state: "sleeping" }, /state/],
    [{ ...snap(), sessions: { active: 1 } }, /sessions/],
    [{ ...snap(), five_hour: { pct: "42" } }, /five_hour\.pct/],
    [{ ...snap(), today: { tokens: -1, est_cost_usd: 0 } }, /today/],
    [{ ...snap(), today: { tokens: 1, work_tokens: -1, est_cost_usd: 0 } }, /today\.work_tokens/],
    [{ ...snap(), today: { tokens: 1, work_tokens: 1.5, est_cost_usd: 0 } }, /today\.work_tokens/],
    [{ ...snap(), today: { tokens: 1, work_tokens: "9", est_cost_usd: 0 } }, /today\.work_tokens/],
    [{ ...snap(), comments: [] }, /^comments must be/],
    [{ ...snap(), comments: null }, /^comments must be/],
    [{ ...snap(), comments: { mine_today: 1, mine_total: 2 } }, /comments\.open/],
    [{ ...snap(), comments: { mine_today: -1, mine_total: 2, open: 0 } }, /comments\.mine_today/],
    [{ ...snap(), comments: { mine_today: 1, mine_total: "2", open: 0 } }, /comments\.mine_total/],
    [{ ...snap(), artifacts: 141 }, /^artifacts must be/],
    [{ ...snap(), artifacts: { total: 141 } }, /artifacts\.today/],
    [{ ...snap(), artifacts: { total: 1.5, today: 0 } }, /artifacts\.total/],
  ];
  for (const [body, re] of bad) {
    const got = parseSnapshot(body, NOW);
    assert.equal(typeof got, "string", JSON.stringify(body));
    assert.match(got as string, re);
  }
});

test("parseSnapshot keeps work_tokens, comments and artifacts, and only their known keys", () => {
  const body = {
    ...snap(),
    today: { tokens: 3_100_000, work_tokens: 210_000, est_cost_usd: 12.3, extra: 1 },
    comments: { mine_today: 7, mine_total: 900, open: 3, extra: 1 },
    artifacts: { total: 141, today: 1, extra: 1 },
  };
  const got = parseSnapshot(body, NOW) as Snapshot;
  assert.equal(typeof got, "object");
  assert.deepEqual(got.today, { tokens: 3_100_000, work_tokens: 210_000, est_cost_usd: 12.3 });
  assert.deepEqual(got.comments, { mine_today: 7, mine_total: 900, open: 3 });
  assert.deepEqual(got.artifacts, { total: 141, today: 1 });
});

test("parseSnapshot still takes an older Mac's snapshot with none of the new fields", () => {
  const got = parseSnapshot(snap(), NOW) as Snapshot;
  assert.equal(typeof got, "object");
  assert.deepEqual(got.today, { tokens: 3_100_000, est_cost_usd: 12.3 });
  assert.equal("work_tokens" in got.today!, false);
  assert.equal("comments" in got, false);
  assert.equal("artifacts" in got, false);
});

test("work tokens add up over the fresh Macs that send them, and are left out when none do", () => {
  const a = snap({ host: "a", today: { tokens: 1_000_000, work_tokens: 100_000, est_cost_usd: 1 } });
  const b = snap({ host: "b", today: { tokens: 2_000_000, work_tokens: 50_000, est_cost_usd: 2 } });
  const older = snap({ host: "c", today: { tokens: 500_000, est_cost_usd: 1 } });
  const asleep = snap({ host: "d", ts: NOW - STALE_SECONDS - 1, today: { tokens: 9, work_tokens: 9_000, est_cost_usd: 9 } });
  assert.deepEqual(merge([a, b, asleep], NOW)?.today, { tokens: 3_000_000, work_tokens: 150_000, est_cost_usd: 3 });
  // An older Mac adds its tokens but no work tokens.
  assert.deepEqual(merge([a, older], NOW)?.today, { tokens: 1_500_000, work_tokens: 100_000, est_cost_usd: 2 });
  // No Mac sent work tokens, so the key is absent and frames fall back to tokens.
  const none = merge([older, snap({ host: "e" })], NOW)?.today;
  assert.deepEqual(none, { tokens: 3_600_000, est_cost_usd: 13.3 });
  assert.equal("work_tokens" in none!, false);
});

test("comments and artifacts come from the newest fresh snapshot, never added up", () => {
  const older = snap({ host: "a", ts: NOW - 300, comments: { mine_today: 5, mine_total: 800, open: 2 }, artifacts: { total: 140, today: 0 } });
  const newer = snap({ host: "b", ts: NOW - 60, comments: { mine_today: 7, mine_total: 900, open: 3 }, artifacts: { total: 141, today: 1 } });
  for (const order of [[older, newer], [newer, older]]) {
    const v = merge(order, NOW);
    assert.deepEqual(v?.comments, { mine_today: 7, mine_total: 900, open: 3 });
    assert.deepEqual(v?.artifacts, { total: 141, today: 1 });
  }
});

test("comments and artifacts are each picked on their own", () => {
  const onlyComments = snap({ host: "a", ts: NOW - 60, comments: { mine_today: 7, mine_total: 900, open: 3 } });
  const onlyArtifacts = snap({ host: "b", ts: NOW - 300, artifacts: { total: 141, today: 1 } });
  const v = merge([onlyComments, onlyArtifacts], NOW);
  assert.deepEqual(v?.comments, { mine_today: 7, mine_total: 900, open: 3 });
  assert.deepEqual(v?.artifacts, { total: 141, today: 1 });
});

test("a stale Mac's comments and artifacts never count, even when no fresh Mac has them", () => {
  const fresh = snap({ host: "a", ts: NOW - 600, comments: { mine_today: 1, mine_total: 10, open: 0 } });
  const asleep = snap({
    host: "b",
    ts: NOW - STALE_SECONDS - 1,
    comments: { mine_today: 9, mine_total: 99, open: 9 },
    artifacts: { total: 999, today: 9 },
  });
  const v = merge([fresh, asleep], NOW);
  assert.deepEqual(v?.comments, { mine_today: 1, mine_total: 10, open: 0 });
  assert.equal("artifacts" in v!, false); // only the stale Mac had artifacts
  const alone = merge([asleep], NOW)!;
  assert.equal("comments" in alone, false);
  assert.equal("artifacts" in alone, false);
});
