/* Visitor count in the footer: today and all-time.
   The numbers live in a Google Apps Script web app attached to the institute's Google Sheet (tab '방문자수').
   Each browser is counted once per day (Korea time); search-engine robots are not counted.
   Settings come from this script tag: data-site (fmri or ecsl) and data-endpoint (the web app's /exec address). */
(function () {
  var me = document.currentScript;
  if (!me || !window.fetch) return;
  var site = me.getAttribute('data-site'), url = me.getAttribute('data-endpoint');
  var boxes = document.querySelectorAll('[data-visits]');
  if (!site || !url || !boxes.length) return;

  var day;
  try { day = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Seoul' }).format(new Date()); }
  catch (e) { day = new Date().toISOString().slice(0, 10); }
  var key = 'visit-day-' + site, seen = null;
  try { seen = localStorage.getItem(key); } catch (e) {}
  var robot = /bot|crawl|spider|slurp|lighthouse|headless|preview/i.test(navigator.userAgent || '');
  var hit = !robot && seen !== day;

  fetch(url + '?site=' + encodeURIComponent(site) + (hit ? '&hit=1' : ''), { cache: 'no-store' })
    .then(function (r) { return r.json(); })
    .then(function (d) {
      if (!d || typeof d.total !== 'number') return;
      if (hit) { try { localStorage.setItem(key, day); } catch (e) {} }
      var fmt = function (n) { return Number(n).toLocaleString('ko-KR'); };
      for (var i = 0; i < boxes.length; i++) {
        var b = boxes[i], t = b.querySelectorAll('[data-v="today"]'), a = b.querySelectorAll('[data-v="total"]');
        for (var j = 0; j < t.length; j++) t[j].textContent = fmt(d.today);
        for (var k = 0; k < a.length; k++) a[k].textContent = fmt(d.total);
        b.hidden = false;
      }
    })
    .catch(function () {});   // count unavailable: the line simply stays hidden
})();
