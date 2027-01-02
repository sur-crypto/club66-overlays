// Run a video through PERFORM's composite signal chain, offline (the analog instrument: feature/perform-analog-lab,
// platform/engine/perform/signal.js). 752x240 RGBA frames in on stdin, 736x240 RGBA out on stdout, 30 fps.
//   ffmpeg -i in.mp4 -vf scale=752:240:flags=area,format=rgba -f rawvideo - \
//     | node perform_bend.cjs <perform dir> '<json overrides>' ['<hits json>'] ['<curves json>'] \
//     | ffmpeg -f rawvideo -pix_fmt rgba -s 736x240 -framerate 30 -i - -vf scale=1920:1080:flags=bicubic out.mp4
// Overrides set the instrument's sliders (controls.js gives each one's default); hits are momentary faults a performer
// strikes: {"tear":[[from_s, to_s]], "roll":[...], "track":[...]}. With no hits, the character runs steadily.
const fs = require('node:fs'), path = require('node:path');
const dir = process.argv[2], over = JSON.parse(process.argv[3] || '{}');
const hits = JSON.parse(process.argv[4] || '{}');
// Curves: a slider moved over time, {"bend": [[t, value], ...]} (seconds), straight lines between the points and held
// past the ends; e.g. the bend's green and magenta lines swept in and out (Director, 1 Jan 2027: "showcase it").
const curves = JSON.parse(process.argv[5] || '{}');
const at = (pts, t) => { if (t <= pts[0][0]) return pts[0][1]; for (let i = 1; i < pts.length; i++) if (t <= pts[i][0]) {
  const [t0, v0] = pts[i - 1], [t1, v1] = pts[i]; return v0 + (v1 - v0) * (t - t0) / (t1 - t0); } return pts[pts.length - 1][1]; };
const on = (k, t) => (hits[k] || []).some(([a, b]) => t >= a && t < b);
const {signalChain} = require(path.join(dir, 'signal.js'));
const src = fs.readFileSync(path.join(dir, 'controls.js'), 'utf8');
const p = {};
for (const m of src.matchAll(/(\w+):\[(-?[\d.]+),(-?[\d.]+),(-?[\d.]+)\]/g)) p[m[1]] = +m[4];   // each slider's default
const keys = ['timebase','wow','jitter','snow','weakSync','ghost','hum','tracking','afc','vhold','hhold','crease','framesync',
  'interference','bend','vbend','tapeNoise','tapeSpeed','deviation','hAudio','vAudio','audio','shuttle','sharpness','bentSignal',
  'rfBeat','killer','drive','freq','resonance','clipLevel','loopGain','loopDelay','swing','colourMix','palette','colourBands',
  'colourSoft','colourStep','colourRate','fader','bMode','aspect'];
for (const k of keys.filter(k => !(k in p))) p[k] = 0;
Object.assign(p, {afc:30,vhold:30,hhold:30,timebase:0,wow:50,jitter:50,snow:0,weakSync:0,ghost:0,hum:0,tracking:0,crease:0,
  framesync:0,interference:0,bend:0,swing:0,colourStep:0}, over);   // a clean base, then the overrides
const chain = signalChain(), IN = 752 * 240 * 4;
const frame = Buffer.alloc(IN); let pos = 0, n = 0;
while (true) {
  const r = fs.readSync(0, frame, pos, IN - pos, null);
  if (!r) break;
  pos += r;
  if (pos === IN) {
    const t = n / 30;
    for (const [k, pts] of Object.entries(curves)) p[k] = at(pts, t);
    const screen = chain.process(new Uint8ClampedArray(frame), p, t, {roll:on('roll', t),tear:on('tear', t),track:on('track', t),rf:1,gap:0}, null);
    fs.writeSync(1, Buffer.from(screen.buffer, screen.byteOffset, screen.byteLength));
    n++; pos = 0;
  }
}
process.stderr.write(`fields ${n}\n`);
