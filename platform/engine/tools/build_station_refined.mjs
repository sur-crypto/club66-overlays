// Refined station screens (design pass, 11 December): builds slate.png, starting.mp4, loop.mp4, end.mp4 from
// platform/engine/station/station.html into a SEPARATE folder (default ../assets-refined), so the current assets are
// untouched until the Director chooses. Same seek-and-capture method as build_station_assets.mjs.
// The words come from the event record (Director: be smart with the event's data), not a baked-in series name:
// the portal's public API, the current or next event, or --event <slug>. Without one, a neutral station default.
//   node platform/engine/tools/build_station_refined.mjs [outdir] [--event 2026-12-18] [--portal https://sync.club66.tv]
import { createRequire } from 'node:module';
import { execFileSync } from 'node:child_process';
import { mkdirSync, rmSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const { chromium } = createRequire(import.meta.url)('playwright');
const here = dirname(fileURLToPath(import.meta.url));
const argv = process.argv.slice(2);
const opt = (k) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : null; };
const out = resolve(argv[0] && !argv[0].startsWith('--') ? argv[0] : join(here, '../assets-refined'));
const PORTAL = opt('--portal') || process.env.CLUB66_PORTAL_URL || 'https://sync.club66.tv';

// The event: --event <slug>, else the station's current or next event; never invented.
async function eventRecord() {
  try {
    const slug = opt('--event');
    const r = await fetch(slug ? `${PORTAL}/public/v1/events/${encodeURIComponent(slug)}` : `${PORTAL}/public/v1/station`);
    if (!r.ok) throw new Error(`portal ${r.status}`);
    const j = await r.json();
    return slug ? (j.event || j) : (j.event || j.next);
  } catch (e) { console.log(`no event record (${e.message}): station default wording`); return null; }
}
const ev = await eventRecord();
// One date format on air: 18.12.2026 (Director, 11 Dec), in the event's own time zone.
const date = ev && ev.starts_at ? new Intl.DateTimeFormat('en-GB', { timeZone: ev.timezone || 'America/Los_Angeles',
  day: '2-digit', month: '2-digit', year: 'numeric' }).format(new Date(ev.starts_at)).replaceAll('/', '.') : '';
const TITLE = ev ? [ev.title, ev.edition ? `No. ${ev.edition}` : ''].filter(Boolean).join(' ') : '';
const LINE = (...xs) => xs.filter(Boolean).join(' · ');
console.log(ev ? `event: ${ev.slug} ${TITLE} ${date}` : 'event: none');
const PAGE = pathToFileURL(join(here, '../station/station.html')).href;
const FPS = 30;
mkdirSync(out, { recursive: true });
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });

async function screen(s) {
  await page.goto(PAGE);
  await page.evaluate((s) => window.setScreen(s), s);
  await page.evaluate(() => document.fonts.ready);
}
async function seek(t) {
  await page.evaluate((t) => { for (const a of document.getAnimations()) { a.pause(); a.currentTime = t; } }, t);
}
async function frames(dir, seconds, start = 0) {
  rmSync(dir, { recursive: true, force: true }); mkdirSync(dir, { recursive: true });
  const n = Math.round(seconds * FPS);
  for (let i = 0; i < n; i++) {
    await seek(start + (i * 1000) / FPS);
    await page.screenshot({ path: join(dir, `f${String(i).padStart(4, '0')}.png`) });
  }
  return n;
}
function encode(dir, name) {   // silent stereo track, as the original assets
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-framerate', String(FPS), '-i', join(dir, 'f%04d.png'),
    '-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo', '-shortest', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18',
    '-g', String(FPS * 2), '-c:a', 'aac', '-b:a', '64k', '-movflags', '+faststart', join(out, `${name}.mp4`)]);
  rmSync(dir, { recursive: true, force: true });
}

// Slate: settled, no motion (shown after Kill, Dump or a failure).
await screen({ head: 'We’ll be right back', sub: LINE('Stay tuned', TITLE), dots: false, still: true });
await page.screenshot({ path: join(out, 'slate.png') });
console.log('slate.png');

// Starting soon and end: 14 s (one full drift cycle) so the loop closes.
await screen({ head: 'Starting soon', sub: LINE(TITLE, date, 'club66.tv'), dots: true });
console.log('starting.mp4', await frames(join(out, '.f-starting'), 14)); encode(join(out, '.f-starting'), 'starting');
await screen({ head: 'Thank you for tuning in', sub: LINE(TITLE, 'club66.tv'), dots: false });
console.log('end.mp4', await frames(join(out, '.f-end'), 14)); encode(join(out, '.f-end'), 'end');

// Intermission: two cards over one continuous 14 s drift, crossfaded inside it, so the loop is seamless.
await screen({ head: 'Next set loading', sub: LINE(TITLE, 'Back shortly'), dots: true });
await frames(join(out, '.f-a'), 14);
await screen({ head: 'We’ll be right back', sub: LINE(TITLE, 'Stay tuned'), dots: true });
await frames(join(out, '.f-b'), 14);
execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-framerate', String(FPS), '-i', join(out, '.f-a', 'f%04d.png'),
  '-framerate', String(FPS), '-i', join(out, '.f-b', 'f%04d.png'), '-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo',
  // card A 0-5.5 s, fade to B by 7 s, B to 12.5 s, fade back to A by 14 s: frame 0 and 14 s are both card A
  '-filter_complex', "[0][1]blend=all_expr='A*(1-clip((T-5.5)/1.5,0,1)*(1-clip((T-12.5)/1.5,0,1)))+B*clip((T-5.5)/1.5,0,1)*(1-clip((T-12.5)/1.5,0,1))',format=yuv420p[v]",
  '-map', '[v]', '-map', '2:a', '-shortest', '-c:v', 'libx264', '-crf', '18', '-g', String(FPS * 2), '-c:a', 'aac', '-b:a', '64k',
  '-movflags', '+faststart', join(out, 'loop.mp4')]);
rmSync(join(out, '.f-a'), { recursive: true, force: true }); rmSync(join(out, '.f-b'), { recursive: true, force: true });
console.log('loop.mp4 (two cards, 14 s)');
await browser.close();
