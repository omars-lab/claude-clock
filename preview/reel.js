// Draws a LaMetric TIME (37 x 8 square pixels, an 8 x 8 colour icon on the left, white text
// beside it) and plays the highlight reel. Plain script, so the page works opened as a file.
(function () {
  const W = 37, H = 8, ICON = 8;
  const GAP = 1;               // one blank column between the icon and the text (owner's call on the page)
  const TEXT_Y = 1;            // rows 1-5 (0-based), one blank row above: filmed (one blank row between the goal value and its bottom-row bar); plain text assumed the same
  const WHITE = [226, 234, 255]; // the clock's white has a cool tint
  const DIM = 0.36;            // unfilled goal-bar pixels (filmed: about 30-40%)
  const SLIDE_MS = 320;        // frames slide vertically (filmed); length assumed
  const SCROLL_PPS = 24;       // scroll speed in pixels a second (assumed; not yet measured)
  const HOLD_MS = 4000;        // a frame that fits stays about 4 s (forum post, not LaMetric)
  const CHART_DRAW_MS = 1000;  // chart bars draw in left to right over about 1 s (filmed)

  const G = window.FONT; // preview/font.js

  function textWidth(s) {
    let w = 0;
    for (const ch of s) w += G[ch][0].length + 1;
    return Math.max(0, w - 1);
  }

  // A buffer is H rows of W cells, each null (off) or [r, g, b].
  const blank = () => Array.from({ length: H }, () => Array(W).fill(null));
  function put(buf, x, y, c, x0 = 0, x1 = W) {
    if (y >= 0 && y < H && x >= x0 && x < x1 && x >= 0 && x < W) buf[y][x] = c;
  }
  const scale = (c, k) => c.map((v) => Math.round(v * k));

  function drawText(buf, s, x, yOff, x0, x1) {
    for (const ch of s) {
      const g = G[ch];
      g.forEach((row, r) => {
        for (let i = 0; i < row.length; i++) if (row[i] === "#") put(buf, x + i, TEXT_Y + r + yOff, WHITE, x0, x1);
      });
      x += g[0].length + 1;
    }
  }

  const parsed = {};
  function art(name) {
    if (!parsed[name]) {
      if (!window.ART[name]) throw new Error(`no icon called "${name}" in art.js`);
      parsed[name] = window.parseArt(name, window.ART[name]);
    }
    return parsed[name];
  }
  function drawIcon(buf, name, t, yOff, x = 0, frameIdx = null) {
    const a = art(name);
    const rows = a.frames[frameIdx ?? Math.floor(t / a.ms) % a.frames.length];
    rows.forEach((row, y) => {
      for (let i = 0; i < 8; i++) {
        const ch = row[i];
        if (ch !== ".") put(buf, x + i, y + yOff, window.PALETTE[ch]);
      }
    });
  }

  function textArea(card) { return card.icon ? [ICON + GAP, W] : [0, W]; }
  function goalText(g) { return g.current + g.unit; }

  function cardDuration(card) {
    if (card.chart) return CHART_DRAW_MS + HOLD_MS;
    if (card.goal) return HOLD_MS;
    const [x0, x1] = textArea(card);
    const w = textWidth(card.text);
    if (w <= x1 - x0) return card.hold || HOLD_MS;
    return ((w + (x1 - x0)) / SCROLL_PPS) * 1000 + 400;
  }

  function drawCard(buf, card, t, yOff) {
    if (card.chart) {
      // Chart (filmed): no icon, one bar 3 columns wide per value from column 0, growing up from
      // the bottom row, the largest filling all 8 rows, drawn in left to right over about 1 s.
      const max = Math.max(...card.chart);
      const shown = Math.min(card.chart.length, Math.floor((t / CHART_DRAW_MS) * card.chart.length) + 1);
      for (let i = 0; i < shown; i++) {
        const h = Math.max(1, Math.round((card.chart[i] / max) * H));
        for (let dx = 0; dx < 3; dx++) for (let r = 0; r < h; r++) put(buf, i * 3 + dx, H - 1 - r + yOff, WHITE);
      }
      return;
    }
    if (card.icon) drawIcon(buf, card.icon, t, yOff);
    const [x0, x1] = textArea(card);
    const areaW = x1 - x0;
    if (card.goal) {
      // Goal (filmed): the value as centred text on rows 1-5, and a one-row bar on the bottom
      // row across the whole text area, filled bright, the rest dim.
      const g = card.goal, s = goalText(g);
      drawText(buf, s, x0 + Math.floor((areaW - textWidth(s)) / 2), yOff, x0, x1);
      const filled = Math.round((areaW * (g.current - g.start)) / Math.max(1, g.end - g.start));
      for (let i = 0; i < areaW; i++) put(buf, x0 + i, H - 1 + yOff, i < filled ? WHITE : scale(WHITE, DIM));
      return;
    }
    const w = textWidth(card.text);
    const x = w <= areaW ? x0 + Math.floor((areaW - w) / 2) : x1 - Math.floor((t * SCROLL_PPS) / 1000);
    drawText(buf, card.text, x, yOff, x0, x1);
  }

  // ---- drawing a buffer as the clock's face -------------------------------------------------
  function sizeCanvas(canvas, cssWidth, cols, rows) {
    const dpr = window.devicePixelRatio || 1;
    const pitch = Math.max(2, Math.floor((cssWidth * dpr) / cols)); // whole device pixels, crisp
    canvas.width = pitch * cols;
    canvas.height = pitch * rows;
    canvas.style.width = canvas.width / dpr + "px";
    canvas.style.height = canvas.height / dpr + "px";
    canvas._pitch = pitch;
  }
  function paint(canvas, buf) {
    const ctx = canvas.getContext("2d");
    const p = canvas._pitch, gap = Math.max(1, Math.round(p * 0.13));
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    for (let y = 0; y < buf.length; y++) {
      for (let x = 0; x < buf[y].length; x++) {
        const c = buf[y][x];
        if (!c) continue; // unlit pixels are invisible on the real face
        ctx.fillStyle = `rgb(${c[0]},${c[1]},${c[2]})`;
        ctx.shadowColor = `rgba(${c[0]},${c[1]},${c[2]},0.45)`;
        ctx.shadowBlur = p * 0.35;
        ctx.fillRect(x * p + gap / 2, y * p + gap / 2, p - gap, p - gap);
      }
    }
    ctx.shadowBlur = 0;
  }

  // ---- checks at load: fail loud ---------------------------------------------------------------
  function check() {
    const problems = [];
    for (const st of window.STATS) {
      for (const dir of Object.keys(st.cards)) {
        for (const c of st.cards[dir]) {
          const s = c.text ?? (c.goal ? goalText(c.goal) : "");
          for (const ch of s) if (!G[ch]) problems.push(`${st.id} ${dir}: "${ch}" is not in the font (text "${s}")`);
          if (c.icon) { try { art(c.icon); } catch (e) { problems.push(e.message); } }
        }
      }
    }
    for (const name of Object.keys(window.ART)) { try { art(name); } catch (e) { problems.push(e.message); } }
    if (problems.length) throw new Error("The reel cannot play:\n" + problems.join("\n"));
  }

  // ---- the reel ----------------------------------------------------------------------------------
  const params = new URLSearchParams(location.search);
  const state = {
    dir: ["A", "B", "C"].includes(params.get("dir")) ? params.get("dir") : "C",  // the owner picked C, the ticker (2026-12-29)
    speed: parseFloat(params.get("speed") || "1"),
    paused: params.get("paused") === "1",
    withNew: params.get("new") !== "0",
    order: [], pos: 0, card: 0, t: 0, slide: null,
  };

  function playable() {
    return window.STATS.filter((s) => s.show !== false && s.cards[state.dir] && (state.withNew || s.status === "snapshot"));
  }
  function shuffle(list, avoidFirst) {
    const a = list.slice();
    for (let i = a.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [a[i], a[j]] = [a[j], a[i]];
    }
    if (a.length > 1 && a[0] === avoidFirst) [a[0], a[1]] = [a[1], a[0]];
    return a;
  }
  function newOrder(startId) {
    const last = state.order[state.order.length - 1];
    state.order = shuffle(playable(), last);
    const i = state.order.findIndex((s) => s.id === startId);
    if (i > 0) state.order.unshift(state.order.splice(i, 1)[0]);
    state.pos = 0;
  }
  const curStat = () => state.order[state.pos];
  const curCard = () => curStat().cards[state.dir][state.card];

  function advance(skipStat) {
    const from = { card: curCard(), t: state.t };
    const st = curStat();
    if (!skipStat && state.card + 1 < st.cards[state.dir].length) {
      state.card++;
    } else {
      state.card = 0;
      state.pos++;
      if (state.pos >= state.order.length) newOrder();
    }
    state.t = 0;
    state.slide = state.paused ? null : { from, t: 0 }; // paused: show the new frame at once
    caption();
  }

  function tick(dt) {
    if (state.paused) return;
    dt *= state.speed;
    if (state.slide) {
      state.slide.t += dt;
      if (state.slide.t >= SLIDE_MS) state.slide = null;
      return; // the new frame starts once it has slid in
    }
    state.t += dt;
    if (state.t >= cardDuration(curCard())) advance(false);
  }

  function frameBuffer() {
    const buf = blank();
    if (state.slide) {
      const k = Math.min(H, Math.round((state.slide.t / SLIDE_MS) * H));
      drawCard(buf, state.slide.from.card, state.slide.from.t, -k); // old frame moves up
      drawCard(buf, curCard(), 0, H - k);                          // new one comes from below
    } else {
      drawCard(buf, curCard(), state.t, 0);
    }
    return buf;
  }

  // ---- page --------------------------------------------------------------------------------------
  const $ = (id) => document.getElementById(id);
  const STATUS_LABEL = {
    snapshot: "In the snapshot today",
    "one-off": "Counted once by hand; the snapshot needs new counting",
    needs: "Needs new data",
  };
  const STATUS_SHORT = { snapshot: "In the snapshot", "one-off": "Counted once by hand", needs: "Needs new data" };

  function caption() {
    const st = curStat();
    $("cap-name").textContent = st.name;
    $("cap-window").textContent = st.window;
    const badge = $("cap-status");
    badge.textContent = STATUS_LABEL[st.status];
    badge.className = "badge " + st.status;
    $("cap-card").textContent = `frame ${state.card + 1} of ${st.cards[state.dir].length}`;
    document.querySelectorAll("[data-dir]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.dir === state.dir));
    $("pause").textContent = state.paused ? "Play" : "Pause";
    $("pause").setAttribute("aria-pressed", state.paused);
    labelCols(curCard());
  }

  // ---- comment targets: one strip over each pixel column of the clock ------------------------
  // Page comments pin to the element under the pointer, so each column gets its own element with
  // a fixed comment id. The strips cover only the canvas, which has no clicks of its own.
  function buildCols() {
    const box = $("cols");
    for (let i = 1; i <= W; i++) {
      const d = document.createElement("div");
      d.className = "col";
      d.dataset.commentId = "clock-col-" + i;
      box.append(d);
    }
  }
  function layoutCols() {
    const fr = $("face").getBoundingClientRect(), cr = $("clock").getBoundingClientRect(), box = $("cols");
    Object.assign(box.style, { left: cr.left - fr.left + "px", top: cr.top - fr.top + "px", width: cr.width + "px", height: cr.height + "px" });
    const w = cr.width / W;
    box.querySelectorAll(".col").forEach((d, i) => { d.style.left = i * w + "px"; d.style.width = w + "px"; });
  }
  function labelCols(card) {
    $("cols").querySelectorAll(".col").forEach((d, i) => {
      const kind = card.chart ? "chart" : card.icon && i < ICON ? "icon" : card.icon && i < ICON + GAP ? "gap" : "text";
      d.setAttribute("aria-label", `Column ${i + 1} (${kind})`);
    });
  }
  // Whether the comment bar is in comment mode. Reads the bar's own button (its shadow root is
  // open); with no bar, or if that changes, it answers false and the strips stay inert.
  function commentMode() {
    // Its Comment button is the primary button that gains the class "on" in comment mode.
    return [...document.documentElement.children, ...document.body.children]
      .some((el) => el.shadowRoot && el.shadowRoot.querySelector("button.primary.on"));
  }
  function wireCols() {
    const box = $("cols");
    box.addEventListener("pointermove", () => box.classList.toggle("commenting", commentMode()));
    // In comment mode, a click on a column opens its open thread or a new comment in one step,
    // and freezes the reel so the frame stays put. Runs before the bar's own click handler.
    window.addEventListener("click", (e) => {
      const strip = e.target.closest && e.target.closest("#cols .col");
      const api = window.__pageCommentsApi;
      if (!strip || !api || !commentMode()) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      state.paused = true;
      state.slide = null;
      caption();
      api.comment(strip, e);
    }, true);
  }

  function setDir(d) {
    state.dir = d;
    state.card = 0; state.t = 0; state.slide = null;
    newOrder(curStat() && curStat().id);
    caption();
  }

  function cssW(el) {
    const s = getComputedStyle(el);
    return el.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight);
  }
  function layout() {
    sizeCanvas($("clock"), cssW($("face")), W, H);
    layoutCols();
    document.querySelectorAll("canvas[data-icon]").forEach((c) => sizeCanvas(c, 96, 8, 8));
  }

  function buildIcons() {
    const box = $("icons");
    for (const name of Object.keys(window.ART)) {
      const fig = document.createElement("figure");
      fig.dataset.commentId = "icon-" + name; // pins a comment to the icon, not its place in the row
      const c = document.createElement("canvas");
      c.dataset.icon = name;
      const cap = document.createElement("figcaption");
      cap.textContent = name;
      fig.append(c, cap);
      box.append(fig);
    }
  }

  function buildTable() {
    const body = $("stat-rows");
    for (const st of window.STATS) {
      const tr = document.createElement("tr");
      const shown = st.show === false ? st.hiddenWhy : st.suggestion ? "Yes (suggestion)" : "Yes";
      const said = st.cards.C.map((c) => c.text ?? (c.goal ? `bar: ${goalText(c.goal)}` : "bar chart")).join(" / ");
      [st.name, STATUS_SHORT[st.status], st.window, st.value, said, st.source, shown].forEach((v, i) => {
        const td = document.createElement("td");
        if (i === 1) { const b = document.createElement("span"); b.className = "badge " + st.status; b.textContent = v; td.append(b); }
        else td.textContent = v;
        tr.append(td);
      });
      body.append(tr);
    }
    const left = $("left-out");
    for (const r of window.LEFT_OUT) {
      const li = document.createElement("li");
      const code = document.createElement("code");
      code.textContent = r.field;
      li.append(code, ` (${r.value}): ${r.why}.`);
      left.append(li);
    }
  }

  function start() {
    try { check(); } catch (e) {
      $("error").textContent = e.message;
      $("error").hidden = false;
      throw e;
    }
    buildIcons();
    buildTable();
    buildCols();
    wireCols();
    layout();
    window.addEventListener("resize", layout);
    newOrder(params.get("stat"));
    state.card = Math.min(parseInt(params.get("card") || "0", 10), curStat().cards[state.dir].length - 1);
    state.t = parseFloat(params.get("t") || "0");

    document.querySelectorAll("[data-dir]").forEach((b) => b.addEventListener("click", () => setDir(b.dataset.dir)));
    $("next").addEventListener("click", () => advance(true));
    $("pause").addEventListener("click", () => { state.paused = !state.paused; caption(); });
    const sp = $("speed");
    sp.value = state.speed;
    $("speed-out").textContent = state.speed + "x";
    sp.addEventListener("input", () => { state.speed = parseFloat(sp.value); $("speed-out").textContent = sp.value + "x"; });
    const nw = $("with-new");
    nw.checked = state.withNew;
    nw.addEventListener("change", () => { state.withNew = nw.checked; setDir(state.dir); });
    caption();

    let last = performance.now(), iconT = 0;
    function frame(now) {
      // The first rAF stamp can be earlier than the performance.now() taken before it.
      const dt = Math.max(0, Math.min(100, now - last));
      last = now;
      iconT += dt;
      tick(dt);
      paint($("clock"), frameBuffer());
      document.querySelectorAll("canvas[data-icon]").forEach((c) => {
        const b = Array.from({ length: 8 }, () => Array(8).fill(null));
        drawIcon(b, c.dataset.icon, iconT, 0, 0);
        paint(c, b);
      });
      requestAnimationFrame(frame);
    }
    requestAnimationFrame(frame);
  }

  window.addEventListener("DOMContentLoaded", start);
})();
