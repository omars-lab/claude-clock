// Write the reel icons from the hub preview (preview/art.js) as art/*.txt grids, the clock's copy.
// Run it again after an icon changes on the preview. Uses no packages.
// Usage: node export-art.cjs <art.js> <out dir> <name>...
const fs = require("fs");
const path = require("path");
const [artJs, outDir, ...names] = process.argv.slice(2);
global.window = {};
new Function("window", fs.readFileSync(artJs, "utf8"))(global.window);
for (const n of names) {
  const text = window.ART[n];
  if (!text) throw new Error(`no icon ${n}`);
  window.parseArt(n, text); // fails loud on a bad grid
  fs.writeFileSync(path.join(outDir, n + ".txt"), text + "\n");
  console.log(`wrote ${n}.txt`);
}
