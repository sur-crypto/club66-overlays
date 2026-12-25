// node platform/engine/tools/build_two_years_band.mjs <outdir> "TWO YEARS" [red|black|white]
// Set version of the red intermission screen (Director, 18 Dec): the TWO YEARS band running, CLUB66.TV in place of
// "Back shortly", silent, 42 s (three seamless 14 s repeats; the engine's 30 s dwell never restarts it).
import { createRequire } from 'node:module';
import { execFileSync } from 'node:child_process';
import { mkdirSync, rmSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
const { chromium } = createRequire('/home/user/club66-overlays/platform/engine/tools/x.mjs')('playwright');
const out = process.argv[2], TITLE = process.argv[3], LOOK = process.argv[4] || 'red';
const PAGE = pathToFileURL('/home/user/club66-overlays/platform/engine/station/station-event.html').href;
const FPS = 30, dir = out + '/.f';
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
await page.goto(PAGE);
await page.evaluate((s) => window.setScreen(s), { title: TITLE, line: 'CLUB66.TV', stack: false, red: LOOK === 'red' });
if (LOOK === 'white') await page.addStyleTag({ content: 'html, body { background: #fff !important; color: #000 !important; }' });
await page.evaluate(() => document.fonts.ready);
await page.evaluate(() => window.setMotion(330));
rmSync(dir, { recursive: true, force: true }); mkdirSync(dir, { recursive: true });
for (let i = 0; i < 14 * FPS; i++) {
  await page.evaluate((t) => { for (const a of document.getAnimations()) { a.pause(); a.currentTime = t; } }, (i * 1000) / FPS);
  await page.screenshot({ path: `${dir}/f${String(i).padStart(4, '0')}.png` });
}
await browser.close();
execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-stream_loop', '2', '-framerate', String(FPS), '-i', `${dir}/f%04d.png`,
  '-vf', 'scale=out_color_matrix=bt709:out_range=tv', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
  '-color_range', 'tv', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '18', '-g', String(FPS * 2), '-an',
  '-movflags', '+faststart', `${out}/two-years-band${LOOK === 'red' ? '' : '-' + LOOK}.mp4`]);
rmSync(dir, { recursive: true, force: true });
console.log('done');
