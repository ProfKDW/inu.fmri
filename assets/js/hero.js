/* Home-page photo slideshow: photos cross-fade at a fixed interval.
   The photos written into the page are shown first; live.js can replace them with the list
   from the sheet's "메인사진" tab by calling window.FMRIHero.set(list, seconds). */
(function () {
  'use strict';
  var box = document.querySelector('.hero .slides');
  if (!box) return;
  var ctl = document.querySelector('.hero .slide-ctl');
  var dots = ctl && ctl.querySelector('.dots');
  var pauseBtn = ctl && ctl.querySelector('.pause');
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var seconds = Math.max(3, +box.getAttribute('data-interval') || 6);
  var idx = 0, timer = null, paused = reduce, gen = 0, lastKeys = '';

  function slides() { return box.querySelectorAll('img'); }

  function show(n) {
    var s = slides(); if (!s.length) return;
    idx = (n + s.length) % s.length;
    var next = s[(idx + 1) % s.length];
    if (next && next.loading === 'lazy') next.loading = 'eager'; // fetch the next photo ahead of time
    for (var i = 0; i < s.length; i++) s[i].classList.toggle('on', i === idx);
    if (dots) for (var j = 0; j < dots.children.length; j++) dots.children[j].setAttribute('aria-current', j === idx ? 'true' : 'false');
  }
  function stop() { if (timer) { clearInterval(timer); timer = null; } }
  function start() {
    stop();
    if (paused || slides().length < 2) return;
    timer = setInterval(function () { show(idx + 1); }, seconds * 1000);
  }
  function setPaused(p) {
    paused = p;
    if (pauseBtn) {
      pauseBtn.setAttribute('aria-pressed', p ? 'true' : 'false');
      pauseBtn.setAttribute('aria-label', p ? '사진 넘김 재생' : '사진 넘김 멈춤');
    }
    start();
  }
  function buildControls() {
    var n = slides().length;
    if (!ctl) return;
    ctl.hidden = n < 2;
    if (!dots) return;
    dots.innerHTML = '';
    for (var i = 0; i < n; i++) {
      var b = document.createElement('button');
      b.type = 'button';
      b.setAttribute('aria-label', '사진 ' + (i + 1) + ' / ' + n);
      b.addEventListener('click', (function (k) { return function () { show(k); start(); }; })(i));
      dots.appendChild(b);
    }
  }

  if (pauseBtn) pauseBtn.addEventListener('click', function () { setPaused(!paused); });
  document.addEventListener('visibilitychange', function () { if (document.hidden) stop(); else start(); });

  window.FMRIHero = {
    /* list: [{src, alt, id?, fallback?}] from the sheet. id = Google Drive file id (size chosen for this screen).
       The photo already on screen stays if it is the sheet's first photo; the others load one at a time,
       so they do not compete with the first photo. Photos that fail are skipped; if none load, the page's photos stay. */
    set: function (list, sec) {
      if (sec) seconds = Math.max(3, sec);
      if (!list || !list.length) { start(); return; }
      var need = (window.innerWidth || 1280) * (window.devicePixelRatio || 1);
      var W = [960, 1600, 2400].filter(function (w) { return w >= need; })[0] || 2400;
      function bare(u) { return String(u || '').split('?')[0]; }
      function keyOf(it) { return it.id || bare(it.src); }
      function keyEl(el) { return el.getAttribute('data-id') || bare(el.getAttribute('src')); }
      var cur = Array.prototype.slice.call(slides()), keys = list.map(keyOf);
      if (keys.join('|') === lastKeys) { if (!timer) start(); return; }  // same photos as the list already loading
      lastKeys = keys.join('|');
      var my = ++gen;                                      // a newer list stops this one's remaining downloads
      if (cur.length === keys.length && cur.every(function (el, i) { return keyEl(el) === keys[i]; })) {
        cur.forEach(function (el, i) { if (list[i].alt) el.alt = list[i].alt; });
        start(); return;                                   // the page already shows exactly the sheet's photos
      }
      stop();
      var spare = {}, got = [];
      cur.forEach(function (el) { var k = keyEl(el); (spare[k] = spare[k] || []).push(el); });
      function ready(im, cb) {
        if (im.complete && im.naturalWidth) { cb(true); return; }
        im.addEventListener('load', function () { cb(true); }, { once: true });
        im.addEventListener('error', function () { cb(false); }, { once: true });
      }
      function get(i, cb) {                                // element for photo i: reuse, copy or download
        var it = list[i], k = keys[i];
        if (spare[k] && spare[k].length) { var el = spare[k].shift(); if (el.loading === 'lazy') el.loading = 'eager'; ready(el, function (ok) { cb(ok ? el : null); }); return; }
        for (var j = 0; j < got.length; j++) if (keyEl(got[j]) === k) { var c = got[j].cloneNode(); c.classList.remove('on'); cb(c); return; }
        var im = new Image(), tried = false;
        im.alt = it.alt || ''; im.decoding = 'async';
        if (it.id) im.setAttribute('data-id', it.id);
        im.onload = function () { cb(im); };
        im.onerror = function () {
          if (!tried && it.fallback) { tried = true; im.src = it.id ? 'https://drive.google.com/thumbnail?id=' + it.id + '&sz=w' + W : it.fallback; return; }
          cb(null);
        };
        im.src = it.id ? 'https://lh3.googleusercontent.com/d/' + it.id + '=w' + W : it.src;
      }
      function add(el) {
        if (list[got.length] && list[got.length].alt) el.alt = list[got.length].alt;
        got.push(el); if (el.parentNode !== box) box.appendChild(el);
        buildControls(); show(idx); if (!timer) start();
      }
      function rest(i) { if (i < list.length && my === gen) get(i, function (el) { if (my !== gen) return; if (el) add(el); rest(i + 1); }); }
      function first(i) {                                  // first photo that loads becomes the one on screen
        if (i >= list.length) { cur.forEach(function (el) { if (!el.parentNode) box.appendChild(el); }); start(); return; }
        get(i, function (el) {
          if (my !== gen) return;
          if (!el) { first(i + 1); return; }
          var shown = box.querySelector('img.on');
          if (el.parentNode !== box) box.appendChild(el);
          requestAnimationFrame(function () { el.classList.add('on'); });
          var drop = cur.filter(function (o) { return o !== el; });
          drop.forEach(function (o) { if (o !== shown && o.parentNode) o.parentNode.removeChild(o); });
          if (shown && shown !== el) { shown.classList.remove('on'); setTimeout(function () { if (shown.parentNode && got.indexOf(shown) < 0) shown.parentNode.removeChild(shown); }, 1700); }
          got = [el]; idx = 0;
          setTimeout(function () { buildControls(); show(0); start(); rest(i + 1); }, shown && shown !== el ? 1700 : 0);
        });
      }
      first(0);
    }
  };

  buildControls(); show(0); setPaused(paused);
  /* The page holds only the first photo; the rest (data-photos, written by build.py from the sheet) load one by one after it. */
  try { var more = JSON.parse(box.getAttribute('data-photos') || 'null'); } catch (e) { more = null; }
  if (more && more.length > 1) window.FMRIHero.set(more);
})();
