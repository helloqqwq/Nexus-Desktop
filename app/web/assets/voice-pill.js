/* VoicePill：从 React Bits 官方组件 1:1 移植为原生实现（由 Nexus 语音事件驱动电平与计时） */
(function () {
  'use strict';

  var WAVE_MAX = 80;
  var SAMPLE_TIME = 1 / 15;
  var SLIDE_MIN = 4;

  function clock(ms) {
    var s = Math.floor(ms / 1000);
    return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
  }

  function reducedMotion() {
    return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  }

  function create(button, opts) {
    if (!button) return null;
    var cfg = Object.assign({
      size: 28,
      shape: 'pill',
      reach: 8,
      showTime: true,
      waveform: true,
      slideToCancel: true,
      cancelDistance: 64,
      attack: 40,
      release: 240,
      sensitivity: 1,
      floor: 0.1,
      openDuration: 200,
      pressScale: 0.95,
      mode: 'auto',
      holdAfter: 300,
      onStart: null,
      onStop: null,
      onCancel: null
    }, opts || {});

    var root = button;
    var waveCanvas = root.querySelector('.voice-pill__wave');
    var timeEl = root.querySelector('.voice-pill__time');
    var glyphEl = root.querySelector('.voice-pill__glyph');

    var listening = false;
    var busy = false;
    var pressed = false;
    var pointerId = null;
    var ownPress = false;
    var downX = 0;
    var downAt = 0;
    var sliding = false;
    var startedAt = 0;
    var frozenMs = 0;
    var last = 0;
    var env = 0;
    var acc = 0;
    var tick = 0;
    var hist = [];
    var extLevel = 0;
    var raf = 0;
    var destroyed = false;

    var radius = cfg.shape === 'rounded' ? Math.round(cfg.size * 0.29) : cfg.size / 2;
    var hit = Math.max(0, Math.min(10, (44 - cfg.size) / 2));
    var timeSize = Math.max(10, Math.round(cfg.size * 0.36));
    var clockW = cfg.showTime ? Math.round(timeSize * 2.5) + 4 : 0;
    var waveW = cfg.waveform ? Math.round(cfg.size * 1.9) : 0;
    var extra = clockW + waveW;
    var vars = {
      '--vp-size': cfg.size + 'px',
      '--vp-radius': radius + 'px',
      '--vp-reach': cfg.reach + 'px',
      '--vp-extra': extra + 'px',
      '--vp-clock-w': clockW + 'px',
      '--vp-wave-w': waveW + 'px',
      '--vp-stop': Math.round(cfg.size * 0.32) + 'px',
      '--vp-icon-size': Math.round(cfg.size * 0.54) + 'px',
      '--vp-time-size': timeSize + 'px',
      '--vp-open': cfg.openDuration + 'ms',
      '--vp-press': cfg.pressScale,
      '--vp-hit': hit + 'px'
    };
    Object.keys(vars).forEach(function (name) { root.style.setProperty(name, vars[name]); });

    root.dataset.state = 'idle';
    root.setAttribute('aria-pressed', 'false');

    var waveColor = '#4176e6';

    function drawWave(level, dt) {
      if (!waveCanvas) return;
      var ctx = waveCanvas.getContext('2d');
      if (!ctx) return;
      var dpr = Math.min(2, window.devicePixelRatio || 1);
      var rect = waveCanvas.getBoundingClientRect();
      var W = Math.max(1, Math.round(rect.width * dpr));
      var H = Math.max(1, Math.round(rect.height * dpr));
      if (waveCanvas.width !== W || waveCanvas.height !== H) {
        waveCanvas.width = W;
        waveCanvas.height = H;
      }
      acc = Math.max(acc, level);
      tick += dt;
      if (tick >= SAMPLE_TIME) {
        tick %= SAMPLE_TIME;
        hist.push(acc);
        acc = 0;
        if (hist.length > WAVE_MAX) hist.shift();
      }
      var bw = 2 * dpr;
      var step = 3 * dpr;
      var shift = (tick / SAMPLE_TIME) * step;
      ctx.clearRect(0, 0, W, H);
      ctx.fillStyle = waveColor;
      for (var i = 0; i < hist.length; i += 1) {
        var v = hist[hist.length - 1 - i];
        var x = W - (i + 1) * step - shift;
        if (x + bw < 0) break;
        var h = Math.max(bw, (cfg.floor + (1 - cfg.floor) * v) * H);
        var t = Math.min(1, Math.max(0, (x + bw / 2) / (W * 0.55)));
        var fade = t * t * (3 - 2 * t);
        ctx.globalAlpha = (0.35 + 0.65 * v) * fade;
        ctx.beginPath();
        if (ctx.roundRect) ctx.roundRect(x, (H - h) / 2, bw, h, bw / 2);
        else ctx.rect(x, (H - h) / 2, bw, h);
        ctx.fill();
      }
      ctx.globalAlpha = 1;
    }

    function frame(now) {
      raf = 0;
      if (!listening || destroyed) return;
      var dt = last ? Math.min((now - last) / 1000, 0.05) : 0;
      last = now;
      var target = busy ? 0 : Math.min(1, extLevel * cfg.sensitivity);
      var tau = Math.max(1, target > env ? cfg.attack : cfg.release) / 1000;
      env += (target - env) * (1 - Math.exp(-dt / tau));
      if (cfg.showTime && timeEl) {
        var text = clock(busy ? frozenMs : (now - startedAt));
        if (timeEl.textContent !== text) timeEl.textContent = text;
      }
      if (cfg.waveform && waveCanvas) {
        if (!waveColor || waveColor === '#4176e6') {
          var c = getComputedStyle(waveCanvas).color;
          if (c && c.indexOf('rgb') === 0) waveColor = c;
        }
        drawWave(env, dt);
      }
      raf = requestAnimationFrame(frame);
    }

    function ensureLoop() {
      if (!raf) raf = requestAnimationFrame(frame);
    }

    function settleSlide() {
      sliding = false;
      root.removeAttribute('data-sliding');
      root.style.setProperty('--vp-slide', '0px');
      root.style.setProperty('--vp-cancel', '0');
    }

    function doCancel() {
      settleSlide();
      busy = false;
      root.removeAttribute('data-busy');
      if (typeof cfg.onCancel === 'function') cfg.onCancel();
    }

    function setListening(next) {
      next = !!next;
      if (listening === next) {
        if (next) ensureLoop();
        return;
      }
      listening = next;
      root.dataset.state = listening ? 'listening' : 'idle';
      root.setAttribute('aria-pressed', listening ? 'true' : 'false');
      if (listening) {
        hist = new Array(WAVE_MAX).fill(0);
        tick = 0;
        acc = 0;
        env = 0;
        extLevel = 0;
        busy = false;
        root.removeAttribute('data-busy');
        startedAt = performance.now();
        last = startedAt;
        frozenMs = 0;
        settleSlide();
        if (timeEl) timeEl.textContent = '0:00';
        ensureLoop();
      } else {
        settleSlide();
        busy = false;
        root.removeAttribute('data-busy');
        if (raf) { cancelAnimationFrame(raf); raf = 0; }
      }
    }

    function setBusy(next) {
      next = !!next;
      if (busy === next) return;
      busy = next;
      if (busy) {
        frozenMs = Math.max(0, performance.now() - startedAt);
        root.setAttribute('data-busy', '');
        if (listening) ensureLoop();
      } else {
        root.removeAttribute('data-busy');
      }
    }

    function setLevel(level, bands) {
      var v = Number(level) || 0;
      if (!v && Array.isArray(bands) && bands.length) {
        var sum = 0;
        for (var i = 0; i < bands.length; i += 1) sum += Number(bands[i]) || 0;
        v = sum / bands.length;
      }
      extLevel = Math.max(0, Math.min(1, v));
    }

    function onPointerDown(e) {
      if (destroyed || busy || e.button !== 0 || !e.isPrimary || pointerId !== null) return;
      pointerId = e.pointerId;
      downX = e.clientX;
      downAt = performance.now();
      try { root.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
      pressed = true;
      root.setAttribute('data-pressed', '');
      ownPress = !listening;
      if (!listening) {
        if (typeof cfg.onStart === 'function') cfg.onStart();
      }
    }

    function onPointerMove(e) {
      if (destroyed || e.pointerId !== pointerId || !cfg.slideToCancel || !listening || busy) return;
      var dx = e.clientX - downX;
      if (!sliding && dx > -SLIDE_MIN) return;
      sliding = true;
      root.setAttribute('data-sliding', '');
      var pull = Math.min(cfg.cancelDistance + 24, Math.max(0, -dx));
      root.style.setProperty('--vp-slide', (-pull) + 'px');
      var progress = Math.min(1, pull / cfg.cancelDistance);
      root.style.setProperty('--vp-cancel', progress.toFixed(3));
      if (progress >= 1) {
        doCancel();
      }
    }

    function finishPointer(e, isUp) {
      if (destroyed || e.pointerId !== pointerId) return;
      pointerId = null;
      pressed = false;
      root.removeAttribute('data-pressed');
      if (sliding) settleSlide();
      try {
        if (root.hasPointerCapture(e.pointerId)) root.releasePointerCapture(e.pointerId);
      } catch (err) { /* ignore */ }
      if (!isUp) {
        if (listening && !busy) doCancel();
        ownPress = false;
        return;
      }
      var held = performance.now() - downAt;
      var wasOwn = ownPress;
      ownPress = false;
      if (busy) return;
      if (!wasOwn) {
        if (listening && typeof cfg.onStop === 'function') {
          cfg.onStop(held < cfg.holdAfter ? 'tap' : 'release', Math.round(held));
        }
        return;
      }
      if (listening && held >= cfg.holdAfter && typeof cfg.onStop === 'function') {
        cfg.onStop('release', Math.round(held));
      }
    }

    function onKeyDown(e) {
      if (e.key === 'Escape' && listening && !busy) {
        e.preventDefault();
        e.stopPropagation();
        doCancel();
      }
    }

    function onClick(e) {
      if (destroyed || busy) return;
      if (pointerId !== null) return;
      if (e.detail !== 0) return;
      if (listening) {
        if (typeof cfg.onStop === 'function') cfg.onStop('key', 0);
      } else if (typeof cfg.onStart === 'function') {
        cfg.onStart();
      }
    }

    function onBlur() {
      pointerId = null;
      pressed = false;
      root.removeAttribute('data-pressed');
      if (sliding) settleSlide();
      if (listening && !busy && typeof cfg.onStop === 'function') {
        cfg.onStop('blur', 0);
      }
    }

    function onVisibility() {
      if (document.hidden) onBlur();
    }

    root.addEventListener('pointerdown', onPointerDown);
    root.addEventListener('pointermove', onPointerMove);
    root.addEventListener('pointerup', function (e) { finishPointer(e, true); });
    root.addEventListener('pointercancel', function (e) { finishPointer(e, false); });
    root.addEventListener('lostpointercapture', function (e) {
      if (e.pointerId === pointerId) finishPointer(e, true);
    });
    root.addEventListener('keydown', onKeyDown);
    root.addEventListener('click', onClick);
    root.addEventListener('contextmenu', function (e) { e.preventDefault(); });
    window.addEventListener('blur', onBlur);
    document.addEventListener('visibilitychange', onVisibility);

    return {
      root: root,
      isListening: function () { return listening; },
      isBusy: function () { return busy; },
      setListening: setListening,
      setBusy: setBusy,
      setLevel: setLevel,
      destroy: function () {
        destroyed = true;
        if (raf) cancelAnimationFrame(raf);
        raf = 0;
        root.removeEventListener('pointerdown', onPointerDown);
        root.removeEventListener('pointermove', onPointerMove);
        window.removeEventListener('blur', onBlur);
        document.removeEventListener('visibilitychange', onVisibility);
      }
    };
  }

  window.NexusVoicePill = { create: create };
})();
