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
    // An error page's own status (the 400 or 404 it is meant to return) is not a console error (UX review, 20 Dec).
    page.on('console', m => { if (m.type() !== 'error') return;
      if (/^Failed to load resource/.test(m.text()) && (m.location() || {}).url === r.url) return;
      errors.push('console: ' + m.text().slice(0, 160)); });
    let status = 0;
    try {
      const resp = await page.goto(r.url, { waitUntil: r.live ? 'load' : 'networkidle', timeout: 20000 });
      status = resp ? resp.status() : 0;
    } catch (e) { errors.push('load: ' + String(e.message).slice(0, 120)); }
    await page.waitForTimeout(r.settle_ms || 600);
    const file = vp[0] === 1280 && vp[1] !== 800 ? `${r.id}-${vp[0]}x${vp[1]}.jpg` : `${r.id}-${vp[0]}.jpg`;   // a short laptop gets its own shot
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
        if (!vis(el) || el.closest('[aria-hidden="true"]') || el.tabIndex < 0) continue;   // spam traps and hidden controls
        const b = el.getBoundingClientRect();
        const t = el.type === 'checkbox' || el.type === 'radio';
        // WCAG 2.5.8 exempts a link inside a sentence; count it only when it stands alone.
        const inline = el.tagName === 'A' && [...el.parentElement.childNodes].some(n => n !== el && n.nodeType === 3 && n.textContent.trim().length > 2);
        if (!t && !inline && (b.width < 24 || b.height < 24)) tiny.push((el.tagName + ' ' + (el.textContent || el.name || '').trim()).slice(0, 40));
      }
      // Is this element (or, with self, its own content) cut off by a sideways scroller inside the window? An absolutely
      // positioned box escapes a scroller unless its positioning box is inside it.
      const clipped = (start, self) => { let cb = null;
        for (let a = start, first = true; a && a !== document.body; a = a.parentElement, first = false) {
          const cs = getComputedStyle(a);
          if ((self || !first) && cs.overflowX !== 'visible' && a.getBoundingClientRect().right <= innerWidth + 1 && (!cb || a === cb || a.contains(cb))) return true;
          if (!cb && (cs.position === 'absolute' || cs.position === 'fixed')) cb = cs.position === 'fixed' ? document.body : (a.offsetParent || document.body);
        }
        return false; };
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
               // Which elements stick out: the outermost ones whose right edge passes the window while their parent's does not.
               overflow_by: document.documentElement.scrollWidth > window.innerWidth + 1 ? [...document.querySelectorAll('body *')].filter(el => {
                 const r = el.getBoundingClientRect(); if (!r.width || r.right <= innerWidth + 1 || clipped(el, false)) return false;
                 const p = el.parentElement;
                 return p === document.body || p.getBoundingClientRect().right <= innerWidth + 1 || clipped(p, false);
               }).slice(0, 6).map(el => `${el.tagName.toLowerCase()}${el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\s+/).join('.') : ''} ${Math.round(el.getBoundingClientRect().right)}px`)
                 .concat((() => {   // text that runs out of its own box (a long word or a no-wrap line) is not an element
                   const out = [], w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
                   for (let n; (n = w.nextNode()) && out.length < 4;) {
                     if (!n.textContent.trim()) continue; const rg = document.createRange(); rg.selectNodeContents(n);
                     const r = rg.getBoundingClientRect(); if (!r.width || r.right <= innerWidth + 1) continue;
                     if (!clipped(n.parentElement, true)) out.push(`text in ${n.parentElement.tagName.toLowerCase()}${n.parentElement.className && typeof n.parentElement.className === 'string' ? '.' + n.parentElement.className.trim().split(/\s+/).join('.') : ''} "${n.textContent.trim().slice(0, 30)}" ${Math.round(r.right)}px`);
                   }
                   return out; })()) : [],
               title: document.title, h1: (document.querySelector('h1') || {}).textContent || null };
    });
    // Keyboard: tab through up to 120 stops (round-20 review: 40 left long staff pages unswept); every stop must show
    // focus and be scrolled into view.
    // Fresh load first: the focus check above moves the browser's focus starting point to the end of the page.
    const kb = { stops: 0, invisible: [], offscreen: [], trapped: false, wrapped: false };
    await page.goto(r.url, { waitUntil: 'load', timeout: 20000 }); await page.waitForTimeout(300);
    let last = null, repeats = 0;
    for (let i = 0; i < 120; i++) {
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
    // Lab performance proxy (not field Core Web Vitals): phone widths under a slow-4G-like network and 4x CPU slowdown,
    // desktop widths unthrottled. LCP and CLS from the browser's own observers; long tasks as a responsiveness hint.
    let perf = null;
    if (vp === r.viewports[0] || vp[0] >= 1280 && r.viewports.filter(v => v[0] >= 1280)[0] === vp) {
      const pc = await browser.newContext({ viewport: { width: vp[0], height: vp[1] } });
      if (r.cookie) await pc.addCookies([{ name: 'c66_s', value: r.cookie, url: r.url }]);
      const pp = await pc.newPage(); const phone = vp[0] < 1000;
      if (phone) { const cdp = await pc.newCDPSession(pp);
        await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 150, downloadThroughput: 1.6e6 / 8, uploadThroughput: 0.75e6 / 8 });
        await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 }); }
      let bytes = 0, reqs = 0;
      pp.on('response', async x => { reqs++; try { bytes += (await x.body()).length; } catch (e) {} });
      await pp.addInitScript(() => { window.__p = { lcp: 0, cls: 0, lt: 0 };
        new PerformanceObserver(l => l.getEntries().forEach(e => window.__p.lcp = e.startTime)).observe({ type: 'largest-contentful-paint', buffered: true });
        new PerformanceObserver(l => l.getEntries().forEach(e => { if (e.hadRecentInput) return; window.__p.cls += e.value;
          if (e.value > 0.01) (window.__p.shifts = window.__p.shifts || []).push(Math.round(e.value * 1000) / 1000 + ' ' + (e.sources || []).map(x => x.node ?
            (x.node.nodeType === 1 ? x.node.tagName + (x.node.id ? '#' + x.node.id : '') + (x.node.className ? '.' + String(x.node.className).split(' ')[0] : '') : '#text<' + (x.node.parentElement ? x.node.parentElement.tagName + (x.node.parentElement.id ? '#' + x.node.parentElement.id : '') + (x.node.parentElement.className ? '.' + String(x.node.parentElement.className).split(' ')[0] : '') : '') + '>') : '?').slice(0, 3).join(',')); })).observe({ type: 'layout-shift', buffered: true });
        new PerformanceObserver(l => l.getEntries().forEach(e => window.__p.lt += Math.max(0, e.duration - 50))).observe({ type: 'longtask', buffered: true }); });
      try { await pp.goto(r.url, { waitUntil: 'load', timeout: 60000 }); await pp.waitForTimeout(1500);
            const m = await pp.evaluate(() => window.__p);
            perf = { profile: phone ? 'phone: 150 ms RTT, 1.6 Mb/s, CPU x4' : 'desktop: unthrottled', lcp_ms: Math.round(m.lcp),
                     cls: Math.round(m.cls * 1000) / 1000, shifts: m.shifts || [], blocking_ms: Math.round(m.lt), requests: reqs, kb: Math.round(bytes / 1024) }; } catch (e) {}
      await pc.close();
    }
    results.push({ id: r.id, name: r.name, surface: r.surface, state: r.state, url: r.url.replace(/^https?:\/\/[^/]+/, ''),
                   width: vp[0], status, shot: 'shots/' + file, js_errors: errors, axe, keyboard: kb, zoom200: zoom, perf, ...facts });
    await ctx.close();
    process.stdout.write(`${r.id}@${vp[0]} ${status} axe=${axe.length}\n`);
  }
}
await browser.close();
fs.writeFileSync(path.join(outDir, 'results.json'), JSON.stringify(results, null, 1));
})().catch(e => { console.error(e); process.exit(1); });
