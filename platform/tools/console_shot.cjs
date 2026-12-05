// Screenshot one Master Control section as an operator sees it: node console_shot.cjs <url> <selector> <out.png>
const { chromium } = require('playwright');
(async () => {
  const [url, sel, out] = process.argv.slice(2);
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 2 });
  await p.goto(url, { waitUntil: 'load' }); await p.waitForTimeout(3000);
  const el = await p.$(sel); if (el) await el.screenshot({ path: out }); else await p.screenshot({ path: out, fullPage: true });
  await b.close();
})();
