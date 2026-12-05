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
const routes = JSON.parse(fs.readFileSync(routesFile, 'utf8'));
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
        if (!t && (b.width < 24 || b.height < 24)) tiny.push((el.tagName + ' ' + (el.textContent || el.name || '').trim()).slice(0, 40));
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
    results.push({ id: r.id, name: r.name, surface: r.surface, state: r.state, url: r.url.replace(/^https?:\/\/[^/]+/, ''),
                   width: vp[0], status, shot: 'shots/' + file, js_errors: errors, axe, ...facts });
    await ctx.close();
    process.stdout.write(`${r.id}@${vp[0]} ${status} axe=${axe.length}\n`);
  }
}
await browser.close();
fs.writeFileSync(path.join(outDir, 'results.json'), JSON.stringify(results, null, 1));
})().catch(e => { console.error(e); process.exit(1); });
