/* ContextMeter：从 React Bits 官方组件 1:1 移植为原生实现。
   48 段刻度表盘 + 展开式上下文分解卡片，带悬停联动、逐项柱条与可用额度。 */
(function () {
  'use strict';

  var PALETTE = ['#688dff', '#3ec8ab', '#ffb254', '#c68fff', '#e46f9d'];
  var EMPTY_STROKE = 'var(--cm-empty)';
  var seq = 0;

  function L(zh, en) {
    return (window.NexusI18n && window.NexusI18n.lang === 'en') ? en : zh;
  }

  function amount(n) {
    n = Number(n);
    return Number.isFinite(n) ? Math.max(0, Math.round(n)) : 0;
  }

  function format(n) {
    try { return amount(n).toLocaleString('en-US'); } catch (e) { return String(amount(n)); }
  }

  function create(host, opts) {
    if (!host) throw new Error('ContextMeter host is required');
    var cfg = Object.assign({
      segments: 48,
      duration: 360,
      defaultOpen: false,
      onOpenChange: null,
      onSelect: null,
      onCompress: null,
      canCompress: null
    }, opts || {});
    var dur = Math.max(0, Number(cfg.duration) || 0);
    var id = 'context-meter-' + (++seq);
    var state = {
      open: !!cfg.defaultOpen,
      hover: -1,
      focused: -1,
      pinned: -1,
      limit: 128000,
      max: 128000,
      total: 0,
      items: [],
      ends: [],
      tickCount: Math.max(16, Math.min(96, amount(cfg.segments) || 48)),
      rowEls: [],
      ticks: [],
      remainingLabel: null,
      remainingValue: null,
      remainingEl: null,
      compressEl: null,
      signature: '',
      loading: false,
    };

    var root = document.createElement('div');
    root.className = 'context-meter';
    root.style.setProperty('--cm-dur', dur + 'ms');

    var panel = document.createElement('div');
    panel.className = 'context-meter__panel';

    var toggle = document.createElement('button');
    toggle.type = 'button';
    toggle.className = 'context-meter__toggle';
    toggle.setAttribute('aria-expanded', 'false');
    toggle.setAttribute('aria-controls', id);

    var dial = document.createElement('span');
    dial.className = 'context-meter__dial';
    dial.setAttribute('aria-hidden', 'true');

    var svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 80 80');
    svg.setAttribute('width', '100%');
    svg.setAttribute('height', '100%');
    svg.setAttribute('aria-hidden', 'true');

    var percentEl = document.createElement('span');
    percentEl.className = 'context-meter__percent';
    // 压缩上下文加载：5 根略微延长的蓝色环节条均匀分布在环上，先伸长再绕环旋转
    var spinner = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    spinner.setAttribute('class', 'context-meter__spinner');
    spinner.setAttribute('viewBox', '0 0 80 80');
    spinner.setAttribute('width', '100%');
    spinner.setAttribute('height', '100%');
    spinner.setAttribute('aria-hidden', 'true');
    // 5 根蓝色环节条均匀分布在圆环四周，先伸长再绕整个圆环旋转
    var rayCount = 5;
    for (var rayIdx = 0; rayIdx < rayCount; rayIdx += 1) {
      var rayG = document.createElementNS('http://www.w3.org/2000/svg', 'g');
      rayG.setAttribute('transform', 'rotate(' + ((360 * rayIdx) / rayCount) + ' 40 40)');
      var ray = document.createElementNS('http://www.w3.org/2000/svg', 'line');
      ray.setAttribute('class', 'context-meter__spinner-ray');
      ray.setAttribute('x1', '40');
      ray.setAttribute('y1', '20.5');
      ray.setAttribute('x2', '40');
      ray.setAttribute('y2', '3');
      ray.setAttribute('pathLength', '100');
      ray.setAttribute('stroke', 'var(--cm-load)');
      ray.setAttribute('stroke-width', '3.8');
      ray.setAttribute('stroke-linecap', 'round');
      ray.style.setProperty('--ray-i', String(rayIdx));
      rayG.appendChild(ray);
      spinner.appendChild(rayG);
    }
    dial.appendChild(svg);
    dial.appendChild(spinner);
    dial.appendChild(percentEl);

    var reading = document.createElement('span');
    reading.className = 'context-meter__reading';

    var detail = document.createElement('span');
    detail.className = 'context-meter__detail';
    var nameEl = document.createElement('span');
    nameEl.className = 'context-meter__name';
    var subEl = document.createElement('span');
    subEl.className = 'context-meter__sub';
    detail.appendChild(nameEl);
    detail.appendChild(subEl);

    var compactEl = document.createElement('span');
    compactEl.className = 'context-meter__name context-meter__compact';

    reading.appendChild(detail);
    reading.appendChild(compactEl);

    var chevron = document.createElement('span');
    chevron.className = 'context-meter__chevron';
    chevron.setAttribute('aria-hidden', 'true');
    chevron.innerHTML = '<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" ' +
      'stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round">' +
      '<path d="M6.5 9.5 12 15l5.5-5.5"/></svg>';

    toggle.appendChild(dial);
    toggle.appendChild(reading);
    toggle.appendChild(chevron);

    var clip = document.createElement('div');
    clip.className = 'context-meter__clip';
    clip.id = id;
    clip.setAttribute('aria-hidden', 'true');
    clip.inert = true;
    var body = document.createElement('div');
    body.className = 'context-meter__body';
    var listEl = document.createElement('div');
    listEl.className = 'context-meter__list';
    body.appendChild(listEl);
    clip.appendChild(body);

    panel.appendChild(toggle);
    panel.appendChild(clip);
    root.appendChild(panel);

    function buildTicks() {
      svg.innerHTML = '';
      state.ticks = [];
      var count = state.tickCount;
      var width = Math.min(5, 138 / count);
      for (var i = 0; i < count; i += 1) {
        var g = document.createElementNS('http://www.w3.org/2000/svg', 'g');
        g.setAttribute('transform', 'rotate(' + ((360 * i) / count) + ' 40 40)');
        var line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
        line.setAttribute('class', 'context-meter__tick');
        line.setAttribute('x1', '40');
        line.setAttribute('y1', '3');
        line.setAttribute('x2', '40');
        line.setAttribute('y2', '15');
        line.setAttribute('stroke', EMPTY_STROKE);
        line.setAttribute('stroke-width', String(width));
        line.setAttribute('stroke-linecap', 'round');
        g.appendChild(line);
        svg.appendChild(g);
        state.ticks.push(line);
      }
    }

    function currentIndex() {
      if (state.hover >= 0) return state.hover;
      if (state.focused >= 0) return state.focused;
      return state.pinned;
    }

    function pctText(value) {
      var pct = Math.round((value / state.max) * 100);
      return pct > 999 ? '999%+' : pct + '%';
    }

    function resetSelection() {
      var hadPin = state.pinned !== -1;
      state.hover = -1;
      state.focused = -1;
      state.pinned = -1;
      if (hadPin && typeof cfg.onSelect === 'function') {
        try { cfg.onSelect(null); } catch (e) { /* ignore */ }
      }
    }

    function syncView() {
      var max = state.max;
      var data = state.items;
      var total = state.total;
      var current = currentIndex();
      var chosen = (current >= 0 && data[current]) ? data[current] : null;
      var title = L('上下文窗口', 'Context window');
      var over = total > max;
      var headline = chosen ? chosen.label : title;
      var caption = chosen
        ? format(chosen.tokens) + ' tokens'
        : format(total) + ' / ' + format(max) + ' tokens';
      var pct = pctText(chosen ? chosen.tokens : total);

      nameEl.textContent = headline;
      subEl.textContent = caption;
      percentEl.textContent = pct;
      var totalPctText = pctText(total);
      compactEl.textContent = L('已用 ' + totalPctText, totalPctText + ' used');
      percentEl.style.color = (over && !chosen) ? 'var(--cm-alert)' : '';
      compactEl.style.color = over ? 'var(--cm-alert)' : '';
      toggle.setAttribute('aria-label', L(
        title + '，已用 ' + format(total) + ' / ' + format(max) + ' tokens' + (over ? '，已超出上限' : ''),
        title + ', ' + format(total) + ' of ' + format(max) + ' tokens used' + (over ? ', over limit' : '')
      ));

      // 表盘刻度：当前类目高亮并拉长，其余类目压暗；未占用的刻度保持空色
      for (var t = 0; t < state.ticks.length; t += 1) {
        var line = state.ticks[t];
        var owner = state.ends.findIndex(function (end) { return end > (t + 0.5) / state.tickCount; });
        var segment = owner >= 0 ? data[owner] : null;
        line.setAttribute('stroke', segment ? segment.color : EMPTY_STROKE);
        var lit = !!chosen && owner === current;
        line.classList.toggle('is-lit', lit);
        line.classList.toggle('is-dim', !!chosen && owner !== current);
        line.style.transitionDelay = (lit && state.open)
          ? ((dur * 0.18 * t) / state.tickCount).toFixed(1) + 'ms' : '0ms';
      }

      // 列表行与柱条
      for (var i = 0; i < state.rowEls.length; i += 1) {
        var row = state.rowEls[i];
        var item = data[i];
        if (!item) continue;
        var active = current === i;
        if (active) row.setAttribute('data-active', '');
        else row.removeAttribute('data-active');
        row.setAttribute('aria-pressed', state.pinned === i ? 'true' : 'false');
        var fill = row.__fill;
        if (fill) {
          fill.style.width = state.open
            ? Math.min(100, (item.tokens / max) * 100).toFixed(3) + '%'
            : '0%';
          fill.style.opacity = (chosen && current !== i) ? '0.45' : '1';
          var delay = state.open ? dur * 0.045 * Math.min(i, 5) : 0;
          fill.style.transitionDelay = delay.toFixed(1) + 'ms';
        }
      }

      if (state.remainingLabel && state.remainingValue) {
        state.remainingLabel.textContent = over ? L('已超出上限', 'Over limit') : L('可用', 'Available');
        state.remainingValue.textContent = format(Math.abs(max - total)) + ' tokens';
        state.remainingEl.style.color = over ? 'var(--cm-alert)' : '';
      }
      if (state.compressEl) {
        var can = typeof cfg.canCompress === 'function' ? !!cfg.canCompress() : true;
        state.compressEl.disabled = state.loading || !can;
        if (state.compressEl.__label) {
          state.compressEl.__label.textContent = state.loading
            ? L('正在压缩…', 'Compressing…')
            : L('压缩上下文', 'Compress context');
        }
      }
    }

    listEl.addEventListener('pointerleave', function () {
      if (state.hover !== -1) {
        state.hover = -1;
        syncView();
      }
    });

    function buildRows() {
      listEl.innerHTML = '';
      state.rowEls = [];
      state.remainingLabel = null;
      state.remainingValue = null;
      state.remainingEl = null;
      state.compressEl = null;

      state.items.forEach(function (item, i) {
        var row = document.createElement('button');
        row.type = 'button';
        row.className = 'context-meter__row';
        row.setAttribute('aria-pressed', 'false');
        var swatch = document.createElement('span');
        swatch.className = 'context-meter__swatch';
        swatch.style.background = item.color;
        var label = document.createElement('span');
        label.className = 'context-meter__item';
        label.textContent = item.label;
        var bar = document.createElement('span');
        bar.className = 'context-meter__bar';
        var fill = document.createElement('span');
        fill.className = 'context-meter__fill';
        fill.style.background = item.color;
        bar.appendChild(fill);
        var count = document.createElement('span');
        count.className = 'context-meter__count';
        count.textContent = format(item.tokens);
        row.appendChild(swatch);
        row.appendChild(label);
        row.appendChild(bar);
        row.appendChild(count);
        row.__fill = fill;

        row.addEventListener('pointermove', function (e) {
          if (e.pointerType === 'mouse' && state.hover !== i) {
            state.hover = i;
            syncView();
          }
        });
        row.addEventListener('focus', function () {
          try {
            if (row.matches(':focus-visible')) {
              state.focused = i;
              syncView();
            }
          } catch (err) { /* ignore */ }
        });
        row.addEventListener('blur', function () {
          if (state.focused !== -1) {
            state.focused = -1;
            syncView();
          }
        });
        row.addEventListener('click', function () {
          var next = state.pinned === i ? -1 : i;
          state.pinned = next;
          if (typeof cfg.onSelect === 'function') {
            try { cfg.onSelect(next >= 0 ? item : null); } catch (err) { /* ignore */ }
          }
          syncView();
        });

        listEl.appendChild(row);
        state.rowEls.push(row);
      });

      var remaining = document.createElement('div');
      remaining.className = 'context-meter__remaining';
      remaining.addEventListener('pointerenter', function () {
        if (state.hover !== -1) {
          state.hover = -1;
          syncView();
        }
      });
      var remLabel = document.createElement('span');
      var remValue = document.createElement('span');
      remaining.appendChild(remLabel);
      remaining.appendChild(remValue);
      listEl.appendChild(remaining);
      state.remainingEl = remaining;
      state.remainingLabel = remLabel;
      state.remainingValue = remValue;

      if (typeof cfg.onCompress === 'function') {
        var compress = document.createElement('button');
        compress.type = 'button';
        compress.className = 'context-meter__row context-meter__compress';
        compress.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" ' +
          'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
          '<path d="M8 4v4M16 4v4M4 8h16M6 8l1.2 11a1 1 0 0 0 1 .9h7.6a1 1 0 0 0 1-.9L18 8"/></svg>' +
          '<span class="context-meter__item">' + L('压缩上下文', 'Compress context') + '</span>';
        compress.__label = compress.querySelector('.context-meter__item');
        compress.addEventListener('click', function () {
          if (compress.disabled) return;
          try { cfg.onCompress(); } catch (err) { /* ignore */ }
        });
        listEl.appendChild(compress);
        state.compressEl = compress;
      }
    }

    function toggleOpen(force) {
      var next = force === undefined ? !state.open : !!force;
      if (next === state.open) return;
      if (!next) resetSelection();
      state.open = next;
      root.classList.toggle('is-open', next);
      toggle.setAttribute('aria-expanded', next ? 'true' : 'false');
      clip.setAttribute('aria-hidden', next ? 'false' : 'true');
      clip.inert = !next;
      syncView();
      if (typeof cfg.onOpenChange === 'function') {
        try { cfg.onOpenChange(next); } catch (e) { /* ignore */ }
      }
    }

    function setData(data) {
      data = data || {};
      var limit = amount(data.limit) || 128000;
      var max = Math.max(1, limit);
      var raw = (data.items || []).map(function (item, i) {
        return {
          key: String(item.key || i),
          label: String(item.label || ''),
          tokens: amount(item.tokens),
          color: item.color || PALETTE[i % PALETTE.length],
        };
      });
      var total = 0;
      raw.forEach(function (item) { total += item.tokens; });
      var ends = [];
      var acc = 0;
      raw.forEach(function (item) {
        acc += item.tokens;
        ends.push(acc / max);
      });
      var sig = JSON.stringify([limit, raw.map(function (it) { return [it.key, it.label, it.tokens, it.color]; })]);
      state.limit = limit;
      state.max = max;
      state.items = raw;
      state.total = total;
      state.ends = ends;
      if (state.pinned >= raw.length) state.pinned = -1;
      if (state.hover >= raw.length) state.hover = -1;
      if (state.focused >= raw.length) state.focused = -1;
      if (sig !== state.signature) {
        state.signature = sig;
        if (!state.ticks.length) buildTicks();
        buildRows();
      }
      syncView();
    }

    toggle.addEventListener('click', function () {
      if (state.open) resetSelection();
      toggleOpen();
    });

    root.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && state.open) {
        e.preventDefault();
        toggleOpen(false);
        try { toggle.focus({ preventScroll: true }); } catch (err) { toggle.focus(); }
      }
    });

    function onDocPointer(e) {
      if (!state.open) return;
      if (root.contains(e.target)) return;
      toggleOpen(false);
    }
    document.addEventListener('pointerdown', onDocPointer, true);

    state.tickCount = Math.max(16, Math.min(96, amount(cfg.segments) || 48));
    buildTicks();
    root.classList.toggle('is-open', state.open);
    toggle.setAttribute('aria-expanded', state.open ? 'true' : 'false');
    clip.setAttribute('aria-hidden', state.open ? 'false' : 'true');
    clip.inert = !state.open;
    host.appendChild(root);

    // 首次渲染缺省数据（立即有内容，不闪烁）
    setData({ limit: 128000, items: [] });

    function setLoading(value) {
      var next = !!value;
      if (next === state.loading) return;
      state.loading = next;
      root.classList.toggle('is-loading', next);
      toggle.setAttribute('aria-busy', next ? 'true' : 'false');
      syncView();
    }

    return {
      root: root,
      set: setData,
      open: function () { toggleOpen(true); },
      close: function () { toggleOpen(false); },
      isOpen: function () { return state.open; },
      setLoading: setLoading,
      isLoading: function () { return state.loading; },
      refresh: syncView,
      destroy: function () {
        document.removeEventListener('pointerdown', onDocPointer, true);
        if (root.parentNode) root.parentNode.removeChild(root);
      }
    };
  }

  window.NexusContextMeter = { create: create };
})();
