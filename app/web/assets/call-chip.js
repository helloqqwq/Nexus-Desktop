/* CallChip：从 React Bits 官方组件 1:1 移植为原生实现（保留原始 DOM 结构、样式类与动画时序） */
(function () {
  'use strict';

  var HOLD_AT = 0.9;
  var SHAKE = [0, -1, 1, -0.66, 0.66, -0.33, 0];
  var WORDS = { running: 'running', done: 'done', error: 'failed', idle: 'queued' };

  /* Hugeicons 原始路径（CommandLine / File02 / Search01 / PencilEdit01 / Tick02 / Refresh） */
  var ICON_PATHS = {
    terminal: [
      'M14 4H10C6.22876 4 4.34315 4 3.17157 5.17157C2 6.34315 2 8.22876 2 12C2 15.7712 2 17.6569 3.17157 18.8284C4.34315 20 6.22876 20 10 20H14C17.7712 20 19.6569 20 20.8284 18.8284C22 17.6569 22 15.7712 22 12C22 8.22876 22 6.34315 20.8284 5.17157C19.6569 4 17.7712 4 14 4Z',
      'M7 9L8.83981 10.5858C9.61327 11.2525 10 11.5858 10 12C10 12.4142 9.61327 12.7475 8.83981 13.4142L7 15',
      'M13 16H17'
    ],
    file: [
      'M8 17H16',
      'M8 13H12',
      'M13 2.5V3C13 5.82843 13 7.24264 13.8787 8.12132C14.7574 9 16.1716 9 19 9H19.5M20 10.6569V14C20 17.7712 20 19.6569 18.8284 20.8284C17.6569 22 15.7712 22 12 22C8.22876 22 6.34315 22 5.17157 20.8284C4 19.6569 4 17.7712 4 14V9.45584C4 6.21082 4 4.58831 4.88607 3.48933C5.06508 3.26731 5.26731 3.06508 5.48933 2.88607C6.58831 2 8.21082 2 11.4558 2C12.1614 2 12.5141 2 12.8372 2.11401C12.9044 2.13772 12.9702 2.165 13.0345 2.19575C13.3436 2.34355 13.593 2.593 14.0919 3.09188L18.8284 7.82843C19.4065 8.40649 19.6955 8.69552 19.8478 9.06306C20 9.4306 20 9.83935 20 10.6569Z'
    ],
    search: [
      'M17 17L21 21',
      'M19 11C19 6.58172 15.4183 3 11 3C6.58172 3 3 6.58172 3 11C3 15.4183 6.58172 19 11 19C15.4183 19 19 15.4183 19 11Z'
    ],
    edit: [
      'M15.2141 5.98239L16.6158 4.58063C17.39 3.80646 18.6452 3.80646 19.4194 4.58063C20.1935 5.3548 20.1935 6.60998 19.4194 7.38415L18.0176 8.78591M15.2141 5.98239L6.98023 14.2163C5.93493 15.2616 5.41226 15.7842 5.05637 16.4211C4.70047 17.058 4.3424 18.5619 4 20C5.43809 19.6576 6.94199 19.2995 7.57889 18.9436C8.21579 18.5877 8.73844 18.0651 9.78375 17.0198L18.0176 8.78591M15.2141 5.98239L18.0176 8.78591',
      'M11 20H17'
    ],
    check: ['M5 14L8.5 17.5L19 6.5'],
    retry: ['M20.0092 2V5.13219C20.0092 5.42605 19.6418 5.55908 19.4537 5.33333C17.6226 3.2875 14.9617 2 12 2C6.47715 2 2 6.47715 2 12C2 17.5228 6.47715 22 12 22C17.5228 22 22 17.5228 22 12']
  };

  function buildIcon(key, size, strokeWidth) {
    var ns = 'http://www.w3.org/2000/svg';
    var svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('width', String(size));
    svg.setAttribute('height', String(size));
    svg.setAttribute('fill', 'none');
    svg.setAttribute('stroke', 'currentColor');
    svg.setAttribute('stroke-linecap', 'round');
    svg.setAttribute('stroke-linejoin', 'round');
    svg.setAttribute('stroke-width', String(strokeWidth));
    (ICON_PATHS[key] || ICON_PATHS.terminal).forEach(function (d) {
      var path = document.createElementNS(ns, 'path');
      path.setAttribute('d', d);
      svg.appendChild(path);
    });
    return svg;
  }

  function fmt(ms) {
    return ms < 10000 ? Math.round(ms) + ' ms' : (ms / 1000).toFixed(1) + ' s';
  }

  function reduceMotion() {
    return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  }

  function glyphOf(status) {
    return status === 'done' ? 'check' : status === 'error' ? 'retry' : 'tool';
  }

  function create(host, opts) {
    var cfg = Object.assign({
      icon: 'terminal',
      name: 'bash',
      argument: 'npm test',
      status: 'running',
      expectedMs: 2500,
      size: 34,
      radius: 10,
      color: 'currentColor',
      surfaceColor: '#1c1c1e',
      progressColor: 'currentColor',
      progressOpacity: 0.08,
      doneColor: '#22c55e',
      errorColor: '#ef4444',
      washOpacity: 0.14,
      shake: 6,
      showTimer: true,
      onRetry: null,
      className: ''
    }, opts || {});

    var status = cfg.status;
    var mounted = false;
    var destroyed = false;
    var hasApplied = false;
    var fraction = 0;
    var clockMs = 0;
    var shakeAnim = null;
    var timerId = null;
    var startedAt = 0;
    var retryBtn = null;
    var roll = { cur: glyphOf(status), prev: null };

    var root = document.createElement('span');
    root.className = 'call-chip' + (cfg.className ? ' ' + cfg.className : '');
    root.setAttribute('role', 'status');
    if (status === 'running') root.setAttribute('aria-busy', 'true');
    root.dataset.status = status;

    var font = Math.max(11, Math.round(cfg.size * 0.38));
    var vars = {
      '--cc-size': cfg.size + 'px',
      '--cc-font': font + 'px',
      '--cc-pad': Math.round(cfg.size * 0.35) + 'px',
      '--cc-gap': Math.round(font * 0.55) + 'px',
      '--cc-radius': cfg.radius + 'px',
      '--cc-color': cfg.color,
      '--cc-surface': cfg.surfaceColor,
      '--cc-progress': cfg.progressColor,
      '--cc-progress-pct': (cfg.progressOpacity * 100) + '%',
      '--cc-done': cfg.doneColor,
      '--cc-error': cfg.errorColor,
      '--cc-wash-pct': (cfg.washOpacity * 100) + '%',
      '--cc-expected': cfg.expectedMs + 'ms'
    };
    Object.keys(vars).forEach(function (name) { root.style.setProperty(name, vars[name]); });

    var fill = document.createElement('span');
    fill.className = 'call-chip__fill';
    fill.setAttribute('aria-hidden', 'true');
    root.appendChild(fill);

    var slot = document.createElement('span');
    slot.className = 'call-chip__slot';
    slot.setAttribute('aria-hidden', 'true');
    var iconSize = font + 2;
    var glyphs = {};
    [['tool', 1.8, 'icon'], ['check', 2.2, 'check'], ['retry', 2, 'retry']].forEach(function (spec) {
      var g = document.createElement('span');
      g.className = 'call-chip__glyph';
      if (spec[0] === 'tool') {
        var custom = cfg.icon;
        if (custom && typeof custom === 'object' && custom.nodeType === 1) {
          g.appendChild(custom);
        } else {
          g.appendChild(buildIcon(String(custom || 'terminal'), iconSize, spec[1]));
        }
      } else {
        g.appendChild(buildIcon(spec[2], iconSize, spec[1]));
      }
      glyphs[spec[0]] = g;
      slot.appendChild(g);
    });
    root.appendChild(slot);

    var nameEl = document.createElement('span');
    nameEl.className = 'call-chip__name';
    nameEl.setAttribute('aria-hidden', 'true');
    nameEl.textContent = cfg.name;
    root.appendChild(nameEl);

    var argEl = document.createElement('span');
    argEl.className = 'call-chip__arg';
    argEl.setAttribute('aria-hidden', 'true');
    argEl.textContent = cfg.argument;
    root.appendChild(argEl);

    var timerEl = document.createElement('span');
    timerEl.className = 'call-chip__timer';
    timerEl.setAttribute('aria-hidden', 'true');
    timerEl.textContent = '0 ms';
    timerEl.hidden = !cfg.showTimer;
    root.appendChild(timerEl);

    var srEl = document.createElement('span');
    srEl.className = 'call-chip__sr';
    root.appendChild(srEl);

    function syncGlyphs() {
      Object.keys(glyphs).forEach(function (g) {
        var el = glyphs[g];
        if (g === roll.cur) el.setAttribute('data-state', 'in');
        else if (g === roll.prev) el.setAttribute('data-state', 'out');
        else el.removeAttribute('data-state');
      });
    }

    function setFraction(f, instant) {
      fraction = f;
      if (instant) fill.style.transition = 'none';
      fill.style.transform = 'scaleX(' + f + ')';
      if (instant) {
        void fill.getBoundingClientRect();
        fill.style.transition = '';
      }
    }

    function apply(s, animate) {
      if (s === 'running') {
        if (shakeAnim) { shakeAnim.cancel(); shakeAnim = null; }
        setFraction(0, true);
        if (animate) setFraction(HOLD_AT, false);
      } else if (s === 'done') {
        setFraction(1, !animate);
      } else if (s === 'error') {
        var tf = getComputedStyle(fill).transform;
        var live = (tf && tf !== 'none') ? new DOMMatrix(tf).a : fraction;
        setFraction(Math.min(1, Math.max(0, live)), true);
        if (animate && cfg.shake > 0 && !reduceMotion() && root.animate) {
          shakeAnim = root.animate(
            SHAKE.map(function (k) {
              return { transform: 'translateX(' + (k * cfg.shake) + 'px)', easing: 'cubic-bezier(0.77, 0, 0.175, 1)' };
            }),
            { duration: 450, composite: 'add' }
          );
        }
      } else {
        setFraction(0, true);
      }
    }

    function write(ms) {
      clockMs = ms;
      if (timerEl) timerEl.textContent = fmt(ms);
    }

    function stopTimer(finalMs) {
      if (timerId) { clearInterval(timerId); timerId = null; }
      if (typeof finalMs === 'number' && isFinite(finalMs) && finalMs >= 0) write(finalMs);
    }

    function startTimer() {
      startedAt = performance.now();
      write(0);
      if (timerId) clearInterval(timerId);
      timerId = setInterval(function () {
        write(performance.now() - startedAt);
      }, reduceMotion() ? 200 : 50);
    }

    function announce() {
      var ms = cfg.showTimer && clockMs ? Math.round(clockMs) : 0;
      var when = status === 'done' && ms ? ' in ' + ms + ' ms'
        : (status === 'error' && ms ? ' after ' + ms + ' ms' : '');
      srEl.textContent = cfg.name + ' ' + cfg.argument + ', ' + (WORDS[status] || status) + when;
    }

    function syncRetry() {
      var needed = status === 'error' && typeof cfg.onRetry === 'function';
      if (needed && !retryBtn) {
        retryBtn = document.createElement('button');
        retryBtn.type = 'button';
        retryBtn.className = 'call-chip__retry';
        retryBtn.setAttribute('aria-label', 'Retry ' + cfg.name + ' ' + cfg.argument);
        retryBtn.addEventListener('click', function (e) {
          e.stopPropagation();
          if (typeof cfg.onRetry === 'function') cfg.onRetry();
        });
        retryBtn.addEventListener('pointerdown', function (e) {
          try { retryBtn.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
          root.setAttribute('data-pressed', '');
        });
        ['pointerup', 'pointercancel'].forEach(function (name) {
          retryBtn.addEventListener(name, function () { root.removeAttribute('data-pressed'); });
        });
        root.insertBefore(retryBtn, srEl);
      } else if (!needed && retryBtn) {
        retryBtn.remove();
        retryBtn = null;
      }
    }

    function setStatus(next, options) {
      options = options || {};
      var prev = status;
      var explicitMs = (typeof options.ms === 'number' && isFinite(options.ms)) ? options.ms : null;
      if (next === status && explicitMs === null) return;
      status = next;
      var nextGlyph = glyphOf(status);
      if (nextGlyph !== roll.cur) roll = { cur: nextGlyph, prev: roll.cur };
      root.dataset.status = status;
      if (status === 'running') root.setAttribute('aria-busy', 'true');
      else root.removeAttribute('aria-busy');
      syncGlyphs();
      if (prev === 'running' && status !== 'running') {
        stopTimer(explicitMs !== null ? explicitMs : (performance.now() - startedAt));
      } else if (status === 'running') {
        startTimer();
      } else if (status === 'idle' || !clockMs) {
        timerEl.textContent = '\u2014';
      }
      if (mounted) {
        apply(status, hasApplied || status === 'running');
        hasApplied = true;
      }
      syncRetry();
      announce();
    }

    syncGlyphs();
    syncRetry();
    announce();
    if (host) host.appendChild(root);

    requestAnimationFrame(function () {
      if (destroyed) return;
      mounted = true;
      root.setAttribute('data-mounted', '');
      apply(status, hasApplied || status === 'running');
      hasApplied = true;
      if (status === 'running') startTimer();
      else if (status === 'idle' || !clockMs) timerEl.textContent = '\u2014';
    });

    return {
      root: root,
      setStatus: setStatus,
      destroy: function () {
        destroyed = true;
        if (shakeAnim) { shakeAnim.cancel(); shakeAnim = null; }
        if (timerId) { clearInterval(timerId); timerId = null; }
        if (root.parentNode) root.parentNode.removeChild(root);
      }
    };
  }

  window.NexusCallChip = { create: create, fmt: fmt };
})();
