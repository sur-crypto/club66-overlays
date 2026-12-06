// Staff operations in the browser (UX addendum 03): Find palette by keyboard, list and detail on desktop and phone,
// j/k through the list, owner, tracker autosave, and an accessibility scan of the open palette.
//   python3 platform/tools/ux_signup_run.py <out dir> ux_staff.cjs        (axe path in AXE env var, optional)
const { chromium } = require('playwright');
const fs = require('fs');
const [base, out, staff] = process.argv.slice(2);
const res = {};
const outbox = out + '/outbox';
const linkFor = (to, path) => { for (const f of fs.readdirSync(outbox).sort().reverse()) {
  const m = JSON.parse(fs.readFileSync(outbox + '/' + f)); if (m.to === to) { const x = m.text.match(new RegExp('https?://[^\\s]+/' + path + '/[A-Za-z0-9_\\-]+')); if (x) return x[0]; } } };
(async () => {
  const b = await chromium.launch();
  // Two real signups through the public form, confirmed by their emailed links.
  for (const [name, email, fmt] of [['Kerri Chandler', 'kerri@example.com', 'live_audio_set'], ['Aisha Devi', 'aisha@example.com', 'prerecorded_mix']]) {
    const p = await (await b.newContext()).newPage();
    await p.goto(base + '/join/2026-12-18'); await p.fill('#stage_name', name); await p.fill('#email', email);
    await p.check(`input[name=format][value=${fmt}]`);
    await Promise.all([p.waitForNavigation(), p.click('button[type=submit]')]);
    await p.goto(linkFor(email, 'verify').replace(/^https?:\/\/[^/]+/, base)); await p.close();
  }
  const ctx = await b.newContext({ viewport: { width: 1280, height: 860 } });
  await ctx.addCookies([{ name: 'c66_s', value: staff, url: base }]);
  const p = await ctx.newPage(); const errors = []; p.on('pageerror', e => errors.push(e.message));
  await p.goto(base + '/staff');

  // Find: Ctrl+K opens with focus in the box; typing finds the artist; arrows and Enter open them; Esc closes.
  await p.keyboard.press('Control+k');
  res.palette_opens_focused = await p.evaluate(() => document.getElementById('pal').open && document.activeElement.id === 'pal-q');
  await p.keyboard.type('aisha'); await p.waitForTimeout(500);
  res.palette_finds_artist = await p.evaluate(() => [...document.querySelectorAll('#pal-list li')].some(l => /Signup.*Aisha Devi/.test(l.textContent)));
  if (process.env.AXE) { await p.addScriptTag({ path: process.env.AXE });
    res.palette_axe = await p.evaluate(async () => (await axe.run(document.getElementById('pal'))).violations.map(v => v.id)); res.palette_axe_clean = !res.palette_axe.length; }
  const idx = await p.evaluate(() => [...document.querySelectorAll('#pal-list li')].findIndex(l => /Aisha/.test(l.textContent)));
  for (let i = 0; i < idx; i++) await p.keyboard.press('ArrowDown');
  res.palette_active_descendant = await p.evaluate(() => !!document.getElementById(document.getElementById('pal-q').getAttribute('aria-activedescendant')));
  await Promise.all([p.waitForNavigation(), p.keyboard.press('Enter')]);
  res.enter_opens_signup = /sel=/.test(p.url()) && (await p.textContent('#d-name')) === 'Aisha Devi';
  await p.keyboard.press('/'); await p.keyboard.press('Escape');
  res.escape_closes = await p.evaluate(() => !document.getElementById('pal').open);
  await p.focus('#f-q'); await p.keyboard.type('/');
  res.slash_types_in_search = await p.evaluate(() => !document.getElementById('pal').open && document.getElementById('f-q').value === '/');
  await p.fill('#f-q', '');

  // j / k move through the list.
  await p.focus('body'); await p.evaluate(() => document.activeElement.blur());
  await p.keyboard.press('j'); await p.keyboard.press('j');
  res.j_moves_focus_in_list = await p.evaluate(() => !!document.activeElement.closest('.list'));

  // Owner: Take it.
  await Promise.all([p.waitForNavigation(), p.click('text=Take it')]);
  res.take_it_sets_owner = await p.evaluate(() => /\(you\)/.test(document.querySelector('#own-sel option:checked').textContent));

  // Tracker: changing a status saves at once.
  await p.goto(base + '/staff/today'); await p.goto(base + '/staff/tasks');
  const sel = p.locator('select[name=status]').first(); const id = await sel.getAttribute('id');
  await Promise.all([p.waitForNavigation(), sel.selectOption('doing')]);
  res.tracker_autosaves = (await p.locator('#' + id).inputValue()) === 'doing' && /Saved/.test(await p.textContent('.notice'));
  await p.screenshot({ path: out + '/tracker-1280.png', fullPage: false });

  // Phone: the list, or one signup with a way back; never both squeezed.
  const ph = await (await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, hasTouch: true })).newPage();
  await ph.context().addCookies([{ name: 'c66_s', value: staff, url: base }]);
  await ph.goto(base + '/staff');
  res.phone_list_only = await ph.evaluate(() => getComputedStyle(document.querySelector('.detail')).display === 'none' && document.querySelector('.list').offsetHeight > 0);
  await Promise.all([ph.waitForNavigation(), ph.locator('.list a').first().tap()]);
  res.phone_detail_only_with_back = await ph.evaluate(() => getComputedStyle(document.querySelector('.listcol')).display === 'none' &&
    document.querySelector('.detail .back').offsetHeight >= 44);
  await ph.screenshot({ path: out + '/signup-detail-phone.png' });
  await Promise.all([ph.waitForNavigation(), ph.locator('.detail .back').tap()]);
  res.phone_back_to_list = await ph.evaluate(() => getComputedStyle(document.querySelector('.detail')).display === 'none');
  res.phone_no_sideways_scroll = await ph.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1);
  res.no_script_errors = !errors.length; if (errors.length) res.errors = errors;
  console.log(JSON.stringify(res, null, 1));
  const bools = Object.entries(res).filter(([, v]) => typeof v === 'boolean');
  console.log(bools.every(([, v]) => v) ? 'ALL PASS' : 'FAILED: ' + bools.filter(([, v]) => !v).map(([k]) => k).join(', '));
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
