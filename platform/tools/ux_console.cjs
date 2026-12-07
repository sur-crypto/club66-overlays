// Master Control (UX addendum 03, UX-04): preview bus, Take, tally, lasting command state, stable layout.
//   run through tools/ux_console_check.py (it starts the engine)
const { chromium } = require('playwright');
const [E, out] = process.argv.slice(2);
const res = {};
const state = async () => (await (await fetch(E + '/state')).json());
const until = async (fn, ms = 6000) => { const t = Date.now(); while (Date.now() - t < ms) { try { const v = await fn(); if (v) return v; } catch (e) {} await new Promise(r => setTimeout(r, 150)); } return null; };
const boxes = p => p.evaluate(() => Object.fromEntries(['.programme', 'aside', '#grid', '.pv-col'].map(q => {
  const b = document.querySelector(q).getBoundingClientRect(); return [q, [Math.round(b.x), Math.round(b.y + scrollY), Math.round(b.width)]]; })));
(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 1440, height: 900 } });
  const p = await ctx.newPage();
  const errors = []; p.on('pageerror', e => errors.push(e.message));
  await p.addInitScript(() => { window.__cls = 0; new PerformanceObserver(l => l.getEntries().forEach(e => { if (!e.hadRecentInput) { window.__cls += e.value; (window.__clsSrc = window.__clsSrc || []).push(e.value.toFixed(3) + ' ' + (e.sources || []).map(x => x.node ? (x.node.id || x.node.className || x.node.nodeName) + '@' + Math.round(x.previousRect.y) + '>' + Math.round(x.currentRect.y) + 'h' + Math.round(x.currentRect.height) : '?').join('|')); } }))
    .observe({ type: 'layout-shift', buffered: true }); });
  await p.goto(E + '/'); await p.waitForTimeout(2500);
  const ordered = await p.evaluate('ORDERED');
  const before = await state();
  const box0 = await boxes(p);

  // 1. Next-source inspection: key 2 puts the second input on the engine's preview bus; programme untouched.
  // A moving input with picture and sound (the station loop), chosen by its number key.
  const target = 'station:loop', key = String(ordered.indexOf(target) + 1);
  res.target = target + ' (key ' + key + ')';
  await p.keyboard.press(key);
  res.preview_held_by_engine = !!await until(async () => (await state()).engine.preview === target);
  const s1 = await state();
  res.preview_does_not_touch_programme = s1.engine.audio_bus === before.engine.audio_bus && s1.engine.video_bus === before.engine.video_bus;
  res.preview_tally = !!await until(() => p.evaluate(t => {
    const card = [...document.querySelectorAll('.src')][ORDERED.indexOf(t)];
    return card.classList.contains('pv') && /Preview/.test(card.querySelector('.badges').textContent);
  }, target));
  res.preview_bus_picture = !!await until(() => p.evaluate(() => { const i = document.getElementById('pv-img'); return i.naturalWidth === 960 && i.style.display !== 'none'; }));
  // The preview bus runs faster than the 2 fps thumbnails: count distinct frames over 2 s.
  const seen = new Set(); const t0 = Date.now();
  while (Date.now() - t0 < 2000) { const r = await fetch(E + '/preview-bus.jpg'); seen.add(Buffer.from(await r.arrayBuffer()).toString('base64').slice(-200)); await new Promise(r => setTimeout(r, 60)); }
  res.preview_bus_rate_fps = seen.size / 2;
  res.preview_bus_faster_than_thumbs = seen.size / 2 > 4;
  // A second console sees the same preview (one shared preview bus).
  const p2 = await (await b.newContext({ viewport: { width: 1280, height: 800 } })).newPage();
  await p2.goto(E + '/'); await p2.waitForTimeout(1500);
  res.second_console_sees_same_preview = (await p2.textContent('#pv-name')).startsWith(await p.evaluate(t => (S.sources[t].artist || S.sources[t].label), target));
  await p2.close();
  // Typing a digit in a text field never changes the preview.
  const inp = p.locator('.artist input').first();
  if (await inp.count()) { await inp.fill(''); await inp.type('3'); await p.waitForTimeout(800);
    res.digits_in_text_fields_ignored = (await state()).engine.preview === target; await p.keyboard.press('Escape'); }

  // A cued recorded set shows its opening picture on preview, and stays cued (nothing plays, nothing airs).
  await p.keyboard.press(String(ordered.indexOf('file:a') + 1));
  res.cued_set_has_preview_picture = !!await until(async () => (await state()).engine.preview === 'file:a' &&
    (await fetch(E + '/preview-bus.jpg')).status === 200 && await p.evaluate(() => document.getElementById('pv-img').naturalWidth === 960), 8000);
  const sa = await state();
  res.cued_set_stays_cued = sa.sources['file:a'].phase === 'cued' && sa.engine.video_bus !== 'file:a';
  await p.screenshot({ path: out + '/master-control-preview-cued-1440.png' });
  await p.keyboard.press(key);
  await until(async () => (await state()).engine.preview === target);

  // 2. Take: one command, acknowledged by the engine; tally follows the engine, not the button.
  await p.click('#btn-take');
  res.take_puts_preview_on_programme = !!await until(async () => { const s = (await state()).engine; return s.video_bus === target && s.audio_bus === target; });
  res.take_acknowledged_in_place = !!await until(() => p.evaluate(() => /Take · .*: confirmed by the engine/.test(document.getElementById('cmd-t').textContent)));
  res.programme_tally_on_card = !!await until(() => p.evaluate(t => { const c = [...document.querySelectorAll('.src')][ORDERED.indexOf(t)];
    return c.classList.contains('pgm') && /Picture/.test(c.textContent) && /confirmed/.test(c.querySelector('.cmd').textContent); }, target));
  res.take_disabled_when_already_on_programme = await p.evaluate(() => document.getElementById('btn-take').disabled && /On programme/.test(document.getElementById('btn-take').textContent));

  // 3. Command states that last: stale (no answer in 3 s), refused, not sent. Simulated between console and engine.
  await p.route('**/command', async r => { await new Promise(x => setTimeout(x, 4500)); await r.continue(); });
  await p.keyboard.press('1'); await p.waitForTimeout(3600);   // any preview change will do
  res.stale_shown_after_3s = /no answer from the engine after [34] s/.test(await p.textContent('#cmd-t'));
  await p.waitForTimeout(2000);
  res.late_answer_still_resolves = /confirmed by the engine/.test(await p.textContent('#cmd-t'));
  await p.unroute('**/command');
  await p.route('**/command', r => r.fulfill({ status: 409, contentType: 'application/json', body: JSON.stringify({ accepted: false, reason: 'simulated refusal' }) }));
  await p.keyboard.press('2'); await p.waitForTimeout(800);
  res.refusal_kept_with_reason = /refused \(simulated refusal\)/.test(await p.textContent('#cmd-t'));
  await p.waitForTimeout(2500);
  res.refusal_still_visible_later = /refused/.test(await p.textContent('#cmd-t'));
  await p.unroute('**/command');
  await p.route('**/command', r => r.abort());
  await p.keyboard.press('2'); await p.waitForTimeout(800);
  res.not_sent_kept = /not sent/.test(await p.textContent('#cmd-t'));
  await p.unroute('**/command');

  // 4. Stable layout while conditions come and go: stop (strip goes critical), resume, nothing moves.
  await p.click('#btn-stop');
  res.strip_shows_stop = !!await until(() => p.evaluate(() => document.getElementById('strip').classList.contains('critical') && /Output stopped/.test(document.getElementById('strip-t').textContent)));
  await p.screenshot({ path: out + '/master-control-stopped-1440.png' });
  const box1 = await boxes(p);
  await p.click('#btn-resume'); await p.click('#btn-resume');
  await until(async () => (await state()).engine.output === 'on');
  await p.waitForTimeout(1500);
  const box2 = await boxes(p);
  res.panels_did_not_move = JSON.stringify(box0) === JSON.stringify(box1) && JSON.stringify(box1) === JSON.stringify(box2);
  if (!res.panels_did_not_move) res.boxes = { box0, box1, box2 };
  res.layout_shift = await p.evaluate(() => Math.round(window.__cls * 1000) / 1000);
  res.layout_shift_ok = res.layout_shift < 0.1;
  if (!res.layout_shift_ok) res.shift_sources = await p.evaluate(() => (window.__clsSrc || []).slice(0, 12));
  // 5. Engine lost: the strip says so, and the panels still do not move.
  await p.route('**/state', r => r.abort());
  res.strip_shows_engine_lost = !!await until(() => p.evaluate(() => /Engine not responding/.test(document.getElementById('strip-t').textContent)), 8000);
  const box3 = await boxes(p);
  res.panels_did_not_move_when_engine_lost = JSON.stringify(box3) === JSON.stringify(box0);
  if (!res.panels_did_not_move_when_engine_lost) res.box_lost = box3;
  await p.unroute('**/state'); await p.waitForTimeout(1500);

  await p.keyboard.press('3'); await p.waitForTimeout(1500);
  await p.screenshot({ path: out + '/master-control-1440.png' });
  await p.setViewportSize({ width: 1920, height: 1080 }); await p.waitForTimeout(800);
  await p.screenshot({ path: out + '/master-control-1920.png' });
  const ph = await (await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, hasTouch: true })).newPage();
  await ph.goto(E + '/'); await ph.waitForTimeout(2000);
  res.phone_no_switcher_and_no_sideways_scroll = await ph.evaluate(() => getComputedStyle(document.querySelector('.pv-col')).display === 'none' &&
    document.documentElement.scrollWidth <= innerWidth + 1);
  await ph.screenshot({ path: out + '/master-control-phone-390.png' });
  // Regression: the preview gate must not stop looping station clips (they would show "Signal lost").
  const st = await state();
  res.station_clips_still_looping = Object.entries(st.sources).filter(([k, v]) => v.kind === 'station' && k !== 'station:loop' || k === 'station:loop')
    .every(([, v]) => v.video_age_s !== null && v.video_age_s < 2);
  // Second screen: view only, tally from the engine, never the operator token.
  const mv = await (await b.newContext({ viewport: { width: 1920, height: 1080 } })).newPage();
  const mvErr = []; mv.on('pageerror', e => mvErr.push(e.message));
  await mv.goto(E + '/multiview'); await mv.waitForTimeout(3000);
  const st2 = await state();
  res.multiview_tally_matches_engine = await mv.evaluate(([v, pv, a]) => {
    const tiles = [...document.querySelectorAll('.src')];
    const pgm = tiles.filter(t => t.classList.contains('pgm')).map(t => t.querySelector('.a').textContent);
    const pvw = tiles.filter(t => t.classList.contains('pvw')).map(t => t.querySelector('.a').textContent);
    const onAir = new Set([v, a].filter(x => x && !x.startsWith('safe')));      // the safe slate has no tile
    return pgm.length === onAir.size && (pv ? pvw.length === 1 : pvw.length === 0);
  }, [st2.engine.video_bus, st2.engine.preview, st2.engine.audio_bus]);
  res.multiview_has_no_controls_or_token = await mv.evaluate(() => !document.querySelector('button') && !/__C66_BOOT__|Bearer/.test(document.documentElement.outerHTML));
  res.multiview_no_script_errors = mvErr.length === 0;
  await mv.screenshot({ path: out + '/multiview-1920.png' });
  res.no_script_errors = errors.length === 0; if (errors.length) res.errors = errors;
  console.log(JSON.stringify(res, null, 1));
  const bools = Object.entries(res).filter(([, v]) => typeof v === 'boolean');
  console.log(bools.every(([, v]) => v) ? 'ALL PASS' : 'FAILED: ' + bools.filter(([, v]) => !v).map(([k]) => k).join(', '));
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
