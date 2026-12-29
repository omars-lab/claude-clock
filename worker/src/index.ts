// The claude-clock Worker behind clock.bytesofpurpose.com (design section 6.4).
//
// Every path checks its own auth (design 4.3):
//   GET  /v1/health          none; returns only {ok: true}, never the data's age
//   POST /v1/ingest          bearer secret per Mac (MAC_SECRETS); a Mac writes only its own row
//   GET  /v1/frames/:app     per-device poll token in ?token= (POLL_TOKEN_SHA256); cached 30 s
//   GET  /v1/config, PUT     bearer secret (MAC_SECRETS)
//   POST /v1/messages        bearer secret (MAC_SECRETS)
// Unknown path 404, wrong method 405, bad auth 401 with no detail.

import { claudeFrames, quotesFrames, withMessages, ICONS, WARN_AT, type Frame, type FrameOptions, type Message } from "./frames.ts";
import { merge, parseSnapshot, isStale, STALE_SECONDS, type Snapshot } from "./merge.ts";

export interface Env {
  DB: D1Database;
  /** JSON map of caller name (the Mac's host) to the hex SHA-256 of its bearer secret. */
  MAC_SECRETS?: string;
  /** Hex SHA-256 of the clock's poll token. */
  POLL_TOKEN_SHA256?: string;
}

/** The parts of the Workers Cache API the frames route uses (caches.default fits). */
export interface FrameCache {
  match(key: Request): Promise<Response | undefined>;
  put(key: Request, res: Response): Promise<void>;
}

export interface Deps {
  now: number; // Unix seconds
  cache?: FrameCache;
  waitUntil?: (p: Promise<unknown>) => void;
}

export const FRAMES_CACHE_SECONDS = 30;
const MAX_BODY_BYTES = 16 * 1024;
const MAX_MESSAGE_CHARS = 200;
const DEFAULT_MESSAGE_TTL = 10 * 60;
const MAX_MESSAGE_TTL = 24 * 3600;
const APPS = ["claude", "quotes"] as const;

export const DEFAULT_CONFIG: Required<FrameOptions> = {
  today_as: "tokens",
  warn_at: WARN_AT,
  stale_seconds: STALE_SECONDS,
  icons: { ...ICONS },
};

/** One log line per event: UTC time, ev=name, key=value pairs. Never a secret value. */
export function log(ev: string, fields: Record<string, string | number> = {}): void {
  const kv = Object.entries(fields).map(([k, v]) => `${k}=${typeof v === "string" && /\s/.test(v) ? JSON.stringify(v) : v}`);
  console.log([new Date().toISOString(), `ev=${ev}`, ...kv].join(" "));
}

// ---------- responses ----------

function json(body: unknown, status = 200, headers: Record<string, string> = {}): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", ...headers },
  });
}

const unauthorized = () => new Response("unauthorized", { status: 401 });
const forbidden = () => new Response("forbidden", { status: 403 });
const notFound = () => new Response("not found", { status: 404 });
const badRequest = (error: string) => json({ error }, 400);

// ---------- auth ----------

export async function sha256Hex(s: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** Compare two strings without an early exit on the first difference. */
export function constantTimeEqual(a: string, b: string): boolean {
  let diff = a.length ^ b.length;
  const n = Math.max(a.length, b.length);
  for (let i = 0; i < n; i++) diff |= (a.charCodeAt(i) || 0) ^ (b.charCodeAt(i) || 0);
  return diff === 0;
}

const HEX64 = /^[0-9a-f]{64}$/;

/** The caller whose secret matches the bearer token, or null. Fails closed on a bad setting. */
async function bearerCaller(req: Request, env: Env): Promise<string | null> {
  const m = /^Bearer\s+(\S+)$/i.exec(req.headers.get("authorization") ?? "");
  let secrets: Record<string, unknown>;
  try {
    secrets = JSON.parse(env.MAC_SECRETS ?? "");
  } catch {
    log("auth_config_bad", { secret: "MAC_SECRETS", msg: "missing or not JSON" });
    return null;
  }
  if (typeof secrets !== "object" || secrets === null || Array.isArray(secrets)) {
    log("auth_config_bad", { secret: "MAC_SECRETS", msg: "not a JSON object" });
    return null;
  }
  if (!m) return null;
  const got = await sha256Hex(m[1]!);
  let caller: string | null = null;
  // Check every entry, with no early exit, so the time taken does not say which one matched.
  for (const [name, value] of Object.entries(secrets)) {
    const want = typeof value === "string" ? value.trim().toLowerCase() : "";
    if (!HEX64.test(want)) {
      log("auth_config_bad", { secret: "MAC_SECRETS", caller: name, msg: "entry is not 64 hex characters" });
      continue;
    }
    if (constantTimeEqual(got, want)) caller = name;
  }
  return caller;
}

async function pollTokenOk(url: URL, env: Env): Promise<boolean> {
  const want = (env.POLL_TOKEN_SHA256 ?? "").trim().toLowerCase();
  if (!HEX64.test(want)) {
    log("auth_config_bad", { secret: "POLL_TOKEN_SHA256", msg: "missing or not 64 hex characters" });
    return false;
  }
  const token = url.searchParams.get("token");
  if (!token) return false;
  return constantTimeEqual(await sha256Hex(token), want);
}

// ---------- storage ----------

async function readBody(req: Request): Promise<unknown | Response> {
  const tooLarge = () => json({ error: "body too large" }, 413);
  if (Number(req.headers.get("content-length") ?? 0) > MAX_BODY_BYTES) return tooLarge();
  // Read at most MAX_BODY_BYTES: stop as soon as the stream passes the cap, without buffering the rest.
  const chunks: Uint8Array[] = [];
  let size = 0;
  if (req.body) {
    const reader = req.body.getReader();
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > MAX_BODY_BYTES) {
        await reader.cancel();
        return tooLarge();
      }
      chunks.push(value);
    }
  }
  const bytes = new Uint8Array(size);
  let at = 0;
  for (const c of chunks) {
    bytes.set(c, at);
    at += c.byteLength;
  }
  const text = new TextDecoder().decode(bytes);
  try {
    return JSON.parse(text);
  } catch {
    return badRequest("body must be JSON");
  }
}

async function loadSnapshots(env: Env, now: number): Promise<Snapshot[]> {
  const { results } = await env.DB.prepare("SELECT host, ts, body FROM snapshots").all<{ host: string; ts: number; body: string }>();
  const out: Snapshot[] = [];
  for (const row of results) {
    // Rows were checked at ingest; check again so one bad row cannot break the clock.
    let raw: unknown;
    try {
      raw = JSON.parse(row.body);
    } catch {
      log("snapshot_bad_row", { host: row.host, msg: "not JSON" });
      continue;
    }
    const snap = parseSnapshot(raw, Math.max(now, row.ts));
    if (typeof snap === "string") log("snapshot_bad_row", { host: row.host, msg: snap });
    else out.push(snap);
  }
  return out;
}

async function loadConfig(env: Env): Promise<Record<string, unknown> | null> {
  const row = await env.DB.prepare("SELECT body FROM config WHERE id = 1").first<{ body: string }>();
  return row ? (JSON.parse(row.body) as Record<string, unknown>) : null;
}

function frameOptions(config: Record<string, unknown> | null): FrameOptions {
  if (!config) return DEFAULT_CONFIG;
  return { ...DEFAULT_CONFIG, ...config, icons: { ...ICONS, ...(config.icons as FrameOptions["icons"]) } } as FrameOptions;
}

/** Check a config document from PUT /v1/config. Returns an error string, or null when it is fine. */
export function checkConfig(c: unknown): string | null {
  if (typeof c !== "object" || c === null || Array.isArray(c)) return "config must be a JSON object";
  const o = c as Record<string, unknown>;
  if (o.today_as !== undefined && o.today_as !== "tokens" && o.today_as !== "usd") return 'today_as must be "tokens" or "usd"';
  for (const k of ["warn_at", "stale_seconds"] as const) {
    const v = o[k];
    if (v !== undefined && !(typeof v === "number" && Number.isFinite(v) && v > 0)) return `${k} must be a number > 0`;
  }
  if (o.icons !== undefined) {
    if (typeof o.icons !== "object" || o.icons === null || Array.isArray(o.icons)) return "icons must be an object";
    for (const [k, v] of Object.entries(o.icons)) {
      if (!Object.hasOwn(ICONS, k)) return `icons.${k} is not a known state`;
      if (typeof v !== "string" || !/^[ia]\d{1,8}$/.test(v)) return `icons.${k} must be an icon code like a76391`;
    }
  }
  return null;
}

// ---------- routes ----------

type Handler = (req: Request, env: Env, deps: Deps, params: string[]) => Promise<Response>;

// Open to anyone, so it says only that the Worker answers. It reads no data: the time of the
// last snapshot would tell a stranger when the owner was last active.
async function health(): Promise<Response> {
  return json({ ok: true });
}

async function ingest(req: Request, env: Env, deps: Deps): Promise<Response> {
  const caller = await bearerCaller(req, env);
  if (!caller) return unauthorized();
  const body = await readBody(req);
  if (body instanceof Response) return body;
  const snap = parseSnapshot(body, deps.now);
  if (typeof snap === "string") return badRequest(snap);
  if (snap.host !== caller) {
    log("ingest_wrong_host", { caller, host: snap.host });
    return forbidden();
  }
  // Keep the newer of the stored and the sent snapshot, so a late retry cannot go backwards.
  await env.DB.prepare(
    "INSERT INTO snapshots (host, ts, body) VALUES (?1, ?2, ?3) " +
      "ON CONFLICT (host) DO UPDATE SET ts = excluded.ts, body = excluded.body WHERE excluded.ts >= snapshots.ts",
  )
    .bind(snap.host, snap.ts, JSON.stringify(snap))
    .run();
  log("ingest", { host: snap.host, ts: snap.ts, state: snap.state });
  return json({ ok: true });
}

async function frames(req: Request, env: Env, deps: Deps, params: string[]): Promise<Response> {
  const app = params[0] as (typeof APPS)[number];
  const url = new URL(req.url);
  if (!(await pollTokenOk(url, env))) return unauthorized();
  // The token was checked above, so the cache key leaves it out: one cached answer per app.
  const key = new Request(`${url.origin}/v1/frames/${app}`, { method: "GET" });
  const hit = await deps.cache?.match(key);
  if (hit) return hit;

  const [config, messages] = await Promise.all([
    loadConfig(env),
    env.DB.prepare("SELECT text, icon FROM messages WHERE expires_at > ?1 ORDER BY id").bind(deps.now).all<Message>(),
  ]);
  const opts = frameOptions(config);
  let body: Frame[];
  if (app === "claude") {
    const view = merge(await loadSnapshots(env, deps.now), deps.now, opts.stale_seconds);
    body = claudeFrames(view, deps.now, opts);
  } else {
    body = quotesFrames();
  }
  const res = json({ frames: withMessages(messages.results, body, opts) }, 200, {
    "cache-control": `max-age=${FRAMES_CACHE_SECONDS}`,
  });
  if (deps.cache) {
    const put = deps.cache.put(key, res.clone());
    if (deps.waitUntil) deps.waitUntil(put);
    else await put;
  }
  return res;
}

async function getConfig(req: Request, env: Env): Promise<Response> {
  if (!(await bearerCaller(req, env))) return unauthorized();
  return json((await loadConfig(env)) ?? DEFAULT_CONFIG);
}

async function putConfig(req: Request, env: Env): Promise<Response> {
  const caller = await bearerCaller(req, env);
  if (!caller) return unauthorized();
  const body = await readBody(req);
  if (body instanceof Response) return body;
  const error = checkConfig(body);
  if (error) return badRequest(error);
  await env.DB.prepare("INSERT INTO config (id, body) VALUES (1, ?1) ON CONFLICT (id) DO UPDATE SET body = excluded.body")
    .bind(JSON.stringify(body))
    .run();
  log("config_put", { caller });
  return json(body);
}

async function postMessage(req: Request, env: Env, deps: Deps): Promise<Response> {
  const caller = await bearerCaller(req, env);
  if (!caller) return unauthorized();
  const body = await readBody(req);
  if (body instanceof Response) return body;
  if (typeof body !== "object" || body === null || Array.isArray(body)) return badRequest("body must be a JSON object");
  const { text, icon, ttl_seconds } = body as Record<string, unknown>;
  if (typeof text !== "string" || text.trim() === "" || text.length > MAX_MESSAGE_CHARS) {
    return badRequest(`text must be 1-${MAX_MESSAGE_CHARS} characters`);
  }
  if (icon !== undefined && (typeof icon !== "string" || !/^[ia]\d{1,8}$/.test(icon))) {
    return badRequest("icon must be an icon code like a76391");
  }
  const ttl = ttl_seconds ?? DEFAULT_MESSAGE_TTL;
  if (typeof ttl !== "number" || !Number.isInteger(ttl) || ttl <= 0 || ttl > MAX_MESSAGE_TTL) {
    return badRequest(`ttl_seconds must be a whole number from 1 to ${MAX_MESSAGE_TTL}`);
  }
  const expiresAt = deps.now + ttl;
  const row = await env.DB.prepare("INSERT INTO messages (text, icon, expires_at) VALUES (?1, ?2, ?3) RETURNING id")
    .bind(text, icon ?? null, expiresAt)
    .first<{ id: number }>();
  log("message_queued", { caller, id: row?.id ?? -1, expires_at: expiresAt });
  return json({ id: row?.id, expires_at: expiresAt }, 201);
}

const ROUTES: [RegExp, Partial<Record<string, Handler>>][] = [
  [/^\/v1\/health$/, { GET: health }],
  [/^\/v1\/ingest$/, { POST: ingest }],
  [new RegExp(`^/v1/frames/(${APPS.join("|")})$`), { GET: frames }],
  [/^\/v1\/config$/, { GET: getConfig, PUT: putConfig }],
  [/^\/v1\/messages$/, { POST: postMessage }],
];

/** Route one request. Tests call this with a fake DB and a fixed time. */
export async function handle(req: Request, env: Env, deps: Deps): Promise<Response> {
  const { pathname } = new URL(req.url);
  for (const [re, methods] of ROUTES) {
    const m = re.exec(pathname);
    if (!m) continue;
    const handler = methods[req.method];
    if (!handler) return new Response("method not allowed", { status: 405, headers: { allow: Object.keys(methods).join(", ") } });
    return handler(req, env, deps, m.slice(1));
  }
  return notFound();
}

/** The Cron Trigger (every 10 minutes): drop expired messages, log which Macs are stale. */
export async function runCron(env: Env, now: number): Promise<{ deleted: number; stale: string[] }> {
  const del = await env.DB.prepare("DELETE FROM messages WHERE expires_at <= ?1").bind(now).run();
  const opts = frameOptions(await loadConfig(env));
  const stale = (await loadSnapshots(env, now)).filter((s) => isStale(s, now, opts.stale_seconds)).map((s) => s.host);
  const deleted = del.meta.changes ?? 0;
  log("cron", { deleted_messages: deleted, stale_hosts: stale.join(",") || "none" });
  return { deleted, stale };
}

const nowSeconds = () => Math.floor(Date.now() / 1000);

export default {
  async fetch(req: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
    try {
      return await handle(req, env, { now: nowSeconds(), cache: caches.default, waitUntil: (p) => ctx.waitUntil(p) });
    } catch (err) {
      log("error", { path: new URL(req.url).pathname, msg: String(err) });
      return new Response("internal error", { status: 500 });
    }
  },
  async scheduled(_controller: ScheduledController, env: Env, ctx: ExecutionContext): Promise<void> {
    await runCron(env, nowSeconds()); // awaited, so a failed clean-up shows as a failed cron run
  },
} satisfies ExportedHandler<Env>;
