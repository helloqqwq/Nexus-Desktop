/* StatusMark：从 React Bits 官方组件 1:1 移植为原生实现。
   状态标志从待办虚线圈 → 运行中旋转进度弧 → 完成勾选逐步变形。 */
(function () {
  'use strict';

  var CHECK = 'M7.5 12.25 10.5 15.25 16.75 8.75';
  var CROSS = 'M8.5 8.5 15.5 15.5M15.5 8.5 8.5 15.5';
  var TEXT = {
    pending: 'Pending',
    running: 'In progress',
    done: 'Completed',
    failed: 'Failed',
    cancelled: 'Cancelled'
  };
  var IDLE_DASH = 0.3;

  function clamp01(v) { return Math.min(1, Math.max(0, v)); }

  function cubicBezier(x1, y1, x2, y2) {
    function coord(t, p1, p2) {
      var mt = 1 - t;
      return 3 * mt * mt * t * p1 + 3 * mt * t * t * p2 + t * t * t;
    }
    return function (x) {
      if (x <= 0) return 0;
      if (x >= 1) return 1;
      var lo = 0;
      var hi = 1;
      var t = x;
      for (var i = 0; i < 8; i += 1) {
        t = (lo + hi) / 2;
        if (coord(t, x1, x2) < x) lo = t;
        else hi = t;
      }
      return coord(t, y1, y2);
    };
  }

  var EASE_UI = cubicBezier(0.23, 1, 0.32, 1);
  var EASE_MORPH = cubicBezier(0.77, 0, 0.175, 1);

  function create(host, opts) {
    var cfg = Object.assign({
      status: 'pending',
      progress: undefined,
      label: undefined,
      color: 'currentColor',
      doneColor: '#22c55e',
      errorColor: '#ef4444',
      size: 20,
      strokeWidth: 2,
      dashes: 8,
      fontSize: 14,
      spinDuration: 1100,
      arcLength: 0.68,
      drawDuration: 240,
      fillOpacity: 0.06,
      strike: true,
      strikeDelay: 60,
      className: ''
    }, opts || {});

    var reduce = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
    var r = 10 - cfg.strokeWidth / 2;
    var C = 2 * Math.PI * r;
    var P = C / Math.max(1, cfg.dashes);

    var status = cfg.status || 'pending';
    var progress = (typeof cfg.progress === 'number' && isFinite(cfg.progress))
      ? cfg.progress : undefined;

    var root = document.createElement('span');
    root.className = 'status-mark' + (cfg.className ? ' ' + cfg.className : '');
    root.setAttribute('role', 'status');
    root.style.setProperty('--sm-size', cfg.size + 'px');
    root.style.setProperty('--sm-stroke', String(cfg.strokeWidth));
    root.style.setProperty('--sm-color', cfg.color);
    root.style.setProperty('--sm-done', cfg.doneColor);
    root.style.setProperty('--sm-error', cfg.errorColor);
    root.style.setProperty('--sm-fill', String(cfg.fillOpacity));
    root.style.setProperty('--sm-font', cfg.fontSize + 'px');
    root.style.setProperty('--sm-draw', cfg.drawDuration + 'ms');
    root.style.setProperty('--sm-strike-delay', (120 + cfg.strikeDelay) + 'ms');

    var ns = 'http://www.w3.org/2000/svg';
    var svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('class', 'status-mark__glyph');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('width', String(cfg.size));
    svg.setAttribute('height', String(cfg.size));

    function makeCircle(cls) {
      var el = document.createElementNS(ns, 'circle');
      el.setAttribute('class', cls);
      el.setAttribute('cx', '12');
      el.setAttribute('cy', '12');
      el.setAttribute('r', String(r));
      el.setAttribute('transform', 'rotate(-90 12 12)');
      return el;
    }
    var track = makeCircle('status-mark__track');
    var ring = makeCircle('status-mark__ring');
    var check = document.createElementNS(ns, 'path');
    check.setAttribute('class', 'status-mark__check');
    check.setAttribute('d', CHECK);
    check.setAttribute('pathLength', '1');
    var cross = document.createElementNS(ns, 'path');
    cross.setAttribute('class', 'status-mark__cross');
    cross.setAttribute('d', CROSS);
    cross.setAttribute('pathLength', '1');
    svg.appendChild(track);
    svg.appendChild(ring);
    svg.appendChild(check);
    svg.appendChild(cross);
    root.appendChild(svg);

    var hasLabel = cfg.label !== undefined && cfg.label !== null;
    var labelEl = null;
    var srEl = null;
    var strikeEl = null;
    if (hasLabel) {
      svg.setAttribute('aria-hidden', 'true');
      srEl = document.createElement('span');
      srEl.className = 'status-mark__sr';
      root.appendChild(srEl);
      labelEl = document.createElement('span');
      labelEl.className = 'status-mark__label';
      labelEl.appendChild(document.createTextNode(String(cfg.label)));
      strikeEl = document.createElement('span');
      strikeEl.className = 'status-mark__strike';
      strikeEl.setAttribute('aria-hidden', 'true');
      labelEl.appendChild(strikeEl);
      root.appendChild(labelEl);
    } else {
      svg.setAttribute('role', 'img');
    }

    function solid() { return status === 'running' || status === 'done' || status === 'failed'; }
    function determinate() {
      return status === 'running' && typeof progress === 'number' && isFinite(progress);
    }
    function indeterminate() { return status === 'running' && !determinate(); }
    function targetArc() {
      if (indeterminate()) return clamp01(cfg.arcLength);
      if (determinate()) return clamp01(progress);
      return 1;
    }

    var vals = {
      mode: solid() ? 1 : 0,
      arc: targetArc(),
      travel: 0
    };
    var tweens = [];
    var spin = false;
    var spinStart = 0;
    var spinFrom = 0;
    var raf = 0;
    var destroyed = false;

    function writeDash() {
      var dash = IDLE_DASH * P + (vals.arc * C - IDLE_DASH * P) * vals.mode;
      var gap = (1 - IDLE_DASH) * P + ((1 - vals.arc) * C - (1 - IDLE_DASH) * P) * vals.mode;
      ring.style.opacity = dash <= 0.01 ? '0' : '';
      ring.setAttribute('stroke-dasharray', Math.max(0, dash) + ' ' + Math.max(0, gap));
    }
    function writeTravel() {
      ring.setAttribute('stroke-dashoffset', String(vals.travel));
    }
    function applyKey(key) {
      if (key === 'mode' || key === 'arc') writeDash();
      else if (key === 'travel') writeTravel();
    }
    function ensureLoop() {
      if (destroyed || raf) return;
      raf = requestAnimationFrame(tick);
    }
    function tween(key, to, dur, ease, onDone) {
      for (var i = tweens.length - 1; i >= 0; i -= 1) {
        if (tweens[i].key === key) tweens.splice(i, 1);
      }
      if (reduce || dur <= 0) {
        vals[key] = to;
        applyKey(key);
        if (typeof onDone === 'function') onDone();
        return;
      }
      tweens.push({
        key: key, from: vals[key], to: to,
        start: performance.now(), dur: dur, ease: ease, onDone: onDone
      });
      ensureLoop();
    }
    function tick(now) {
      raf = 0;
      if (destroyed) return;
      for (var i = 0; i < tweens.length; i += 1) {
        var t = tweens[i];
        var p = t.dur <= 0 ? 1 : Math.min(1, (now - t.start) / t.dur);
        vals[t.key] = t.from + (t.to - t.from) * t.ease(p);
        applyKey(t.key);
        if (p >= 1) t._done = true;
      }
      var done = tweens.filter(function (t) { return t._done; });
      tweens = tweens.filter(function (t) { return !t._done; });
      done.forEach(function (t) {
        if (typeof t.onDone === 'function') t.onDone();
      });
      if (spin && indeterminate()) {
        var cyc = Math.max(1, cfg.spinDuration);
        var frac = ((now - spinStart) % cyc) / cyc;
        vals.travel = spinFrom - frac * C;
        writeTravel();
      }
      if (tweens.length || (spin && indeterminate())) ensureLoop();
    }
    function updateSpoken() {
      var text = TEXT[status] || status;
      if (determinate()) text += ', ' + Math.round(clamp01(progress) * 100) + '%';
      if (hasLabel) {
        if (srEl) srEl.textContent = text + ': ';
      } else {
        svg.setAttribute('aria-label', text);
      }
    }

    function applyStatus(next, options) {
      options = options || {};
      status = next || 'pending';
      if (typeof options.progress === 'number' && isFinite(options.progress)) {
        progress = options.progress;
      }
      root.setAttribute('data-status', status);
      if (indeterminate()) root.setAttribute('data-indeterminate', '');
      else root.removeAttribute('data-indeterminate');
      updateSpoken();
      if (strikeEl) { /* 标签内置删除线由 CSS 根据 data-status 驱动 */ }
      if (cfg.strike) root.setAttribute('data-strike', '');
      else root.removeAttribute('data-strike');
      if (reduce) {
        spin = false;
        tweens = [];
        vals.mode = solid() ? 1 : 0;
        vals.arc = targetArc();
        vals.travel = 0;
        writeDash();
        writeTravel();
        return;
      }
      tween('mode', solid() ? 1 : 0, 300, EASE_MORPH);
      tween('arc', targetArc(), 300, EASE_UI);
      if (indeterminate()) {
        spin = true;
        spinStart = performance.now();
        spinFrom = vals.travel;
        ensureLoop();
      } else {
        spin = false;
        var unit = determinate() ? C : P;
        var to = Math.floor(vals.travel / unit) * unit;
        tween('travel', to, 300, EASE_UI, function () {
          vals.travel = 0;
          writeTravel();
        });
      }
    }

    writeDash();
    writeTravel();
    applyStatus(status);

    if (host) host.appendChild(root);

    return {
      root: root,
      el: root,
      setStatus: function (next, options) { applyStatus(next, options); },
      setProgress: function (p) {
        progress = (typeof p === 'number' && isFinite(p)) ? p : undefined;
        applyStatus(status);
      },
      setLabel: function (text) {
        if (!labelEl) return;
        labelEl.textContent = String(text == null ? '' : text);
        labelEl.appendChild(strikeEl);
      },
      destroy: function () {
        destroyed = true;
        spin = false;
        tweens = [];
        if (raf) { cancelAnimationFrame(raf); raf = 0; }
        if (root.parentNode) root.parentNode.removeChild(root);
      }
    };
  }

  window.NexusStatusMark = { create: create };
})();
