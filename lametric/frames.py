"""Turn the snapshot and the day-by-day history into the clock's frames, and preview them.

The reel is direction C, the ticker (owner, 2026-12-29): one spelled-out sentence per stat that
scrolls, each naming its time window, each with an icon drawn for it (art/claude-*.txt, made in
the hub preview). Some stats add a second frame: a goal bar (plan used, the next milestone) or a
bar chart (tokens per day). Stats come in random order; the order holds for a 10-minute block so
an unchanged reel is not re-sent every minute.

Frame shapes follow LaMetric's format: {icon, text}; {icon, goalData:{start, current, end, unit}};
{chartData:[...]} (no icon). The clock places the icon and the text itself.
"""
from __future__ import annotations

import datetime as dt
import random
import time

from . import art

STALE_SECONDS = 15 * 60
ORDER_BLOCK_SECONDS = 600  # the shuffle changes once per block (the pusher resends every 10 min)
ARTIFACT_STEP, COMMENT_STEP = 50, 250  # milestones for the "N MORE TO ..." bars

MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")


def short_tokens(n: int) -> str:
    for unit, size in (("B", 1e9), ("M", 1e6), ("K", 1e3)):
        if n >= size:
            return f"{n / size:.1f}{unit}"
    return str(n)


def words(n: int | float) -> str:
    """Rounded words for the ticker: "~40 MILLION", "~2.3 BILLION", "210,000"."""
    if n >= 1e9:
        return f"~{n / 1e9:.1f}".rstrip("0").rstrip(".") + " BILLION"
    if n >= 1e6:
        return f"~{round(n / 1e6)} MILLION"
    return f"{round(n):,}"


def day_name(iso: str, this_year: int | None = None) -> str:
    """ "DEC 2"; with the year when it is not `this_year` ("NOV 17 2025")."""
    d = dt.date.fromisoformat(iso)
    year = f" {d.year}" if this_year is not None and d.year != this_year else ""
    return f"{MONTHS[d.month - 1]} {d.day}{year}"


def plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n:,} {one if n == 1 else (many or one + 'S')}"


def _text(icon: str, text: str) -> dict:
    return {"icon": art.icon_uri(icon), "text": text}


def _goal(icon: str, start, current, end, unit: str = "") -> dict:
    return {"icon": art.icon_uri(icon), "goalData": {"start": start, "current": current, "end": end, "unit": unit}}


def _milestone(total: int, step: int) -> tuple[int, int]:
    """(start, end) of the step-sized stretch the total is in: 141 by 50 is (100, 150)."""
    end = (total // step + 1) * step
    return end - step, end


def snapshot_stats(snap: dict) -> list[list[dict]]:
    """Groups of frames from the snapshot: today, all-time totals, plan used."""
    groups = []
    today = snap.get("today") or {}
    work = today.get("work_tokens") or 0
    if work > 0:
        groups.append([_text("claude-walk", f"{words(work)} TOKENS TODAY")])
    cost = today.get("est_cost_usd") or 0
    if cost >= 1:
        groups.append([_text("claude-walk", f"~${cost:,.0f} OF WORK TODAY AT API PRICES")])

    comments = snap.get("comments") or {}
    if comments.get("mine_today"):
        groups.append([_text("claude-comment", f"{plural(comments['mine_today'], 'COMMENT')} LEFT TODAY")])
    if comments.get("mine_total"):
        n = comments["mine_total"]
        groups.append([_text("claude-fireworks", f"* {plural(n, 'COMMENT')} ALL TIME *")])
        start, end = _milestone(n, COMMENT_STEP)
        groups.append([_text("claude-comment", f"{end - n:,} MORE COMMENTS TO {end:,}"),
                       _goal("claude-comment", start, n, end)])

    arts = snap.get("artifacts") or {}
    if arts.get("today"):
        groups.append([_text("claude-page", f"{plural(arts['today'], 'ARTIFACT')} MADE TODAY")])
    if arts.get("total"):
        n = arts["total"]
        groups.append([_text("claude-fireworks", f"* {plural(n, 'ARTIFACT')} ALL TIME *")])
        start, end = _milestone(n, ARTIFACT_STEP)
        groups.append([_text("claude-page", f"{end - n:,} MORE ARTIFACTS TO {end:,}"),
                       _goal("claude-page", start, n, end)])

    # Plan used shows always, as a sentence and a bar (owner, 2026-12-28: what share of the plan
    # is used, not only near the end).
    for key, label in (("seven_day", "7-DAY PLAN"), ("five_hour", "5-HOUR WINDOW")):
        w = snap.get(key)
        if w and w.get("pct") is not None:
            pct = round(w["pct"])
            groups.append([_text("claude-plan-calendar", f"{pct}% OF THE {label} USED"),
                           _goal("claude-plan-calendar", 0, pct, 100, "%")])
    return groups


def history_stats(s: dict) -> list[list[dict]]:
    """Groups of frames from `stats.summary`: 30-day totals, top day, streak, chart, today's counts.
    A stat never counted is left out; it never shows as 0."""
    groups = []

    def window(w):
        return f"SINCE {day_name(w['counted_since'])}" if w.get("counted_since") else f"IN THE PAST {w['days']} DAYS"

    w = s.get("work_tokens_30d") or {}
    if w.get("known") and w["value"] > 0:
        groups.append([_text("claude-walk", f"{words(w['value'])} TOKENS {window(w)}")])
    w = s.get("est_cost_usd_30d") or {}
    if w.get("known") and w["value"] >= 1:
        groups.append([_text("claude-walk", f"~${w['value']:,.0f} OF WORK {window(w)} AT API PRICES")])

    chart = s.get("chart") or {}
    values = chart.get("values") or []
    if any(values):
        groups.append([_text("claude-walk", f"WORK TOKENS PER DAY, PAST {chart['days']} DAYS"),
                       {"chartData": [int(v) for v in values]}])

    if s.get("new_record_today"):
        groups.append([_text("claude-fireworks",
                             f"* NEW RECORD: {short_tokens(s['work_tokens_today'])} TOKENS TODAY *")])
    elif s.get("top_day"):
        # The top day is over the whole history, so the sentence says "EVER".
        top, year = s["top_day"], dt.date.fromisoformat(s["today"]).year
        groups.append([_text("claude-trophy",
                             f"TOP DAY EVER: {short_tokens(top['value'])} TOKENS ON {day_name(top['date'], year)}")])

    if (s.get("streak_days") or 0) >= 2:
        groups.append([_text("claude-flame", f"* {s['streak_days']} DAYS IN A ROW WITH CLAUDE *")])

    for key, icon, what in (("comments_30d", "claude-comment", "COMMENT"),
                            ("artifacts_30d", "claude-page", "ARTIFACT")):
        w = s.get(key) or {}
        if w.get("known") and w["value"] > 0:
            groups.append([_text(icon, f"{plural(w['value'], what)} {window(w)}")])

    for key, text in (("sessions_today", lambda n: f"{plural(n, 'CLAUDE SESSION')} STARTED TODAY"),
                      ("commits_today", lambda n: f"{plural(n, 'COMMIT')} TODAY")):
        c = s.get(key) or {}
        if c.get("known") and c["value"] > 0:
            groups.append([_text("claude-walk", text(c["value"]))])
    return groups


def build(snap: dict | None, now: float | None = None, summary: dict | None = None) -> list[dict]:
    """The reel: every stat's group of frames, groups in an order that holds for a 10-minute
    block. A snapshot older than STALE_SECONDS adds nothing (its numbers are not current), but
    the history's stats, which name their own days, still show."""
    now = now if now is not None else time.time()
    groups = []
    if snap and now - snap.get("ts", 0) <= STALE_SECONDS:
        groups += snapshot_stats(snap)
    if summary:
        groups += history_stats(summary)
    random.Random(int(now // ORDER_BLOCK_SECONDS)).shuffle(groups)
    frames = [f for g in groups for f in g]
    # Nothing counted yet: say so, never an old number or a status word.
    return frames or [_text("claude-walk", "NO STATS YET")]


def preview(frames: list[dict]) -> str:
    """One line per frame: what the clock would show, in order, with icons by name."""
    lines = []
    for i, f in enumerate(frames, 1):
        if "chartData" in f:
            top = max(f["chartData"]) or 1
            lines.append(f"{i}. (chart) " + "".join(" ▁▂▃▄▅▆▇█"[round(8 * v / top)] for v in f["chartData"]))
            continue
        if "goalData" in f:
            g = f["goalData"]
            filled = round(20 * (g["current"] - g["start"]) / max(1, g["end"] - g["start"]))
            body = "[" + "#" * filled + "." * (20 - filled) + f"] {g['current']}{g['unit']}"
        else:
            body = f["text"]
        lines.append(f"{i}. ({art.icon_name(f['icon']) or f['icon']}) {body}")
    return "\n".join(lines)
