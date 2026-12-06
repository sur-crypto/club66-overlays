// Renders the design-direction boards (docs/design/directions/{a,b,c}/*.html) to PNG at their true sizes.
//   node platform/tools/render_directions.cjs [a,b,c] [board,...]
const { chromium } = require('playwright');
const path = require('path'), fs = require('fs');
const dir = path.join(__dirname, '..', 'docs', 'design', 'directions');
const SIZES = { public: [1440, 900, 1], artist: [390, 844, 2], mc: [1440, 900, 1], onair: [1920, 1080, 1], system: [1440, 900, 1] };
const only = (process.argv[2] || '1-dark,2-light,3-grid').split(','), boards = (process.argv[3] || Object.keys(SIZES).join(',')).split(',');
(async () => {
  const b = await chromium.launch(); fs.mkdirSync(path.join(dir, 'boards'), { recursive: true });
  for (const d of only) for (const k of boards) {
    const f = path.join(dir, d, k + '.html'); if (!fs.existsSync(f)) continue;
    const [w, h, s] = SIZES[k];
    const p = await (await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: s })).newPage();
    const errs = []; p.on('pageerror', e => errs.push(e.message)); p.on('requestfailed', r => errs.push('missing ' + r.url()));
    await p.goto('file://' + f); await p.evaluate(() => document.fonts.ready); await p.waitForTimeout(200);
    await p.screenshot({ path: path.join(dir, 'boards', `${d}-${k}.png`) });
    console.log(`${d}-${k}`, errs.length ? errs.join('; ') : 'ok'); await p.close();
  }
  await b.close();
})();
