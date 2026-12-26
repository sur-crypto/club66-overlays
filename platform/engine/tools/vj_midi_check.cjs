// Visual Booth MIDI controller check, against the real engine booth (run by vj_live_check.py with C66_VJ_BROWSER_TEST=1).
// The page's Web MIDI is given a stand-in controller (headless Chromium has no MIDI devices); everything after that
// is the booth's own code and the engine's own commands. Proves: learn a knob and a pad; pickup (a knob far from the
// value changes nothing until it reaches it); the edit reaches the engine; a pad presses Tap; the mapping is kept
// across a reload; a mapping edited to name Kill does nothing; programme and safety controls are not mappable; and
// Learn never holds back Kill. Then the scene library's page controls (Save; Delete asks twice).
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
(async () => {
  const url = process.argv[2], token = process.env.CLUB66_OPERATOR_TOKEN;
  const browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] });
  const get = async () => await (await fetch(url + '/state')).json();
  const post = async (body) => await fetch(url + '/command', { method: 'POST', headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
    body: JSON.stringify({ origin: 'operator', actor: 'midi check', idempotency_key: 'midi-' + Date.now() + Math.random(), ...body }) });
  const wait = async (fn, what) => { for (let i = 0; i < 100; i++) { if (await fn()) return; await new Promise((r) => setTimeout(r, 100)); } throw Error('timed out: ' + what); };
  const results = [];
  const ok = (name, cond, detail) => { results.push({ name, ok: !!cond, detail }); assert.ok(cond, name + ' ' + JSON.stringify(detail ?? '')); };
  try {
    const ctx = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
    await ctx.addInitScript(() => {
      const input = { id: 'in-1', name: 'Test Controller', state: 'connected', onmidimessage: null };
      window.__sent = [];
      const output = { id: 'out-1', name: 'Test Controller', state: 'connected', send: (d) => window.__sent.push(Array.from(d)) };
      navigator.requestMIDIAccess = async () => ({ inputs: new Map([[input.id, input]]), outputs: new Map([[output.id, output]]), onstatechange: null, sysexEnabled: false });
      window.__midi = (...bytes) => input.onmidimessage && input.onmidimessage({ data: new Uint8Array(bytes) });
      window.__routes = [];
      const f = window.fetch; window.fetch = (u, o) => { if (String(u).endsWith('/command') && !String(u).includes('/vj/')) window.__routes.push(o && o.body); return f(u, o); };
    });
    const page = await ctx.newPage();
    const errors = []; page.on('pageerror', (e) => errors.push(e.message));
    const open = async () => {
      await page.goto(url + '/visual-booth');
      await wait(async () => await page.locator('#layers .layer').count() === 3, 'layers');
      await page.click('#midi-connect');
      await wait(async () => /Test Controller/.test(await page.textContent('#midi-st')), 'controller listed');
    };
    await open();
    const notMappable = await page.evaluate(() => ['route', 'slate', 'black', 'kill', 'allow', 'reset', 'smart', 'auto']
      .filter((id) => C66_MIDI.mappable(C66_MIDI.targetOf(document.getElementById(id)))));
    ok('programme and safety controls are not mappable', notMappable.length === 0, notMappable);

    // Learn: Layer 1 opacity <- CC 21, Tap <- note 36. Pressing the slider while learning does not move it.
    const op = page.locator('#layers .layer').first().locator('input[type=range]').first();
    await page.click('#midi-learn');
    const before = await op.inputValue();
    await op.click({ position: { x: 4, y: 5 } });
    ok('Learn: pressing a slider picks it and does not move it', await op.inputValue() === before, [before, await op.inputValue()]);
    await page.evaluate(() => __midi(0xB0, 21, 10));
    await wait(async () => /Layer 1 opacity ← CC 21/.test(await page.textContent('#midi-st')), 'CC learnt');
    await page.click('#tap');
    await page.evaluate(() => { __midi(0x90, 36, 100); __midi(0x80, 36, 0); });
    await wait(async () => /Tap ← Note 36/.test(await page.textContent('#midi-st')), 'note learnt');
    await page.click('#midi-learn');
    ok('two mappings listed', await page.locator('#midi-map li').count() === 2, await page.locator('#midi-map').textContent());

    // Pickup, then the edit reaches the engine.
    const cur = (await get()).smart_vj.preview[0].opacity;
    await page.evaluate((v) => __midi(0xB0, 21, v), cur > 0.5 ? 0 : 127);
    await page.waitForTimeout(400);
    ok('pickup: a knob far from the value changes nothing', Math.abs(Number(await op.inputValue()) - cur) < 0.01 && /pick up/.test(await page.textContent('#midi-st')),
       [cur, await op.inputValue(), await page.textContent('#midi-st')]);
    const want = cur > 0.5 ? 0.25 : 0.75;
    for (const v of [Math.round(cur * 127), Math.round((cur + want) / 2 * 127), Math.round(want * 127)]) { await page.evaluate((x) => __midi(0xB0, 21, x), v); await page.waitForTimeout(30); }
    await wait(async () => Math.abs((await get()).smart_vj.preview[0].opacity - want) < 0.02, 'opacity edit at the engine');
    ok('the knob, once picked up, edits the preview at the engine', true, (await get()).smart_vj.preview[0].opacity);

    // A pad presses Tap (the booth reports what the engine accepted).
    await page.evaluate(() => __midi(0x90, 36, 0x7f));
    await wait(async () => /Accepted: tap/.test(await page.textContent('#status')), 'tap accepted');
    await page.evaluate(() => __midi(0x80, 36, 0));
    ok('a pad presses Tap', true);

    // Lights: a pad mapped to Layer 2 on/off is lit while the layer is on, and follows a change made on the screen.
    await page.click('#midi-learn');
    await page.locator('#layers .layer').nth(1).locator('input[type=checkbox]').click();
    await page.evaluate(() => __midi(0x90, 38, 100));
    await wait(async () => /Layer 2 on\/off ← Note 38/.test(await page.textContent('#midi-st')), 'layer pad learnt');
    await page.click('#midi-learn');
    const lit = async () => await page.evaluate(() => { const m = __sent.filter((x) => x[0] === 0x90 && x[1] === 38); return m.length ? m[m.length - 1][2] : null; });
    const on2 = (await get()).smart_vj.preview[1].enabled;
    await wait(async () => (await lit()) === (on2 ? 127 : 0), 'light shows the layer');
    await page.locator('#layers .layer').nth(1).locator('input[type=checkbox]').click();
    await wait(async () => (await get()).smart_vj.preview[1].enabled === !on2, 'layer toggled on screen');
    await wait(async () => (await lit()) === (!on2 ? 127 : 0), 'light follows the screen');
    ok('lights: the layer pad shows the layer, and follows a change on the screen', true, await page.evaluate(() => __sent.slice(-3)));

    // A pad right after a knob move acts (desktop review, 26 Dec: Cancel was dropped while the knob's edit was on its
    // way, and the status still named it). Queue a take 16 beats ahead, then a knob move and Cancel 10 ms apart.
    await page.click('#midi-learn');
    await page.click('#cancel');
    await page.evaluate(() => { __midi(0x90, 37, 100); __midi(0x80, 37, 0); });
    await wait(async () => /Cancel ← Note 37/.test(await page.textContent('#midi-st')), 'cancel learnt');
    await page.click('#midi-learn');
    await page.fill('#bpm', '120'); await page.click('#tempo');
    await wait(async () => (await get()).smart_vj.clock.bpm !== null, 'tempo set');
    await page.evaluate(() => { const q = document.getElementById('quant'); q.value = '16'; q.dispatchEvent(new Event('change')); });
    await page.click('#take');
    await wait(async () => (await get()).smart_vj.pending_s !== null, 'take queued');
    const o1 = (await get()).smart_vj.preview[0].opacity;
    await page.evaluate((v) => { __midi(0xB0, 21, v); setTimeout(() => { __midi(0x90, 37, 100); __midi(0x80, 37, 0); }, 10); }, Math.round(o1 * 127) + 2);
    await wait(async () => (await get()).smart_vj.pending_s === null, 'queued take cancelled');
    await wait(async () => /Accepted: cancel/.test(await page.textContent('#status')), 'cancel accepted');
    ok('a pad right after a knob move acts: Cancel cancels the queued take', true, await page.textContent('#midi-st'));
    await page.evaluate(() => { const q = document.getElementById('quant'); q.value = '0'; q.dispatchEvent(new Event('change')); });

    // Pickup after a change elsewhere (a recall, the mouse): the knob is measured again, and nothing jumps (desktop
    // review: 100 % fell to 51 % in one message).
    const setOp = async (v) => { await op.evaluate((el, x) => { el.value = String(x); el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new Event('change')); }, v);
      await wait(async () => Math.abs((await get()).smart_vj.preview[0].opacity - v) < 0.01, 'opacity ' + v); };
    await setOp(0.3);
    await page.evaluate(() => __midi(0xB0, 21, 64));                   // ~50 %: above 30 %, so it waits to pick up
    await page.waitForTimeout(300);
    ok('pickup: a knob above the value waits', /pick up/.test(await page.textContent('#midi-st')), await page.textContent('#midi-st'));
    await setOp(1.0);                                                  // changed on the screen while it waited
    await page.evaluate(() => __midi(0xB0, 21, 65));                   // ~51 %: still below 100 %, not a crossing
    await page.waitForTimeout(400);
    ok('pickup after a change elsewhere: nothing jumps', Math.abs((await get()).smart_vj.preview[0].opacity - 1.0) < 0.01
       && /pick up/.test(await page.textContent('#midi-st')), [(await get()).smart_vj.preview[0].opacity, await page.textContent('#midi-st')]);

    // Kept across a reload; a stored mapping edited to name Kill or Send to programme is dropped, not listed, and
    // does nothing.
    await page.evaluate(() => { const m = JSON.parse(localStorage.getItem('c66.booth.midi.v1')); m['Test Controller|note|0|40'] = 'kill';
      m['Test Controller|note|0|41'] = 'route'; localStorage.setItem('c66.booth.midi.v1', JSON.stringify(m)); });
    await open();
    ok('the mapping is kept in this browser, without the forbidden ones', await page.locator('#midi-map li').count() === 4
       && !/kill|route/i.test(await page.locator('#midi-map').textContent()), await page.locator('#midi-map').textContent());
    await page.evaluate(() => { __midi(0x90, 40, 100); __midi(0x90, 41, 100); });
    await page.waitForTimeout(800);
    const s1 = await get();
    ok('a mapping that names Kill or Send to programme does nothing', !s1.engine.killed_sources.includes('visual:booth')
       && s1.engine.video_bus !== 'visual:booth' && (await page.evaluate(() => __routes.length)) === 0, s1.engine.killed_sources);

    // Learn never holds back Kill (first press, as everywhere).
    await page.click('#midi-learn');
    await page.click('#kill');
    await wait(async () => (await get()).engine.killed_sources.includes('visual:booth'), 'kill during learn');
    ok('Kill works while learning', true);
    await page.click('#midi-learn');
    assert.equal((await post({ op: 'reauthorize_source', source: 'visual:booth' })).status, 200);
    await wait(async () => !(await get()).engine.killed_sources.includes('visual:booth'), 'allowed again');
    // Scene library on the page: this run has no state directory, so the page says "this session only"; Save adds the
    // scene; Delete needs a second press, then it is gone.
    ok('scenes: the page says where they are kept', /this session only/.test(await page.textContent('#scenes-kept')), await page.textContent('#scenes-kept'));
    await page.fill('#name', 'MIDI check scene'); await page.click('#save');
    await wait(async () => (await get()).smart_vj.scenes.includes('MIDI check scene'), 'scene saved');
    await page.selectOption('#scenes', 'MIDI check scene');
    await page.click('#delete');
    ok('scenes: the first press on Delete only asks again', (await get()).smart_vj.scenes.includes('MIDI check scene') && /again/.test(await page.textContent('#delete')));
    await page.click('#delete');
    await wait(async () => !(await get()).smart_vj.scenes.includes('MIDI check scene'), 'scene deleted');
    ok('scenes: the second press deletes it', true);
    ok('no page errors', errors.length === 0, errors);
    console.log('MIDI_CHECK', JSON.stringify(results));
  } finally { await browser.close(); }
})().catch((e) => { console.error(e); process.exit(1); });
