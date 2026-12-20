/* GlideSelect：把页面中的原生 <select> 渐进增强为 React Bits Micro / Glide Select 风格下拉框。
   - 原生 select 仍保留在 DOM 中作为值与事件来源，外部代码读写 .value / .selectedIndex 照常生效；
   - 菜单 pop 180ms 从角落缩放展开，悬停高亮 pill 220ms 滑行（React Bits 参数）；
   - 选项由 MutationObserver 与 value/selectedIndex 拦截同步，动态生成的下拉框也会自动增强。 */
(function () {
  'use strict';

  var UID = 0;
  var instances = [];
  var active = null;
  var shared = null;
  var scanning = false;
  var scanTimer = 0;
  var globalBound = false;

  var ICON_CHEVRON =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" ' +
    'stroke-linecap="round" stroke-linejoin="round"><path d="M6 9l6 6 6-6"/></svg>';
  var ICON_CHECK =
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" ' +
    'stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.2 4.2L19 7"/></svg>';

  var valueDesc = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value');
  var indexDesc = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'selectedIndex');

  function setNativeValue(sel, value) {
    if (valueDesc && valueDesc.set) valueDesc.set.call(sel, value);
    else sel.value = value;
  }

  function ensureShared() {
    if (shared) return shared;
    var menu = document.createElement('div');
    menu.className = 'glide-menu';
    menu.id = 'glide-listbox';
    menu.hidden = true;
    menu.setAttribute('role', 'listbox');
    var list = document.createElement('div');
    list.className = 'glide-list';
    var pill = document.createElement('span');
    pill.className = 'glide-pill';
    pill.setAttribute('aria-hidden', 'true');
    list.appendChild(pill);
    menu.appendChild(list);
    document.body.appendChild(menu);
    shared = { menu: menu, list: list, pill: pill };
    menu.addEventListener('pointerleave', function () {
      menu.classList.remove('is-hovering');
    });
    return shared;
  }

  function entriesOf(sel) {
    var out = [];
    Array.prototype.forEach.call(sel.children || [], function (child) {
      if (child.tagName === 'OPTGROUP') {
        var groupLabel = child.label || child.getAttribute('label') || '';
        if (groupLabel) out.push({ group: true, label: groupLabel });
        Array.prototype.forEach.call(child.children || [], function (opt) {
          if (opt.tagName !== 'OPTION') return;
          if (opt.hidden || opt.style.display === 'none') return;
          out.push({ option: opt, disabled: !!child.disabled || !!opt.disabled });
        });
        return;
      }
      if (child.tagName !== 'OPTION') return;
      if (child.hidden || child.style.display === 'none') return;
      out.push({ option: child, disabled: !!child.disabled });
    });
    return out;
  }

  function selectedText(inst) {
    var sel = inst.select;
    if (sel.selectedIndex >= 0 && sel.options[sel.selectedIndex]) {
      var opt = sel.options[sel.selectedIndex];
      return opt.label || opt.textContent || opt.value || '';
    }
    var value = sel.value;
    for (var i = 0; i < sel.options.length; i++) {
      if (sel.options[i].value === value) {
        return sel.options[i].label || sel.options[i].textContent || value;
      }
    }
    return '';
  }

  function syncDisabled(inst) {
    var sel = inst.select;
    var disabled = !!sel.disabled || (sel.matches && sel.matches(':disabled'));
    inst.disabled = disabled;
    inst.wrapper.classList.toggle('is-disabled', disabled);
    inst.chip.disabled = disabled;
    inst.chip.setAttribute('aria-disabled', disabled ? 'true' : 'false');
    if (disabled && active === inst) closeMenu();
    return disabled;
  }

  function syncChip(inst) {
    if (!inst.select || !inst.select.isConnected) return;
    var text = selectedText(inst);
    if (text) {
      inst.labelEl.textContent = text;
      inst.labelEl.classList.remove('is-placeholder');
    } else {
      inst.labelEl.textContent = inst.placeholder || 'Select…';
      inst.labelEl.classList.add('is-placeholder');
    }
    var fieldLabel = '';
    try {
      var labelWrap = inst.select.closest ? inst.select.closest('label') : null;
      if (labelWrap) {
        var labelSpan = labelWrap.querySelector(':scope > span');
        if (labelSpan) fieldLabel = (labelSpan.textContent || '').trim();
      }
    } catch (err) { /* ignore */ }
    if (fieldLabel) inst.ariaLabel = fieldLabel;
    var aria = inst.ariaLabel || inst.select.getAttribute('aria-label')
      || inst.select.getAttribute('title') || text || inst.placeholder || 'Select';
    inst.chip.setAttribute('aria-label', aria);
    inst.wrapper.classList.toggle('is-open', active === inst && inst.open);
    syncDisabled(inst);
  }

  function placePill(row) {
    if (!shared || !row) return;
    var y = row.offsetTop;
    var h = row.offsetHeight || 32;
    shared.pill.style.transform = 'translate3d(0,' + y + 'px,0)';
    shared.pill.style.height = h + 'px';
    shared.menu.classList.add('has-rest');
  }

  function renderMenu(inst) {
    var sh = ensureShared();
    var list = sh.list;
    Array.prototype.slice.call(list.querySelectorAll('.glide-row,.glide-group')).forEach(function (n) {
      n.remove();
    });
    inst.rows = [];
    inst.selectedRow = null;
    var entries = entriesOf(inst.select);
    entries.forEach(function (entry) {
      if (entry.group) {
        var head = document.createElement('div');
        head.className = 'glide-group';
        head.textContent = entry.label;
        list.appendChild(head);
        return;
      }
      var opt = entry.option;
      var row = document.createElement('button');
      row.type = 'button';
      row.className = 'glide-row';
      row.setAttribute('role', 'option');
      row.id = 'glide-opt-' + inst.uid + '-' + inst.rows.length;
      row._option = opt;
      row._inst = inst;
      row._index = inst.rows.length;
      var lab = document.createElement('span');
      lab.className = 'glide-row-label';
      lab.textContent = opt.label || opt.textContent || opt.value || '';
      var tagText = opt.getAttribute('data-tag') || opt.getAttribute('data-glide-tag') || '';
      var tail = document.createElement('span');
      tail.className = 'glide-row-check';
      tail.setAttribute('aria-hidden', 'true');
      tail.innerHTML = ICON_CHECK;
      row.appendChild(lab);
      if (tagText) {
        var tag = document.createElement('span');
        tag.className = 'glide-row-tag';
        tag.textContent = tagText;
        row.appendChild(tag);
      }
      row.appendChild(tail);
      if (entry.disabled) {
        row.classList.add('is-disabled');
        row.setAttribute('aria-disabled', 'true');
      }
      if (opt.selected) {
        row.setAttribute('aria-selected', 'true');
        inst.selectedRow = row;
      } else {
        row.setAttribute('aria-selected', 'false');
      }
      row.addEventListener('pointerenter', function () {
        if (inst.disabled || row.classList.contains('is-disabled')) return;
        inst.kbIndex = row._index;
        inst.chip.setAttribute('aria-activedescendant', row.id);
        placePill(row);
        sh.menu.classList.add('is-hovering');
      });
      row.addEventListener('click', function (e) {
        e.preventDefault();
        e.stopPropagation();
        selectRow(inst, row);
      });
      inst.rows.push(row);
      list.appendChild(row);
    });
  }

  function enabledRowIndex(inst, start, dir) {
    var n = inst.rows.length;
    if (!n) return -1;
    var i = start;
    for (var step = 0; step < n; step++) {
      if (i < 0) i = dir > 0 ? 0 : n - 1;
      if (i >= n) i = dir > 0 ? 0 : n - 1;
      var row = inst.rows[i];
      if (row && !row.classList.contains('is-disabled')) return i;
      i += dir;
    }
    return -1;
  }

  function moveKb(inst, dir) {
    var sh = shared;
    if (!sh) return;
    var start = inst.kbIndex >= 0 ? inst.kbIndex + dir : (dir > 0 ? 0 : inst.rows.length - 1);
    var idx = enabledRowIndex(inst, start, dir);
    if (idx < 0) return;
    inst.kbIndex = idx;
    var row = inst.rows[idx];
    inst.chip.setAttribute('aria-activedescendant', row.id);
    placePill(row);
    sh.menu.classList.add('is-hovering');
    try { row.scrollIntoView({ block: 'nearest' }); } catch (err) { /* ignore */ }
  }

  function openMenu(inst) {
    if (!inst || inst.disabled) return;
    if (active === inst && inst.open) return;
    if (active && active !== inst) closeMenu();
    var sh = ensureShared();
    var menu = sh.menu;
    active = inst;
    inst.open = true;
    inst.kbIndex = -1;
    inst.hoverIndex = -1;
    renderMenu(inst);
    // 初始键盘位置停在已选项
    if (inst.selectedRow) inst.kbIndex = inst.selectedRow._index;
    menu.classList.remove('is-open', 'is-hovering', 'has-rest', 'no-anim');
    menu.hidden = false;
    var chipRect = inst.chip.getBoundingClientRect();
    var maxW = Math.max(120, window.innerWidth - 16);
    var width = Math.min(maxW, Math.max(chipRect.width, inst.menuWidth || 176));
    menu.style.width = Math.round(width) + 'px';
    var mh = menu.offsetHeight;
    var margin = 8;
    var gap = 6;
    var place = 'bottom';
    var top = chipRect.bottom + gap;
    if (top + mh > window.innerHeight - margin && chipRect.top - gap - mh >= margin) {
      place = 'top';
      top = chipRect.top - gap - mh;
    }
    var align = 'left';
    var left = chipRect.left;
    if (left + width > window.innerWidth - margin) {
      left = chipRect.right - width;
      align = 'right';
    }
    left = Math.max(margin, Math.min(left, window.innerWidth - margin - width));
    menu.style.left = Math.round(left) + 'px';
    menu.style.top = Math.round(top) + 'px';
    menu.style.transformOrigin =
      (align === 'left' ? 'left ' : 'right ') + (place === 'bottom' ? 'top' : 'bottom');
    menu.classList.add('no-anim');
    if (inst.selectedRow) {
      placePill(inst.selectedRow);
    } else {
      sh.pill.style.transform = 'translate3d(0,0,0)';
      sh.pill.style.height = '32px';
      menu.classList.remove('has-rest');
    }
    inst.wrapper.classList.add('is-open');
    inst.chip.setAttribute('aria-expanded', 'true');
    if (inst.kbIndex >= 0) inst.chip.setAttribute('aria-activedescendant', inst.rows[inst.kbIndex].id);
    var raf = window.requestAnimationFrame || function (cb) { return setTimeout(cb, 16); };
    raf(function () {
      if (!inst.open || active !== inst) return;
      menu.classList.remove('no-anim');
      menu.classList.add('is-open');
    });
  }

  function closeMenu(immediate) {
    if (!active) return;
    var inst = active;
    active = null;
    inst.open = false;
    inst.wrapper.classList.remove('is-open');
    inst.chip.setAttribute('aria-expanded', 'false');
    inst.chip.removeAttribute('aria-activedescendant');
    if (!shared) return;
    var menu = shared.menu;
    menu.classList.remove('is-open', 'is-hovering');
    if (immediate) {
      menu.hidden = true;
      return;
    }
    setTimeout(function () {
      if (!active && shared) shared.menu.hidden = true;
    }, 130);
  }

  function selectRow(inst, row) {
    if (!row || row.classList.contains('is-disabled')) return;
    var opt = row._option;
    var sel = inst.select;
    var changed = sel.value !== opt.value;
    if (changed) {
      setNativeValue(sel, opt.value);
    }
    syncChip(inst);
    if (changed) {
      try {
        sel.dispatchEvent(new Event('input', { bubbles: true }));
        sel.dispatchEvent(new Event('change', { bubbles: true }));
      } catch (err) { /* ignore */ }
    }
    closeMenu();
    try { inst.chip.focus({ preventScroll: true }); } catch (err) { /* ignore */ }
  }

  function scheduleSync(inst) {
    if (!inst || !inst.select.isConnected) return;
    syncChip(inst);
    if (active === inst && inst.open) {
      renderMenu(inst);
      if (inst.selectedRow) placePill(inst.selectedRow);
    }
  }

  function enhance(sel) {
    if (!sel || sel.tagName !== 'SELECT') return null;
    if (sel.hasAttribute('data-glide-select')) return null;
    if (sel.multiple || Number(sel.size) > 1) return null;
    if (sel.closest && sel.closest('.glide-select')) return null;
    sel.setAttribute('data-glide-select', '1');
    var cs = window.getComputedStyle(sel);
    var parent = sel.parentElement;
    var pcs = parent ? window.getComputedStyle(parent) : null;
    var rect = sel.getBoundingClientRect();
    var uid = ++UID;

    var wrapper = document.createElement('span');
    wrapper.className = 'glide-select';
    wrapper.setAttribute('data-glide-id', String(uid));
    var font = parseFloat(cs.fontSize);
    wrapper.style.setProperty('--gs-font', (isFinite(font) && font >= 9 && font <= 24 ? font : 13) + 'px');
    var h = parseFloat(cs.height);
    wrapper.style.setProperty('--gs-h', (isFinite(h) && h >= 24 && h <= 48 ? h : 32) + 'px');

    if (pcs && pcs.display.indexOf('flex') >= 0) {
      wrapper.style.flex = cs.flex || '0 0 auto';
      if (rect.width > 0) wrapper.style.width = Math.round(rect.width) + 'px';
      wrapper.style.minWidth = '0';
    } else {
      var pw = parent ? parent.clientWidth : 0;
      if (pw > 0 && rect.width >= pw - 2) wrapper.style.width = '100%';
      else if (rect.width > 0) wrapper.style.width = Math.round(rect.width) + 'px';
      else wrapper.style.width = '100%';
      wrapper.style.display = 'block';
    }

    var chip = document.createElement('button');
    chip.type = 'button';
    chip.className = 'glide-chip';
    chip.setAttribute('role', 'combobox');
    chip.setAttribute('aria-haspopup', 'listbox');
    chip.setAttribute('aria-expanded', 'false');
    chip.setAttribute('aria-controls', 'glide-listbox');
    var labelEl = document.createElement('span');
    labelEl.className = 'glide-chip-label';
    var chev = document.createElement('span');
    chev.className = 'glide-chevron';
    chev.setAttribute('aria-hidden', 'true');
    chev.innerHTML = ICON_CHEVRON;
    chip.appendChild(labelEl);
    chip.appendChild(chev);
    wrapper.appendChild(chip);

    // 原生 select 保留为值来源，移入 wrapper 并隐藏
    sel.parentNode.insertBefore(wrapper, sel);
    wrapper.appendChild(sel);
    sel.classList.add('glide-native');
    sel.setAttribute('tabindex', '-1');
    sel.setAttribute('aria-hidden', 'true');

    var ariaLabel = '';
    if (parent && parent.tagName === 'LABEL') {
      var span = parent.querySelector(':scope > span');
      if (span) ariaLabel = (span.textContent || '').trim();
    }
    var inst = {
      uid: uid,
      select: sel,
      wrapper: wrapper,
      chip: chip,
      labelEl: labelEl,
      rows: [],
      selectedRow: null,
      kbIndex: -1,
      disabled: false,
      open: false,
      ariaLabel: ariaLabel,
      placeholder: sel.getAttribute('data-glide-placeholder')
        || sel.getAttribute('placeholder') || '',
      menuWidth: parseInt(sel.getAttribute('data-glide-menu-width') || '0', 10) || 176,
      observer: null
    };

    // 外部代码读写 value / selectedIndex 时同步自定义外壳
    try {
      if (valueDesc && valueDesc.get) {
        Object.defineProperty(sel, 'value', {
          configurable: true,
          get: function () { return valueDesc.get.call(sel); },
          set: function (v) { valueDesc.set.call(sel, v); scheduleSync(inst); }
        });
      }
      if (indexDesc && indexDesc.get) {
        Object.defineProperty(sel, 'selectedIndex', {
          configurable: true,
          get: function () { return indexDesc.get.call(sel); },
          set: function (v) { indexDesc.set.call(sel, v); scheduleSync(inst); }
        });
      }
    } catch (err) { /* 忽略：仍可通过事件同步 */ }

    chip.addEventListener('click', function (e) {
      e.preventDefault();
      if (inst.disabled) return;
      if (inst.open && active === inst) closeMenu();
      else openMenu(inst);
    });
    chip.addEventListener('keydown', function (e) {
      if (inst.disabled) return;
      var key = e.key;
      if (!inst.open) {
        if (key === 'ArrowDown' || key === 'ArrowUp' || key === 'Enter' || key === ' ') {
          e.preventDefault();
          openMenu(inst);
          if (key === 'ArrowUp') moveKb(inst, -1);
        }
        return;
      }
      if (key === 'Escape') {
        e.preventDefault();
        closeMenu();
        return;
      }
      if (key === 'ArrowDown' || key === 'ArrowUp') {
        e.preventDefault();
        moveKb(inst, key === 'ArrowDown' ? 1 : -1);
        return;
      }
      if (key === 'Home' || key === 'End') {
        e.preventDefault();
        var target = key === 'Home' ? 0 : inst.rows.length - 1;
        var idx = enabledRowIndex(inst, target, key === 'Home' ? 1 : -1);
        if (idx >= 0) {
          inst.kbIndex = idx;
          placePill(inst.rows[idx]);
          if (shared) shared.menu.classList.add('is-hovering');
        }
        return;
      }
      if (key === 'Enter' || key === ' ') {
        e.preventDefault();
        if (inst.kbIndex >= 0 && inst.rows[inst.kbIndex]) selectRow(inst, inst.rows[inst.kbIndex]);
        return;
      }
      if (key === 'Tab') closeMenu();
    });
    sel.addEventListener('change', function () { scheduleSync(inst); });
    sel.addEventListener('input', function () { scheduleSync(inst); });
    // 点击 label 文字时浏览器会激活原生 select，这里改为打开自定义菜单
    sel.addEventListener('click', function (e) {
      e.preventDefault();
      if (!inst.disabled) openMenu(inst);
    });

    inst.observer = new MutationObserver(function () {
      if (!sel.isConnected) {
        cleanup(inst);
        return;
      }
      scheduleSync(inst);
    });
    inst.observer.observe(sel, {
      childList: true, subtree: true, characterData: true, attributes: true,
      attributeFilter: ['disabled', 'hidden', 'selected', 'style', 'class', 'label', 'value']
    });

    instances.push(inst);
    syncChip(inst);
    return inst;
  }

  function cleanup(inst) {
    if (!inst) return;
    if (active === inst) closeMenu(true);
    if (inst.observer) {
      try { inst.observer.disconnect(); } catch (err) { /* ignore */ }
      inst.observer = null;
    }
    var idx = instances.indexOf(inst);
    if (idx >= 0) instances.splice(idx, 1);
  }

  function scan() {
    scanning = false;
    for (var i = instances.length - 1; i >= 0; i--) {
      if (!instances[i].select.isConnected) cleanup(instances[i]);
    }
    var list = document.querySelectorAll('select');
    for (var j = 0; j < list.length; j++) {
      var sel = list[j];
      if (!sel.hasAttribute('data-glide-select')) enhance(sel);
    }
  }

  function scheduleScan() {
    if (scanTimer) return;
    scanTimer = setTimeout(function () {
      scanTimer = 0;
      scan();
    }, 30);
  }

  function wantsScan(node) {
    if (!node || node.nodeType !== 1) return false;
    if (node.tagName === 'SELECT') return true;
    try { return !!node.querySelector('select'); } catch (err) { return false; }
  }

  function bindGlobal() {
    if (globalBound) return;
    globalBound = true;
    document.addEventListener('pointerdown', function (e) {
      if (!active) return;
      var t = e.target;
      if (shared && shared.menu.contains(t)) return;
      if (active.wrapper.contains(t)) return;
      closeMenu();
    }, true);
    document.addEventListener('focusin', function (e) {
      if (!active) return;
      var t = e.target;
      if (active.wrapper.contains(t)) return;
      if (shared && shared.menu.contains(t)) return;
      closeMenu();
    }, true);
    window.addEventListener('resize', function () {
      if (active) closeMenu(true);
    }, true);
    window.addEventListener('scroll', function (e) {
      if (!active) return;
      if (shared && shared.menu.contains(e.target)) return;
      closeMenu(true);
    }, true);
    var obs = new MutationObserver(function (muts) {
      for (var i = 0; i < muts.length; i++) {
        var m = muts[i];
        var nodes = m.addedNodes || [];
        for (var j = 0; j < nodes.length; j++) {
          if (wantsScan(nodes[j])) { scheduleScan(); return; }
        }
        // 容器被移除时清理对应的增强实例
        var removed = m.removedNodes || [];
        for (var k = 0; k < removed.length; k++) {
          if (removed[k] && removed[k].nodeType === 1) { scheduleScan(); return; }
        }
      }
    });
    obs.observe(document.documentElement, { childList: true, subtree: true });
  }

  function init() {
    if (!document.body) return;
    bindGlobal();
    scan();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }

  window.NexusGlideSelect = {
    enhance: enhance,
    scan: scan,
    close: function () { closeMenu(true); }
  };
})();
