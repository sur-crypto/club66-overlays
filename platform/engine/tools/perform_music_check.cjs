// Check: perform_music.cjs's analyser against Chromium's own AnalyserNode (fftSize 2048, smoothing 0), on the same
// samples, at 81 moments in 8 s. node perform_music_check.cjs <mono f32le 48 kHz>  (e.g. perform/groove.py's loop)
// 1 Jan 2027: worst bin 0.0013 dB, mean 0.0003 dB.
const {chromium} = require('playwright');
const fs = require('node:fs');
const {spectrum, N} = require('./perform_music.cjs');
(async () => {
  const pcm = new Float32Array(fs.readFileSync(process.argv[2]).buffer.slice(0));
  const rate = 48000, take = pcm.subarray(0, rate * 8);
  const b = await chromium.launch(); const pg = await b.newPage();
  const out = await pg.evaluate(async ({data, rate, N}) => {
    const x = new Float32Array(data), ctx = new OfflineAudioContext(1, x.length, rate);
    const buf = ctx.createBuffer(1, x.length, rate); buf.copyToChannel(x, 0);
    const src = ctx.createBufferSource(); src.buffer = buf;
    const an = ctx.createAnalyser(); an.fftSize = N; an.smoothingTimeConstant = 0;
    src.connect(an); an.connect(ctx.destination);
    const res = [];
    for (let q = 24; q * 128 < x.length - 128; q += 37) {        // every 37 render quanta (~99 ms)
      ctx.suspend(q * 128 / rate).then(() => { const s = new Float32Array(N / 2); an.getFloatFrequencyData(s); res.push([q * 128, Array.from(s)]); ctx.resume(); });
    }
    src.start(); await ctx.startRendering(); return res;
  }, {data: Array.from(take), rate, N});
  await b.close();
  let worst = 0, n = 0, sumd = 0;
  const mine = new Float32Array(N / 2);
  for (const [end, theirs] of out) {
    // the analyser's window at a suspend: the N samples before the quantum it stops at (try the two alignments)
    let best = Infinity;
    for (const e of [end, end + 128]) {
      spectrum(take.subarray(e - N, e), mine);
      let d = 0, c = 0;
      for (let k = 1; k < N / 2; k++) if (theirs[k] > -100) { d = Math.max(d, Math.abs(theirs[k] - mine[k])); c++; }
      best = Math.min(best, d);
    }
    worst = Math.max(worst, best); sumd += best; n++;
  }
  console.log(`frames ${n}, worst bin difference ${worst.toFixed(4)} dB, mean of worst ${(sumd / n).toFixed(4)} dB`);
  process.exit(worst < 0.05 ? 0 : 1);
})();
