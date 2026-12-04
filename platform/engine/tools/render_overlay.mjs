// Render a CLUB66 overlay page (1920x1080, transparent) to a PNG the engine composites.
// usage: node render_overlay.mjs <overlay.html> <out.png> [--text "DJ Name=ILLE"] [--wait 2000]
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';
import { resolve } from 'node:path';

// Works with a project-local or global Playwright install (set NODE_PATH for global).
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const [html, out, ...rest] = process.argv.slice(2);
if (!html || !out) {
  console.error('usage: node render_overlay.mjs <overlay.html> <out.png> [--text "Old=New"] [--wait ms]');
  process.exit(2);
}
const swaps = [];
let wait = 2000;
for (let i = 0; i < rest.length; i += 2) {
  if (rest[i] === '--text') swaps.push(rest[i + 1].split('='));
  else if (rest[i] === '--wait') wait = Number(rest[i + 1]);
}

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
await page.goto(pathToFileURL(resolve(html)).href);
for (const [from, to] of swaps) {
  await page.evaluate(([f, t]) => {
    const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    let n;
    while ((n = walk.nextNode())) if (n.nodeValue.includes(f)) n.nodeValue = n.nodeValue.replace(f, t);
  }, [from, to]);
}
await page.waitForTimeout(wait); // let entrance animations settle
await page.screenshot({ path: out, omitBackground: true });
await browser.close();
console.log(out);
