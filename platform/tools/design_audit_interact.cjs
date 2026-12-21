// Design audit: interaction checks a still capture cannot show (re-score after round 2, 20 Dec: Show night's
// refresh could swallow a press and reset a screen reader; the states that matter had no evidence).
//
//   node design_audit_interact.cjs <portal url> <staff session> <out dir>
//
// Run by design_audit.py (AUDIT_INTERACT=1) while its portal and fixtures are up. Writes interact.json and
// screenshots to <out dir>; exits 1 if a check fails. Leaves the fixture as it found it.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const [P, staff, out] = process.argv.slice(2);

(async () => {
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

  await page.goto(P + '/staff/show', { waitUntil: 'load' });
  await page.evaluate(() => { window.__noReload = 1; document.querySelectorAll('li[data-k]').forEach((r) => { r.__kept = 1; }); });
  await page.waitForTimeout(6500);                                         // one refresh
  const kept = await page.evaluate(() => [window.__noReload, [...document.querySelectorAll('li[data-k]')].filter((r) => !r.__kept).map((r) => r.dataset.name)]);
  check('refresh leaves the page in place', kept[0] === 1);
  check('refresh replaces no unchanged row', kept[1].length === 0, kept[1].join(', '));
  check('update line shows', /Updated/.test(await page.textContent('#sn-upd')));

  // A keyboard press on a row's control: sent in place, confirmed on the row and to screen readers, focus kept.
  const row = page.locator('li[data-name="Kerri Chandler"]');
  const pass = row.locator('button[value^="soundcheck:"]');
  const before = (await pass.textContent()).trim();
  await pass.focus();
  await page.keyboard.press('Enter');
  await page.waitForFunction(() => document.querySelector('li[data-name="Kerri Chandler"] .rowmsg'), null, { timeout: 8000 }).catch(() => {});
  const after = await page.evaluate(() => {
    const r = document.querySelector('li[data-name="Kerri Chandler"]');
    const a = document.activeElement;
    return { reload: window.__noReload !== 1, msg: r && r.querySelector('.rowmsg') ? r.querySelector('.rowmsg').textContent : '',
             say: document.getElementById('sn-say').textContent, focusInRow: !!(r && r.contains(a)), focusText: a ? (a.tagName + ' ' + a.textContent.trim()).slice(0, 80) : '',
             toggle: r ? r.querySelector('button[value^="soundcheck:"]').textContent.trim() : '' };
  });
  check('a press does not reload the page', !after.reload);
  check('the press is confirmed on its row', after.msg.length > 0 && !/^Not sent/.test(after.msg), after.msg);
  check('the press is announced', after.say.startsWith('Kerri Chandler:'), after.say);
  check('the row shows the new state', after.toggle !== before, `${before} → ${after.toggle}`);
  check('keyboard focus stays in the row', after.focusInRow, after.focusText);
  await row.screenshot({ path: path.join(out, 'shots', 'show-row-pressed-1280.jpg'), type: 'jpeg', quality: 80 });
  await page.keyboard.press('Enter');                                      // undo: leave the fixture as it was
  await page.waitForFunction((b) => document.querySelector('li[data-name="Kerri Chandler"] button[value^="soundcheck:"]').textContent.trim() === b, before, { timeout: 8000 }).catch(() => {});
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
