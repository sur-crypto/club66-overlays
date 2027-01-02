// PERFORM's analog chain played by a mix, offline, frame by frame as PERFORM plays it live (Director, 1 Jan 2027:
// "isn't it supposed to be live with the music?"). The instrument's own code does the listening and the moving:
//   - the analyser: the spectrum of the latest 2048 samples, no smoothing (performance.js: fftSize 2048,
//     smoothingTimeConstant 0), computed as the Web Audio standard defines getFloatFrequencyData: Blackman window
//     (alpha 0.16), FFT, magnitude over N, dB;
//   - the ear: listen.js (BASS, MIDS, HATS) with its defaults; the gate held, as for a track with a steady tempo;
//   - the knobs: controls.js modulate(), BASS, MIDS and HATS each on a knob with a depth, as PRO's three bands;
//   - H AUDIO and V AUDIO: the sound itself on the deflection, the last 526 lines of it (performance.js yokeAudio).
// Frames: 752x240 RGBA in on stdin, 736x240 RGBA out on stdout, 30 fps (perform_bend.cjs's format).
//   node perform_music.cjs <perform dir> <mix.f32> '<json>'
// mix.f32: the mix as raw 32-bit float mono, the analyser's down-mix of stereo (0.5 L + 0.5 R):
//   ffmpeg -i mix.wav -af "pan=mono|c0=0.5*c0+0.5*c1" -ar 48000 -f f32le mix.f32
// json: {"rate":48000, "start":<s in the mix at frame 0>, "base":{sliders}, "bass":["bend",80], "mids":[...],
//        "hats":[...], "hits":{"tear":[[from,to]]}, "trace":"<file>",
//        "parts":[{"from":s,"to":s,"base":{...},"bass":[...]}]}: a stretch of the programme with its own setting, e.g. a
//        gentler kick over a saturated red picture (the Sun: bend 80 flashed red 6-7 times a second; 25 passes).
//        trace writes t, bass, mids, hats, bend a frame.
//        "skip":[[from,to]]: stretches where only the clean picture is shown; the ear still listens every frame (its
//        running references stay true), but the chain is not run and a blank frame keeps the stream in step.
const fs = require('node:fs'), path = require('node:path');
const N = 2048, FPS = 30;
// The analyser (Web Audio: getFloatFrequencyData with smoothingTimeConstant 0).
const win = new Float64Array(N);
for (let i = 0; i < N; i++) win[i] = 0.42 - 0.5 * Math.cos(2 * Math.PI * i / N) + 0.08 * Math.cos(4 * Math.PI * i / N);
const re = new Float64Array(N), im = new Float64Array(N), rev = new Uint32Array(N);
for (let i = 0, bits = Math.log2(N); i < N; i++) { let r = 0; for (let b = 0; b < bits; b++) r |= ((i >> b) & 1) << (bits - 1 - b); rev[i] = r; }
function spectrum(x, out) {
  for (let i = 0; i < N; i++) { re[rev[i]] = x[i] * win[i]; im[rev[i]] = 0; }
  for (let size = 2; size <= N; size *= 2) {
    const half = size / 2, step = -2 * Math.PI / size;
    for (let s = 0; s < N; s += size) for (let j = 0; j < half; j++) {
      const c = Math.cos(step * j), sn = Math.sin(step * j), a = s + j, b = a + half;
      const tr = re[b] * c - im[b] * sn, ti = re[b] * sn + im[b] * c;
      re[b] = re[a] - tr; im[b] = im[a] - ti; re[a] += tr; im[a] += ti;
    }
  }
  for (let k = 0; k < N / 2; k++) out[k] = 20 * Math.log10(Math.hypot(re[k], im[k]) / N);
  return out;
}
// H/V AUDIO: the last 526 lines of the sound (performance.js yokeAudio).
const lines = new Float32Array(526);
function yoke(x, rate) {
  const per = rate / (59.94 * 262.5);
  for (let l = 0; l < 526; l++) {
    const a = N - (526 - l) * per; let s = 0, c = 0;
    for (let i = Math.max(0, Math.ceil(a)); i < a + per && i < N; i++) { s += x[i]; c++; }
    lines[l] = c ? s / c : 0;
  }
  return lines;
}

function main() {
const [dir, mixPath, json] = process.argv.slice(2);
const cfg = JSON.parse(json || '{}');
const {signalChain} = require(path.join(dir, 'signal.js'));
const {listener, listenDefaults} = require(path.join(dir, 'listen.js'));
const {ranges, modulate} = require(path.join(dir, 'controls.js'));
const RATE = cfg.rate || 48000, START = cfg.start || 0;
// The sliders: each one's default (controls.js ranges), then the clean base perform_bend.cjs uses, then the look.
const p = {};
for (const [k, r] of Object.entries(ranges)) if (Array.isArray(r)) p[k] = r[2];
const keys = ['timebase','wow','jitter','snow','weakSync','ghost','hum','tracking','afc','vhold','hhold','crease','framesync',
  'interference','bend','vbend','tapeNoise','tapeSpeed','deviation','hAudio','vAudio','audio','shuttle','sharpness','bentSignal',
  'rfBeat','killer','drive','freq','resonance','clipLevel','loopGain','loopDelay','swing','colourMix','palette','colourBands',
  'colourSoft','colourStep','colourRate','fader','bMode','aspect'];
for (const k of keys) if (!(k in p)) p[k] = 0;
Object.assign(p, {afc:30,vhold:30,hhold:30,timebase:0,wow:50,jitter:50,snow:0,weakSync:0,ghost:0,hum:0,tracking:0,crease:0,
  framesync:0,interference:0,bend:0,swing:0,colourStep:0}, cfg.base || {});
const hits = cfg.hits || {}, on = (k, t) => (hits[k] || []).some(([a, b]) => t >= a && t < b);

const fd = fs.openSync(mixPath, 'r'), mixLen = fs.fstatSync(fd).size / 4;
const raw = Buffer.alloc(N * 4), x = new Float32Array(N), spec = new Float32Array(N / 2);
function windowAt(t) {              // the latest N samples at t
  const end = Math.round(t * RATE), from = end - N;
  raw.fill(0);
  const a = Math.max(0, from), b = Math.min(mixLen, end);
  if (b > a) fs.readSync(fd, raw, (a - from) * 4, (b - a) * 4, a * 4);
  for (let i = 0; i < N; i++) x[i] = raw.readFloatLE(i * 4);
  return x;
}
const ear = listener(), settings = {...listenDefaults, hold: true};
const chain = signalChain(), IN = 752 * 240 * 4, frame = Buffer.alloc(IN), blank = Buffer.alloc(736 * 240 * 4);
const trace = cfg.trace ? [] : null;
let pos = 0, n = 0;
while (true) {
  const r = fs.readSync(0, frame, pos, IN - pos, null);
  if (!r) break;
  pos += r;
  if (pos < IN) continue;
  const t = n / FPS, w = windowAt(START + t);
  const heard = ear.step(spectrum(w, spec), RATE, 1 / FPS, settings);
  const part = (cfg.parts || []).find(q => t >= q.from && t < q.to) || {};
  let v = {...p, ...(part.base || {})};
  for (const band of ['bass', 'mids', 'hats']) {
    const knob = band in part ? part[band] : cfg[band];
    if (knob) v = modulate(v, knob[0], knob[1], heard[band]);
  }
  v.audio = v.hAudio > 0 || v.vAudio > 0 ? yoke(w, RATE) : null;
  if ((cfg.skip || []).some(([a, b]) => t >= a && t < b)) fs.writeSync(1, blank);
  else {
    const screen = chain.process(new Uint8ClampedArray(frame), v, t, {roll:on('roll', t),tear:on('tear', t),track:on('track', t),rf:1,gap:0}, null);
    fs.writeSync(1, Buffer.from(screen.buffer, screen.byteOffset, screen.byteLength));
  }
  if (trace) trace.push([+t.toFixed(3), +heard.bass.toFixed(3), +heard.mids.toFixed(3), +heard.hats.toFixed(3), +v.bend.toFixed(1)]);
  n++; pos = 0;
}
if (trace) fs.writeFileSync(cfg.trace, JSON.stringify(trace));
process.stderr.write(`fields ${n}\n`);
}
module.exports = {spectrum, yoke, N};
if (require.main === module) main();
