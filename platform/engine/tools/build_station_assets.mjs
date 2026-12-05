// Build the engine's station assets from the CLUB66 overlay pages at the repo root.
//
//   node platform/engine/tools/build_station_assets.mjs [outDir] [--artists "ILLÉ,DJ Dan,..."]
//
// Produces in outDir (default platform/engine/assets):
//   slate.png                 safe slate: logo on the brand background, no text, no motion
//   starting.mp4  loop.mp4  end.mp4   seamless 1080p30 loops of the starting-soon,
//                             intermission and end screens (silent AAC track)
//   gfx-bug.png               corner logo bug (cropped)
//   gfx-card-<slug>.png       "Now Playing" card per artist (cropped)
//   manifest.json             what the engine loads, with on-screen positions
//
// Frames are rendered deterministically: every CSS animation on the page is paused and
// stepped to an exact time per frame, so loops are clean at exactly 30 fps.
// Needs Node, Playwright (Chromium) and ffmpeg.
import { createRequire } from 'node:module';
import { mkdirSync, writeFileSync, rmSync, readdirSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const here = dirname(fileURLToPath(import.meta.url));
const repo = resolve(here, '../../..');
const args = process.argv.slice(2);
const out = resolve(args[0] && !args[0].startsWith('--') ? args[0] : join(here, '../assets'));
const ai = args.indexOf('--artists');
const ARTISTS = (ai >= 0 ? args[ai + 1] : 'ILLÉ,DJ Dan,Hurricane Richard,If You Moustache,Jackie C,ParadiseXClub')
  .split(',').map(s => s.trim()).filter(Boolean);

// Channel wording replaces the 29 May 2026 Vendome / Arcadia event details.
const META = ['Friday Sessions', 'club66.tv'];
const CARD_SUB = 'Club66  ·  Friday Sessions  ·  club66.tv';
const FPS = 30;

mkdirSync(out, { recursive: true });
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });

async function open(file, { background = null, edits = null } = {}) {
  await page.goto(pathToFileURL(join(repo, file)).href);
  await page.evaluate(({ background, meta }) => {
    if (background) document.documentElement.style.background = background;
    // Event details -> channel wording.
    const items = [...document.querySelectorAll('.meta-item')];
    const seps = [...document.querySelectorAll('.meta-sep')];
    items.forEach((el, i) => { if (i < meta.length) el.textContent = meta[i]; else el.remove(); });
    seps.forEach((el, i) => { if (i >= meta.length - 1) el.remove(); });
  }, { background, meta: META });
  if (edits) await page.evaluate(edits);
  await page.evaluate(() => document.fonts.ready);
}

// Pause every animation (pseudo-elements included) and set them all to time t (ms).
async function seek(t) {
  await page.evaluate((t) => {
    for (const a of document.getAnimations()) { a.pause(); a.currentTime = t; }
  }, t);
}

async function loop(name, file, { start, seconds, edits }) {
  const dir = join(out, `.frames-${name}`);
  rmSync(dir, { recursive: true, force: true });
  mkdirSync(dir, { recursive: true });
  await open(file, { background: '#060606', edits });
  const n = Math.round(seconds * FPS);
  for (let i = 0; i < n; i++) {
    await seek(start + (i * 1000) / FPS);
    await page.screenshot({ path: join(dir, `f${String(i).padStart(4, '0')}.png`) });
  }
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-framerate', String(FPS), '-i', join(dir, 'f%04d.png'),
    '-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo', '-shortest',
    '-c:v', 'libx264', '-preset', 'slow', '-crf', '20', '-tune', 'grain', '-pix_fmt', 'yuv420p',
    '-g', String(FPS * 2), '-c:a', 'aac', '-b:a', '64k', '-movflags', '+faststart', join(out, `${name}.mp4`)]);
  rmSync(dir, { recursive: true, force: true });
  console.log(`${name}.mp4  ${n} frames`);
}

// Transparent overlay -> PNG cropped to its visible area, with position for the compositor.
async function graphic(id, file, edits, label) {
  await open(file, { edits });
  await seek(5000);                       // entrance animations finished
  const buf = await page.screenshot({ omitBackground: true });
  const box = await page.evaluate(() => {
    // Union of the visible elements' boxes, padded for shadows.
    let x0 = 1920, y0 = 1080, x1 = 0, y1 = 0;
    for (const el of document.body.querySelectorAll('*')) {
      const r = el.getBoundingClientRect();
      if (r.width < 2 || r.height < 2 || r.width >= 1900) continue;
      x0 = Math.min(x0, r.left); y0 = Math.min(y0, r.top); x1 = Math.max(x1, r.right); y1 = Math.max(y1, r.bottom);
    }
    const pad = 24;
    return { x: Math.max(0, Math.floor(x0 - pad)), y: Math.max(0, Math.floor(y0 - pad)),
             w: Math.ceil(Math.min(1920, x1 + pad) - Math.max(0, x0 - pad)),
             h: Math.ceil(Math.min(1080, y1 + pad) - Math.max(0, y0 - pad)) };
  });
  const full = join(out, `.${id}-full.png`);
  writeFileSync(full, buf);
  const fileOut = `gfx-${id.replace(':', '-')}.png`;
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-i', full, '-vf', `crop=${box.w}:${box.h}:${box.x}:${box.y}`,
    join(out, fileOut)]);
  rmSync(full);
  console.log(`${fileOut}  ${box.w}x${box.h} at ${box.x},${box.y}`);
  return { file: fileOut, x: box.x, y: box.y, width: box.w, height: box.h, label };
}

const slug = s => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

// Safe slate: end screen without its headline, settled, grain at a fixed frame.
await open('club66-end-screen.html', { background: '#060606',
  edits: () => document.querySelectorAll('.headline').forEach(e => e.remove()) });
await seek(5000);
await page.screenshot({ path: join(out, 'slate.png') });
console.log('slate.png');

// Logo (as embedded in the overlay pages) for the Master Control header.
await open('club66-video-overlay.html');
const logo = await page.evaluate(() => document.querySelector('img').src);
writeFileSync(join(out, 'logo.png'), Buffer.from(logo.split(',')[1], 'base64'));
console.log('logo.png');

// Loops: start after the entrance animations so every frame is a settled frame.
// starting: logo "breathe" cycle is 7 s -> 14 s loop. loop: dots cycle 1.8 s -> 7.2 s. end: static + grain -> 4 s.
await loop('starting', 'club66-starting-soon.html', { start: 4000, seconds: 14 });
await loop('loop', 'club66-intermission.html', { start: 4000, seconds: 7.2,
  edits: () => document.querySelectorAll('.sub').forEach(e => { e.textContent = 'Back shortly'; }) });
await loop('end', 'club66-end-screen.html', { start: 4000, seconds: 4 });

// Graphics.
const graphics = {};
graphics['bug'] = await graphic('bug', 'club66-video-overlay.html', null, 'CLUB66 logo');
for (const name of ARTISTS) {
  const id = `card:${slug(name)}`;
  graphics[id] = await graphic(id, 'club66-card-ille.html', `(() => {
      document.querySelector('.artist-name').textContent = ${JSON.stringify(name)};
      document.querySelector('.card-sub').textContent = ${JSON.stringify(CARD_SUB)};
    })()`, name);
}

const manifest = {
  generated: new Date().toISOString(),
  source: 'club66-overlays repo root pages',
  slate: 'slate.png',
  logo: 'logo.png',
  station: {
    'station:starting': { file: 'starting.mp4', label: 'Starting soon' },
    'station:loop': { file: 'loop.mp4', label: 'Intermission' },
    'station:end': { file: 'end.mp4', label: 'End screen' },
  },
  graphics,
};
writeFileSync(join(out, 'manifest.json'), JSON.stringify(manifest, null, 2) + '\n');
for (const f of readdirSync(out)) if (f.startsWith('.')) rmSync(join(out, f), { recursive: true, force: true });
console.log(`manifest.json  ${Object.keys(graphics).length} graphics`);
await browser.close();
