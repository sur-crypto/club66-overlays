// Design audit: interaction checks a still capture cannot show (re-score after round 2, 20 Dec: Show night's
// refresh could swallow a press and reset a screen reader; the states that matter had no evidence).
//
//   node design_audit_interact.cjs <portal url> <staff session> <out dir> [before <artist session>]
//   node design_audit_interact.cjs <portal url> <staff session> <out dir> after <artist session> <registration> <file>
//
// Run by design_audit.py (AUDIT_INTERACT=1) while its portal and fixtures are up. Writes interact.json (or
// interact-after.json) and screenshots to <out dir>; exits 1 if a check fails. The first form leaves the fixture as it
// found it; "after" runs once the captures are done, because it changes it (a signup with errors, an upload).
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const [P, staff, out, mode, artist, regId, bigFile] = process.argv.slice(2);
// "before" passes Lumen's session as the sixth argument and "mtx" as the seventh when MediaMTX runs (the monitor).
const vjSession = mode === 'before' ? regId : null, withMtx = mode === 'before' && bigFile === 'mtx';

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
  // On every staff page, not one (round-20 review: a page under More named beside it pushed "Visuals review" off).
  const navCut = [];
  for (const sp of ['/staff/today', '/staff', '/staff/programme', '/staff/show', '/staff/tasks', '/staff/visuals', '/staff/publishing',
                    '/staff/archive', '/staff/team', '/staff/partners', '/staff/audience', '/staff/resources', '/staff/emergency']) {
    await page.goto(P + sp, { waitUntil: 'load' });
    const cut = await page.evaluate(() => {
      const m = document.querySelector('.staffnav .main'); if (!m) return 'no menu';
      const box = m.getBoundingClientRect();
      return [...m.querySelectorAll('a')].filter((a) => { const r = a.getBoundingClientRect(); return r.left < box.left - 1 || r.right > box.right + 1; })
        .map((a) => a.textContent.trim()).join(', ');
    });
    if (cut) navCut.push(sp + ': ' + cut);
  }
  await page.goto(P + '/staff/today', { waitUntil: 'load' });
  const navOk = navCut.join('; ');
  check('staff menu: every main item fully visible at 1280, on every staff page', navOk === '', navOk);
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
  await firstRow.locator('.tedit').click();                                 // Close: the row reads its new status
  // A late task stays "Late · …" while it is not done (round-11 re-score: any change cleared Late until a reload).
  const roEl = firstRow.locator('td:last-child .ro'), wasLate = await roEl.evaluate((e) => e.hasAttribute('data-late'));
  const shown = (await roEl.textContent()).trim(), want = (wasLate ? 'Late · ' : '') + (to === 'doing' ? 'Doing' : 'To do');
  check('Tracker: the row shows the new status, and Late while still late', shown === want, `${shown} (expected ${want})`);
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
  // The address already has msg= from the save above, so wait for this save's own page load (round 11: waiting for
  // msg= returned at once, and the next step's navigation cut this save off).
  await Promise.all([page.waitForNavigation({ waitUntil: 'load', timeout: 10000 }).catch(() => {}), page.click('#sb-save')]);
  check('Studio: the audit leaves the subtitle as it was', (await page.locator('#subtitle').inputValue()) === oldSub, await page.locator('#subtitle').inputValue());
  check('no console errors', errors.length === 0, errors.join(' | '));

  // ---- Amendment CLUB66-ENG-AMD-2026-01 (round 11): Event Studio in tabs; live content first on staff phones.
  const SL = P + '/staff/events/2026-12-18';
  // 1. Every Studio tab is under 1,600 px at 1280, and nothing scrolls sideways at 390.
  const heights = [], tall = [], wide = [];
  for (const t of ['', '/artwork', '/graphics', '/signup', '/continuity', '/history']) {
    await page.goto(SL + t, { waitUntil: 'load' });
    const hh = await page.evaluate(() => document.documentElement.scrollHeight);
    heights.push(`${t || '/details'} ${hh}`); if (hh > 1600) tall.push(`${t || '/details'} ${hh}`);
  }
  check('Studio tabs: each under 1,600 px at 1280', tall.length === 0, heights.join(' · '));
  const phs = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 });
  await phs.addCookies([{ name: 'c66_s', value: staff, url: P }]);
  const sp = await phs.newPage();
  for (const t of ['', '/artwork', '/graphics', '/signup', '/continuity', '/history']) {
    await sp.goto(SL + t, { waitUntil: 'load' });
    const w = await sp.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    if (w > 1) wide.push(`${t || '/details'} +${w}px`);
  }
  check('Studio tabs: nothing scrolls sideways at 390', wide.length === 0, wide.join(', '));
  // 10a (independent review). Six tabs at 390: 44 px targets, the chosen tab whole in view, a fade at an edge with more
  //     beyond it, and the tab's form starting on the first screen.
  const strip = [];
  for (const t of ['', '/history']) {
    await sp.goto(SL + t, { waitUntil: 'load' });
    strip.push(await sp.evaluate(() => { const n = document.querySelector('nav.atabs'), a = [...n.querySelectorAll('a')], cur = n.querySelector('[aria-current]');
      const nb = n.getBoundingClientRect(), cb = cur.getBoundingClientRect(), f = document.querySelector('main form:not(.st-acts), main .pane, main .pair');
      return { tabs: a.length, small: a.filter((x) => x.getBoundingClientRect().height < 44).length, whole: cb.left >= nb.left - 1 && cb.right <= nb.right + 1,
               overflow: n.scrollWidth > n.clientWidth + 2, fade: n.classList.contains('more-r') || n.classList.contains('more-l'),
               formTop: f ? Math.round(f.getBoundingClientRect().top + scrollY) : -1 }; }));
  }
  check('Studio tabs at 390: 44 px targets, the chosen tab in view, a fade where more is hidden, the form on the first screen',
        strip.every((x) => x.tabs >= 5 && x.small === 0 && x.whole && (!x.overflow || x.fade) && x.formTop > 0 && x.formTop < 844), JSON.stringify(strip));
  // 2. Unsaved changes: a failed save keeps what was typed and says why; leaving asks first; Ctrl+S saves.
  const stp = await ctx.newPage();                       // its own page: the forced failure is not a console error to count
  const dlg = { mode: 'accept', seen: '' };
  stp.on('dialog', async (d) => { dlg.seen = d.type(); if (dlg.mode === 'dismiss') await d.dismiss(); else await d.accept(); });
  await stp.goto(SL, { waitUntil: 'load' });
  const subS = stp.locator('#subtitle'), wasS = await subS.inputValue();
  await subS.fill(wasS + ' (audit fail)');
  await stp.route(SL, (route) => route.request().method() === 'POST' ? route.fulfill({ status: 500, body: 'audit' }) : route.continue());
  await stp.click('#sb-save');
  await stp.waitForFunction(() => /Not saved/i.test(document.getElementById('sb-say').textContent), null, { timeout: 8000 }).catch(() => {});
  const fail = { say: await stp.textContent('#sb-say'), kept: await subS.inputValue(), bar: await stp.locator('#savebar').isVisible() };
  await stp.unroute(SL);
  check('Studio: a failed save keeps what was typed and says why', /not saved/i.test(fail.say) && fail.kept === wasS + ' (audit fail)' && fail.bar, `${fail.say} · kept: ${fail.kept}`);
  // 8 (independent review). A state button with a change unsaved is stopped and says why; nothing typed is lost. Take
  //    off has its own confirmation: if the guard ever failed, that dialog is dismissed and recorded here.
  dlg.mode = 'dismiss'; dlg.seen = '';
  await stp.evaluate(() => document.querySelectorAll('.st-acts details').forEach((d) => { d.open = true; }));   // Take off is folded (round 20)
  const off = stp.locator('.st-acts button[value="withdraw"], .st-acts button[value="approve"], .st-acts button[value="publish"]').first();
  await off.click({ timeout: 5000, noWaitAfter: true }).catch(() => {});
  await stp.waitForTimeout(600);
  const guard = { url: stp.url(), say: await stp.textContent('#sb-say'), kept: await subS.inputValue(), dialog: dlg.seen };
  check('Studio: Approve / Publish / Take off with a change unsaved is stopped and says why', guard.dialog === '' && guard.url.split('?')[0] === SL
        && /uses what is saved/.test(guard.say) && guard.kept === wasS + ' (audit fail)', `${guard.say} · dialog: ${guard.dialog || 'none'} · kept: ${guard.kept}`);
  dlg.seen = '';
  await stp.click('nav.atabs a[href$="/artwork"]', { timeout: 5000, noWaitAfter: true }).catch(() => {});
  await stp.waitForTimeout(800);
  check('Studio: leaving a tab with unsaved changes asks first, and keeps what was typed', dlg.seen === 'beforeunload' && stp.url().split('?')[0] === SL
        && (await subS.inputValue()) === wasS + ' (audit fail)', `${dlg.seen || 'no dialog'} · ${stp.url()}`);
  dlg.mode = 'accept';
  await Promise.all([stp.waitForURL(/msg=/, { timeout: 10000 }).catch(() => {}), stp.keyboard.press('Control+s')]);
  check('Studio: Ctrl+S saves', /msg=Saved/.test(stp.url()) && (await stp.locator('#subtitle').inputValue()).trim() === (wasS + ' (audit fail)').trim(), stp.url());
  await stp.goto(SL, { waitUntil: 'load' });
  await stp.locator('#subtitle').fill(wasS);                                  // leave it as it was
  await Promise.all([stp.waitForURL(/msg=/, { timeout: 10000 }).catch(() => {}), stp.click('#sb-save')]);
  // Round-11 fourth review: a change put back is not unsaved, and "Undo changes" puts a form back.
  await stp.goto(SL, { waitUntil: 'load' });
  const sb2 = stp.locator('#subtitle'), w2 = await sb2.inputValue();
  await sb2.fill(w2 + ' x'); await sb2.fill(w2);
  const backClean = await stp.locator('#savebar').isHidden();
  await sb2.fill(w2 + ' (undo me)');
  await stp.click('#sb-undo');
  const undone = { value: await sb2.inputValue(), hidden: await stp.locator('#savebar').isHidden() };
  check('Studio: a change put back is not unsaved, and "Undo changes" restores the form', backClean && undone.value === w2 && undone.hidden,
        `put back: ${backClean} · after undo: "${undone.value}" bar hidden ${undone.hidden}`);
  // 3. The Graphics preview follows what is typed, with the fill-ins and no doubled separators.
  await stp.goto(SL + '/graphics', { waitUntil: 'load' });
  await stp.locator('#card_label').fill('Audit label');
  await stp.locator('#sub_line').fill('{series} · {edition} · {date}');
  const pv = await stp.evaluate(() => [document.getElementById('pv-l').textContent, document.getElementById('pv-s').textContent]);
  check('Studio: the Graphics preview follows what is typed', pv[0] === 'Audit label' && /\d\d\.\d\d\.\d{4}$/.test(pv[1]) && !/[{}]/.test(pv[1]) && !/· ·|^·/.test(pv[1]), pv.join(' | '));
  // 9 (independent review). Markup typed into the card is shown as text and never runs; an accent outside the palette
  //    changes nothing.
  const evil = '<img src=x onerror="window.__pwned=1">';
  await stp.locator('#card_label').fill(evil); await stp.locator('#sub_line').fill(evil + ' {title}');
  await stp.evaluate(() => { const sel = document.getElementById('accent'); const o = document.createElement('option');
    o.value = 'red;background:url(x)'; o.textContent = 'x'; sel.appendChild(o); sel.value = o.value; sel.dispatchEvent(new Event('change', { bubbles: true })); });
  await stp.waitForTimeout(300);
  const inj = await stp.evaluate(() => { const f = document.querySelector('.frame'); const acc = JSON.parse(f.getAttribute('data-accents'));
    return { label: document.getElementById('pv-l').textContent, imgs: f.querySelectorAll('img').length, pwned: !!window.__pwned,
             accent: getComputedStyle(f.querySelector('.ac')).getPropertyValue('--accent').trim(), palette: Object.values(acc) }; });
  // The card label field holds 24 characters, so it keeps the start of the markup; the sub-line holds all of it.
  inj.field = await stp.locator('#card_label').inputValue(); inj.sub = await stp.evaluate(() => document.getElementById('pv-s').textContent);
  check('Studio: markup in the preview is text only, and an unknown accent changes nothing', inj.label === inj.field && inj.label.startsWith('<img')
        && inj.sub.startsWith(evil) && inj.imgs === 0 && !inj.pwned
        && inj.palette.includes(inj.accent), `imgs ${inj.imgs} · ran: ${inj.pwned} · accent ${inj.accent}`);
  // Round-11 third review: approving a revision with the package form edited is stopped, and the edits stay.
  const appr = stp.locator('section button[name="action"][value="approve"]').first();
  if (await appr.count()) {
    const before = stp.url();
    await appr.click({ timeout: 5000, noWaitAfter: true }).catch(() => {});
    await stp.waitForTimeout(600);
    const g = { url: stp.url(), say: await stp.textContent('#sb-say'), kept: await stp.locator('#card_label').inputValue() };
    check('Studio: approving with the package form edited is stopped, and the edits stay', g.url === before && /first/.test(g.say) && g.kept.startsWith('<img'),
          `${g.say} · kept: ${g.kept}`);
  } else check('Studio: approving with the package form edited is stopped, and the edits stay', false, 'no Approve button in the fixture');
  // 4. Links to a section of the old one-page Studio land on the tab that holds it.
  const lost = [];
  for (const [hsh, t] of [['#registration', '/signup'], ['#graphics-h', '/graphics'], ['#flyer-h', '/artwork'], ['#history', '/history']]) {
    await stp.goto(SL + hsh, { waitUntil: 'load' });
    await stp.waitForURL((u) => u.pathname.endsWith(t), { timeout: 5000 }).catch(() => {});
    if (!new URL(stp.url()).pathname.endsWith(t)) lost.push(`${hsh} → ${stp.url()}`);
  }
  check('Studio: links to the old sections land on their tab', lost.length === 0, lost.join(', '));
  await stp.close();
  // 5. Show night on a phone while the show is on: the live artist's cue buttons are on the first screen.
  await sp.goto(P + '/staff/show', { waitUntil: 'load' });
  const live = await sp.evaluate(() => {
    const r = document.querySelector('li.air'), sn = document.getElementById('sn');
    if (!r) return { none: true, showing: !!(sn && sn.classList.contains('showing')) };
    const btns = [...r.querySelectorAll('.cues .btn')];
    const nx = document.querySelector('#lane-music') && document.querySelector('#lane-music').closest('section').querySelector('li.next');
    return { cueBottom: Math.round(Math.max(...btns.map((b) => b.getBoundingClientRect().bottom + scrollY))), buttons: btns.length,
             oair: Math.round(document.querySelector('.oair').getBoundingClientRect().top + scrollY),
             next: nx ? Math.round(nx.getBoundingClientRect().top + scrollY) : null, showing: sn.classList.contains('showing') };
  });
  check("Show night on a phone, show on: the live artist's cue buttons are on the first screen", !live.none && live.showing && live.buttons > 0 && live.cueBottom <= 844, JSON.stringify(live));
  await sp.screenshot({ path: path.join(out, 'shots', 'show-live-first-390.jpg'), type: 'jpeg', quality: 80 });   // the first screen
  // 10c (independent review). NEXT counts down on its own row, and the other lane's next is on the first screen.
  const nx = await sp.evaluate(() => { const r = document.querySelector('li.next .in[data-at]'), v = document.querySelector('.sn-now .nx[data-lane="visual"]');
    return { countdown: r ? r.textContent.trim() : null, visual: v && getComputedStyle(v).display !== 'none' ? v.textContent.trim() : null,
             visualTop: v ? Math.round(v.getBoundingClientRect().top + scrollY) : -1 }; });
  check("Show night on a phone, show on: NEXT counts down on its row, and the other lane's next is on the first screen",
        /\(in |\(due now|\(tomorrow/.test(nx.countdown || '') && /^Visuals next/.test(nx.visual || '') && nx.visualTop > 0 && nx.visualTop < 844, JSON.stringify(nx));
  // 10b (independent review). A long event title: the clock stays on the title's line, and the cue buttons stay on the
  //     first screen. The page is served with the longest title the Studio allows (80 characters).
  const longT = 'Ensemble Nocturne für Elektronische Klangforschung — Winter Solstice All-Nighter';
  const showPage = /\/staff\/show(\?.*)?$/;
  await sp.route(showPage, async (route) => { if (/part=live/.test(route.request().url())) return route.continue();
    const r = await route.fetch(); const b = (await r.text()).replace(/(<div class="sn-head"><strong>)[^<]*(<\/strong>)/, `$1${longT}$2`); await route.fulfill({ response: r, body: b }); });
  await sp.goto(P + '/staff/show', { waitUntil: 'load' });
  const lt = await sp.evaluate(() => { const h = document.querySelector('.sn-title h1').getBoundingClientRect(), c = document.querySelector('.sn-tclock').getBoundingClientRect();
    const btns = [...document.querySelectorAll('li.air .cues .btn')];
    return { titled: document.querySelector('.sn-head strong').textContent.length > 60, clockLine: Math.abs(c.top - h.top) < h.height && c.height < 40, cueBottom: btns.length ? Math.round(Math.max(...btns.map((b) => b.getBoundingClientRect().bottom + scrollY))) : -1 }; });
  await sp.screenshot({ path: path.join(out, 'shots', 'show-live-first-long-title-390.jpg'), type: 'jpeg', quality: 80 });
  await sp.unroute(showPage);
  check('Show night on a phone, long title: the clock stays on its line and the cue buttons on the first screen', lt.titled && lt.clockLine && lt.cueBottom > 0 && lt.cueBottom <= 844, JSON.stringify(lt));
  // 6. Finished sets fold, and the fold stays as the operator left it when the lane comes again from the server. Each
  //    refresh here carries a changed row list, so the lane is replaced as it is when a set finishes.
  let bump = 0;
  await sp.route(/part=live/, async (route) => { const r = await route.fetch(); const b = (await r.text()).replace(/data-rows="([^"]*)"/, (m, v) => `data-rows="${v}x${++bump}"`); await route.fulfill({ response: r, body: b }); });
  const f0 = await sp.evaluate(() => { const d = document.querySelector('details[data-fold="music"]'); if (!d) return 'none';
    d.open = true; d.closest('[data-rows]').__old = 1; return d.querySelector('summary').textContent.trim(); });
  const folds = [];
  for (let i = 0; i < 2; i++) {
    const was = bump;
    await sp.waitForFunction((w) => window.__bumpSeen !== w, was, { timeout: 100 }).catch(() => {});
    await sp.waitForTimeout(6000);
    folds.push(await sp.evaluate(() => { const d = document.querySelector('details[data-fold="music"]'); const lane = d && d.closest('[data-rows]');
      const out = { open: !!(d && d.open), replaced: !!(lane && !lane.__old) }; if (lane) lane.__old = 1; return out; }));
  }
  await sp.unroute(/part=live/);
  check('Show night: finished sets fold, and stay open across two refreshes that replace the lane',
        f0 !== 'none' && folds.every((f) => f.open && f.replaced), `${f0} · ${JSON.stringify(folds)}`);
  const laneBox = await sp.locator('#lane-music').evaluate((h) => { const r = h.closest('section').getBoundingClientRect(); return { y: r.top + scrollY, h: r.height }; });
  await sp.screenshot({ path: path.join(out, 'shots', 'show-fold-open-390.jpg'), type: 'jpeg', quality: 80,
                        clip: { x: 0, y: Math.max(0, laneBox.y - 8), width: 390, height: Math.min(laneBox.h + 16, 900) }, fullPage: true });
  // 7. Today on a phone while something is on air: On air starts within the first 300 px.
  await sp.goto(P + '/staff/today', { waitUntil: 'load' });
  const oa = await sp.evaluate(() => { const e = document.querySelector('.oair'); return e ? Math.round(e.getBoundingClientRect().top + scrollY) : -1; });
  check('Today on a phone, on air: On air starts within the first 300 px', oa >= 0 && oa <= 300, `${oa} px`);
  // Round-11 third review: signed out, Show night says it stopped updating (it kept "Updated just now").
  await sp.goto(P + '/staff/show', { waitUntil: 'load' });
  await phs.clearCookies();
  await sp.waitForFunction(() => /Signed out/.test((document.getElementById('sn-stale') || {}).textContent || ''), null, { timeout: 12000 }).catch(() => {});
  const so = await sp.evaluate(() => { const e = document.getElementById('sn-stale'); return { text: e.textContent, shown: !e.hidden }; });
  check('Show night signed out: says it stopped updating', so.shown && /Signed out/.test(so.text), so.text);
  await phs.addCookies([{ name: 'c66_s', value: staff, url: P }]);
  await phs.close();
  // Round-13 review: on the artist's page only the On air chip changed, so it could read "Confirmed" beside "You're on
  // air now". When the answer changes, the whole show card is drawn again from the server, said once, not drawn again.
  if (artist) {
    const ak = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 });
    await ak.addCookies([{ name: 'c66_s', value: artist, url: P }]);
    const ap = await ak.newPage();
    await ap.clock.install();
    await ap.goto(P + '/me', { waitUntil: 'load' });
    const first = await ap.evaluate(() => { const c = document.querySelector('.status[data-rid]');
      return c ? { rid: c.getAttribute('data-rid'), on: c.getAttribute('data-on') } : null; });
    const name = 'Artist page: when on air changes, the whole card is drawn again and said once';
    if (!first) check(name, false, 'no live status on /me');
    else {
      const flip = first.on === '1' ? '0' : '1';
      let draws = 0;
      await ap.route('**/live/status', (r) => r.fulfill({ contentType: 'application/json', body: JSON.stringify({ on_air: flip === '1' }) }));
      await ap.route(P + '/me', async (r) => {       // the server's card, marked, as it would be once the state changed
        if (r.request().resourceType() !== 'fetch') return r.continue();
        draws++;
        const res = await r.fetch(); let body = await res.text();
        const i = body.indexOf('id="show-' + first.rid + '"'), j = body.indexOf('</section>', i);
        const card = body.slice(i, j).replace('data-on="' + first.on + '"', 'data-on="' + flip + '"')
          .replace('<span class="label">Next</span>', '<span class="label">Next</span><b id="redrawn" hidden></b>');
        await r.fulfill({ response: res, body: body.slice(0, i) + card + body.slice(j) });
      });
      await ap.clock.fastForward(16000);
      await ap.waitForFunction(() => !!document.getElementById('redrawn'), null, { timeout: 8000 }).catch(() => {});
      const got = await ap.evaluate(() => { const c = document.querySelector('.status[data-rid]');
        return { redrawn: !!document.getElementById('redrawn'), on: c && c.getAttribute('data-on'), said: document.getElementById('me-said').textContent,
                 local: [...document.querySelectorAll('.card [data-utc]')].every((e) => e.textContent), focus: document.activeElement === document.body }; });
      await ap.evaluate(() => { document.getElementById('me-said').textContent = ''; });
      await ap.clock.fastForward(16000);
      await ap.waitForTimeout(1500);
      const again = await ap.evaluate(() => document.getElementById('me-said').textContent);
      check(name, got.redrawn && got.on === flip && got.said && got.local && got.focus && draws === 1 && !again,
            JSON.stringify({ ...got, draws, again }));
    }
    await ak.close();
  }

  // The VJ's music monitor (CLUB66-ADD-VJ-AUDIO-2026-V1, VJA-01/07): in Lumen's green room, with her connection test
  // window open, Join audio gets a grant from the portal, MediaMTX asks the portal, the browser receives the programme
  // music over WebRTC and the page says it is listening; Leave stops it. Run when the audit has MediaMTX (AUDIT_MEDIAMTX).
  // Mode C (recorded collaboration): Lumen plays the mix Nocturne shared with her, in her green room, and seeks in
  // it; the portal answers with private, uncached partial responses (206) and the browser keeps playing.
  if (vjSession) try {
    const rk = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 });
    await rk.addCookies([{ name: 'c66_s', value: vjSession, url: P }]);
    const rp = await rk.newPage();
    const got = [];
    rp.on('response', (r) => { if (r.url().includes('/reference/')) got.push({ s: r.status(), cr: r.headers()['content-range'] || '', cc: r.headers()['cache-control'] || '' }); });
    await rp.goto(P + '/me', { waitUntil: 'load' });
    await rp.goto(P + await rp.getAttribute('a[href$="/live"]', 'href'), { waitUntil: 'load' });
    const has = await rp.locator('#prepare audio').count();
    let res = { has };
    if (has) {
      res = await rp.evaluate(async () => {
        const a = document.querySelector('#prepare audio'); a.muted = true;
        const wait = (f, ms) => new Promise((ok) => { const t0 = Date.now(); const i = setInterval(() => { if (f() || Date.now() - t0 > ms) { clearInterval(i); ok(f()); } }, 100); });
        await a.play().catch(() => {});
        const played = await wait(() => a.currentTime > 1, 8000);
        a.currentTime = 15;
        const sought = await wait(() => a.currentTime >= 15.5 && !a.paused, 8000);
        return { has: 1, played, sought, t: Math.round(a.currentTime * 10) / 10, dur: Math.round(a.duration), error: a.error && a.error.code };
      });
    }
    const partial = got.length && got.every((g) => g.s === 206 && /^bytes \d+-\d+\/\d+$/.test(g.cr) && g.cc === 'private, no-store');
    check('Green room (VJ): the mix shared with her plays, and seeking works (Mode C)', res.has && res.played && res.sought && partial,
          JSON.stringify({ ...res, responses: got.length, partial: !!partial }));
    await rp.locator('#prepare').scrollIntoViewIfNeeded();
    await rp.screenshot({ path: path.join(out, 'shots', 'green-room-vj-prepare-390.jpg'), type: 'jpeg', quality: 80, fullPage: false });
    await rk.close();
  } catch (e) { check('Green room (VJ): the Mode C listening check ran to the end', false, String(e).slice(0, 200)); }

  const vjS = vjSession;
  if (withMtx && vjS) try {
    const vk = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 });
    await vk.addCookies([{ name: 'c66_s', value: vjS, url: P }]);
    const vp = await vk.newPage();
    await vp.goto(P + '/me', { waitUntil: 'load' });
    const room = await vp.getAttribute('a[href$="/live"]', 'href');
    await vp.goto(P + room, { waitUntil: 'load' });
    await vp.click('#vjm-join');
    const st = await vp.waitForFunction(() => /Listening|silent/.test(document.getElementById('vjm-st').textContent), null, { timeout: 20000 })
      .then(() => vp.textContent('#vjm-st')).catch(async () => 'timeout: ' + await vp.textContent('#vjm-st'));
    check('Green room (VJ): Join audio admits her to the music monitor and says what it hears', /Listening|silent/.test(st), st);
    await vp.locator('.vjmon').scrollIntoViewIfNeeded();
    await vp.screenshot({ path: path.join(out, 'shots', 'green-room-vj-monitor-390.jpg'), type: 'jpeg', quality: 80, fullPage: false });
    const deletes = [];
    vp.on('response', (r) => { if (r.request().method() === 'DELETE' && r.url().includes('/vjmon/live/whep')) deletes.push(r.status() + ' ' + new URL(r.url()).pathname); });
    await vp.click('#vjm-leave');
    const left = await vp.textContent('#vjm-st');
    check('Green room (VJ): Leave stops the music monitor', /Not joined/.test(left) && !(await vp.isHidden('#vjm-join')), left);
    await vp.waitForTimeout(1500);
    // Leave also closes the session at MediaMTX (WHEP DELETE), across origins, freeing its place at once.
    check('Green room (VJ): Leave closes the session at MediaMTX', deletes.length === 1 && /^2\d\d /.test(deletes[0]), JSON.stringify(deletes));
    // Stopped by staff while listening (addendum §03): the engine closes her session; the page says why, not
    // "Listening." or a bare "connection lost". Then allowed again, as the fixture was.
    await vp.click('#vjm-join');
    await vp.waitForFunction(() => /Listening|silent/.test(document.getElementById('vjm-st').textContent), null, { timeout: 20000 }).catch(() => {});
    const rid = room.split('/')[3];
    const sk = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 1 });
    await sk.addCookies([{ name: 'c66_s', value: staff, url: P }]);
    const sp = await sk.newPage();
    await sp.goto(P + '/staff?sel=' + rid + '#live', { waitUntil: 'load' });
    const stopBtn = sp.locator('#live button[value="monitor:stop"]'), found = await stopBtn.count();
    const t0 = Date.now();
    if (found) await stopBtn.first().click({ timeout: 8000 }).catch((e) => check('Staff: Stop their music can be pressed', false, String(e).slice(0, 160)));
    const said = await vp.waitForFunction(() => /Stopped by the producer/.test(document.getElementById('vjm-st').textContent), null, { timeout: 30000 })
      .then(() => vp.textContent('#vjm-st')).catch(async () => 'timeout: ' + await vp.textContent('#vjm-st'));
    check('Green room (VJ): stopped by staff while listening, the page says so', /Stopped by the producer/.test(said),
          `${said} · ${((Date.now() - t0) / 1000).toFixed(1)} s after Stop · staff button found: ${found}`);
    await sp.goto(P + '/staff?sel=' + rid + '#live', { waitUntil: 'load' });
    if (await sp.locator('#live button[value="monitor:allow"]').count()) await sp.locator('#live button[value="monitor:allow"]').first().click({ timeout: 8000 }).catch(() => {});
    await sk.close();
    await vk.close();
  } catch (e) { check('Green room (VJ): the music monitor checks ran to the end', false, String(e).slice(0, 200)); }

  await browser.close();
  fs.writeFileSync(path.join(out, 'interact.json'), JSON.stringify(checks, null, 1));
  for (const c of checks) console.log(`${c.ok ? 'ok  ' : 'FAIL'} ${c.name}${c.detail ? ': ' + c.detail : ''}`);
  process.exit(checks.every((c) => c.ok) ? 0 : 1);
})();
