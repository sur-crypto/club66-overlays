// Signup form feedback at phone size: errors are always seen, with and without JavaScript.
//   node ux_signup.cjs <portal base url> <screenshot dir>
const { chromium } = require('playwright');
const [base, out] = process.argv.slice(2);
const inView = el => { const r = el.getBoundingClientRect(); return r.top >= -2 && r.top < window.innerHeight; };
(async () => {
  const b = await chromium.launch(), res = {};
  // 1. JavaScript on: empty submit is caught in the browser, no reload, summary in view and focused.
  let p = await (await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 })).newPage();
  await p.goto(base + '/join/2026-12-18');
  let navigated = false; p.on('framenavigated', () => { navigated = true; });
  await p.click('button[type=submit]');
  await p.waitForTimeout(400);
  res.js_empty = await p.evaluate(inView => {
    const s = document.getElementById('problems');
    return { shown: !s.hidden, in_view: new Function('el', 'return (' + inView + ')(el)')(s), focused: document.activeElement === s,
             items: [...s.querySelectorAll('li')].map(l => l.textContent),
             links_ok: [...s.querySelectorAll('a')].every(a => !!document.querySelector(a.getAttribute('href'))),
             invalid: document.querySelectorAll('[aria-invalid="true"]').length };
  }, inView.toString());
  res.js_empty.reloaded = navigated;
  await p.screenshot({ path: out + '/signup-errors-js.png' });
  // Fixing the name clears its message.
  await p.fill('#stage_name', 'Test DJ');
  res.js_fix_clears = await p.evaluate(() => !document.getElementById('err-stage_name'));
  // 2. JavaScript off: the server's answer opens on the summary, with "Error:" in the title.
  const ctx = await b.newContext({ viewport: { width: 390, height: 844 }, javaScriptEnabled: false, deviceScaleFactor: 2 });
  p = await ctx.newPage();
  await p.goto(base + '/join/2026-12-18');
  await p.fill('#stage_name', 'Test DJ'); await p.fill('#email', 'not-an-email');
  await p.check('input[name=format][value=live_av_set]');
  await p.click('button[type=submit]'); await p.waitForLoadState('load');
  res.nojs = { title: await p.title(), status_page: p.url().endsWith('#problems'),
               in_view: await p.evaluate(() => { const r = document.getElementById('problems').getBoundingClientRect(); return r.top >= -2 && r.top < innerHeight; }),
               items: await p.$$eval('#problems li', l => l.map(x => x.textContent)) };
  await p.screenshot({ path: out + '/signup-errors-nojs.png' });
  // 3. VJ role: the clearance box is required for VJs only.
  p = await (await b.newContext({ viewport: { width: 390, height: 844 } })).newPage();
  await p.goto(base + '/join/2026-12-18?as=vj');
  await p.fill('#stage_name', 'Lumen'); await p.fill('#email', 'lumen@example.com');
  await p.check('input[name=format][value=vj_live]');
  await p.click('button[type=submit]'); await p.waitForTimeout(300);
  res.vj_needs_clearance = await p.$$eval('#problems li', l => l.map(x => x.textContent));
  // 4. A correct musician signup goes through.
  p = await (await b.newContext({ viewport: { width: 390, height: 844 } })).newPage();
  await p.goto(base + '/join/2026-12-18');
  await p.fill('#stage_name', 'Test DJ'); await p.fill('#email', 'dj@example.com');
  await p.check('input[name=format][value=live_av_set]');
  await Promise.all([p.waitForNavigation(), p.click('button[type=submit]')]);
  res.valid_submits = (await p.textContent('body')).includes('Check your email');
  console.log(JSON.stringify(res, null, 1));
  await b.close();
})();
