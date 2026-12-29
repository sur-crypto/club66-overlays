// node shoot.cjs '<query>' <seconds> <fps> <sub> [t0]  ->  stdout: per frame, per sub-frame: [u32 meta len][meta json][u32 png len][png]
// Renders sets.html at exact times (a virtual clock: no real-time playback), sub-frames spread over a 180° shutter.
const {chromium} = require('playwright'); const path = require('path');
const [query, secs, fps, sub, t0] = [process.argv[2], +process.argv[3], +(process.argv[4] || 30), +(process.argv[5] || 1), +(process.argv[6] || 0)];
(async () => {
  const b = await chromium.launch();
  const pg = await b.newPage({viewport: {width: 1920, height: 1080}, deviceScaleFactor: 1});
  pg.on('pageerror', e => process.stderr.write('pageerror ' + e.message + '\n'));
  await pg.goto('file://' + path.join(__dirname, 'sets.html') + '?' + query);
  await pg.evaluate(() => window.ready);
  const n = Math.max(1, Math.round(secs * fps)), u32 = v => { const x = Buffer.alloc(4); x.writeUInt32LE(v); return x; };
  for (let i = 0; i < n; i++) for (let k = 0; k < sub; k++) {
    const t = t0 + i / fps + (sub > 1 ? (k / sub) * (0.5 / fps) : 0);
    const meta = Buffer.from(JSON.stringify(await pg.evaluate(t => window.frameAt(t), t) || {}));
    const png = await pg.screenshot({type: 'png'});
    process.stdout.write(Buffer.concat([u32(meta.length), meta, u32(png.length), png]));
  }
  await b.close();
})();
