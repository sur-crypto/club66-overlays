// Artist "Change details" (UX-02): every field the artist entered is filled in, edits save, nothing is lost.
//   python3 platform/tools/ux_signup_run.py <out dir> ux_change_details.cjs
const { chromium } = require('playwright');
const fs = require('fs');
const [base, out] = process.argv.slice(2);
const linkFor = (to, path) => { for (const f of fs.readdirSync(out + '/outbox').sort().reverse()) {
  const m = JSON.parse(fs.readFileSync(out + '/outbox/' + f)); if (m.to === to) { const x = m.text.match(new RegExp('https?://[^\\s]+/' + path + '/[A-Za-z0-9_\\-]+')); if (x) return x[0].replace(/^https?:\/\/[^/]+/, base); } } };
(async () => {
  const b = await chromium.launch(), res = {};
  const p = await (await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, hasTouch: true })).newPage();
  const entered = { stage_name: 'Kerri Chandler', email: 'kerri@example.com', city: 'Berlin', genres: 'deep house, garage',
                    social_link: 'https://soundcloud.com/kerri', availability: 'any time after 7', notes: 'Bringing a controller' };
  await p.goto(base + '/join/2026-12-18');
  for (const [k, v] of Object.entries(entered)) await p.fill('#' + k, v);
  await p.check('input[name=format][value=live_audio_set]'); await p.check('input[name=visuals][value=own_vj]');
  await p.fill('#vj_name', 'Lumen'); await p.fill('#vj_email', 'lumen@example.com');
  await p.selectOption('#requested_minutes', '90').catch(() => p.check('input[name=requested_minutes][value="90"]'));
  await Promise.all([p.waitForNavigation(), p.click('button[type=submit]')]);
  const after = await p.textContent('main, body'); if (!/Check your email/.test(after)) { console.log('SIGNUP DID NOT GO THROUGH:', (await p.$$eval('#problems li', l => l.map(x => x.textContent))).join(' | ')); }
  await p.goto(linkFor('kerri@example.com', 'verify'));
  // Confirming the email signs the artist in (as it does for real).
  await p.goto(base + '/me');
  await Promise.all([p.waitForNavigation(), p.click('text=Change details')]);
  const got = await p.evaluate(() => {
    const v = id => (document.getElementById(id) || {}).value;
    const c = n => (document.querySelector(`input[name=${n}]:checked`) || {}).value;
    const m = document.getElementById('requested_minutes');
    return { stage_name: v('stage_name'), email: v('email'), city: v('city'), genres: v('genres'), social_link: v('social_link'),
             availability: v('availability'), notes: v('notes'), format: c('format'), visuals: c('visuals'), vj_name: v('vj_name'),
             vj_email: v('vj_email'), minutes: m ? m.value : c('requested_minutes'), url: location.pathname };
  });
  res.got = got;
  res.all_filled = Object.entries(entered).every(([k, v]) => got[k] === v) && got.format === 'live_audio_set' && got.visuals === 'own_vj'
    && got.vj_name === 'Lumen' && got.vj_email === 'lumen@example.com' && String(got.minutes) === '90';
  await p.screenshot({ path: out + '/change-details-phone.png', fullPage: true });
  // Edit one field and save: back on Your page, the change is there and nothing else was lost.
  await p.fill('#city', 'Detroit');
  await Promise.all([p.waitForNavigation(), p.click('form[action^="/join"] button[type=submit]')]);
  res.saved_to_your_page = /\/me/.test(p.url());
  await p.click('text=Change details');
  res.edit_kept_others_intact = await p.evaluate(() => document.getElementById('city').value === 'Detroit' &&
    document.getElementById('notes').value === 'Bringing a controller' && document.getElementById('vj_name').value === 'Lumen');
  console.log(JSON.stringify(res, null, 1));
  console.log(res.all_filled && res.saved_to_your_page && res.edit_kept_others_intact ? 'ALL PASS' : 'FAILED');
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
