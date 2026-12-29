#!/usr/bin/env node
// Print the developer.lametric.com helper's last shape reports (structure only), newest last.
// Usage: node scripts/userscript-shapes.mjs <state dir> [count]
// Its own file because Make expands ${...} inside an inline `node -e`, which blanked the header.
import fs from "node:fs";

const [dir, count = "5"] = process.argv.slice(2);
if (!dir) {
  console.error("usage: userscript-shapes.mjs <state dir> [count]");
  process.exit(2);
}
const file = `${dir}/reports.jsonl`;
if (!fs.existsSync(file)) {
  console.log("no reports yet: install the helper and press Send on a page");
  process.exit(0);
}
const reports = fs.readFileSync(file, "utf8").trim().split("\n").filter(Boolean).map((l) => JSON.parse(l));
const shapes = reports.filter((r) => r.ev === "shape").slice(-Number(count));
const other = reports.length - reports.filter((r) => r.ev === "shape").length;
console.log(`${reports.length} reports: ${reports.length - other} shape, ${other} other; showing the last ${shapes.length} shapes`);
for (const r of shapes) {
  console.log(`== ${r.at} view=${(r.fields || {}).view || "-"} page=${r.page} v${r.version}`);
  console.log((r.fields.lines || []).join("\n"));
}
