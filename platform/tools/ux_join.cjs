// Permanent registration link on a phone (Artist Sync spec 03): /join -> pick the session -> register -> confirm email
// -> /join shows "You've registered"; targets and layout checked at 375 px.
//   python3 platform/tools/ux_signup_run.py <out dir> ux_join.cjs
const { chromium } = require('playwright');
const fs = require('fs');
const [base, out] = process.argv.slice(2);
const linkFor = (to, path) => { for (const f of fs.readdirSync(out + '/outbox').sort().reverse()) {
  const m = JSON.parse(fs.readFileSync(out + '/outbox/' + f)); if (m.to === to) { const x = m.text.match(new RegExp('https?://[^\\s]+/' + path + '/[A-Za-z0-9_\\-]+')); if (x) return x[0].replace(/^https?:\/\/[^/]+/, base); } } };
(async () => {
  const b = await chromium.launch(), res = {};
  const p = await (await b.newContext({ viewport: { width: 375, height: 812 }, deviceScaleFactor: 2, hasTouch: true })).newPage();
  await p.goto(base + '/join');
  res.lists_session_with_local_time = await p.evaluate(() => /TWO YEARS/.test(document.body.textContent) && /Your time:/.test(document.body.textContent));
  res.no_sideways_scroll = await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1);
  res.register_button_44px = (await p.locator('text=Register for TWO YEARS').boundingBox()).height >= 44;
  await p.screenshot({ path: out + '/join-list-phone.png', fullPage: true });
  await Promise.all([p.waitForNavigation(), p.locator('text=Register for TWO YEARS').tap()]);
  res.opens_event_form = p.url().endsWith('/join/2026-12-18');
  await p.fill('#stage_name', 'Ada Okoro'); await p.fill('#email', 'ada@example.com');
  await p.check('input[name=format][value=prerecorded_mix]');
  await Promise.all([p.waitForNavigation(), p.click('form[action^="/join"] button[type=submit]')]);
  res.check_email_page = /Check your email/.test(await p.textContent('body'));
  await p.goto(linkFor('ada@example.com', 'verify'));
  await p.goto(base + '/join');
  res.shows_registered_after = /You've registered/.test(await p.textContent('body'));
  console.log(JSON.stringify(res, null, 1));
  console.log(Object.values(res).every(Boolean) ? 'ALL PASS' : 'FAILED');
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
