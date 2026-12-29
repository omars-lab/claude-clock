#!/usr/bin/env node
// Draws the clock playing a short highlight reel as one animated SVG, for the README and a
// project card: the clock's body, the 37 x 8 square pixels, each icon's frames and the
// scrolling text. Sample numbers only (the repo never holds real usage).
//
// The icons (preview/art.js) and the font (preview/font.js) are the hub preview's own files, so
// the drawing and the preview cannot drift. Timing follows preview/reel.js. The text uses
// FONT_TALL, one pixel taller than the clock's own font (the owner asked for it).
//
// The SVG has no script and no outside font, so it plays inside an <img> tag. Its first frame
// works as a still, and `prefers-reduced-motion: reduce` stops it there.
//
//   node scripts/clock-svg.mjs [--out docs/media/clock.svg] [--check]
//
// --check: build in memory and fail if the file on disk differs (the file is generated).
// Logs ev= lines to stderr. Plain JavaScript that runs on Node 18.
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const log = (ev, kv = {}) =>
  process.stderr.write(`${new Date().toISOString()} pid=${process.pid} ev=${ev}` +
    Object.entries(kv).map(([k, v]) => ` ${k}=${typeof v === "string" && /\s/.test(v) ? JSON.stringify(v) : v}`).join("") + "\n");

// ---- the clock, as preview/reel.js draws it -------------------------------------------------
const W = 37, H = 8, ICON = 8, GAP = 1;
const TEXT_Y = 1;      // 6-row text on rows 1-6 (FONT_TALL, the owner's call: one pixel taller than the clock)
const GOAL_TEXT_Y = 0; // a goal value on rows 0-5, one blank row, the bar on row 7
const SCROLL_PPS = 24, HOLD_MS = 4000, CHART_DRAW_MS = 1000, SLIDE_MS = 320;
const WHITE = "#e2eaff", DIM_WHITE = "#515462";

// ---- the reel: sample numbers, in frames.py's words -----------------------------------------
const REEL = [
  { icon: "claude-walk", text: "CLAUDE", hold: 3000 },
  { icon: "claude-walk", text: "~40 MILLION TOKENS TODAY" },
  { icon: "claude-fireworks", text: "* 1,000 COMMENTS ALL TIME *" },
  { icon: "claude-plan-calendar", text: "55% OF THE 7-DAY PLAN USED" },
  { icon: "claude-plan-calendar", goal: { start: 0, current: 55, end: 100, unit: "%" } },
  { chart: [30, 34, 41, 52, 38, 22, 25, 33, 44, 61, 70, 47] },
  { icon: "claude-flame", text: "* 12 DAYS IN A ROW WITH CLAUDE *" },
];

// ---- body and pixel sizes (SVG user units) ---------------------------------------------------
const P = 10;                 // one clock pixel
const DOT = 8.4;              // the lit square inside it
const PAD_X = 34, PAD_Y = 22; // body edge to the display
const DISP_W = W * P, DISP_H = H * P;
const BODY_W = DISP_W + 2 * PAD_X, BODY_H = DISP_H + 2 * PAD_Y;
const TOP = 8;                // room for the buttons on top
const VIEW_W = BODY_W + 4, VIEW_H = BODY_H + TOP + 6;
const BX = 2, BY = TOP;       // body origin
const DX = BX + PAD_X, DY = BY + PAD_Y; // display origin

function load() {
  const window = {};
  const ctx = vm.createContext({ window });
  for (const f of ["preview/art.js", "preview/font.js"]) {
    vm.runInContext(fs.readFileSync(path.join(ROOT, f), "utf8"), ctx, { filename: f });
  }
  for (const k of ["ART", "PALETTE", "FONT_TALL", "parseArt"]) {
    if (!window[k]) throw new Error(`preview files did not set window.${k}; check preview/art.js and preview/font.js`);
  }
  return window;
}

const hex = (c) => "#" + c.map((v) => v.toString(16).padStart(2, "0")).join("");
const fmt = (n) => (Math.round(n * 1000) / 1000).toString();
const pct = (ms, total) => fmt((100 * ms) / total) + "%";

function textWidth(FONT, s) {
  let w = 0;
  for (const ch of s) {
    if (!FONT[ch]) throw new Error(`no glyph for "${ch}" in preview/font.js FONT_TALL (text: ${s})`);
    w += FONT[ch][0].length + 1;
  }
  return Math.max(0, w - 1);
}

function cardDuration(FONT, card) {
  if (card.chart) return CHART_DRAW_MS + HOLD_MS;
  if (card.goal) return HOLD_MS;
  const [x0, x1] = card.icon ? [ICON + GAP, W] : [0, W];
  const w = textWidth(FONT, card.text);
  if (w <= x1 - x0) return card.hold || HOLD_MS;
  return Math.round(((w + (x1 - x0)) / SCROLL_PPS) * 1000 + 400);
}

function build() {
  const win = load();
  const { FONT_TALL: FONT, PALETTE } = win;
  const art = {};
  const icon = (name) => {
    if (!art[name]) {
      if (!win.ART[name]) throw new Error(`no icon called "${name}" in preview/art.js`);
      art[name] = win.parseArt(name, win.ART[name]);
    }
    return art[name];
  };

  const defs = [], css = [], body = [];
  const sq = (x, y, fill) => `<rect x="${fmt(x * P + (P - DOT) / 2)}" y="${fmt(y * P + (P - DOT) / 2)}" width="${DOT}" height="${DOT}" rx="1.2"${fill ? ` fill="${fill}"` : ""}/>`;

  // Glyphs, once each, in white.
  const used = new Set(REEL.flatMap((c) => [...(c.text || ""), ...(c.goal ? String(c.goal.current) + c.goal.unit : "")]));
  for (const ch of used) {
    const g = FONT[ch];
    const rects = [];
    g.forEach((row, r) => [...row].forEach((v, i) => { if (v === "#") rects.push(sq(i, r)); }));
    defs.push(`<g id="g${ch.codePointAt(0)}">${rects.join("")}</g>`);
  }
  // Icon frames, once each.
  const iconNames = [...new Set(REEL.filter((c) => c.icon).map((c) => c.icon))];
  for (const name of iconNames) {
    icon(name).frames.forEach((rows, f) => {
      const rects = [];
      rows.forEach((row, y) => [...row].forEach((ch, x) => { if (ch !== ".") rects.push(sq(x, y, hex(PALETTE[ch]))); }));
      defs.push(`<g id="${name}-${f}">${rects.join("")}</g>`);
    });
  }

  // Timeline: each card holds for its duration; the next slides in over the last SLIDE_MS.
  const durs = REEL.map((c) => cardDuration(FONT, c));
  const starts = [];
  let t = 0;
  durs.forEach((d) => { starts.push(t); t += d; });
  const TOTAL = t;
  const T = `${TOTAL}ms`;

  const iconCss = new Set();
  REEL.forEach((card, n) => {
    const s = starts[n], e = s + durs[n];
    const parts = [];
    // Show and slide: in from below over SLIDE_MS (card 0 starts in place: it is the still),
    // out upward over the last SLIDE_MS, in pixel steps like the clock.
    const inEnd = n === 0 ? 0 : s + SLIDE_MS;
    const outStart = e - SLIDE_MS;
    const k = [];
    if (n === 0) {
      k.push(`0%{opacity:1;transform:translateY(0)}`);
      k.push(`${pct(outStart, TOTAL)}{opacity:1;transform:translateY(0);animation-timing-function:steps(8,end)}`);
      k.push(`${pct(e, TOTAL)}{opacity:1;transform:translateY(-${DISP_H}px);animation-timing-function:step-end}`);
      k.push(`${pct(Math.min(e + 1, TOTAL), TOTAL)}{opacity:0}`);
      k.push(`${pct(TOTAL - SLIDE_MS, TOTAL)}{opacity:1;transform:translateY(${DISP_H}px);animation-timing-function:steps(8,end)}`);
      k.push(`100%{opacity:1;transform:translateY(0)}`);
    } else {
      k.push(`0%{opacity:0;transform:translateY(${DISP_H}px);animation-timing-function:step-end}`);
      k.push(`${pct(s - SLIDE_MS, TOTAL)}{opacity:1;transform:translateY(${DISP_H}px);animation-timing-function:steps(8,end)}`);
      k.push(`${pct(s, TOTAL)}{opacity:1;transform:translateY(0);animation-timing-function:step-end}`);
      k.push(`${pct(outStart, TOTAL)}{opacity:1;transform:translateY(0);animation-timing-function:steps(8,end)}`);
      k.push(`${pct(e, TOTAL)}{opacity:1;transform:translateY(-${DISP_H}px);animation-timing-function:step-end}`);
      k.push(`${pct(Math.min(e + 1, TOTAL), TOTAL)}{opacity:0}`);
      k.push(`100%{opacity:0}`);
    }
    void inEnd;
    css.push(`@keyframes c${n}{${k.join("")}}.c${n}{animation:c${n} ${T} infinite;${n === 0 ? "" : "opacity:0;"}}`);

    if (card.chart) {
      const max = Math.max(...card.chart);
      card.chart.forEach((v, i) => {
        const h = Math.max(1, Math.round((v / max) * H));
        const rects = [];
        for (let dx = 0; dx < 3; dx++) for (let r = 0; r < h; r++) rects.push(sq(i * 3 + dx, H - 1 - r, WHITE));
        const on = s + Math.floor((i / card.chart.length) * CHART_DRAW_MS);
        css.push(`@keyframes b${n}_${i}{0%{opacity:0}${pct(on, TOTAL)}{opacity:1}${pct(e, TOTAL)}{opacity:0}}` +
          `.b${n}_${i}{animation:b${n}_${i} ${T} step-end infinite;opacity:0}`);
        parts.push(`<g class="b${n}_${i}">${rects.join("")}</g>`);
      });
    } else {
      if (card.icon) {
        const a = icon(card.icon);
        const cycle = a.ms * a.frames.length;
        a.frames.forEach((_, f) => {
          const cls = `i${a.frames.length}_${f}_${a.ms}`;
          if (!iconCss.has(cls)) {
            iconCss.add(cls);
            const from = (100 * f) / a.frames.length, to = (100 * (f + 1)) / a.frames.length;
            css.push(`@keyframes ${cls}{0%{opacity:${f === 0 ? 1 : 0}}${fmt(from)}%{opacity:1}${fmt(to)}%{opacity:0}}` +
              `.${cls}{animation:${cls} ${cycle}ms step-end infinite;${f === 0 ? "" : "opacity:0;"}}`);
          }
          parts.push(`<use href="#${card.icon}-${f}" class="${cls}"/>`);
        });
      }
      const x0 = card.icon ? ICON + GAP : 0, areaW = W - x0;
      const glyphs = (s, x, y = TEXT_Y) => {
        const out = [];
        for (const ch of s) {
          out.push(`<use href="#g${ch.codePointAt(0)}" x="${x * P}" y="${y * P}"/>`);
          x += FONT[ch][0].length + 1;
        }
        return out.join("");
      };
      if (card.goal) {
        const g = card.goal, label = g.current + g.unit;
        const tx = x0 + Math.floor((areaW - textWidth(FONT, label)) / 2);
        const filled = Math.round((areaW * (g.current - g.start)) / Math.max(1, g.end - g.start));
        const bar = [];
        for (let i = 0; i < areaW; i++) bar.push(sq(x0 + i, H - 1, i < filled ? WHITE : DIM_WHITE));
        parts.push(`<g fill="${WHITE}">${glyphs(label, tx, GOAL_TEXT_Y)}</g>${bar.join("")}`);
      } else {
        const w = textWidth(FONT, card.text);
        if (w <= areaW) {
          parts.push(`<g fill="${WHITE}">${glyphs(card.text, x0 + Math.floor((areaW - w) / 2))}</g>`);
        } else {
          // Scroll right to left, one pixel at a time at SCROLL_PPS, from the right edge.
          const steps = Math.floor(((durs[n] - 0) * SCROLL_PPS) / 1000);
          css.push(`@keyframes s${n}{0%{transform:translateX(0);animation-timing-function:step-end}` +
            `${pct(s, TOTAL)}{transform:translateX(0);animation-timing-function:steps(${steps},end)}` +
            `${pct(e, TOTAL)}{transform:translateX(-${steps * P}px)}100%{transform:translateX(-${steps * P}px)}}` +
            `.s${n}{animation:s${n} ${T} infinite}`);
          parts.push(`<g clip-path="url(#text)"><g class="s${n}" fill="${WHITE}">${glyphs(card.text, W)}</g></g>`);
        }
      }
    }
    body.push(`<g class="c${n}">${parts.join("")}</g>`);
  });

  // Unlit pixels: faint squares, as the face looks in a lit room.
  defs.push(`<pattern id="off" width="${P}" height="${P}" patternUnits="userSpaceOnUse"><rect x="${fmt((P - DOT) / 2)}" y="${fmt((P - DOT) / 2)}" width="${DOT}" height="${DOT}" rx="1.2" fill="#1d1f24"/></pattern>`);
  defs.push(`<clipPath id="face"><rect width="${DISP_W}" height="${DISP_H}"/></clipPath>`);
  defs.push(`<clipPath id="text"><rect x="${(ICON + GAP) * P}" width="${(W - ICON - GAP) * P}" height="${DISP_H}"/></clipPath>`);
  defs.push(`<linearGradient id="shell" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3a3d44"/><stop offset="0.5" stop-color="#24262b"/><stop offset="1" stop-color="#17181c"/></linearGradient>`);
  defs.push(`<linearGradient id="btn" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4a4d55"/><stop offset="1" stop-color="#2b2d33"/></linearGradient>`);

  const buttons = [0.36, 0.5, 0.64].map((f) =>
    `<rect x="${fmt(BX + BODY_W * f - 13)}" y="${TOP - 5}" width="26" height="8" rx="3" fill="url(#btn)"/>`).join("");

  const svg = [
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${VIEW_W} ${VIEW_H}" role="img" aria-labelledby="t">`,
    `<!-- Generated by scripts/clock-svg.mjs from preview/art.js and preview/font.js (FONT_TALL). Do not edit; run make clock-svg. Sample numbers. -->`,
    `<title id="t">A pixel clock showing a Claude Code highlight reel: a walking Claude icon beside scrolling stats such as tokens today, comments all time, plan used and a bar chart (sample numbers)</title>`,
    `<style>${css.join("")}@media (prefers-reduced-motion:reduce){*{animation:none!important}}</style>`,
    `<defs>${defs.join("")}</defs>`,
    buttons,
    `<rect x="${BX}" y="${BY}" width="${BODY_W}" height="${BODY_H}" rx="16" fill="url(#shell)"/>`,
    `<rect x="${BX + 1}" y="${BY + 1}" width="${BODY_W - 2}" height="${BODY_H - 2}" rx="15" fill="none" stroke="#ffffff" stroke-opacity="0.08"/>`,
    `<rect x="${DX - 8}" y="${DY - 8}" width="${DISP_W + 16}" height="${DISP_H + 16}" rx="6" fill="#0b0c0e"/>`,
    `<g transform="translate(${DX} ${DY})"><rect width="${DISP_W}" height="${DISP_H}" fill="url(#off)"/>`,
    `<g clip-path="url(#face)">${body.join("")}</g></g>`,
    `</svg>`,
  ].join("\n") + "\n";
  return { svg, total: TOTAL, cards: REEL.length };
}

function main() {
  const args = process.argv.slice(2);
  const outIdx = args.indexOf("--out");
  const out = path.resolve(ROOT, outIdx >= 0 ? args[outIdx + 1] : "docs/media/clock.svg");
  log("clock_svg_start", { out: path.relative(ROOT, out) });
  const { svg, total, cards } = build();
  if (args.includes("--check")) {
    const disk = fs.existsSync(out) ? fs.readFileSync(out, "utf8") : "";
    if (disk !== svg) {
      log("clock_svg_stale", { out: path.relative(ROOT, out), msg: "run make clock-svg and commit the file" });
      process.exit(1);
    }
    log("clock_svg_ok", { bytes: svg.length, cards, loop_ms: total });
    return;
  }
  fs.mkdirSync(path.dirname(out), { recursive: true });
  fs.writeFileSync(out, svg);
  log("clock_svg_written", { bytes: svg.length, cards, loop_ms: total });
}

try {
  main();
} catch (e) {
  log("clock_svg_error", { msg: e.message });
  process.exit(2);
}
