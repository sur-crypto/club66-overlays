// Reads the Master Control programme clock as an operator sees it; optional screenshot. Used by timeline_check.
const { chromium } = require('playwright');
(async () => {
  const [url, shot] = process.argv.slice(2);
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1600, height: 1000 } });
  const errs = []; p.on('pageerror', e => errs.push(e.message));
  // Ready when the clock shows the engine's schedule, not on the 'load' event: Master Control's live pictures are fetched
  // by script continuously and also hold 'load' back on a busy machine, though the operator never waits for them.
  await p.goto(url, { waitUntil: 'domcontentloaded' });
  await p.waitForFunction(() => { const m = document.getElementById('cn-music'); return m && m.textContent.trim() && m.textContent.trim() !== '—'; },
                          null, { timeout: 30000 });
  await p.waitForTimeout(1000);
  const step = await p.evaluate(() => { const out = {};
    for (const f of ['render', 'renderPartner', 'renderClock']) { try { window[f](); out[f] = 'ok'; } catch (e) { out[f] = e.message; } } return out; });
  errs.push(...Object.entries(step).filter(([, v]) => v !== 'ok').map(([k, v]) => k + ': ' + v));
  const r = await p.evaluate(() => ({ music: document.getElementById('cn-music').textContent, visual: document.getElementById('cn-visual').textContent,
    music_next: document.getElementById('cn-music-next').textContent, blocks: document.querySelectorAll('#lanes .blk').length,
    current_blocks: document.querySelectorAll('#lanes .blk.cur').length, playhead: !!document.querySelector('#lanes .ph') }));
  if (shot) { const el = await p.$('#clock'); await el.screenshot({ path: shot }); }
  console.log(JSON.stringify({ ...r, errors: errs }));
  await b.close();
})();
