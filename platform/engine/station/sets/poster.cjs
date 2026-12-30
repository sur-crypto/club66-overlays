// node poster.cjs '<query with w= and h=>' out.png  ->  a flat poster from sets.html (screen=poster), at its own size
const {chromium} = require('playwright'); const path = require('path');
const [query, out] = [process.argv[2], process.argv[3]];
const p = new URLSearchParams(query), w = +(p.get('w') || 1080), h = +(p.get('h') || 1350);
(async () => {
  const b = await chromium.launch();
  const pg = await b.newPage({viewport: {width: w, height: h}, deviceScaleFactor: 1});
  pg.on('pageerror', e => process.stderr.write('pageerror ' + e.message + '\n'));
  await pg.goto('file://' + path.join(__dirname, 'sets.html') + '?' + query);
  await pg.evaluate(() => window.ready);
  await pg.evaluate(() => window.frameAt(0));
  await pg.screenshot({path: out, type: 'png'});
  await b.close();
})();
