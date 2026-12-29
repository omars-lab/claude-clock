// Turn the merged view into LaMetric indicator-app frames (design section 5.4).
// Mirrors lametric/frames.py: same frames, same texts, same order. Change both together.
//
// Every frame is a simple {icon, text} frame. (LaMetric also has goal frames; the clock no
// longer uses one.)

import { STALE_SECONDS, type State, type View } from "./merge.ts";

export const WARN_AT = 80; // percent; the warning icon from here up

export type IconName = State | "warning";

// a76391 is the community "Claude" mascot in the LaMetric gallery (design 5.5), the same as
// lametric/frames.py. Our own animations replace these once Phase 0 shows how custom art
// reaches the clock.
export const ICONS: Record<IconName, string> = {
  idle: "a76391",
  working: "a76391",
  waiting: "a76391",
  done: "a76391",
  warning: "a76391", // TODO: pick a warning icon in Phase 0 (same TODO as frames.py)
};

export interface Frame {
  icon: string;
  text: string;
}

export interface FrameOptions {
  today_as?: "tokens" | "usd"; // design open question 7
  warn_at?: number;
  stale_seconds?: number;
  icons?: Partial<Record<IconName, string>>;
}

/**
 * Format x with `digits` decimals the way Python's f"{x:.Nf}" and round() do: an exact tie
 * goes to the even digit (Python gives "1.2" for 1.25 and 42 for round(42.5); JavaScript's
 * toFixed and Math.round go up). Only for x >= 0, which is all the clock shows.
 */
export function pyFixed(x: number, digits: number): string {
  const up = x.toFixed(digits); // nearest; ties go up
  const exact = x.toFixed(Math.min(100, digits + 30));
  const tail = exact.slice(exact.length - 30);
  const isTie = tail === "5" + "0".repeat(29);
  if (!isTie) return up;
  const lastDigit = Number(up.replace(".", "").slice(-1));
  if (lastDigit % 2 === 0) return up;
  return (Number(up) - 10 ** -digits).toFixed(digits);
}

export function pyRound(x: number): number {
  return Number(pyFixed(x, 0));
}

export function shortTokens(n: number): string {
  for (const [unit, size] of [["B", 1e9], ["M", 1e6], ["K", 1e3]] as const) {
    if (n >= size) return `${pyFixed(n / size, 1)}${unit}`;
  }
  return String(n);
}

/**
 * Frames for the Claude app, usage first: what was done today, then hub comments and
 * artifacts. Never session status. A limit window shows only once its rounded percent
 * reaches warn_at. With nothing to show, the state is the only frame. A missing or stale view
 * gives one "idle" frame.
 */
export function claudeFrames(view: View | null, now: number, opts: FrameOptions = {}): Frame[] {
  const icons = { ...ICONS, ...opts.icons };
  const warnAt = opts.warn_at ?? WARN_AT;
  const staleSeconds = opts.stale_seconds ?? STALE_SECONDS;
  if (!view || now - view.ts > staleSeconds) {
    return [{ icon: icons.idle, text: "idle" }]; // never show old numbers as current
  }
  const state = view.state;
  const icon = icons[state];
  const frames: Frame[] = [];
  // No session status: the clock is a highlight reel of work done (CLAUDE.md, "Mental model").
  const today = view.today;
  if (today) {
    // The one fallback: an older Mac sends no work_tokens, so its total tokens show instead.
    const text = opts.today_as === "usd" ? `$${pyFixed(today.est_cost_usd, 0)}` : shortTokens(today.work_tokens ?? today.tokens);
    frames.push({ icon, text });
  }
  if (view.comments) frames.push({ icon, text: `${view.comments.mine_today} cmt` });
  if (view.artifacts) frames.push({ icon, text: `${view.artifacts.total} art` });
  for (const [name, label] of [["five_hour", "5h"], ["seven_day", "7d"]] as const) {
    const w = view[name];
    if (!w) continue;
    const pct = pyRound(w.pct);
    if (pct >= warnAt) frames.push({ icon: icons.warning, text: `${label} ${pct}%` });
  }
  if (frames.length === 0) frames.push({ icon, text: state });
  return frames;
}

/** Frames for the quotes app. */
export function quotesFrames(): Frame[] {
  // TODO: pick the day's quote from a `quotes` table (design section 8). Out of scope for the
  // Worker skeleton, so the app gets one fixed frame until then.
  return [{ icon: ICONS.idle, text: "quotes soon" }];
}

export interface Message {
  text: string;
  icon: string | null;
}

/** One-off messages go first, in the order they were queued (design 6.4). */
export function withMessages(messages: Message[], frames: Frame[], opts: FrameOptions = {}): Frame[] {
  const fallback = opts.icons?.idle ?? ICONS.idle;
  return [...messages.map((m) => ({ icon: m.icon ?? fallback, text: m.text })), ...frames];
}
