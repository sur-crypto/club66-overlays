// node shoot_overlay.cjs '<query>' <seconds> <fps> <exposures> [t0]  ->  stdout, per frame, as shoot.cjs:
//   [u32 n][u32 meta len][meta json] then n x ([u32 png len][png]), the PNGs with transparency (omitBackground)
// Renders ident.html (the transparent ident) at exact times; a moving frame is exposed <exposures> times across a 180°
// shutter, a still one once.
const {chromium} = require('playwright'); const path = require('path');
const [query, secs, fps, subs, t0] = [process.argv[2], +process.argv[3], +(process.argv[4] || 30), +(process.argv[5] || 1), +(process.argv[6] || 0)];
(async () => {
  const b = await chromium.launch();
  const pg = await b.newPage({viewport: {width: 1920, height: 1080}, deviceScaleFactor: 1});
  pg.on('pageerror', e => process.stderr.write('pageerror ' + e.message + '\n'));
  await pg.goto('file://' + path.join(__dirname, 'ident.html') + '?' + query);
  await pg.evaluate(() => window.ready);
  const n = Math.max(1, Math.round(secs * fps)), u32 = v => { const x = Buffer.alloc(4); x.writeUInt32LE(v); return x; };
  const shot = () => pg.screenshot({type: 'png', omitBackground: true});
  for (let i = 0; i < n; i++) {
    const t = t0 + i / fps, meta = (await pg.evaluate(t => window.frameAt(t), t)) || {};
    const k = meta.moving && subs > 1 ? subs : 1, shots = [await shot()];
    for (let j = 1; j < k; j++) { await pg.evaluate(t => window.frameAt(t), t + (j / k) * (0.5 / fps)); shots.push(await shot()); }
    const m = Buffer.from(JSON.stringify(meta));
    process.stdout.write(Buffer.concat([u32(k), u32(m.length), m, ...shots.flatMap(p => [u32(p.length), p])]));
  }
  await b.close();
})();
