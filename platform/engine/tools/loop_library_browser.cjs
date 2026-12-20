// Master Control's loop library in Chromium, against a real engine (run by loop_controls_check.py --browser).
//   node loop_library_browser.cjs <engine url> <screenshot dir>
// Drives the view as an operator would and checks what the page shows against what the engine confirmed.
// Works from whatever state the library is in, and puts back what it changes. Prints one line per check.
const { chromium } = require('playwright');
const [E, OUT] = process.argv.slice(2);
let failed = 0;
const ok = (label, cond, detail) => { console.log((cond ? 'PASS ' : 'FAIL ') + label + (detail ? `  (${detail})` : '')); if (!cond) failed++; };

(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  p.on('pageerror', e => errors.push(String(e)));
  p.on('console', m => { if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) errors.push(m.text()); });
  const state = async () => (await (await fetch(E + '/state')).json()).visuals;
  await p.goto(E + '/console');
  await p.waitForSelector('#lib .lr', { timeout: 15000 });
  let v = await state();
  ok('one row per clip in the library', await p.locator('#lib .lr').count() === v.assets.length, `${v.assets.length} clips`);
  const engine = (await (await fetch(E + '/state')).json()).engine;
  const target = v.assets.filter(a => !a.out && !a.blocked && a.id !== engine.visual_current && a.id !== engine.visual_next)
    .sort((x, y) => x.title.localeCompare(y.title))[0];
  ok('a clip to work on', !!target, target && target.id);
  const row = p.locator(`.lr[data-id="${target.id}"]`);
  const confirmed = async () => { await p.waitForFunction(() => /confirmed by the engine|refused|not sent/.test(document.getElementById('cmd-t').textContent), null, { timeout: 5000 });
                                  return (await p.locator('#cmd-t').textContent()).trim(); };
  const waitFor = async (fn, ms = 4000) => { const end = Date.now() + ms; while (Date.now() < end) { if (await fn()) return true; await p.waitForTimeout(150); } return false; };

  await row.scrollIntoViewIfNeeded();
  await row.locator('.rot button[data-v="out"]').click();
  let t = await confirmed();
  ok('Out: the engine confirms it', /out of rotation: confirmed by the engine/.test(t), t);
  ok('Out: the row shows the engine state', await waitFor(async () => /\bout\b/.test(await row.getAttribute('class'))));
  ok('Out: shown filled (an exception)', /\bx\b/.test(await row.locator('.rot button[data-v="out"]').getAttribute('class')));
  v = await state();
  ok('Out: the engine has it out', v.assets.find(a => a.id === target.id).out);
  ok('Undo names the change', /out/i.test(await p.locator('#lib-undo').textContent()), (await p.locator('#lib-undo').textContent()).trim());
  await p.click('#lib-undo'); await confirmed();
  ok('Undo: back in', await waitFor(async () => !/\bout\b/.test(await row.getAttribute('class'))) && !(await state()).assets.find(a => a.id === target.id).out);

  await row.locator('.wt button[data-v="2"]').click(); await confirmed();
  ok('2x: pressed and filled', await waitFor(async () => (await row.locator('.wt button[aria-pressed="true"]').textContent()) === '2×')
     && /\bx\b/.test(await row.locator('.wt button[data-v="2"]').getAttribute('class')));
  ok('2x: the engine has weight 2', (await state()).assets.find(a => a.id === target.id).weight === 2);
  await row.locator('.wt button[data-v="1"]').click(); await confirmed();
  ok('1x: back, marked quietly', await waitFor(async () => (await row.locator('.wt button[aria-pressed="true"]').textContent()) === '1×')
     && !/\bx\b/.test(await row.locator('.wt button[data-v="1"]').getAttribute('class')));

  v = await state();
  const before = v.dwell_s, up = !(await p.locator('#dw-up').isDisabled());
  await p.click(up ? '#dw-up' : '#dw-down'); await confirmed();
  v = await state();
  ok('Dwell: one 30 s step, applied by the engine', v.dwell_s === before + (up ? 30 : -30), `${before} -> ${v.dwell_s} s`);
  ok('Dwell: shown as the engine has it', await waitFor(async () => {
    const s = (await p.locator('#dw-v').textContent()).trim(); return s === `${Math.floor(v.dwell_s / 60)}:${String(v.dwell_s % 60).padStart(2, '0')}`; }));
  ok('Dwell: marked as set here', (await p.locator('#dw-src').textContent()) === 'set here');
  await p.click('#lib-undo'); await confirmed();
  ok('Undo: dwell restored', (await state()).dwell_s === before);

  await p.locator('#lib-logw summary').click();
  ok('Change log lists the changes', (await p.locator('#lib-log tr').count()) >= 6);
  await p.locator('#lib').screenshot({ path: OUT + '/library-1440.png' });
  v = await state();
  await p.click('[data-libf="out"]');
  ok('Filter Out: only clips out', await p.locator('.lr:not([hidden])').count() === v.assets.filter(a => a.out).length);
  await p.click('[data-libf="in"]');
  ok('Filter In: only clips in rotation', await p.locator('.lr:not([hidden])').count() === v.assets.filter(a => !a.out && !a.blocked).length);
  await p.click('[data-libf="all"]');
  await p.waitForTimeout(2800);    // the operator log polls every 2.5 s
  ok('Operator log shows the library changes', /Rotation/.test(await p.locator('#log').textContent()) && /How often/.test(await p.locator('#log').textContent()));

  await p.setViewportSize({ width: 390, height: 844 }); await p.waitForTimeout(600);
  ok('Phone: no sideways scroll', await p.evaluate(() => document.scrollingElement.scrollWidth <= 390));
  const r = await row.boundingBox();
  ok('Phone: rows fit the screen', r && r.width <= 390, r && `${Math.round(r.width)} px`);
  await row.scrollIntoViewIfNeeded();
  await p.locator('#lib').screenshot({ path: OUT + '/library-390.png' });
  ok('No script errors', errors.length === 0, errors.join(' | '));
  await b.close();
  console.log(failed ? `${failed} FAILED` : 'BROWSER ALL PASS');
  process.exit(failed ? 1 : 0);
})();
