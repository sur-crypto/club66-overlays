// Mixcloud covers, one per set: 1400 x 1400 PNG from docs/design/package/mixcloud-cover.html.
//   node platform/engine/tools/render_mixcloud_covers.mjs <out dir> <sets.json>
// sets.json: {"title": "TWO YEARS", "date": "18.12.2026", "red": true, "sets": ["If U Moustache", ...]}
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const [out, cfgPath] = process.argv.slice(2);
const cfg = JSON.parse(fs.readFileSync(cfgPath, 'utf8'));
fs.mkdirSync(out, { recursive: true });
const page_ = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../docs/design/package/mixcloud-cover.html');
const { chromium } = createRequire(import.meta.url)('playwright');
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1400, height: 1400 }, deviceScaleFactor: 1 });
await page.goto('file://' + page_);
await page.evaluate(() => document.fonts.ready);
for (const [i, artist] of cfg.sets.entries()) {
  await page.evaluate(c => window.setCover(c), { title: cfg.title, artist, date: cfg.date, red: !!cfg.red });
  const name = `${String(i + 1).padStart(2, '0')} ${artist} — CLUB66 ${cfg.title} — cover${cfg.red ? ' red' : ''}.png`;
  await page.screenshot({ path: path.join(out, name) });
  console.log(name);
}
await browser.close();
