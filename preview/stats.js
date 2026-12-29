// Every stat the highlight reel could show, its time window, where its number comes from, and
// the frames each direction makes of it. The page's stat list is drawn from this table.
//
// Data status:
//   "snapshot"  a field `lametric snapshot` has today
//   "one-off"   counted once by hand with `ccusage daily --json --offline` (sample values here),
//               but the snapshot does not carry it yet, so the clock cannot show it until it does
//   "needs"     needs new counting; shown as "??", never as a made-up number

// Sample numbers, made up for the preview (never real usage: the repo is written as if public).
// They have the shape of `uv run lametric snapshot` (stat fields only).
window.SNAPSHOT = {
  seven_day: { pct: 55.0 },
  today: { tokens: 600000000, work_tokens: 40000000, est_cost_usd: 210.0 },
  comments: { mine_today: 20, mine_total: 1040, open: 120 },
  artifacts: { total: 120, today: 2 },
  sessions: { active: 6, waiting: 2 },
};

// Sample work tokens per day (input + output + cache writes, as the snapshot counts them),
// made up with the rough shape of a busy month. Real ones come from `lametric stats`.
window.DAILY_WORK_TOKENS = [
  ["2026-01-01", 30000000], ["2026-01-02", 34037411], ["2026-01-03", 41074822],
  ["2026-01-04", 52112233], ["2026-01-05", 38149644], ["2026-01-06", 22187055],
  ["2026-01-07", 25224466], ["2026-01-08", 33261877], ["2026-01-09", 29299288],
  ["2026-01-10", 27336699], ["2026-01-11", 35374110], ["2026-01-12", 31411521],
  ["2026-01-13", 20448932], ["2026-01-14", 18486343], ["2026-01-15", 9523754],
  ["2026-01-16", 12561165], ["2026-01-17", 15598576], ["2026-01-18", 8635987],
  ["2026-01-19", 17673398], ["2026-01-20", 19710809], ["2026-01-21", 21748220],
  ["2026-01-22", 13785631], ["2026-01-23", 44823042], ["2026-01-24", 61860453],
  ["2026-01-25", 70897864], ["2026-01-26", 47035275], ["2026-01-27", 33072686],
  ["2026-01-28", 18110097], ["2026-01-29", 36147508], ["2026-01-30", 40184919],
];

(function () {
  const S = window.SNAPSHOT;
  const days = window.DAILY_WORK_TOKENS;

  // Same rule as lametric/frames.py _short_tokens: one decimal and a unit.
  function short(n) {
    for (const [u, size] of [["B", 1e9], ["M", 1e6], ["K", 1e3]]) {
      if (n >= size) return (n / size).toFixed(1) + u;
    }
    return String(n);
  }
  // Rounded words for the ticker: "~40 MILLION", "~1.5 BILLION".
  function words(n) {
    if (n >= 1e9) return "~" + +(n / 1e9).toFixed(1) + " BILLION";
    if (n >= 1e6) return "~" + Math.round(n / 1e6) + " MILLION";
    return String(n);
  }
  const comma = (n) => n.toLocaleString("en-US");
  const MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];
  const dayName = (iso) => MONTHS[+iso.slice(5, 7) - 1] + " " + +iso.slice(8, 10);

  const tokens30 = days.reduce((a, d) => a + d[1], 0);
  const best = days.reduce((a, d) => (d[1] > a[1] ? d : a));
  const last12 = days.slice(-12).map((d) => d[1]);
  // Every one of the 30 days counted has work, so the streak is at least 30; the count went
  // back only 30 days, so the true length is not known yet.
  const streak = days.every((d) => d[1] > 0) ? days.length + "+" : null;

  // The next round number above a total, and the one before it, for a progress bar.
  function milestone(total, step) {
    const end = Math.ceil((total + 1) / step) * step;
    return { start: end - step, end, left: end - total };
  }
  const pct5 = S.five_hour ? Math.round(S.five_hour.pct) : 0;
  const artM = milestone(S.artifacts.total, 50);
  const cmtM = milestone(S.comments.mine_total, 250);

  const T = (icon, text, hold) => ({ icon, text, hold });
  const goal = (icon, start, current, end, unit) => ({ icon, goal: { start, current, end, unit } });

  window.STATS = [
    {
      id: "tokens_today", name: "Work tokens", window: "Today", status: "snapshot",
      source: "today.work_tokens", value: short(S.today.work_tokens),
      cards: {
        A: [T("claude-walk", short(S.today.work_tokens)), T("claude-walk", "TODAY")],
        B: [T("claude-walk", "TODAY", 1800), T("claude-walk", short(S.today.work_tokens) + " TOKENS")],
        C: [T("claude-walk", words(S.today.work_tokens) + " TOKENS TODAY")],
      },
    },
    {
      id: "cost_today", name: "Work at API prices (estimate)", window: "Today", status: "snapshot",
      source: "today.est_cost_usd", value: "$" + Math.round(S.today.est_cost_usd),
      cards: {
        A: [T("claude-walk", "$" + Math.round(S.today.est_cost_usd)), T("claude-walk", "TODAY")],
        B: [T("claude-walk", "TODAY", 1800), T("claude-walk", "$" + Math.round(S.today.est_cost_usd) + " OF WORK AT API PRICES")],
        C: [T("claude-walk", "~$" + Math.round(S.today.est_cost_usd) + " OF WORK TODAY AT API PRICES")],
      },
    },
    {
      id: "comments_today", name: "Comments left on hub pages", window: "Today", status: "snapshot",
      source: "comments.mine_today", value: String(S.comments.mine_today),
      cards: {
        A: [T("claude-comment", String(S.comments.mine_today)), T("claude-comment", "TODAY")],
        B: [T("claude-comment", "TODAY", 1800), T("claude-comment", S.comments.mine_today + " COMMENTS")],
        C: [T("claude-comment", S.comments.mine_today + " COMMENTS LEFT TODAY")],
      },
    },
    {
      id: "comments_total", name: "Comments left on hub pages", window: "All time", status: "snapshot",
      source: "comments.mine_total", value: comma(S.comments.mine_total), milestone: "past 1,000",
      cards: {
        A: [T("claude-comment", String(S.comments.mine_total)), T("claude-comment", "TOTAL")],
        B: [T("claude-fireworks", "1000+", 2400), T("claude-comment", S.comments.mine_total + " COMMENTS ALL TIME")],
        C: [T("claude-fireworks", "* " + comma(S.comments.mine_total) + " COMMENTS ALL TIME *")],
      },
    },
    {
      id: "artifacts_total", name: "Artifacts made", window: "All time", status: "snapshot",
      source: "artifacts.total", value: String(S.artifacts.total), milestone: "past 100",
      cards: {
        A: [T("claude-page", String(S.artifacts.total)), T("claude-page", "TOTAL")],
        B: [T("claude-fireworks", "100+", 2400), T("claude-page", S.artifacts.total + " ARTIFACTS ALL TIME")],
        C: [T("claude-fireworks", "* " + S.artifacts.total + " ARTIFACTS ALL TIME *")],
      },
    },
    {
      id: "artifacts_today", name: "Artifacts made", window: "Today", status: "snapshot",
      source: "artifacts.today", value: String(S.artifacts.today),
      show: S.artifacts.today > 0, hiddenWhy: "hidden while it is 0",
      cards: {
        A: [T("claude-page", String(S.artifacts.today)), T("claude-page", "TODAY")],
        B: [T("claude-page", "TODAY", 1800), T("claude-page", S.artifacts.today + " ARTIFACTS")],
        C: [T("claude-page", S.artifacts.today + " ARTIFACTS MADE TODAY")],
      },
    },
    {
      id: "plan_7d", name: "Plan used (bar)", window: "This 7-day window", status: "snapshot",
      source: "seven_day.pct", value: Math.round(S.seven_day.pct) + "%",
      cards: {
        A: [T("claude-plan-calendar", "7D PLAN", 2200), goal("claude-plan-calendar", 0, Math.round(S.seven_day.pct), 100, "%")],
        B: [T("claude-plan-calendar", "7-DAY", 1800), goal("claude-plan-calendar", 0, Math.round(S.seven_day.pct), 100, "%")],
        C: [T("claude-plan-calendar", Math.round(S.seven_day.pct) + "% OF THE 7-DAY PLAN USED"),
            goal("claude-plan-calendar", 0, Math.round(S.seven_day.pct), 100, "%")],
      },
    },
    {
      id: "plan_5h", name: "Plan used (bar)", window: "This 5-hour window", status: "snapshot",
      source: "five_hour.pct", value: S.five_hour ? pct5 + "%" : "absent today",
      show: !!S.five_hour, hiddenWhy: "the snapshot has no five_hour today; shows when it does",
      cards: {
        A: [T("claude-plan-calendar", "5H PLAN", 2200), goal("claude-plan-calendar", 0, pct5, 100, "%")],
        B: [T("claude-plan-calendar", "5-HOUR", 1800), goal("claude-plan-calendar", 0, pct5, 100, "%")],
        C: [T("claude-plan-calendar", pct5 + "% OF THE 5-HOUR WINDOW USED"), goal("claude-plan-calendar", 0, pct5, 100, "%")],
      },
    },
    {
      id: "tokens_30d", name: "Work tokens", window: "Past 30 days", status: "one-off",
      source: "sum of ccusage daily since 30 days ago", value: short(tokens30),
      cards: {
        A: [T("claude-walk", short(tokens30)), T("claude-walk", "30 DAYS")],
        B: [T("claude-walk", "30 DAYS", 1800), T("claude-walk", short(tokens30) + " TOKENS")],
        C: [T("claude-walk", words(tokens30) + " TOKENS IN THE PAST 30 DAYS")],
      },
    },
    {
      id: "tokens_chart", name: "Work tokens per day (bar chart)", window: "Past 12 days", status: "one-off",
      source: "ccusage daily, one bar a day", value: "12 bars",
      cards: {
        A: [T("claude-walk", "12 DAYS", 2000), { chart: last12 }],
        B: [T("claude-walk", "TOKENS PER DAY", 2000), { chart: last12 }],
        C: [T("claude-walk", "WORK TOKENS PER DAY, PAST 12 DAYS"), { chart: last12 }],
      },
    },
    {
      id: "top_day", name: "Top day for work tokens", window: "Past 30 days", status: "one-off",
      source: "the largest ccusage day; NEW RECORD with fireworks when today beats it",
      value: short(best[1]) + " on " + dayName(best[0]),
      cards: {
        A: [T("claude-trophy", short(best[1])), T("claude-trophy", "TOP DAY")],
        B: [T("claude-trophy", "TOP DAY", 2000), T("claude-trophy", short(best[1]) + " TOKENS ON " + dayName(best[0]))],
        C: [T("claude-trophy", "TOP DAY IN THE PAST 30 DAYS: " + short(best[1]) + " TOKENS ON " + dayName(best[0]))],
      },
    },
    {
      id: "new_record", name: "New record day for work tokens", window: "Today against every day before",
      status: "needs", source: "the snapshot needs the top day so far; this frame plays only when today beats it",
      value: "??",
      cards: {
        A: [T("claude-trophy", "??"), T("claude-trophy", "RECORD")],
        B: [T("claude-fireworks", "NEW RECORD", 2400), T("claude-trophy", "?? TOKENS IN ONE DAY")],
        C: [T("claude-fireworks", "* NEW RECORD: ?? TOKENS IN ONE DAY *")],
      },
    },
    {
      id: "streak", name: "Days in a row with work", window: "Ending today", status: "one-off",
      source: "consecutive ccusage days with tokens; the count went back only 30 days",
      value: streak + " days",
      cards: {
        A: [T("claude-flame", streak), T("claude-flame", "STREAK")],
        B: [T("claude-flame", "STREAK", 2000), T("claude-flame", streak + " DAYS IN A ROW")],
        C: [T("claude-flame", "* " + streak + " DAYS IN A ROW WITH CLAUDE *")],
      },
    },
    {
      id: "artifacts_next", name: "Progress to the next artifact milestone (bar)", window: "All time",
      status: "snapshot", source: "artifacts.total, bar from " + artM.start + " to " + artM.end,
      value: S.artifacts.total + " of " + artM.end, suggestion: true,
      cards: {
        A: [T("claude-page", "TO " + artM.end, 2200), goal("claude-page", artM.start, S.artifacts.total, artM.end, "")],
        B: [T("claude-page", artM.left + " TO GO", 2000), goal("claude-page", artM.start, S.artifacts.total, artM.end, "")],
        C: [T("claude-page", artM.left + " MORE ARTIFACTS TO " + artM.end),
            goal("claude-page", artM.start, S.artifacts.total, artM.end, "")],
      },
    },
    {
      id: "comments_next", name: "Progress to the next comment milestone (bar)", window: "All time",
      status: "snapshot", source: "comments.mine_total, bar from " + comma(cmtM.start) + " to " + comma(cmtM.end),
      value: comma(S.comments.mine_total) + " of " + comma(cmtM.end), suggestion: true,
      cards: {
        A: [T("claude-comment", "TO " + cmtM.end, 2200), goal("claude-comment", cmtM.start, S.comments.mine_total, cmtM.end, "")],
        B: [T("claude-comment", cmtM.left + " TO GO", 2000), goal("claude-comment", cmtM.start, S.comments.mine_total, cmtM.end, "")],
        C: [T("claude-comment", cmtM.left + " MORE COMMENTS TO " + comma(cmtM.end)),
            goal("claude-comment", cmtM.start, S.comments.mine_total, cmtM.end, "")],
      },
    },
    {
      id: "comments_30d", name: "Comments left on hub pages", window: "Past 30 days", status: "needs",
      source: "count the comment scan's rows by date (it already reads each row's time)", value: "??",
      cards: {
        A: [T("claude-comment", "??"), T("claude-comment", "30 DAYS")],
        B: [T("claude-comment", "30 DAYS", 1800), T("claude-comment", "?? COMMENTS")],
        C: [T("claude-fireworks", "* ?? COMMENTS IN THE PAST 30 DAYS *")],
      },
    },
    {
      id: "artifacts_30d", name: "Artifacts made", window: "Past 30 days", status: "needs",
      source: "keep the date of each artifact the hook notes; the saved total has no dates", value: "??",
      cards: {
        A: [T("claude-page", "??"), T("claude-page", "30 DAYS")],
        B: [T("claude-page", "30 DAYS", 1800), T("claude-page", "?? ARTIFACTS")],
        C: [T("claude-page", "?? ARTIFACTS IN THE PAST 30 DAYS")],
      },
    },
    {
      id: "comments_top_day", name: "Top day for comments", window: "All time", status: "needs",
      source: "group the comment scan's rows by day and keep the largest", value: "??",
      cards: {
        A: [T("claude-trophy", "??"), T("claude-trophy", "TOP DAY")],
        B: [T("claude-fireworks", "RECORD", 2400), T("claude-comment", "?? COMMENTS IN ONE DAY")],
        C: [T("claude-trophy", "TOP DAY FOR COMMENTS: ??")],
      },
    },
    {
      id: "sessions_today", name: "Sessions started", window: "Today", status: "needs",
      source: "count session-start hook events by day (the snapshot keeps only live sessions)", value: "??",
      cards: {
        A: [T("claude-walk", "??"), T("claude-walk", "TODAY")],
        B: [T("claude-walk", "TODAY", 1800), T("claude-walk", "?? SESSIONS")],
        C: [T("claude-walk", "?? CLAUDE SESSIONS STARTED TODAY")],
      },
    },
    {
      id: "commits_today", name: "Commits made", window: "Today", status: "needs",
      source: "git log --since today over the workspace repos", value: "??",
      cards: {
        A: [T("claude-walk", "??"), T("claude-walk", "TODAY")],
        B: [T("claude-walk", "TODAY", 1800), T("claude-walk", "?? COMMITS")],
        C: [T("claude-walk", "?? COMMITS TODAY")],
      },
    },
  ];

  // Fields the snapshot has that the reel leaves out on purpose (CLAUDE.md, "Mental model").
  window.LEFT_OUT = [
    { field: "comments.open", value: S.comments.open, why: "open threads are a to-do, and the clock never asks for action" },
    { field: "sessions.active, sessions.waiting, state", value: S.sessions.active + " / " + S.sessions.waiting,
      why: "session status, not work done" },
    { field: "today.tokens", value: short(S.today.tokens),
      why: "includes cache re-reads, which are most of it and say little about work done; work tokens are shown instead" },
  ];
})();
