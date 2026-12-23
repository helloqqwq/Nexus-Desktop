/* ThoughtLine：从 React Bits 官方组件 1:1 移植为原生实现（保留原始 DOM、样式类与动画时序） */
(function () {
  'use strict';

  var EASE_OUT = 'cubic-bezier(0.23, 1, 0.32, 1)';
  var EASE_IN_OUT = 'cubic-bezier(0.77, 0, 0.175, 1)';
  var GLYPH_DONE = 0.55;

  /* Hugeicons 原始路径：Sparkles / ArrowDown01 / Tick02 */
  var ICON_PATHS = {
    sparkle: [
      ['M15 2L15.5387 4.39157C15.9957 6.42015 17.5798 8.00431 19.6084 8.46127L22 9L19.6084 9.53873C17.5798 9.99569 15.9957 11.5798 15.5387 13.6084L15 16L14.4613 13.6084C14.0043 11.5798 12.4202 9.99569 10.3916 9.53873L8 9L10.3916 8.46127C12.4201 8.00431 14.0043 6.42015 14.4613 4.39158L15 2Z', 2, false],
      ['M7 12L7.38481 13.7083C7.71121 15.1572 8.84275 16.2888 10.2917 16.6152L12 17L10.2917 17.3848C8.84275 17.7112 7.71121 18.8427 7.38481 20.2917L7 22L6.61519 20.2917C6.28879 18.8427 5.15725 17.7112 3.70827 17.3848L2 17L3.70827 16.6152C5.15725 16.2888 6.28879 15.1573 6.61519 13.7083L7 12Z', 2, false]
    ],
    arrow: [
      ['M18 9.00005C18 9.00005 13.5811 15 12 15C10.4188 15 6 9 6 9', 2.2, true]
    ],
    check: [
      ['M5 14L8.5 17.5L19 6.5', 2.5, true]
    ]
  };

  function buildIcon(key) {
    var ns = 'http://www.w3.org/2000/svg';
    var svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('width', '100%');
    svg.setAttribute('height', '100%');
    svg.setAttribute('fill', 'none');
    svg.setAttribute('stroke', 'currentColor');
    svg.setAttribute('stroke-linecap', 'round');
    svg.setAttribute('stroke-linejoin', 'round');
    (ICON_PATHS[key] || []).forEach(function (spec) {
      var path = document.createElementNS(ns, 'path');
      path.setAttribute('d', spec[0]);
      path.setAttribute('stroke-width', String(spec[1]));
      path.setAttribute('stroke-linejoin', 'round');
      if (spec[2]) path.setAttribute('stroke-linecap', 'round');
      svg.appendChild(path);
    });
    return svg;
  }

  function fmt(ds) {
    if (ds < 600) return (ds / 10).toFixed(1) + 's';
    return Math.floor(ds / 600) + 'm ' + ((ds % 600) / 10).toFixed(1) + 's';
  }

  function spoken(ds) {
    if (ds < 600) return (ds / 10).toFixed(1) + ' seconds';
    return Math.floor(ds / 600) + ' minutes ' + ((ds % 600) / 10).toFixed(1) + ' seconds';
  }

  function setText(el, value) {
    if (!el) return;
    if (value && typeof value === 'object' && value.nodeType) {
      el.textContent = '';
      el.appendChild(value);
    } else {
      el.textContent = value == null ? '' : String(value);
    }
  }

  function create(host, opts) {
    var cfg = Object.assign({
      label: 'Thinking\u2026',
      doneLabel: '',
      renderLabel: null,
      glyph: 'sparkle',
      steps: [],
      collapsible: true,
      collapseOnSettle: true,
      openWhileWorking: true,
      color: 'currentColor',
      glyphColor: '',
      fontSize: 16,
      breathPeriod: 1.6,
      breathDepth: 0.45,
      shimmer: true,
      shimmerDuration: 1.8,
      settleDuration: 350,
      settleBlur: 2,
      working: true,
      settleAfter: 0,
      elapsed: null,
      showTimer: true,
      onSettle: null,
      className: '',
      style: null
    }, opts || {});

    var reduce = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
    var autoSettled = false;
    var open = !(cfg.collapsible && cfg.openWhileWorking === false);
    // 用户手动点过思考区后，后续状态切换不再自动展开/收起
    var userToggled = false;
    var stepOpen = {};
    var steps = Array.isArray(cfg.steps) ? cfg.steps.slice() : [];
    var dsRef = 0;
    var accumDs = (typeof cfg.elapsed === 'number' && isFinite(cfg.elapsed))
      ? Math.round(cfg.elapsed * 10) : 0;
    // 端到端计时：传入任务开始的墙钟时间后，计时不再随工具执行暂停，始终显示真实总耗时。
    var wallStart = (typeof cfg.wallStart === 'number' && isFinite(cfg.wallStart) && cfg.wallStart > 0)
      ? cfg.wallStart : 0;
    var segStart = 0;
    var frozen = false;
    var timerId = null;
    var prevWorking = null;
    var running = [];
    var runToken = 0;
    var destroyed = false;
    var ro = null;

    var depth = reduce ? 0 : cfg.breathDepth;
    var period = reduce ? cfg.breathPeriod * 1.5 : cfg.breathPeriod;
    var trough = 1 - depth;
    var sheen = !!cfg.shimmer && !reduce;

    function isWorkingNow() { return !!cfg.working && !autoSettled; }
    function doneTextNow() {
      return cfg.doneLabel || (cfg.showTimer ? 'Thought for' : 'Done thinking');
    }

    var root = document.createElement('div');
    root.className = 'thought-line' + (cfg.className ? ' ' + cfg.className : '');
    root.style.setProperty('--tl-font', cfg.fontSize + 'px');
    root.style.setProperty('--tl-color', cfg.color);
    root.style.setProperty('--tl-glyph', cfg.glyphColor || cfg.color);
    root.style.setProperty('--tl-settle', cfg.settleDuration + 'ms');
    root.style.setProperty('--tl-blur', cfg.settleBlur + 'px');
    root.style.setProperty('--tl-shimmer', cfg.shimmerDuration + 's');
    if (cfg.style && typeof cfg.style === 'object') {
      Object.keys(cfg.style).forEach(function (k) { root.style.setProperty(k, cfg.style[k]); });
    }

    var head = document.createElement(cfg.collapsible ? 'button' : 'div');
    head.className = 'thought-line__head';
    if (cfg.collapsible) head.type = 'button';

    var glyphEl = null;
    if (cfg.glyph !== 'none') {
      glyphEl = document.createElement('span');
      glyphEl.className = 'thought-line__glyph';
      glyphEl.setAttribute('aria-hidden', 'true');
      if (cfg.glyph === 'sparkle') glyphEl.appendChild(buildIcon('sparkle'));
      else if (cfg.glyph === 'dot') {
        var dot = document.createElement('span');
        dot.className = 'thought-line__dot';
        glyphEl.appendChild(dot);
      } else if (cfg.glyph && typeof cfg.glyph === 'object' && cfg.glyph.nodeType) {
        glyphEl.appendChild(cfg.glyph);
      }
      head.appendChild(glyphEl);
    }

    var stack = document.createElement('span');
    stack.className = 'thought-line__label';
    stack.setAttribute('aria-hidden', 'true');

    var workRef = document.createElement('span');
    workRef.className = 'thought-line__text';
    var breathEl = document.createElement('span');
    breathEl.className = 'thought-line__breath';
    if (sheen) breathEl.setAttribute('data-shimmer', '');
    workRef.appendChild(breathEl);
    stack.appendChild(workRef);

    var doneRef = document.createElement('span');
    doneRef.className = 'thought-line__text thought-line__text--done';
    stack.appendChild(doneRef);
    head.appendChild(stack);

    var timerEl = null;
    if (cfg.showTimer) {
      timerEl = document.createElement('span');
      timerEl.className = 'thought-line__timer';
      timerEl.setAttribute('aria-hidden', 'true');
      timerEl.textContent = '0.0s';
      head.appendChild(timerEl);
    }

    var chevronEl = null;
    if (cfg.collapsible) {
      chevronEl = document.createElement('span');
      chevronEl.className = 'thought-line__chevron';
      chevronEl.setAttribute('aria-hidden', 'true');
      chevronEl.appendChild(buildIcon('arrow'));
      head.appendChild(chevronEl);
    }

    var srEl = document.createElement('span');
    srEl.className = 'thought-line__sr';
    srEl.setAttribute('role', 'status');
    head.appendChild(srEl);

    root.appendChild(head);

    var traceEl = null;
    var foldEl = null;
    var stepsEl = null;
    var contentNode = null;

    // 有待办步骤时展开待办列表（多级折叠）；没有待办时允许挂一段折叠内容（如思考正文）。
    function traceAvailable() {
      return steps.length > 0 || !!contentNode;
    }

    function renderLabels() {
      var working = isWorkingNow();
      if (cfg.renderLabel) {
        setText(breathEl, cfg.renderLabel(cfg.label, true));
        setText(doneRef, cfg.renderLabel(doneTextNow(), false));
      } else {
        setText(breathEl, cfg.label);
        setText(doneRef, doneTextNow());
      }
      if (working) {
        workRef.setAttribute('data-active', '');
        doneRef.removeAttribute('data-active');
      } else {
        workRef.removeAttribute('data-active');
        doneRef.setAttribute('data-active', '');
      }
      if (timerEl) {
        if (working) timerEl.removeAttribute('data-done');
        else timerEl.setAttribute('data-done', '');
      }
    }

    function renderSteps() {
      var hasTrace = traceAvailable();
      if (traceEl) {
        traceEl.remove();
        traceEl = null;
        foldEl = null;
        stepsEl = null;
      }
      var toggle = hasTrace && cfg.collapsible;
      if (cfg.collapsible) {
        if (toggle) head.setAttribute('data-toggle', '');
        else head.removeAttribute('data-toggle');
        if (toggle) head.setAttribute('aria-expanded', open ? 'true' : 'false');
        else head.removeAttribute('aria-expanded');
        head.tabIndex = toggle ? 0 : -1;
      }
      if (chevronEl) {
        if (hasTrace) chevronEl.setAttribute('data-on', '');
        else chevronEl.removeAttribute('data-on');
      }
      if (hasTrace) {
        traceEl = document.createElement('div');
        traceEl.className = 'thought-line__trace';
        foldEl = document.createElement('div');
        foldEl.className = 'thought-line__fold';
        if (steps.length > 0) {
          stepsEl = document.createElement('div');
          stepsEl.className = 'thought-line__steps';
          var working = isWorkingNow();
          steps.forEach(function (step, i) {
            if (step && typeof step === 'object') {
              var status = String(step.status || 'pending');
              var key = step.key != null ? String(step.key) : ('s' + i);
              var workNode = (step.work && step.work.nodeType) ? step.work : null;
              var row = document.createElement('div');
              row.className = 'thought-line__step thought-line__step--todo' + (workNode ? ' has-work' : '');
              row.setAttribute('data-status', status);
              if (stepOpen[key]) row.setAttribute('data-open', '');
              var stepHead = document.createElement(workNode ? 'button' : 'div');
              if (workNode) stepHead.type = 'button';
              stepHead.className = 'thought-line__step-row';
              if (workNode) stepHead.setAttribute('aria-expanded', stepOpen[key] ? 'true' : 'false');
              var tmark = document.createElement('span');
              tmark.className = 'thought-line__mark';
              tmark.setAttribute('aria-hidden', 'true');
              if (step.mark && step.mark.nodeType) {
                tmark.classList.add('has-status-mark');
                tmark.appendChild(step.mark);
              } else if (status === 'done') tmark.appendChild(buildIcon('check'));
              else if (status === 'doing') {
                var tpulse = document.createElement('i');
                tpulse.className = 'thought-line__pulse';
                tmark.appendChild(tpulse);
              } else {
                var ring = document.createElement('span');
                ring.className = 'thought-line__step-ring';
                tmark.appendChild(ring);
              }
              var ttxt = document.createElement('span');
              ttxt.className = 'thought-line__step-text';
              ttxt.textContent = String(step.text == null ? '' : step.text);
              stepHead.appendChild(tmark);
              stepHead.appendChild(ttxt);
              if (workNode) {
                var tchev = document.createElement('span');
                tchev.className = 'thought-line__step-chev';
                tchev.setAttribute('aria-hidden', 'true');
                tchev.textContent = '›';
                stepHead.appendChild(tchev);
              }
              row.appendChild(stepHead);
              if (workNode) {
                var workWrap = document.createElement('div');
                workWrap.className = 'thought-line__work';
                var workInner = document.createElement('div');
                workInner.className = 'thought-line__work-inner';
                workInner.appendChild(workNode);
                workWrap.appendChild(workInner);
                row.appendChild(workWrap);
                stepHead.addEventListener('click', function () {
                  var nowOpen = !stepOpen[key];
                  stepOpen[key] = nowOpen;
                  if (nowOpen) row.setAttribute('data-open', '');
                  else row.removeAttribute('data-open');
                  stepHead.setAttribute('aria-expanded', nowOpen ? 'true' : 'false');
                });
              }
              stepsEl.appendChild(row);
              return;
            }
            var text = String(step == null ? '' : step);
            var done = !working || i < steps.length - 1;
            var srow = document.createElement('div');
            srow.className = 'thought-line__step';
            if (done) srow.setAttribute('data-done', '');
            var mark = document.createElement('span');
            mark.className = 'thought-line__mark';
            mark.setAttribute('aria-hidden', 'true');
            if (done) mark.appendChild(buildIcon('check'));
            else {
              var pulse = document.createElement('i');
              pulse.className = 'thought-line__pulse';
              mark.appendChild(pulse);
            }
            var txt = document.createElement('span');
            txt.className = 'thought-line__step-text';
            txt.textContent = text;
            srow.appendChild(mark);
            srow.appendChild(txt);
            stepsEl.appendChild(srow);
          });
          foldEl.appendChild(stepsEl);
        } else if (contentNode) {
          var contentEl = document.createElement('div');
          contentEl.className = 'thought-line__content';
          contentEl.appendChild(contentNode);
          foldEl.appendChild(contentEl);
        }
        traceEl.appendChild(foldEl);
        root.appendChild(traceEl);
      }
      syncOpen();
    }

    function syncOpen() {
      var hasTrace = traceAvailable();
      if (!cfg.collapsible) open = true;
      if (open && hasTrace) root.setAttribute('data-open', '');
      else root.removeAttribute('data-open');
      if (traceEl) {
        if (open) traceEl.setAttribute('data-open', '');
        else traceEl.removeAttribute('data-open');
        traceEl.setAttribute('aria-hidden', open ? 'false' : 'true');
      }
      if (cfg.collapsible && chevronEl) {
        if (hasTrace) head.setAttribute('aria-expanded', open ? 'true' : 'false');
      }
    }

    function stopAnims() {
      runToken += 1;
      running.forEach(function (a) {
        try { if (a && a.cancel) a.cancel(); } catch (err) { /* ignore */ }
      });
      running = [];
    }

    function tween(el, to, durationSec) {
      if (!el || !el.animate) return null;
      var from = parseFloat(getComputedStyle(el).opacity);
      if (isNaN(from)) from = 1;
      var a = el.animate(
        [{ opacity: from }, { opacity: to }],
        { duration: Math.max(1, durationSec * 1000), easing: EASE_OUT, fill: 'forwards' }
      );
      return a;
    }

    function loopOpacity(el, delaySec) {
      if (!el || !el.animate) return null;
      return el.animate(
        [{ opacity: trough }, { opacity: 1 }, { opacity: trough }],
        { duration: period * 1000, easing: EASE_IN_OUT, iterations: Infinity, delay: delaySec * 1000, fill: 'both' }
      );
    }

    function applyAnimations() {
      stopAnims();
      var token = runToken;
      var sMs = cfg.settleDuration;
      if (isWorkingNow()) {
        if (depth > 0) {
          if (sheen && breathEl) running.push(tween(breathEl, 1, 0.2));
          if (glyphEl && glyphEl.animate) {
            var lead = tween(glyphEl, trough, 0.2);
            if (lead) {
              running.push(lead);
              lead.finished.then(function () {
                if (destroyed || token !== runToken) return;
                running.push(loopOpacity(glyphEl, 0));
                if (!sheen) running.push(loopOpacity(breathEl, 0.14));
              }).catch(function () {});
            }
          } else if (!sheen) {
            running.push(loopOpacity(breathEl, 0.14));
          }
        } else {
          if (glyphEl) running.push(tween(glyphEl, 1, 0.2));
          running.push(tween(breathEl, 1, 0.2));
        }
      } else {
        if (glyphEl) running.push(tween(glyphEl, GLYPH_DONE, sMs / 1000));
        running.push(tween(breathEl, 1, sMs / 1000));
      }
    }

    function paint(ds) {
      dsRef = ds;
      if (timerEl) timerEl.textContent = fmt(ds);
    }

    function stopTimer() {
      if (timerId) { clearInterval(timerId); timerId = null; }
    }

    function currentDs() {
      if (frozen) return accumDs;
      if (wallStart) {
        return Math.max(0, Math.floor((Date.now() - wallStart) / 100));
      }
      if (isWorkingNow() && segStart) {
        return accumDs + Math.max(0, Math.floor((performance.now() - segStart) / 100));
      }
      return accumDs;
    }

    function startTimerEffect() {
      if (wallStart) {
        // 端到端模式：思考、工具执行都持续计时，任务结束调用 freeze 后停止
        if (frozen) {
          paint(accumDs);
          return;
        }
        paint(currentDs());
        if (timerId) return;
        timerId = setInterval(function () {
          if (destroyed) { stopTimer(); return; }
          var ds = currentDs();
          paint(ds);
          if (cfg.settleAfter > 0 && ds >= Math.round(cfg.settleAfter * 10)) {
            autoSettled = true;
            sync(true);
          }
        }, 100);
        return;
      }
      if (!isWorkingNow()) {
        // 暂停/结束思考：累计本段用时并冻结显示；再次进入思考时在同一任务内继续累加
        if (segStart) {
          accumDs += Math.max(0, Math.floor((performance.now() - segStart) / 100));
          segStart = 0;
        }
        stopTimer();
        paint(accumDs);
        return;
      }
      if (!segStart) segStart = performance.now();
      paint(currentDs());
      if (timerId) return;
      timerId = setInterval(function () {
        if (destroyed) { stopTimer(); return; }
        var ds = currentDs();
        paint(ds);
        if (cfg.settleAfter > 0 && ds >= Math.round(cfg.settleAfter * 10)) {
          autoSettled = true;
          sync(true);
        }
      }, 100);
    }

    function place(glide) {
      if (!timerEl && !chevronEl) return;
      var active = isWorkingNow() ? workRef : doneRef;
      if (!active) return;
      var shift = active.offsetWidth - stack.offsetWidth;
      if (chevronEl) {
        if (!glide) chevronEl.style.transition = 'none';
        chevronEl.style.translate = shift + 'px';
        if (!glide) {
          void chevronEl.offsetWidth;
          chevronEl.style.transition = '';
        }
      }
      if (!timerEl) return;
      if (!glide) timerEl.style.transition = 'none';
      timerEl.style.transform = 'translateX(' + shift + 'px)';
      if (!glide) {
        void timerEl.offsetWidth;
        timerEl.style.transition = '';
      }
    }

    function announce() {
      if (isWorkingNow()) {
        srEl.textContent = cfg.label;
        return;
      }
      srEl.textContent = cfg.showTimer
        ? (doneTextNow() + ' ' + spoken(dsRef))
        : doneTextNow();
    }

    function sync(force) {
      var working = isWorkingNow();
      if (working) root.setAttribute('data-working', '');
      else root.removeAttribute('data-working');
      // 仅在用户未手动操作过时随状态切换自动展开/收起；手动展开的待办列表/思考区不再被自动收起
      if (cfg.collapsible) {
        if (working) {
          if (cfg.openWhileWorking && !userToggled) open = true;
        } else if (prevWorking === true && cfg.collapseOnSettle && !userToggled) {
          open = false;
        }
      } else {
        open = true;
      }
      renderLabels();
      syncOpen();
      applyAnimations();
      startTimerEffect();
      var changed = prevWorking !== null && prevWorking !== working;
      if (force || changed || prevWorking === null) {
        place(changed && prevWorking !== null);
      }
      if (prevWorking !== working || force) {
        announce();
        if (!working && prevWorking !== null && typeof cfg.onSettle === 'function') {
          try { cfg.onSettle(dsRef / 10); } catch (err) { /* ignore */ }
        }
      }
      prevWorking = working;
    }

    head.addEventListener('click', function () {
      if (traceAvailable() && cfg.collapsible) {
        userToggled = true;
        open = !open;
        syncOpen();
      }
    });

    if (host) host.appendChild(root);
    renderLabels();
    renderSteps();
    sync(true);

    /* 等布局稳定后再按当前状态放置一次计时器，并监听文字宽度变化 */
    requestAnimationFrame(function () {
      if (destroyed) return;
      place(false);
    });
    if (window.ResizeObserver) {
      ro = new ResizeObserver(function () {
        if (!destroyed) place(false);
      });
      ro.observe(workRef);
      ro.observe(doneRef);
    }

    return {
      root: root,
      el: root,
      isWorking: isWorkingNow,
      setWorking: function (val) {
        val = !!val;
        if (cfg.working === val) return;
        cfg.working = val;
        if (val) autoSettled = false;
        sync(false);
      },
      setLabel: function (label) {
        cfg.label = String(label == null ? '' : label);
        renderLabels();
        place(false);
        if (isWorkingNow()) announce();
      },
      setDoneLabel: function (label) {
        cfg.doneLabel = String(label == null ? '' : label);
        renderLabels();
        place(false);
        if (!isWorkingNow()) announce();
      },
      setSteps: function (list) {
        steps = Array.isArray(list) ? list.slice() : [];
        renderSteps();
        renderLabels();
        place(false);
      },
      setContent: function (node) {
        contentNode = (node && node.nodeType) ? node : null;
        renderSteps();
        renderLabels();
        place(false);
      },
      setElapsed: function (seconds) {
        if (typeof seconds === 'number' && isFinite(seconds)) {
          accumDs = Math.round(seconds * 10);
          if (wallStart && !frozen) wallStart = Date.now() - accumDs * 100;
          if (isWorkingNow()) segStart = performance.now();
          paint(currentDs());
          if (!isWorkingNow()) announce();
        }
      },
      freeze: function () {
        // 本轮结束时调用：冻结端到端计时，停止继续走秒，并把最终秒数回报给 onSettle。
        if (frozen) return accumDs / 10;
        accumDs = currentDs();
        frozen = true;
        stopTimer();
        paint(accumDs);
        if (!isWorkingNow()) announce();
        if (typeof cfg.onSettle === 'function') {
          try { cfg.onSettle(accumDs / 10); } catch (err) { /* ignore */ }
        }
        return accumDs / 10;
      },
      destroy: function () {
        destroyed = true;
        stopTimer();
        stopAnims();
        if (ro) { try { ro.disconnect(); } catch (err) { /* ignore */ } ro = null; }
        if (root.parentNode) root.parentNode.removeChild(root);
      }
    };
  }

  window.NexusThoughtLine = { create: create, fmt: fmt };
})();
