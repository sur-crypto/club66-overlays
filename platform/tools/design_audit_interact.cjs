// Design audit: interaction checks a still capture cannot show (re-score after round 2, 20 Dec: Show night's
// refresh could swallow a press and reset a screen reader; the states that matter had no evidence).
//
//   node design_audit_interact.cjs <portal url> <staff session> <out dir>
//   node design_audit_interact.cjs <portal url> <staff session> <out dir> after <artist session> <registration> <file>
//
// Run by design_audit.py (AUDIT_INTERACT=1) while its portal and fixtures are up. Writes interact.json (or
// interact-after.json) and screenshots to <out dir>; exits 1 if a check fails. The first form leaves the fixture as it
// found it; "after" runs once the captures are done, because it changes it (a signup with errors, an upload).
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const [P, staff, out, mode, artist, regId, bigFile] = process.argv.slice(2);

async function afterCaptures() {
  const browser = await chromium.launch();
  const checks = [];
  const check = (name, ok, detail) => { checks.push({ name, ok: !!ok, detail: detail || '' }); };
  // A signup sent with nothing filled in: the error summary, each field's message, focus on the summary.
  const ph = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 });
  const p1 = await ph.newPage();
  await p1.goto(P + '/join/2026-12-18', { waitUntil: 'load' });
  await p1.click('form[data-validate] button[type=submit], form[data-validate] .btn.primary');
  await p1.waitForTimeout(400);
  const errs = await p1.evaluate(() => ({ summary: !!document.querySelector('#problems:not([hidden])'),
    fields: document.querySelectorAll('.err:not([hidden])').length, focus: document.activeElement && (document.activeElement.id || document.activeElement.className) }));
  check('signup: sending it empty shows what is missing', errs.summary && errs.fields > 0, `${errs.fields} field messages · focus ${errs.focus}`);
  await p1.screenshot({ path: path.join(out, 'shots', 'join-errors-390.jpg'), type: 'jpeg', quality: 80, fullPage: false });
  await ph.close();
  // An upload in progress, on a slow connection: the bar, the words, and that it is read aloud.
  const ac = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 });
  await ac.addCookies([{ name: 'c66_s', value: artist, url: P }]);
  const p2 = await ac.newPage();
  const cdp = await ac.newCDPSession(p2);
  await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 40, downloadThroughput: -1, uploadThroughput: 400 * 1024 });
  await p2.goto(P + '/me/registrations/' + regId + '/submit', { waitUntil: 'load' });
  const card = p2.locator('.up').first();
  await p2.evaluate(() => { const d = document.querySelector('.up details.replace'); if (d) d.open = true; });
  for (const box of await card.locator('input.r[name="rights_live"]').all()) await box.check();
  const chooser = p2.waitForEvent('filechooser');
  await card.locator('button.pick').click();
  await (await chooser).setFiles(bigFile);
  await p2.waitForFunction(() => { const b = document.querySelector('.up .prog:not([hidden]) .bar i'); return b && parseFloat(b.style.width) > 3; }, null, { timeout: 30000 }).catch(() => {});
  const up = await p2.evaluate(() => { const c = document.querySelector('.up'); return { bar: (c.querySelector('.bar i') || {}).style ? c.querySelector('.bar i').style.width : '',
    words: (c.querySelector('.pstat') || {}).textContent || '', said: (c.querySelector('.say') || {}).textContent || '' }; });
  check('upload: progress shows while it uploads', parseFloat(up.bar) > 3 && /Uploading/.test(up.words), `${up.bar} · ${up.words}`);
  check('upload: the start is read aloud', /Uploading/.test(up.said), up.said);
  await card.scrollIntoViewIfNeeded();
  await p2.screenshot({ path: path.join(out, 'shots', 'submit-uploading-390.jpg'), type: 'jpeg', quality: 80, fullPage: false });
  await ac.close();
  await browser.close();
  fs.writeFileSync(path.join(out, 'interact-after.json'), JSON.stringify(checks, null, 1));
  for (const c of checks) console.log(`${c.ok ? 'ok  ' : 'FAIL'} ${c.name}${c.detail ? ': ' + c.detail : ''}`);
  process.exit(checks.every((c) => c.ok) ? 0 : 1);
}

(async () => {
  if (mode === 'after') { fs.mkdirSync(path.join(out, 'shots'), { recursive: true }); return afterCaptures(); }
  fs.mkdirSync(path.join(out, 'shots'), { recursive: true });
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  await ctx.addCookies([{ name: 'c66_s', value: staff, url: P }]);
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  const checks = [];
  const check = (name, ok, detail) => { checks.push({ name, ok: !!ok, detail: detail || '' }); };

  // The staff menu at 1280: every main item fully visible (round-9 review: the on-air light pushed pages out of it),
  // and the on-air light whole, borders included.
  await page.goto(P + '/staff/today', { waitUntil: 'load' });
  const navOk = await page.evaluate(() => {
    const m = document.querySelector('.staffnav .main'); if (!m) return 'no menu';
    const box = m.getBoundingClientRect();
    const cut = [...m.querySelectorAll('a')].filter((a) => { const r = a.getBoundingClientRect(); return r.left < box.left - 1 || r.right > box.right + 1; });
    return cut.map((a) => a.textContent.trim()).join(', ');
  });
  check('staff menu: every main item fully visible at 1280', navOk === '', navOk);
  const light = await page.evaluate(() => { const a = document.querySelector('a.airlight'); if (!a) return 'none';
    const cs = getComputedStyle(a); return ['Top', 'Right', 'Bottom', 'Left'].every((k) => parseFloat(cs['border' + k + 'Width']) >= 1 && cs['border' + k + 'Color'] !== 'rgba(0, 0, 0, 0)') ? 'whole' : 'broken'; });
  check('on-air light: whole, all four borders', light === 'whole' || light === 'none', light);
  // On a phone the header keeps to one line: "Sign out" unbroken, the light a dot and "On air" (round-10 review).
  const ph = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 });
  await ph.addCookies([{ name: 'c66_s', value: staff, url: P }]);
  const pp = await ph.newPage();
  await pp.goto(P + '/staff/today', { waitUntil: 'load' });
  const head = await pp.evaluate(() => { const so = document.querySelector('header.top .signout'); const a = document.querySelector('a.airlight');
    const lines = (el) => { const r = document.createRange(); r.selectNodeContents(el); return new Set([...r.getClientRects()].map((x) => Math.round(x.top))).size; };
    return { signout: so ? lines(so) === 1 : true,
             // What a sighted person reads: text whose element box is drawn (the name and the off-slot note are clipped
             // to 1 px for screen readers, and innerText still returns them), and the label not cut off by its ellipsis.
             light: a ? (() => { const w = document.createTreeWalker(a, NodeFilter.SHOW_TEXT); let s = '', n;
               while ((n = w.nextNode())) { let e = n.parentElement, drawn = true;
                 for (; e && e !== a.parentElement; e = e.parentElement) { const r = e.getBoundingClientRect(); if (r.width <= 1 || r.height <= 1) { drawn = false; break; } }
                 if (drawn) s += n.textContent; }
               const t = a.querySelector('.t'); const cut = t && t.scrollWidth > t.clientWidth + 1;
               return s.replace(/\s+/g, ' ').trim() + (cut ? ' [cut off]' : ''); })() : 'none' }; });
  check('phone header: Sign out on one line', head.signout);
  check('phone header: the light reads "On air"', head.light === 'none' || /^ON AIR$|^On air$/i.test(head.light), head.light);
  await ph.close();

  await page.goto(P + '/staff/show', { waitUntil: 'load' });
  await page.evaluate(() => { window.__noReload = 1; document.querySelectorAll('li[data-k]').forEach((r) => { r.__kept = 1; }); });
  await page.waitForTimeout(6500);                                         // one refresh
  // Rows carrying a live signal may change between refreshes (and should be replaced): the check is on the others.
  const kept = await page.evaluate(() => [window.__noReload, [...document.querySelectorAll('li[data-k]')]
    .filter((r) => !r.__kept && !r.querySelector('.st.ok, .st.air')).map((r) => r.dataset.name)]);
  check('refresh leaves the page in place', kept[0] === 1);
  check('refresh replaces no unchanged row', kept[1].length === 0, kept[1].join(', '));
  check('update line shows', /Updated/.test(await page.textContent('#sn-upd')));

  // A keyboard press on a row's control: sent in place, confirmed on the row and to screen readers, focus kept. On a
  // row not on air: the soundcheck cannot be undone while its artist is on air.
  const WHO = 'Aïsha Devi';
  const row = page.locator(`li[data-name="${WHO}"]`);
  const pass = row.locator('button[value^="soundcheck:"]');
  const before = (await pass.textContent()).trim();
  await pass.focus();
  await page.keyboard.press('Enter');
  await page.waitForFunction((who) => document.querySelector(`li[data-name="${who}"] .rowmsg`), WHO, { timeout: 8000 }).catch(() => {});
  const after = await page.evaluate((who) => {
    const r = document.querySelector(`li[data-name="${who}"]`);
    const a = document.activeElement;
    return { reload: window.__noReload !== 1, msg: r && r.querySelector('.rowmsg') ? r.querySelector('.rowmsg').textContent : '',
             say: document.getElementById('sn-say').textContent, focusInRow: !!(r && r.contains(a)), focusText: a ? (a.tagName + ' ' + a.textContent.trim()).slice(0, 80) : '',
             toggle: r ? r.querySelector('button[value^="soundcheck:"]').textContent.trim() : '' };
  }, WHO);
  check('a press does not reload the page', !after.reload);
  check('the press is confirmed on its row', after.msg.length > 0 && !/^Not sent/.test(after.msg), after.msg);
  check('the press is announced', after.say.startsWith(WHO + ':'), after.say);
  check('the row shows the new state', after.toggle !== before, `${before} → ${after.toggle}`);
  check('keyboard focus stays in the row', after.focusInRow, after.focusText);
  // After the press the row must settle: no refresh may keep replacing it.
  await page.evaluate((who) => { const r = document.querySelector(`li[data-name="${who}"]`); if (r) r.__settled = 1; }, WHO);
  await page.waitForTimeout(6500);
  check('the pressed row is not replaced again', await page.evaluate((who) => { const r = document.querySelector(`li[data-name="${who}"]`); return !!(r && r.__settled); }, WHO));
  const box = await row.boundingBox().catch(() => null);
  if (box) await page.screenshot({ path: path.join(out, 'shots', 'show-row-pressed-1280.jpg'), type: 'jpeg', quality: 80,
                                   clip: { x: box.x, y: Math.max(0, box.y), width: box.width, height: box.height } }).catch(() => {});
  await page.keyboard.press('Enter');                                      // undo: leave the fixture as it was
  await page.waitForFunction(([b, who]) => document.querySelector(`li[data-name="${who}"] button[value^="soundcheck:"]`).textContent.trim() === b, [before, WHO], { timeout: 8000 }).catch(() => {});
  check('a second press undoes it', (await row.locator('button[value^="soundcheck:"]').textContent()).trim() === before);

  // A mouse press on the automatic-cues switch, while the pointer stays on it.
  const sw = page.locator('form.sn-auto button');
  const swBefore = (await sw.textContent()).trim();
  await sw.click();
  await page.waitForFunction((b) => document.querySelector('form.sn-auto button').textContent.trim() !== b, swBefore, { timeout: 8000 }).catch(() => {});
  const swSay = await page.textContent('#sn-say');
  check('the switch changes in place', (await sw.textContent()).trim() !== swBefore && !(await page.evaluate(() => window.__noReload !== 1)), swSay);
  await page.locator('form.sn-auto button').click();
  await page.waitForFunction((b) => document.querySelector('form.sn-auto button').textContent.trim() === b, swBefore, { timeout: 8000 }).catch(() => {});
  check('the switch is back as it was', (await sw.textContent()).trim() === swBefore);
  // The Tracker saves a changed status in place: no reload, focus kept, a note beside it, and the change kept.
  await page.goto(P + '/staff/today', { waitUntil: 'load' });              // the show's milestones are made here
  await page.goto(P + '/staff/tasks', { waitUntil: 'load' });
  await page.evaluate(() => { window.__noReload = 1; });
  const firstRow = page.locator('table.tt tbody tr').first();
  check('Tracker: rows read as text until Edit', !(await firstRow.locator('select[name="status"]').isVisible()));
  await firstRow.locator('.tedit').click();                                 // Edit opens owner, date and status
  const st = firstRow.locator('select[name="status"]');
  const was = await st.inputValue(), to = was === 'doing' ? 'todo' : 'doing';
  await st.focus();
  await st.selectOption(to);
  await page.waitForFunction(() => /Saved/.test((document.querySelector('form.auto .saved-note') || {}).textContent || ''), null, { timeout: 8000 }).catch(() => {});
  const tr = await page.evaluate(() => ({ reload: window.__noReload !== 1, note: (document.querySelector('form.auto .saved-note') || {}).textContent || '',
                                          focus: document.activeElement && document.activeElement.name }));
  check('Tracker: a status change saves in place', !tr.reload && /Saved/.test(tr.note), tr.note);
  check('Tracker: focus stays on the field', tr.focus === 'status', tr.focus);
  await firstRow.locator('.tedit').click();                                 // Done: the row reads its new status
  check('Tracker: the row shows the new status', (await firstRow.locator('td:last-child .ro').textContent()).trim() === (to === 'doing' ? 'Doing' : 'To do'));
  await page.reload({ waitUntil: 'load' });
  check('Tracker: the change is kept', (await page.locator('form.auto select[name="status"]').first().inputValue()) === to);
  await page.locator('table.tt tbody tr').first().locator('.tedit').click();
  await page.locator('form.auto select[name="status"]').first().selectOption(was);   // leave it as it was
  await page.waitForFunction(() => /Saved/.test((document.querySelector('form.auto .saved-note') || {}).textContent || ''), null, { timeout: 8000 }).catch(() => {});
  // Event Studio: one save bar names what is unsaved and saves it, then the page shows it saved.
  await page.goto(P + '/staff/events', { waitUntil: 'load' });
  check('Studio: no save bar while nothing changed', await page.locator('#savebar').isHidden());
  const sub = page.locator('#subtitle'), oldSub = await sub.inputValue();
  await page.evaluate(() => { const d = document.getElementById('subtitle').closest('details'); if (d) d.open = true; });
  await sub.fill(oldSub + ' (audit)');
  check('Studio: the bar names what is unsaved', /Unsaved: details/.test(await page.textContent('#sb-what')));
  await Promise.all([page.waitForURL(/msg=/, { timeout: 10000 }).catch(() => {}), page.click('#sb-save')]);
  await page.waitForLoadState('load');
  const sv = { url: page.url(), say: await page.textContent('#sb-say').catch(() => ''), sub: await page.locator('#subtitle').inputValue() };
  check('Studio: saved, and the page says so', /msg=Saved/.test(sv.url) && await page.locator('#savebar').isHidden() && sv.sub.trim() === (oldSub + ' (audit)').trim(),
        `${sv.url.split('?')[1] || sv.url} · bar hidden: ${await page.locator('#savebar').isHidden()} · sub: ${sv.sub} · what: ${await page.textContent('#sb-what')}`);
  await page.evaluate(() => { const d = document.getElementById('subtitle').closest('details'); if (d) d.open = true; });
  await page.locator('#subtitle').fill(oldSub);                              // leave it as it was
  await Promise.all([page.waitForURL(/msg=/, { timeout: 10000 }).catch(() => {}), page.click('#sb-save')]);
  check('no console errors', errors.length === 0, errors.join(' | '));

  await browser.close();
  fs.writeFileSync(path.join(out, 'interact.json'), JSON.stringify(checks, null, 1));
  for (const c of checks) console.log(`${c.ok ? 'ok  ' : 'FAIL'} ${c.name}${c.detail ? ': ' + c.detail : ''}`);
  process.exit(checks.every((c) => c.ok) ? 0 : 1);
})();
