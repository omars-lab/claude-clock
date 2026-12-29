"""Stats worked out from the day-by-day history (lametric/history.py). Pure: rows in, numbers out.

`rows` is {date "YYYY-MM-DD": row}. Rows are sparse: a day with no row, or a row without a field,
counts as 0 in a sum. Dates are walked as calendar days, never by subtracting seconds.
"""
from __future__ import annotations

import datetime as dt

from .frames import short_tokens as short

Rows = dict[str, dict]

WINDOW_DAYS = 30
CHART_DAYS = 12


def last_days(today: dt.date, n: int) -> list[str]:
    """The n days ending today, oldest first."""
    return [(today - dt.timedelta(days=i)).isoformat() for i in range(n - 1, -1, -1)]


def value(rows: Rows, day: str, field: str):
    return (rows.get(day) or {}).get(field) or 0


def total(rows: Rows, field: str, today: dt.date, days: int = WINDOW_DAYS):
    return sum(value(rows, d, field) for d in last_days(today, days))


def counted_since(rows: Rows, field: str) -> str | None:
    """The first day the field was counted, or None if never."""
    have = [d for d, r in rows.items() if r.get(field) is not None]
    return min(have) if have else None


def top_day(rows: Rows, field: str = "work_tokens") -> tuple[int | float, str] | None:
    """(value, date) of the best day in the whole history; the earlier day wins a tie."""
    best = None
    for d in sorted(rows):
        v = rows[d].get(field)
        if v is not None and (best is None or v > best[0]):
            best = (v, d)
    return best if best and best[0] > 0 else None


def streak(rows: Rows, today: dt.date, field: str = "work_tokens") -> int:
    """Days in a row with field > 0, ending today; if today has none yet, ending yesterday."""
    day = today if value(rows, today.isoformat(), field) > 0 else today - dt.timedelta(days=1)
    n = 0
    while value(rows, day.isoformat(), field) > 0:
        n += 1
        day -= dt.timedelta(days=1)
    return n


def is_new_record(rows: Rows, today: dt.date, field: str = "work_tokens") -> bool:
    """True when today beats every earlier day. False with no earlier day to beat."""
    t = today.isoformat()
    earlier = [r[field] for d, r in rows.items() if d < t and r.get(field) is not None]
    return bool(earlier) and value(rows, t, field) > max(earlier)


def chart(rows: Rows, today: dt.date, field: str = "work_tokens", days: int = CHART_DAYS) -> list:
    """The field for each of the last `days` days, oldest first, 0 for a day with nothing."""
    return [value(rows, d, field) for d in last_days(today, days)]


def summary(rows: Rows, today: dt.date) -> dict:
    """Every stat, with its window, for `lametric stats show --json`."""
    t = today.isoformat()
    first_window_day = last_days(today, WINDOW_DAYS)[0]

    def window(field):
        since = counted_since(rows, field)
        return {"value": total(rows, field, today), "days": WINDOW_DAYS,
                # counting began inside the window, so the sum covers fewer days
                "counted_since": since if since and since > first_window_day else None,
                "known": since is not None}

    top = top_day(rows)
    return {
        "today": t,
        "work_tokens_30d": window("work_tokens"),
        "est_cost_usd_30d": window("est_cost_usd"),
        "top_day": {"value": top[0], "date": top[1], "since": counted_since(rows, "work_tokens")}
        if top else None,
        "streak_days": streak(rows, today),
        "new_record_today": is_new_record(rows, today),
        "work_tokens_today": value(rows, t, "work_tokens"),
        "chart": {"field": "work_tokens", "days": CHART_DAYS, "values": chart(rows, today)},
        "comments_30d": window("comments_left"),
        "artifacts_30d": window("artifacts_made"),
        "sessions_today": {"value": value(rows, t, "sessions_started"),
                           "known": (rows.get(t) or {}).get("sessions_started") is not None},
        "commits_today": {"value": value(rows, t, "commits"),
                          "known": (rows.get(t) or {}).get("commits") is not None},
    }


def lines(s: dict) -> list[str]:
    """The summary in plain lines, each naming its window."""
    def window(w, what):
        if not w["known"]:
            return f"{what}: not counted yet"
        note = f" (counted since {w['counted_since']})" if w["counted_since"] else ""
        return f"{short(w['value'])} {what}, past {w['days']} days{note}"

    def today_count(c, what):
        return f"{c['value']} {what} today" if c["known"] else f"{what} today: not counted yet"

    out = [window(s["work_tokens_30d"], "work tokens"),
           f"${s['est_cost_usd_30d']['value']:,.0f} estimated cost, past 30 days"
           if s["est_cost_usd_30d"]["known"] else "estimated cost: not counted yet"]
    top = s["top_day"]
    out.append(f"Top day: {short(top['value'])} work tokens on {top['date']} (all days since {top['since']})"
               if top else "Top day: none yet")
    out.append(f"Streak: {s['streak_days']} days in a row with work")
    out.append(f"NEW RECORD today: {short(s['work_tokens_today'])} work tokens" if s["new_record_today"]
               else f"Today so far: {short(s['work_tokens_today'])} work tokens (no record)")
    c = s["chart"]
    out.append(f"Work tokens per day, last {c['days']} days (oldest first): "
               + " ".join(short(v) for v in c["values"]))
    out.append(window(s["comments_30d"], "comments left"))
    out.append(window(s["artifacts_30d"], "artifacts made"))
    out.append(today_count(s["sessions_today"], "sessions started"))
    out.append(today_count(s["commits_today"], "commits"))
    return out
