// CLUB66 portal: scripts that run once the page is read (tabs, refreshes, saves). Linked from templates/base.html.
  document.querySelectorAll('[data-utc]').forEach(c66Local);
  // Signup detail: the sections marked data-tab become tabs beside Overview; links and returns to one open its tab.
  document.querySelectorAll('.detail').forEach(function (d) {
    var panels = [].slice.call(d.querySelectorAll(':scope > [data-tab]'));
    if (!panels.length) return;
    var head = d.querySelector(':scope > header'), bar = d.querySelector(':scope > .dtabs') || document.createElement('div');
    bar.className = 'dtabs'; bar.setAttribute('role', 'tablist'); bar.setAttribute('aria-label', 'Signup sections');
    var overview = [].slice.call(d.children).filter(function (el) {
      return el !== head && !el.hasAttribute('data-tab') && !el.matches('.back, .notice, .dtabs') && el.compareDocumentPosition(head) & Node.DOCUMENT_POSITION_PRECEDING;
    });
    var tabs = [['Overview', overview]].concat(panels.map(function (p) { return [p.getAttribute('data-tab'), [p]]; }));
    var buttons = tabs.map(function (t, i) {
      var b = document.createElement('button'); b.type = 'button'; b.setAttribute('role', 'tab'); b.id = 'dt-' + i;
      b.textContent = t[0];
      if (t[0] === 'Files') { var n = t[1][0].querySelectorAll('.sub').length;   /* one per file (round-16 review: .file inside .sub counted twice) */ if (n) { var c = document.createElement('span'); c.className = 'n'; c.textContent = n; b.appendChild(c); } }
      b.addEventListener('click', function () { show(i); });
      // The tab pattern in full (round-11 re-score): each panel labelled by its tab, each tab naming its panels.
      b.setAttribute('aria-controls', t[1].map(function (el, k) { if (!el.id) el.id = 'dtp-' + i + '-' + k;
        el.setAttribute('role', 'tabpanel'); el.setAttribute('aria-labelledby', b.id); return el.id; }).join(' '));
      bar.appendChild(b); return b;
    });
    function show(i) {
      tabs.forEach(function (t, j) { t[1].forEach(function (el) { if (el.hasAttribute('data-tab')) el.classList.toggle('tab-on', j === i); else el.hidden = j !== i; });
        buttons[j].setAttribute('aria-selected', j === i ? 'true' : 'false'); buttons[j].tabIndex = j === i ? 0 : -1; });
    }
    bar.addEventListener('keydown', function (e) {
      var i = buttons.indexOf(document.activeElement); if (i < 0) return;
      var k = e.key === 'ArrowRight' ? i + 1 : e.key === 'ArrowLeft' ? i - 1 : null; if (k === null) return;
      k = (k + buttons.length) % buttons.length; show(k); buttons[k].focus(); e.preventDefault();
    });
    if (!bar.parentNode) head.after(bar);
    var want = 0, h = location.hash.slice(1);
    tabs.forEach(function (t, i) { t[1].forEach(function (el) { if (h && (el.id === h || el.querySelector('#' + CSS.escape(h)))) want = i; }); });
    show(want);
    d.querySelectorAll('a[href^="#"]').forEach(function (a) { a.addEventListener('click', function () {
      var id = a.getAttribute('href').slice(1); tabs.forEach(function (t, i) { t[1].forEach(function (el) { if (el.id === id) show(i); }); }); }); });
  });
  // On air, kept current on every staff page (round-11 re-score: the header light and the On air element were drawn
  // once). Show night and the Emergency page refresh their own On air element; here only their header light, every 5 s
  // (round-15 review: it stayed as the page was loaded, all evening). An answer that does not come marks the light as
  // no longer updating instead of leaving it as if it were current.
  (function () {
    var slot = document.getElementById('airlight-slot'); if (!slot) return;
    var own = !!document.getElementById('live-part') || /^\/staff\/emergency/.test(location.pathname);
    var stale = function (why) { var a = slot.querySelector('.airlight'); if (!a || a.classList.contains('stale')) return;
      a.classList.add('stale'); a.title = 'Not updating: ' + why;
      var n = document.createElement('span'); n.className = 'vh'; n.textContent = ' (not updating: ' + why + ')'; a.appendChild(n); };
    async function upd() {
      if (document.hidden) return;
      var panel = own ? null : document.querySelector('.oair[data-here]');
      try {
        var r = await fetch('/staff/on-air?here=' + encodeURIComponent(panel ? panel.getAttribute('data-here') : ''), { cache: 'no-store' });
        if (r.redirected || r.status === 401 || r.status === 403) return stale('signed out');
        if (!r.ok) return stale('no answer from the portal');
        var t = document.createElement('template'); t.innerHTML = await r.text();
        var L = t.content.getElementById('part-light'), P = t.content.querySelector('#part-panel .oair');
        if (L && slot.innerHTML.trim() !== L.innerHTML.trim()) slot.innerHTML = L.innerHTML;
        if (panel && P && panel.outerHTML !== P.outerHTML) panel.replaceWith(P);
      } catch (e) { stale('no connection'); }
    }
    setInterval(upd, own ? 5000 : 15000);
  })();
  // A sideways strip opens with its chosen item in view (re-score 4: on a phone the active filter sat off-screen).
  document.querySelectorAll('.queues, .evacts, .seg, .jump, .atabs').forEach(function (strip) {
    var on = strip.querySelector('.on, [aria-current], [aria-pressed="true"]');
    if (on && strip.scrollWidth > strip.clientWidth + 1 && getComputedStyle(strip).position !== 'static')
      strip.scrollLeft = Math.max(0, on.offsetLeft - (strip.clientWidth - on.offsetWidth) / 2);
    // Which edges still have more beyond them (the fade marks only those).
    var edges = function () { strip.classList.toggle('more-r', strip.scrollLeft + strip.clientWidth < strip.scrollWidth - 2);
                              strip.classList.toggle('more-l', strip.scrollLeft > 2); };
    edges(); strip.addEventListener('scroll', edges, { passive: true }); window.addEventListener('resize', edges);
  });
  // Native date fields show the browser's order (12/24/2026 in a US browser); echo the date the portal's way beside
  // each one, so a date reads the same everywhere (re-score 4, 20 Dec).
  document.querySelectorAll('input[type=date], input[type=datetime-local]').forEach(function (el) {
    var out = document.createElement('span'); out.className = 'date-echo'; out.setAttribute('aria-hidden', 'true'); el.after(out);
    var upd = function () {
      var v = el.value, d = v ? new Date(el.type === 'date' ? v + 'T12:00' : v) : null;
      out.textContent = d && !isNaN(d) ? d.toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' })
        + (el.type === 'date' ? '' : ', ' + d.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })) : '';
    };
    el.addEventListener('input', upd); el.addEventListener('change', upd); upd();
  });
  // The page menu and More close on Escape (focus back on them) or a press outside, as menus do (round-14 review).
  (function () {
    var menus = function () { return document.querySelectorAll('details.pmenu[open], details.mored[open]'); };
    document.addEventListener('keydown', function (e) {
      if (e.key !== 'Escape') return;
      menus().forEach(function (d) { var had = d.contains(document.activeElement); d.open = false; if (had) d.querySelector('summary').focus(); });
    });
    document.addEventListener('click', function (e) { menus().forEach(function (d) { if (!d.contains(e.target)) d.open = false; }); });
  })();
  if (window.c66Watch) c66Watch.disconnect();
  var tz = document.querySelector('input[name=tz]');
  if (tz && !tz.value) { try { tz.value = Intl.DateTimeFormat().resolvedOptions().timeZone || ''; } catch (e) {} }
  if (/Mac|iPhone|iPad/.test(navigator.platform || '')) document.querySelectorAll('kbd.kmod').forEach(function (k) { k.textContent = '\u2318 K'; });
  // Save a form in place, beside the control that changed (round-3 review: owner and status selects submitted on change,
  // reloading the page and losing focus, WCAG 3.2.2; on Windows a closed select fires change at every arrow key). The
  // form posts in the background after a short pause, the page and focus stay, and a note beside the control says
  // what happened, read aloud. Without scripts the forms keep their Set buttons.
  window.c66Save = function (form, near, wait) {
    var note = near.parentNode.querySelector(':scope > .saved-note');
    if (!note) { note = document.createElement('span'); note.className = 'saved-note'; note.setAttribute('role', 'status'); near.after(note); }
    clearTimeout(form.__c66t); note.textContent = '';
    form.__c66t = setTimeout(async function () {
      note.textContent = 'Saving…';
      try {
        var r = await fetch(form.getAttribute('action') || location.pathname, { method: 'POST', body: new FormData(form), cache: 'no-store' });
        var u = new URL(r.url), said = u.searchParams.get('done') || u.searchParams.get('msg');
        note.textContent = !r.ok ? 'Not saved: try again' : /login/.test(u.pathname) ? 'Not saved: sign in again' : (said || 'Saved');
        note.classList.toggle('bad', !r.ok || /^Not /.test(note.textContent));
      } catch (e) { note.textContent = 'Not saved: the portal did not answer'; note.classList.add('bad'); }
    }, wait === undefined ? 600 : wait);
  };
