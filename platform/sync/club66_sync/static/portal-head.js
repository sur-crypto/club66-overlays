// CLUB66 portal: scripts that run as the page is read (form checks, own-time lines). Linked from templates/base.html.
// Shared form feedback: an error summary that is always seen, errors tied to their fields, and the same checks
// in the browser before sending (the server still checks everything).
document.addEventListener('DOMContentLoaded', function () {
  function visible(el) { return !el.closest('[hidden]') && !el.disabled; }
  function mark(form) {
    form.querySelectorAll('.err[id^="err-"]').forEach(function (e) {
      var field = e.closest('.field') || e.parentElement; field.classList.add('has-err');
      field.querySelectorAll('input:not([type=hidden]), select, textarea').forEach(function (i) {
        i.setAttribute('aria-invalid', 'true'); i.setAttribute('aria-describedby', e.id);
      });
    });
  }
  function errorAt(el, key, msg) {
    var id = 'err-' + key, e = document.getElementById(id);
    if (!e) { e = document.createElement('div'); e.className = 'err'; e.id = id;
              var field = el.closest('.field') || el.parentElement; field.appendChild(e); }
    e.textContent = msg; return e;
  }
  document.querySelectorAll('form[data-validate]').forEach(function (form) {
    mark(form);
    var sum = form.querySelector('#problems');
    if (sum && !sum.hidden) {                                   // server found problems: take the person to them
      if (!document.title.startsWith('Error: ')) document.title = 'Error: ' + document.title;
      sum.scrollIntoView({ block: 'start' }); sum.focus({ preventScroll: true });
    }
    form.addEventListener('submit', function (ev) {
      var problems = [], seen = {};
      form.querySelectorAll('[required], [data-group-required]').forEach(function (el) {
        if (!visible(el)) return;
        var key = el.getAttribute('data-err') || el.name, bad;
        if (seen[key]) return;
        if (el.hasAttribute('data-group-required')) {
          bad = !Array.prototype.some.call(form.querySelectorAll('[name="' + el.name + '"]'), function (r) { return r.checked && visible(r); });
        } else if (el.type === 'checkbox') { bad = !el.checked; }
        else if (el.type === 'email') { bad = !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(el.value.trim()); }
        else { bad = !el.value.trim(); }
        if (bad) { seen[key] = 1; problems.push([key, el.getAttribute('data-msg') || 'Please fill this in.', el]); }
      });
      if (!problems.length || !sum) return;
      ev.preventDefault();
      form.querySelectorAll('.err[id^="err-"]').forEach(function (e) { e.remove(); });
      form.querySelectorAll('[aria-invalid]').forEach(function (e) { e.removeAttribute('aria-invalid'); });
      form.querySelectorAll('.has-err').forEach(function (e) { e.classList.remove('has-err'); });
      var ul = sum.querySelector('ul'); ul.textContent = '';
      problems.forEach(function (p) {
        errorAt(p[2], p[0], p[1]);
        var li = document.createElement('li'), a = document.createElement('a');
        a.href = '#err-' + p[0]; a.textContent = p[1]; li.appendChild(a); ul.appendChild(li);
      });
      sum.querySelector('h2').textContent = 'Please fix ' + problems.length + ' thing' + (problems.length > 1 ? 's' : '') + ' before sending';
      sum.hidden = false; mark(form);
      sum.scrollIntoView({ block: 'start' }); sum.focus({ preventScroll: true });
    });
    // A problem's link in the summary goes to the field itself, focused, not to its message (round-18 review).
    if (sum) sum.addEventListener('click', function (ev) {
      var a = ev.target.closest('a[href^="#err-"]'); if (!a) return;
      // The first of the field's controls that is shown: a VJ's form hides the Live / Recorded choice, whose radios
      // share the key (round-19 review: focus stayed on the link). None shown: the link's own jump to the message.
      var key = a.getAttribute('href').slice(5),
          all = form.querySelectorAll('[data-err="' + key + '"], [name="' + key + '"]:not([type=hidden])'), field = null;
      for (var i = 0; i < all.length && !field; i++) if (visible(all[i]) && all[i].getClientRects().length) field = all[i];
      if (!field) return;
      ev.preventDefault();
      var box = field.closest('.field') || field;
      box.scrollIntoView({ block: 'center' }); field.focus({ preventScroll: true });
    });
    form.addEventListener('input', function (ev) {          // a fixed answer clears its own message
      var key = ev.target.getAttribute('data-err') || ev.target.name, e = document.getElementById('err-' + key);
      if (e && (ev.target.value || ev.target.checked)) { e.remove(); ev.target.removeAttribute('aria-invalid');
        var f = ev.target.closest('.has-err'); if (f) f.classList.remove('has-err'); }
    });
  });
});
  // Show every [data-utc] time in the visitor's own time zone as well, filled in as the page is read so the
  // extra line is there at first paint (a slow phone paints the page in pieces; filling it at the end made content jump).
  // Own time first (re-score 4, 20 Dec): the whole span when the page knows the end, nothing extra for someone who
  // is on Pacific time already (the CLUB66 line is their time).
  function c66Local(el) {
    if (el.textContent) return;
    var d = new Date(el.getAttribute('data-utc')), endAt = el.getAttribute('data-utc-end'), e = endAt ? new Date(endAt) : null;
    if (isNaN(d)) return;
    // A deadline at the end of a Pacific day (23:59:59) is "before" the next minute: "before 8:00 AM", not "7:59 AM".
    var dl = el.classList.contains('deadline-local') && d.getUTCSeconds() === 59;
    if (dl) d = new Date(d.getTime() + 1000);
    var here = ''; try { here = Intl.DateTimeFormat().resolvedOptions().timeZone; } catch (x) {}
    if (here === 'America/Los_Angeles' || here === 'US/Pacific') return;
    // One AM/PM when both ends share it ("3:00–4:00 AM UTC"), and no line break inside a time (final review).
    var parts = function (x, zone) { var o = { hour: 'numeric', minute: '2-digit' }; if (zone) o.timeZoneName = 'short';
                                     return new Intl.DateTimeFormat(undefined, o).formatToParts(x); };
    var period = function (ps) { for (var i = 0; i < ps.length; i++) if (ps[i].type === 'dayPeriod') return ps[i].value; return ''; };
    var join = function (ps, drop) { return ps.filter(function (p) { return !(drop && p.type === 'dayPeriod'); })
                                             .map(function (p) { return p.value; }).join('').trim(); };
    var range;
    if (e && !isNaN(e)) { var a = parts(d), b = parts(e, true); range = join(a, period(a) && period(a) === period(b)) + '\u2060–\u2060' + join(b); }
    else range = join(parts(d, true));
    // A labelled time says what it is ("Connection opens, your time: …"); round-6 review: two bare "Your time" lines.
    var lab = el.getAttribute('data-label');
    el.textContent = (lab ? lab + ', your time: ' : 'Your time: ') + (dl ? 'before ' : '') + d.toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' }) + ', '   // day first, as every date here (re-score after round 2)
      + range.replace(/[ \u202f]/g, '\u00a0');
  }
  if (window.MutationObserver) {
    window.c66Watch = new MutationObserver(function (ms) { ms.forEach(function (m) { m.addedNodes.forEach(function (n) {
      if (n.nodeType !== 1) return;
      if (n.hasAttribute('data-utc')) c66Local(n);
      n.querySelectorAll && n.querySelectorAll('[data-utc]').forEach(c66Local); }); }); });
    c66Watch.observe(document.documentElement, { childList: true, subtree: true });
  }
