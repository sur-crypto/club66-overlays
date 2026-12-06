// Screenshots and automated accessibility checks for every route in routes.json (design audit, Design Direction 04, 08).
//   node design_audit_shots.cjs routes.json outdir path/to/axe.min.js
// For each route and viewport: a full-page JPEG, axe-core (WCAG 2.2 A/AA) violations, and measured facts the brief
// calls out: text smaller than 12px, targets smaller than 24x24 (WCAG 2.5.8), controls with no visible focus style,
// and horizontal overflow on small screens.
const { chromium } = require('playwright');
const fs = require('node:fs');
const path = require('node:path');

(async () => {
const [routesFile, outDir, axePath] = process.argv.slice(2);
const only = (process.env.AUDIT_ONLY || '').split(',').filter(Boolean);   // re-run a few routes while fixing
const routes = JSON.parse(fs.readFileSync(routesFile, 'utf8')).filter(r => !only.length || only.includes(r.id));
const axeSrc = fs.readFileSync(axePath, 'utf8');
fs.mkdirSync(path.join(outDir, 'shots'), { recursive: true });
const browser = await chromium.launch();
const results = [];

for (const r of routes) {
  for (const vp of r.viewports) {
    const ctx = await browser.newContext({ viewport: { width: vp[0], height: vp[1] }, deviceScaleFactor: 1, reducedMotion: 'reduce', bypassCSP: true });   // to inject the checker only
    if (r.cookie) await ctx.addCookies([{ name: 'c66_s', value: r.cookie, url: r.url }]);
    const page = await ctx.newPage();
    const errors = [];
    page.on('pageerror', e => errors.push(String(e.message).slice(0, 200)));
    page.on('console', m => { if (m.type() === 'error') errors.push('console: ' + m.text().slice(0, 160)); });
    let status = 0;
    try {
      const resp = await page.goto(r.url, { waitUntil: r.live ? 'load' : 'networkidle', timeout: 20000 });
      status = resp ? resp.status() : 0;
    } catch (e) { errors.push('load: ' + String(e.message).slice(0, 120)); }
    await page.waitForTimeout(r.settle_ms || 600);
    const file = `${r.id}-${vp[0]}.jpg`;
    await page.screenshot({ path: path.join(outDir, 'shots', file), fullPage: true, type: 'jpeg', quality: 72 });
    await page.addScriptTag({ content: axeSrc });
    const axe = await page.evaluate(async () => {
      const res = await window.axe.run(document, { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] } });
      return res.violations.map(v => ({ id: v.id, impact: v.impact, help: v.help, nodes: v.nodes.length,
                                        sample: v.nodes.slice(0, 3).map(n => n.target.join(' ')) }));
    });
    const facts = await page.evaluate(() => {
      const vis = el => { const s = getComputedStyle(el), b = el.getBoundingClientRect();
                          return s.visibility !== 'hidden' && s.display !== 'none' && b.width > 0 && b.height > 0; };
      const small = new Set(), tiny = [], nofocus = [];
      for (const el of document.querySelectorAll('body *')) {
        if (!vis(el)) continue;
        const own = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
        const fs_ = parseFloat(getComputedStyle(el).fontSize);
        if (own && fs_ < 12) small.add(fs_ + 'px');
      }
      const smallCount = [...document.querySelectorAll('body *')].filter(el => vis(el) &&
        [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && parseFloat(getComputedStyle(el).fontSize) < 12).length;
      for (const el of document.querySelectorAll('a[href], button, input:not([type=hidden]), select, textarea, [tabindex]')) {
        if (!vis(el)) continue;
        const b = el.getBoundingClientRect();
        const t = el.type === 'checkbox' || el.type === 'radio';
        // WCAG 2.5.8 exempts a link inside a sentence; count it only when it stands alone.
        const inline = el.tagName === 'A' && [...el.parentElement.childNodes].some(n => n !== el && n.nodeType === 3 && n.textContent.trim().length > 2);
        if (!t && !inline && (b.width < 24 || b.height < 24)) tiny.push((el.tagName + ' ' + (el.textContent || el.name || '').trim()).slice(0, 40));
      }
      // Focus visibility: focus each control and compare outline/box-shadow/border with the unfocused style.
      const ctrls = [...document.querySelectorAll('a[href], button, input:not([type=hidden]), select, textarea')].filter(vis).slice(0, 60);
      for (const el of ctrls) {
        const before = getComputedStyle(el); const b = [before.outlineStyle, before.outlineWidth, before.boxShadow, before.borderColor, before.backgroundColor].join('|');
        el.focus({ preventScroll: true });
        if (document.activeElement !== el) continue;          // disabled or inside a closed panel: cannot take focus
        const after = getComputedStyle(el); const a = [after.outlineStyle, after.outlineWidth, after.boxShadow, after.borderColor, after.backgroundColor].join('|');
        if (a === b || (after.outlineStyle === 'none' && after.boxShadow === 'none' && a === b)) nofocus.push((el.tagName + ' ' + (el.textContent || el.name || '').trim()).slice(0, 40));
      }
      document.activeElement && document.activeElement.blur();
      return { small_text_sizes: [...small].sort(), small_text_elements: smallCount, small_targets: tiny.length,
               small_target_samples: tiny.slice(0, 5), no_visible_focus: nofocus.length, no_focus_samples: nofocus.slice(0, 5),
               overflow_x: document.documentElement.scrollWidth > window.innerWidth + 1,
               title: document.title, h1: (document.querySelector('h1') || {}).textContent || null };
    });
    // Keyboard: tab through up to 40 stops; every stop must show focus and be scrolled into view.
    // Fresh load first: the focus check above moves the browser's focus starting point to the end of the page.
    const kb = { stops: 0, invisible: [], offscreen: [], trapped: false, wrapped: false };
    await page.goto(r.url, { waitUntil: 'load', timeout: 20000 }); await page.waitForTimeout(300);
    let last = null, repeats = 0;
    for (let i = 0; i < 40; i++) {
      await page.keyboard.press('Tab');
      const f = await page.evaluate(() => {
        const el = document.activeElement;
        if (!el || el === document.body) return null;
        if (!el.dataset.kbid) el.dataset.kbid = String(++window.__kbn || (window.__kbn = 1));
        const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
        const ring = cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0 || cs.boxShadow !== 'none';
        return { id: el.dataset.kbid, multipart: /^(date|time|datetime-local|month|week)$/.test(el.type || ''), key: (el.tagName + ' ' + (el.textContent || el.name || el.id || '').trim()).slice(0, 40),
                 ring, visible: r.bottom > 0 && r.top < innerHeight && r.width > 0, x: r.left + scrollX, y: r.top + scrollY };
      });
      if (!f) break;
      if (last && f.id === last) {                                    // Tab did not move focus
        if (f.multipart && ++repeats < 8) continue;                    // date/time fields: Tab walks the day, month, hour parts
        kb.trapped = f.key; break; }
      repeats = 0;       // Tab did not move focus: a trap
      if (f.id === '1' && kb.stops) { kb.wrapped = true; break; }    // back at the first stop: the whole page was reachable
      last = f.id; kb.stops++;
      if (!f.ring) kb.invisible.push(f.key);
      if (!f.visible) kb.offscreen.push(f.key);
    }
    // 200% zoom on desktop widths: half the CSS width must still reflow without sideways scrolling (WCAG 1.4.10).
    let zoom = null;
    if (vp[0] >= 1280) {
      const z = await (await browser.newContext({ viewport: { width: Math.round(vp[0] / 2), height: Math.round(vp[1] / 2) } })).newPage();
      if (r.cookie) await z.context().addCookies([{ name: 'c66_s', value: r.cookie, url: r.url }]);
      try { await z.goto(r.url, { waitUntil: 'load', timeout: 20000 }); await z.waitForTimeout(500);
            zoom = { width: Math.round(vp[0] / 2), overflow_x: await z.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1) }; } catch (e) {}
      await z.context().close();
    }
    results.push({ id: r.id, name: r.name, surface: r.surface, state: r.state, url: r.url.replace(/^https?:\/\/[^/]+/, ''),
                   width: vp[0], status, shot: 'shots/' + file, js_errors: errors, axe, keyboard: kb, zoom200: zoom, ...facts });
    await ctx.close();
    process.stdout.write(`${r.id}@${vp[0]} ${status} axe=${axe.length}\n`);
  }
}
await browser.close();
fs.writeFileSync(path.join(outDir, 'results.json'), JSON.stringify(results, null, 1));
})().catch(e => { console.error(e); process.exit(1); });
