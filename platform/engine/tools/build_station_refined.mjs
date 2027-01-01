// Refined station screens (design pass, 11 December): builds slate.png, starting.mp4, loop.mp4, end.mp4 from
// platform/engine/station/station.html into a SEPARATE folder (default ../assets-refined), so the current assets are
// untouched until the Director chooses. Same seek-and-capture method as build_station_assets.mjs.
// The words come from the event record (Director: be smart with the event's data), not a baked-in series name:
// the portal's public API, the current or next event, or --event <slug>. Without one, a neutral station default.
//   node platform/engine/tools/build_station_refined.mjs [outdir] [--event 2026-12-18] [--portal https://sync.club66.tv]
// --look red: the red look's versions (starting-red.mp4, loop-red.mp4, end-red.mp4) beside the others, which are left
// as they are, and no slate (the safe slate stays the same in every look). The manifest names them under "looks".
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
const LOOK = opt('--look');
if (LOOK && LOOK !== 'red') throw new Error(`unknown look ${LOOK}`);
const SUFFIX = LOOK ? `-${LOOK}` : '';

// The event: --event <slug>, else the station's current or next event; never invented.
async function eventRecord() {
  // A one-off broadcast with no event record (Director, 1 Jan 2027: the New Year stream): --title and --starts give the
  // words directly, in the station's time zone: --title "NEW YEAR" --starts 2027-01-01T17:00:00-08:00
  if (opt('--title')) return { slug: 'manual', title: opt('--title'), starts_at: opt('--starts') || null, timezone: 'America/Los_Angeles' };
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
const PAGE = pathToFileURL(join(here, '../station/station-event.html')).href;
const FPS = 30;
mkdirSync(out, { recursive: true });
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });

async function screen(s) {
  await page.goto(PAGE);
  await page.evaluate((s) => window.setScreen(s), { ...s, red: LOOK === 'red' });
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
// HD colour, converted and tagged: ffmpeg's default (BT.601, untagged) is read as BT.709 by GStreamer for HD, which
// turned the red look's #FF1717 into #FF2C10 on air. Black, white and grey are the same either way.
const BT709 = ['-vf', 'scale=out_color_matrix=bt709:out_range=tv', '-colorspace', 'bt709', '-color_primaries', 'bt709',
  '-color_trc', 'bt709', '-color_range', 'tv'];
function encode(dir, name) {   // silent stereo track, as the original assets
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-framerate', String(FPS), '-i', join(dir, 'f%04d.png'),
    '-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo', '-shortest', ...BT709, '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18',
    '-g', String(FPS * 2), '-c:a', 'aac', '-b:a', '64k', '-movflags', '+faststart', join(out, `${name}${SUFFIX}.mp4`)]);
  rmSync(dir, { recursive: true, force: true });
}

// Screens (Director-approved 11 Dec): an extension of the event's own flyer. CLUB66 in bold type, the event title huge and
// left-aligned, one data line: an em dash between parts, except next to the flyer's own "2024—" (a middle dot there). Starting and end stack the title like the flyer;
// intermission and slate keep it on one line so the "Next set" card has the lower left. Static: no motion needed.
const SINCE = '2024\u2014';                     // the station's own line on the flyer
const time = ev && ev.starts_at ? new Intl.DateTimeFormat('en-GB', { timeZone: ev.timezone || 'America/Los_Angeles',
  hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date(ev.starts_at)) + ' PT' : '';
const T = TITLE || 'CLUB66.TV';
const still = async (name, s) => {             // a held frame as a 14 s loop (same length as the originals)
  await screen(s);
  const dir = join(out, `.f-${name}`);
  rmSync(dir, { recursive: true, force: true }); mkdirSync(dir, { recursive: true });
  await page.screenshot({ path: join(dir, 'f0000.png') });
  execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-loop', '1', '-framerate', String(FPS), '-t', '14', '-i', join(dir, 'f0000.png'),
    '-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo', '-shortest', ...BT709, '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', '-tune', 'stillimage',
    '-g', String(FPS * 2), '-c:a', 'aac', '-b:a', '64k', '-movflags', '+faststart', join(out, `${name}${SUFFIX}.mp4`)]);
  rmSync(dir, { recursive: true, force: true });
  console.log(`${name}${SUFFIX}.mp4`);
};
const DASH = (...xs) => xs.filter(Boolean).join(' \u2014 ');   // Director: the long dash between parts
if (!LOOK) {
  await screen({ title: T, line: DASH('Back shortly', '<span class=dim>Stay tuned</span>'), stack: false });
  await page.screenshot({ path: join(out, 'slate.png') });
  console.log('slate.png');
}
// Bottom right: the engine draws "Next set" bottom left over Starting soon (found on the rehearsal candidate, 11 Dec).
await still('starting', { title: T, line: DASH(date, time), stack: true, right: true });
// Intermission in motion (Director, 11 Dec): the title as one huge band running off both edges, one repeat per 14 s.
await screen({ title: T, line: 'Back shortly', stack: false });
await page.evaluate(() => window.setMotion(330));
console.log(`loop${SUFFIX}.mp4`, await frames(join(out, '.f-loop'), 14)); encode(join(out, '.f-loop'), 'loop');
await still('end', { title: T, line: LINE('Thank you', `<span class=dim>${SINCE}</span>`), stack: true });
await browser.close();
