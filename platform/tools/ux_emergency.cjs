// Independent emergency page on a phone (UX addendum 03, 05): Stop and Safe act on the first press, Dump needs a
// second press, the buttons stay put while status arrives, and each command reaches the queue the engine reads.
//   python3 platform/tools/ux_signup_run.py <out dir> ux_emergency.cjs
const { chromium } = require('playwright');
const { execFileSync } = require('child_process');
const [base, out, staff, dsn] = process.argv.slice(2);
const q = sql => execFileSync('psql', [dsn.replace(/user=postgres /, '') , '-U', 'postgres', '-At', '-c', sql]).toString().trim();
(async () => {
  const b = await chromium.launch(), res = {}, ok = [];
  const ctx = await b.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, hasTouch: true });
  await ctx.addCookies([{ name: 'c66_s', value: staff, url: base }]);
  const p = await ctx.newPage();
  await p.goto(base + '/staff/emergency');
  const y0 = (await p.locator('.emb.stop').boundingBox()).y;
  await p.waitForTimeout(3500);                                     // several status polls (engine absent: alerts appear)
  res.stop_did_not_move = (await p.locator('.emb.stop').boundingBox()).y === y0;
  res.stop_above_fold = y0 + 84 < 844;
  await Promise.all([p.waitForNavigation(), p.locator('.emb.stop').tap()]);
  res.stop_one_press = q("SELECT string_agg(op, ',') FROM emergency_command") === 'stop_all_output';
  await p.waitForTimeout(1800);
  res.feedback_at_the_buttons = /Stop all output: sent, waiting for the engine/.test(await p.textContent('#ack'));
  q("UPDATE emergency_command SET created_at = now() - interval '15 seconds'");    // the engine never picks it up
  await p.waitForTimeout(1800);
  res.says_when_not_picked_up = /not picked up after 1\d s.*terminal route/.test(await p.textContent('#ack'));
  q("UPDATE emergency_command SET acked_at = now(), accepted = true");              // as the engine would
  await p.waitForTimeout(1800);
  res.says_when_confirmed = /confirmed by the engine/.test(await p.textContent('#ack'));
  res.buttons_still_did_not_move = (await p.locator('.emb.stop').boundingBox()).y === y0;
  await Promise.all([p.waitForNavigation(), p.getByRole('button', { name: /Safe/ }).tap()]);
  res.safe_one_press = q("SELECT count(*) FROM emergency_command WHERE op = 'safe'") === '1';
  const dump = p.getByRole('button', { name: /Dump safety delay/ });
  await dump.tap(); await p.waitForTimeout(400);
  res.dump_first_press_only_arms = q("SELECT count(*) FROM emergency_command WHERE op = 'dump'") === '0' && /Press again/.test(await dump.textContent());
  await Promise.all([p.waitForNavigation(), p.getByRole('button', { name: /Press again/ }).tap()]);
  res.dump_second_press_sends = q("SELECT count(*) FROM emergency_command WHERE op = 'dump'") === '1';
  await p.screenshot({ path: out + '/emergency-phone.png' });
  console.log(JSON.stringify(res, null, 1));
  console.log(Object.values(res).every(Boolean) ? 'ALL PASS' : 'SOME FAILED');
  await b.close();
})();
