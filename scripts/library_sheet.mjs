// Contact sheets of the drawing library: node scripts/library_sheet.mjs [out_dir] [per_sheet]
// Each drawing is shown on the channel's dark background with its name, 6 per row.
import { readFileSync, mkdirSync } from "node:fs";
import { createRequire } from "node:module";
const { chromium } = createRequire(import.meta.url)("playwright");

const out = process.argv[2] || "output/library";
const per = Number(process.argv[3] || 48);
const lib = JSON.parse(readFileSync(process.env.LIB_FILE || "data/library/drawings.json", "utf8"));
const names = Object.keys(lib);
mkdirSync(out, { recursive: true });
const esc = (s) => String(s).replace(/[<&>]/g, "");
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1500, height: 800 } });
for (let p = 0; p * per < names.length; p++) {
  const cells = names.slice(p * per, (p + 1) * per).map((n) =>
    `<div class="c"><svg viewBox="-220 -430 440 450"><defs></defs>${lib[n].svg}</svg><b>${esc(n)}</b><i>${esc(lib[n].cat || "")}${lib[n].score != null ? " · " + lib[n].score + "/10" : ""}</i></div>`).join("");
  await page.setContent(`<html><body style="margin:0;background:#0B0E1A;font-family:sans-serif">
    <style>.g{display:grid;grid-template-columns:repeat(6,240px);gap:10px;padding:14px}
    .c{background:radial-gradient(#1C2340,#10142A);border-radius:12px;padding:6px;text-align:center;color:#E8ECF8}
    svg{width:228px;height:228px} b{display:block;font-size:15px} i{font-size:11px;color:#8A93B8}</style>
    <div class="g">${cells}</div></body></html>`);
  await page.waitForTimeout(300);
  await page.screenshot({ path: `${out}/library-${p + 1}.png`, fullPage: true });
}
await browser.close();
console.log(`${names.length} drawings -> ${Math.ceil(names.length / per)} sheet(s) in ${out}`);
