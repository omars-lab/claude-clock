// The router end to end, on a fake D1 over Node's SQLite with the real migration.
// Secrets are made-up strings, hashed at run time; no real secret or hash is in the repo.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { handle, runCron, sha256Hex, constantTimeEqual, type Env, type FrameCache } from "../src/index.ts";
import { FakeD1 } from "./fake-d1.ts";

const NOW = 1_800_000_000;
const BASE = "https://clock.example.test";
const MAC_A = "fake-secret-for-mac-a";
const MAC_B = "fake-secret-for-mac-b";
const POLL = "fake-poll-token";

let db: FakeD1;
let env: Env;

beforeEach(async () => {
  db = new FakeD1();
  env = {
    DB: db.asD1(),
    MAC_SECRETS: JSON.stringify({ "mac-a": await sha256Hex(MAC_A), "mac-b": await sha256Hex(MAC_B) }),
    POLL_TOKEN_SHA256: await sha256Hex(POLL),
  };
});

function req(method: string, path: string, opts: { bearer?: string; body?: unknown } = {}): Request {
  const headers: Record<string, string> = {};
  if (opts.bearer) headers.authorization = `Bearer ${opts.bearer}`;
  const body = opts.body === undefined ? undefined : typeof opts.body === "string" ? opts.body : JSON.stringify(opts.body);
  return new Request(BASE + path, { method, headers, body });
}

const call = (r: Request, now = NOW, cache?: FrameCache) => handle(r, env, { now, cache });

function snapshot(host: string, over: Record<string, unknown> = {}) {
  return {
    host,
    ts: NOW - 30,
    state: "working",
    sessions: { active: 1, waiting: 0 },
    five_hour: { pct: 42.4, resets_at: NOW + 80 * 60 },
    seven_day: { pct: 61, resets_at: NOW + 86400 },
    today: { tokens: 1_000_000, est_cost_usd: 4 },
    ...over,
  };
}

async function frames(app = "claude", now = NOW) {
  const res = await call(req("GET", `/v1/frames/${app}?token=${POLL}`), now);
  assert.equal(res.status, 200);
  return ((await res.json()) as { frames: Record<string, unknown>[] }).frames;
}

test("constant-time compare", () => {
  assert.equal(constantTimeEqual("abc", "abc"), true);
  assert.equal(constantTimeEqual("abc", "abd"), false);
  assert.equal(constantTimeEqual("abc", "ab"), false);
});

test("unknown path is 404, wrong method is 405 with Allow", async () => {
  assert.equal((await call(req("GET", "/"))).status, 404);
  assert.equal((await call(req("GET", "/v1/frames/nope?token=" + POLL))).status, 404);
  assert.equal((await call(req("GET", "/v2/health"))).status, 404);
  const res = await call(req("POST", "/v1/health"));
  assert.equal(res.status, 405);
  assert.equal(res.headers.get("allow"), "GET");
  assert.equal((await call(req("DELETE", "/v1/config"))).headers.get("allow"), "GET, PUT");
});

test("health needs no auth and returns only ok, never when the owner was last active", async () => {
  let res = await call(req("GET", "/v1/health"));
  assert.equal(res.status, 200);
  assert.deepEqual(await res.json(), { ok: true });
  assert.equal((await call(req("POST", "/v1/ingest", { bearer: MAC_A, body: snapshot("mac-a") }))).status, 200);
  res = await call(req("GET", "/v1/health"));
  assert.deepEqual(await res.json(), { ok: true });
});

test("ingest refuses a missing or wrong bearer with a bare 401", async () => {
  for (const bearer of [undefined, "wrong", MAC_A + "x"]) {
    const res = await call(req("POST", "/v1/ingest", { bearer, body: snapshot("mac-a") }));
    assert.equal(res.status, 401);
    assert.equal(await res.text(), "unauthorized");
  }
  const raw = new Request(BASE + "/v1/ingest", { method: "POST", headers: { authorization: MAC_A }, body: "{}" });
  assert.equal((await call(raw)).status, 401);
});

test("bearer auth fails closed when MAC_SECRETS is unset or bad", async () => {
  for (const value of [undefined, "", "not json", "[]", JSON.stringify({ "mac-a": "short" })]) {
    env.MAC_SECRETS = value;
    assert.equal((await call(req("POST", "/v1/ingest", { bearer: MAC_A, body: snapshot("mac-a") }))).status, 401);
    assert.equal((await call(req("GET", "/v1/config", { bearer: MAC_A }))).status, 401);
  }
});

test("a Mac can only write its own row", async () => {
  const res = await call(req("POST", "/v1/ingest", { bearer: MAC_A, body: snapshot("mac-b") }));
  assert.equal(res.status, 403);
  assert.equal(db.sqlite.prepare("SELECT COUNT(*) AS n FROM snapshots").get()?.n, 0);
});

test("ingest checks the snapshot", async () => {
  const bad = await call(req("POST", "/v1/ingest", { bearer: MAC_A, body: snapshot("mac-a", { state: "asleep" }) }));
  assert.equal(bad.status, 400);
  assert.match(((await bad.json()) as { error: string }).error, /state/);
  assert.equal((await call(req("POST", "/v1/ingest", { bearer: MAC_A, body: "{nope" }))).status, 400);
  const big = await call(req("POST", "/v1/ingest", { bearer: MAC_A, body: "x".repeat(20_000) }));
  assert.equal(big.status, 413);
});

test("ingest keeps one row per Mac and never goes backwards", async () => {
  const send = (ts: number, pct: number) =>
    call(req("POST", "/v1/ingest", { bearer: MAC_A, body: snapshot("mac-a", { ts, five_hour: { pct, resets_at: NOW + 3600 } }) }));
  assert.equal((await send(NOW - 60, 10)).status, 200);
  assert.equal((await send(NOW - 30, 20)).status, 200);
  assert.equal((await send(NOW - 90, 99)).status, 200); // a late retry of an older snapshot
  const rows = db.sqlite.prepare("SELECT host, ts, body FROM snapshots").all();
  assert.equal(rows.length, 1);
  assert.equal(rows[0]?.ts, NOW - 30);
  assert.equal(JSON.parse(String(rows[0]?.body)).five_hour.pct, 20);
});

test("frames need the poll token", async () => {
  for (const q of ["", "?token=", "?token=wrong"]) {
    const res = await call(req("GET", `/v1/frames/claude${q}`));
    assert.equal(res.status, 401);
    assert.equal(await res.text(), "unauthorized");
  }
  env.POLL_TOKEN_SHA256 = undefined;
  assert.equal((await call(req("GET", `/v1/frames/claude?token=${POLL}`))).status, 401);
});

test("no data shows idle", async () => {
  assert.deepEqual(await frames(), [{ icon: "a76391", text: "idle" }]);
});

test("frames merge every Mac: newest windows, summed tokens, no session status", async () => {
  await call(req("POST", "/v1/ingest", { bearer: MAC_A, body: snapshot("mac-a", { ts: NOW - 300, five_hour: { pct: 90, resets_at: NOW + 3600 } }) }));
  await call(
    req("POST", "/v1/ingest", {
      bearer: MAC_B,
      body: snapshot("mac-b", { ts: NOW - 30, state: "waiting", sessions: { active: 1, waiting: 1 }, today: { tokens: 2_100_000, est_cost_usd: 8 } }),
    }),
  );
  // The stale 90% from the older report lost to the newest 42%, which is under warn_at.
  const texts = (await frames()).map((f) => f.text ?? null);
  assert.deepEqual(texts, ["3.1M"]);
});

test("frames keep work tokens, comments and artifacts through ingest and storage", async () => {
  const owner = { comments: { mine_today: 7, mine_total: 900, open: 3 }, artifacts: { total: 141, today: 1 } };
  await call(
    req("POST", "/v1/ingest", {
      bearer: MAC_A,
      body: snapshot("mac-a", { ts: NOW - 300, today: { tokens: 3_000_000, work_tokens: 200_000, est_cost_usd: 9 }, comments: { mine_today: 5, mine_total: 800, open: 2 } }),
    }),
  );
  const res = await call(
    req("POST", "/v1/ingest", {
      bearer: MAC_B,
      body: snapshot("mac-b", { today: { tokens: 100_000, work_tokens: 10_000, est_cost_usd: 1 }, ...owner }),
    }),
  );
  assert.equal(res.status, 200);
  assert.deepEqual(await frames(), [
    { icon: "a76391", text: "210.0K" },
    { icon: "a76391", text: "7 cmt" },
    { icon: "a76391", text: "141 art" },
  ]);
  const bad = await call(req("POST", "/v1/ingest", { bearer: MAC_A, body: snapshot("mac-a", { artifacts: { total: -1, today: 0 } }) }));
  assert.equal(bad.status, 400);
  assert.match(((await bad.json()) as { error: string }).error, /artifacts\.total/);
});

test("a stale snapshot gives one idle frame", async () => {
  await call(req("POST", "/v1/ingest", { bearer: MAC_A, body: snapshot("mac-a") }));
  assert.deepEqual(await frames("claude", NOW + 16 * 60), [{ icon: "a76391", text: "idle" }]);
});

test("frames are cached for 30 seconds, keyed without the token", async () => {
  const store = new Map<string, Response>();
  const cache: FrameCache = {
    async match(key) {
      return store.get(key.url)?.clone();
    },
    async put(key, res) {
      store.set(key.url, res);
    },
  };
  const first = await call(req("GET", `/v1/frames/claude?token=${POLL}`), NOW, cache);
  assert.equal(first.headers.get("cache-control"), "max-age=30");
  assert.deepEqual([...store.keys()], [`${BASE}/v1/frames/claude`]);
  await call(req("POST", "/v1/ingest", { bearer: MAC_A, body: snapshot("mac-a") }));
  const second = (await (await call(req("GET", `/v1/frames/claude?token=${POLL}`), NOW, cache)).json()) as { frames: unknown[] };
  assert.deepEqual(second.frames, [{ icon: "a76391", text: "idle" }]); // the cached answer
  // A wrong token never reaches the cache.
  assert.equal((await call(req("GET", "/v1/frames/claude?token=wrong"), NOW, cache)).status, 401);
});

test("config: default, put, get back, used by frames, and checked", async () => {
  assert.equal((await call(req("GET", "/v1/config"))).status, 401);
  const def = (await (await call(req("GET", "/v1/config", { bearer: MAC_A }))).json()) as Record<string, unknown>;
  assert.equal(def.today_as, "tokens");
  assert.equal(def.stale_seconds, 900);

  const doc = { today_as: "usd", frames: ["five_hour", "today"] };
  assert.equal((await call(req("PUT", "/v1/config", { bearer: MAC_B, body: doc }))).status, 200);
  assert.deepEqual(await (await call(req("GET", "/v1/config", { bearer: MAC_A }))).json(), doc);

  await call(req("POST", "/v1/ingest", { bearer: MAC_A, body: snapshot("mac-a") }));
  assert.equal((await frames()).at(-1)?.text, "$4");

  for (const bad of [[], { today_as: "both" }, { stale_seconds: -1 }, { icons: { sleepy: "a1" } }, { icons: { idle: "x" } }]) {
    assert.equal((await call(req("PUT", "/v1/config", { bearer: MAC_A, body: bad }))).status, 400, JSON.stringify(bad));
  }
  assert.equal((await call(req("PUT", "/v1/config", { body: doc }))).status, 401);
});

test("messages show first until they expire, and cron deletes them", async () => {
  assert.equal((await call(req("POST", "/v1/messages", { body: { text: "hi" } }))).status, 401);
  const res = await call(req("POST", "/v1/messages", { bearer: MAC_A, body: { text: "Deploy done", icon: "i123", ttl_seconds: 60 } }));
  assert.equal(res.status, 201);
  assert.deepEqual(await res.json(), { id: 1, expires_at: NOW + 60 });

  assert.deepEqual((await frames())[0], { icon: "i123", text: "Deploy done" });
  assert.deepEqual((await frames("quotes"))[0], { icon: "i123", text: "Deploy done" });
  assert.deepEqual(await frames("claude", NOW + 60), [{ icon: "a76391", text: "idle" }]);

  for (const bad of [{}, { text: "" }, { text: "x".repeat(201) }, { text: "a", ttl_seconds: 0 }, { text: "a", icon: "bad" }]) {
    assert.equal((await call(req("POST", "/v1/messages", { bearer: MAC_A, body: bad }))).status, 400, JSON.stringify(bad));
  }

  await call(req("POST", "/v1/ingest", { bearer: MAC_A, body: snapshot("mac-a", { ts: NOW - 3600 }) }));
  const out = await runCron(env, NOW + 60);
  assert.deepEqual(out, { deleted: 1, stale: ["mac-a"] });
  assert.equal(db.sqlite.prepare("SELECT COUNT(*) AS n FROM messages").get()?.n, 0);
});

test("quotes app answers with its placeholder", async () => {
  assert.deepEqual(await frames("quotes"), [{ icon: "a76391", text: "quotes soon" }]);
});

test("a stored row that is not JSON is skipped, not fatal", async () => {
  await call(req("POST", "/v1/ingest", { bearer: MAC_A, body: snapshot("mac-a") }));
  await env.DB.prepare("INSERT INTO snapshots (host, ts, body) VALUES (?, ?, ?)").bind("mac-b", NOW - 30, "{not json").run();
  const texts = (await frames()).map((f) => f.text ?? null);
  assert.deepEqual(texts, ["1.0M"]);
});

test("a body over the cap is refused, with or without a content-length", async () => {
  const big = JSON.stringify({ host: "mac-a", pad: "x".repeat(20_000) });
  const res = await call(req("POST", "/v1/ingest", { bearer: MAC_A, body: big }));
  assert.equal(res.status, 413);
  const stream = new ReadableStream({
    start(c) {
      c.enqueue(new TextEncoder().encode(big));
      c.close();
    },
  });
  const r2 = new Request(BASE + "/v1/ingest", {
    method: "POST",
    headers: { authorization: `Bearer ${MAC_A}` },
    body: stream,
    // @ts-expect-error duplex is required by Node for a stream body
    duplex: "half",
  });
  assert.equal((await call(r2)).status, 413);
});
