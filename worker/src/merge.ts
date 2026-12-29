// Check each Mac's snapshot, and merge the latest snapshot of every Mac into one view
// (design section 5.3). Pure functions: no bindings, no clock. Times are Unix seconds.

export const STATES = ["idle", "working", "waiting", "done"] as const;
export type State = (typeof STATES)[number];

export const STALE_SECONDS = 15 * 60; // a Mac silent this long is stale (design 5.3)
export const MAX_CLOCK_SKEW_SECONDS = 5 * 60; // a snapshot dated further ahead is refused

export interface LimitWindow {
  pct: number;
  resets_at: number | null;
}

export interface Today {
  tokens: number;
  /** Tokens without cache reads: the number the clock shows. An older Mac leaves it out. */
  work_tokens?: number;
  est_cost_usd: number;
}

export interface Sessions {
  active: number;
  waiting: number;
}

/** The owner's comments on local hub pages (lametric/activity.py). */
export interface Comments {
  mine_today: number;
  mine_total: number;
  open: number;
}

/** The owner's claude.ai artifacts (lametric/activity.py). */
export interface Artifacts {
  total: number;
  today: number;
}

/** All a Mac ever sends (design 5.3), as built by lametric/snapshot.py. */
export interface Snapshot {
  host: string;
  ts: number;
  five_hour?: LimitWindow;
  seven_day?: LimitWindow;
  today?: Today;
  hourly_tokens?: number[];
  sessions: Sessions;
  state: State;
  comments?: Comments;
  artifacts?: Artifacts;
}

/** The merged view of every Mac; frames.ts turns it into frames. */
export interface View {
  ts: number; // the newest snapshot's time; frames shows "idle" once this is stale
  five_hour?: LimitWindow;
  seven_day?: LimitWindow;
  today?: Today;
  sessions: Sessions;
  state: State;
  comments?: Comments;
  artifacts?: Artifacts;
  stale_hosts: string[];
}

const HOST_RE = /^[A-Za-z0-9._-]{1,64}$/;

function isObject(v: unknown): v is Record<string, unknown> {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

function isCount(v: unknown): v is number {
  return typeof v === "number" && Number.isInteger(v) && v >= 0;
}

function isAmount(v: unknown): v is number {
  return typeof v === "number" && Number.isFinite(v) && v >= 0;
}

function parseWindow(v: unknown, name: string): LimitWindow | string {
  if (!isObject(v)) return `${name} must be an object`;
  if (!isAmount(v.pct)) return `${name}.pct must be a number >= 0`;
  const r = v.resets_at;
  if (r !== null && r !== undefined && !isAmount(r)) return `${name}.resets_at must be a number or null`;
  return { pct: v.pct, resets_at: typeof r === "number" ? r : null };
}

/** An object of the named counts, and only those. Returns it, or a string naming the problem. */
function parseCounts<K extends string>(v: unknown, name: string, keys: readonly K[]): Record<K, number> | string {
  if (!isObject(v)) return `${name} must be {${keys.join(", ")}}`;
  const out = {} as Record<K, number>;
  for (const k of keys) {
    const n = v[k];
    if (!isCount(n)) return `${name}.${k} must be a count`;
    out[k] = n;
  }
  return out;
}

/**
 * Check a snapshot from POST /v1/ingest and keep only the known fields.
 * Returns the snapshot, or a string naming the first problem.
 */
export function parseSnapshot(body: unknown, now: number): Snapshot | string {
  if (!isObject(body)) return "body must be a JSON object";
  const { host, ts, state, sessions } = body;
  if (typeof host !== "string" || !HOST_RE.test(host)) return "host must be 1-64 letters, digits, '.', '_' or '-'";
  if (!isCount(ts)) return "ts must be Unix seconds";
  if (ts > now + MAX_CLOCK_SKEW_SECONDS) return "ts is in the future";
  if (typeof state !== "string" || !(STATES as readonly string[]).includes(state)) {
    return `state must be one of ${STATES.join(", ")}`;
  }
  if (!isObject(sessions) || !isCount(sessions.active) || !isCount(sessions.waiting)) {
    return "sessions must be {active, waiting} counts";
  }
  const snap: Snapshot = {
    host,
    ts,
    state: state as State,
    sessions: { active: sessions.active, waiting: sessions.waiting },
  };
  for (const name of ["five_hour", "seven_day"] as const) {
    if (body[name] === undefined) continue;
    const w = parseWindow(body[name], name);
    if (typeof w === "string") return w;
    snap[name] = w;
  }
  if (body.today !== undefined) {
    const t = body.today;
    if (!isObject(t) || !isCount(t.tokens) || !isAmount(t.est_cost_usd)) {
      return "today must be {tokens, est_cost_usd}";
    }
    snap.today = { tokens: t.tokens, est_cost_usd: t.est_cost_usd };
    if (t.work_tokens !== undefined) {
      if (!isCount(t.work_tokens)) return "today.work_tokens must be a count";
      snap.today.work_tokens = t.work_tokens;
    }
  }
  if (body.comments !== undefined) {
    const c = parseCounts(body.comments, "comments", ["mine_today", "mine_total", "open"] as const);
    if (typeof c === "string") return c;
    snap.comments = c;
  }
  if (body.artifacts !== undefined) {
    const a = parseCounts(body.artifacts, "artifacts", ["total", "today"] as const);
    if (typeof a === "string") return a;
    snap.artifacts = a;
  }
  if (body.hourly_tokens !== undefined) {
    const h = body.hourly_tokens;
    if (!Array.isArray(h) || h.length > 48 || !h.every(isCount)) return "hourly_tokens must be up to 48 counts";
    snap.hourly_tokens = h;
  }
  return snap;
}

export function isStale(snap: Snapshot, now: number, staleSeconds = STALE_SECONDS): boolean {
  return now - snap.ts > staleSeconds;
}

// When Macs disagree, the state that needs the owner most wins.
const STATE_RANK: Record<State, number> = { idle: 0, done: 1, working: 2, waiting: 3 };

/**
 * Merge the latest snapshot of every Mac (design 5.3). Returns null when no Mac has reported.
 *
 * - Limit windows belong to the account: each comes from the NEWEST snapshot that has it, from
 *   any Mac, stale or not, and is dropped once its resets_at has passed. There is no fallback to
 *   an older snapshot. (A max would let a stale 90% beat a fresh 5% after a reset.) This is
 *   lametric/snapshot.py's merge_windows.
 * - Tokens, work tokens and cost add up across Macs; sessions and waiting add up across Macs.
 *   Work tokens are the sum over the Macs that sent them, and are left out when none did, so
 *   frames.ts falls back to tokens.
 * - Comments and artifacts belong to the owner, not the Mac (two Macs may see the same repos),
 *   so each comes from the NEWEST fresh snapshot that has it. They never add up.
 * - A Mac silent for more than staleSeconds is stale. Its sessions, state, today, comments and
 *   artifacts count no longer, so old numbers never show as current. Only its limit windows can
 *   still be used, and only while they are the newest and their reset time has not passed.
 * - The view's ts is the newest snapshot's, so when every Mac is stale the clock shows "idle".
 */
export function merge(snaps: Snapshot[], now: number, staleSeconds = STALE_SECONDS): View | null {
  if (snaps.length === 0) return null;
  const view: View = {
    ts: Math.max(...snaps.map((s) => s.ts)),
    sessions: { active: 0, waiting: 0 },
    state: "idle",
    stale_hosts: [],
  };
  for (const name of ["five_hour", "seven_day"] as const) {
    let newest: Snapshot | undefined;
    for (const s of snaps) if (s[name] && (!newest || s.ts > newest.ts)) newest = s;
    const w = newest?.[name];
    if (!w) continue;
    if (w.resets_at && w.resets_at <= now) continue;
    view[name] = w;
  }
  let tokens = 0;
  let workTokens = 0;
  let haveWorkTokens = false;
  let cost = 0;
  let haveToday = false;
  const newestFresh: { comments?: Snapshot; artifacts?: Snapshot } = {};
  for (const s of snaps) {
    if (isStale(s, now, staleSeconds)) {
      view.stale_hosts.push(s.host);
      continue;
    }
    view.sessions.active += s.sessions.active;
    view.sessions.waiting += s.sessions.waiting;
    if (STATE_RANK[s.state] > STATE_RANK[view.state]) view.state = s.state;
    if (s.today) {
      haveToday = true;
      tokens += s.today.tokens;
      cost += s.today.est_cost_usd;
      if (s.today.work_tokens !== undefined) {
        haveWorkTokens = true;
        workTokens += s.today.work_tokens;
      }
    }
    for (const name of ["comments", "artifacts"] as const) {
      const prev = newestFresh[name];
      if (s[name] && (!prev || s.ts > prev.ts)) newestFresh[name] = s;
    }
  }
  if (view.sessions.waiting > 0) view.state = "waiting";
  if (haveToday) {
    view.today = { tokens, est_cost_usd: Math.round(cost * 100) / 100 };
    if (haveWorkTokens) view.today.work_tokens = workTokens;
  }
  const comments = newestFresh.comments?.comments;
  if (comments) view.comments = comments;
  const artifacts = newestFresh.artifacts?.artifacts;
  if (artifacts) view.artifacts = artifacts;
  view.stale_hosts.sort();
  return view;
}
