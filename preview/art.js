// 8x8 icons for the highlight-reel preview, kept as text grids in the art/ format
// (lametric/art.py): frames separated by a blank line, an optional first line "ms: <n>".
//
// Every icon is built on the Claude mascot the clock already shows (LaMetric gallery icon
// a76391: 4 frames at 200 ms, facing, stepping left, facing, stepping right). The mascot is
// Anthropic's character; our own variants are fine on a personal clock, and a store release
// would need permission or a different character.
//
// Palette, one character per pixel:
//   .  off             C  mascot orange, as the clock shows it      W  white
//   R  red             Y  gold     D  dark gold     B  blue     G  green     g  grey
//   r y b              red, gold and blue at part brightness (a fading spark)
window.PALETTE = {
  C: [0xff, 0x77, 0x37], W: [0xff, 0xff, 0xff], R: [0xe5, 0x39, 0x35],
  Y: [0xff, 0xc4, 0x2e], D: [0xa8, 0x6d, 0x10], B: [0x42, 0xa5, 0xf5], G: [0x66, 0xbb, 0x6a],
  g: [0x78, 0x7c, 0x86], r: [0x73, 0x1c, 0x1a], y: [0x80, 0x62, 0x17], b: [0x21, 0x52, 0x7a],
};

(function () {
  // The clock's own mascot, pixel for pixel: facing, stepping left, facing, stepping right.
  const FACING = ["..CCCC..", ".CCCCCC.", "CC.CC.CC", "CCCCCCCC", ".CCCCCC.", ".CCCCCC.", "..C..C..", "..C..C.."];
  const LEFT = ["........", ".CCCC...", "CCCCCC..", "C.CC.C..", "CCCCCCC.", "CCCCCCC.", "CCCCCC..", ".C..C..."];
  const RIGHT = ["........", "...CCCC.", "..CCCCCC", "..C.CC.C", ".CCCCCCC", ".CCCCCCC", "..CCCCCC", "...C..C."];
  const WALK = [FACING, LEFT, FACING, RIGHT];
  // The same walk in sunglasses (a grey frame over dark lenses, a glint in each).
  const COOL_F = ["..CCCC..", ".CCCCCC.", "gbbggbbg", "CbWCCbWC", ".CCCCCC.", ".CCCCCC.", "..C..C..", "..C..C.."];
  const COOL_L = ["........", ".CCCC...", "gggggg..", "bWCbWC..", "CCCCCCC.", "CCCCCCC.", "CCCCCC..", ".C..C..."];
  const COOL_R = ["........", "...CCCC.", "..gggggg", "..CbWCbW", ".CCCCCCC", ".CCCCCCC", "..CCCCCC", "...C..C."];

  // The mascot shrunk to 6 x 5, so an item fits above it. Its legs step like the full one.
  // (Tried and dropped: the full mascot walking with the item shown alone between steps. At
  // clock size the item then flashes past and no longer reads as held.)
  const MINI = [
    [".CCCC.", "C.CC.C", "CCCCCC", ".CCCC.", ".C..C."],
    [".CCCC.", "C.CC.C", "CCCCCC", ".CCCC.", "C..C.."],
    [".CCCC.", "C.CC.C", "CCCCCC", ".CCCC.", ".C..C."],
    [".CCCC.", "C.CC.C", "CCCCCC", ".CCCC.", "..C..C"],
  ];
  // The small mascot with its right hand stuck out (to hold a torch).
  const ARM = MINI.map((m) => [m[0], m[1], "CCCCCCC", m[3], m[4]]);

  // Draw layers ([grid, x, y], later ones on top) into one 8x8 frame.
  function frame(layers) {
    const px = Array.from({ length: 8 }, () => Array(8).fill("."));
    for (const [grid, x, y] of layers) {
      grid.forEach((row, r) => {
        for (let i = 0; i < row.length; i++) {
          if (row[i] !== "." && y + r < 8 && x + i < 8) px[y + r][x + i] = row[i];
        }
      });
    }
    return px.map((r) => r.join("")).join("\n");
  }
  const art = (ms, frames) => `ms: ${ms}\n` + frames.map(frame).join("\n\n");
  const walk = () => WALK.map((f) => [[f, 0, 0]]);

  // A chat bubble with a tail at its head, the "someone is typing" dots filling in one by one.
  const bubble = (dots) => [".WWWWW.", "W" + "BW".repeat(dots) + "WW".repeat(3 - dots), ".WWWWW.", "....W.."];
  const page = ["WWW.", "WWWW", "WggW", "WWWW"];
  const cup = ["Y..Y", "YYYY", ".YY.", "DDDD"];
  // A torch: a flickering flame on a handle, held out in its hand.
  const torch = [[".R.", "RYR", ".Y.", ".D.", ".D."], ["R..", ".RR", ".Y.", ".D.", ".D."]];
  // A small calendar page held up: two rings, a red top bar, then two full rows of 4 days,
  // the used ones lit (4 of 8 is about the 55% of the week used; built at send time, the
  // count could follow the real percent).
  const calendar = (used) => {
    const d = Array.from({ length: 8 }, (_, i) => (i < used ? "W" : "g"));
    return [".W.W", "RRRR", d.slice(0, 4).join(""), d.slice(4).join("")];
  };
  // A small round clock held up, its hand stepping round the four quarters: the plan is a
  // window of time. (Tried and dropped: an hourglass, which at 3 x 5 did not read as one; and a
  // 5 x 5 wall clock behind the mascot, whose rim showed through its eyes.)
  const HAND = [[2, 1], [2, 2], [1, 2], [1, 1]];
  const clockFace = (step) => {
    const g = [".WW.", "W..W", "W..W", ".WW."].map((r) => r.split(""));
    const [x, y] = HAND[step];
    g[y][x] = "Y";
    return g.map((r) => r.join(""));
  };
  // A fireball tossed from its outstretched hand: gold core, red edge, a fading trail behind.
  const ball = ["YR", "RR"];
  const toss = [
    [[ARM[0], 0, 3], [ball, 6, 3]],
    [[ARM[1], 0, 3], [ball, 6, 1], [["y"], 6, 3], [["r"], 7, 4]],
    [[MINI[2], 0, 3], [ball, 7, 0], [["y"], 7, 2], [["r"], 6, 2], [["r"], 6, 4]],
    [[MINI[3], 0, 3], [["r"], 7, 1], [["r"], 6, 3]],
  ];
  const plus = [".Y.", "YWY", ".Y."], ring = ["r.r", ".y.", "r.r"];
  const plusB = [".B.", "BWB", ".B."], ringB = ["b.b", ".b.", "b.b"];

  window.ART = {
    "claude-walk": art(200, walk()),
    // Speech bubble over its head: comments.
    "claude-comment": art(300, [0, 1, 2, 3].map((dots, i) => [[MINI[i], 0, 3], [bubble(dots), 1, 0]])),
    // Holding a page up: artifacts.
    "claude-page": art(250, MINI.map((m) => [[m, 0, 3], [page, 4, 0]])),
    // Fireworks going off above it: milestones and records.
    "claude-fireworks": art(220, [
      [[MINI[0], 1, 3], [plus, 0, 0]],
      [[MINI[1], 1, 3], [ring, 0, 0], [["B"], 6, 1]],
      [[MINI[2], 1, 3], [plusB, 5, 0]],
      [[MINI[3], 1, 3], [ringB, 5, 0]],
    ]),
    // Holding a cup: the top day.
    "claude-trophy": art(250, MINI.map((m) => [[m, 0, 3], [cup, 4, 0]])),
    // Holding a torch out: a streak of days.
    "claude-flame": art(220, ARM.map((m, i) => [[m, 0, 3], [torch[i % 2], 5, 0]])),
    // How much of the plan is used: two options for the owner to pick from on the page.
    // (a) Holding a calendar page whose days fill up to the used share of the week.
    "claude-plan-calendar": art(250, [1, 2, 3, 4, 4, 4].map((used, i) => [[MINI[i % 4], 0, 3], [calendar(used), 4, 0]])),
    // (b) Holding up a clock whose hand steps round.
    "claude-plan-clock": art(300, MINI.map((m, i) => [[m, 0, 3], [clockFace(i), 4, 0]])),
    // The walk in sunglasses: for a record or a big day.
    "claude-cool": art(200, [COOL_F, COOL_L, COOL_F, COOL_R].map((f) => [[f, 0, 0]])),
    // Tossing fireballs: a second option for the streak, beside the torch.
    "claude-fireball": art(180, toss),
  };
})();

// Parse one grid text, like lametric/art.py's parse(); fail loud on a wrong size or colour.
window.parseArt = function parseArt(name, text) {
  let lines = text.replace(/^\n+|\n+$/g, "").split("\n");
  let ms = 200;
  if (lines[0].startsWith("ms:")) {
    ms = parseInt(lines[0].split(":")[1], 10);
    lines = lines.slice(1);
  }
  const frames = [];
  let cur = [];
  lines.concat([""]).forEach((raw, i) => {
    const line = raw.trimEnd();
    if (!line) {
      if (cur.length) {
        if (cur.length !== 8) throw new Error(`art ${name}: frame ${frames.length + 1} has ${cur.length} rows, needs 8`);
        frames.push(cur);
        cur = [];
      }
      return;
    }
    if (line.length !== 8) throw new Error(`art ${name}: line ${i + 1} has ${line.length} pixels, needs 8`);
    for (const ch of line) {
      if (ch !== "." && !window.PALETTE[ch]) throw new Error(`art ${name}: unknown pixel character "${ch}"`);
    }
    cur.push(line);
  });
  if (!frames.length) throw new Error(`art ${name}: no frames`);
  return { frames, ms };
};
