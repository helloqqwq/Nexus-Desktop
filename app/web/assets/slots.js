/* Nexus 表面槽位体系（NexusSlots）
 * 负责把插件声明式贡献（contributions.surfaces / settings / composerActions / islandActions /
 * rightTabs）挂载到界面上的 data-nx-slot 锚点，并在插件停用 / 重载 / 卸载时完整回滚。
 * 不依赖 app.js，可在其之前加载。
 */
(function () {
  'use strict';

  var blocks = [];          // 已应用的表面贡献块（按后端顺序）
  var active = [];          // 当前已挂载的记录
  var elMounts = new WeakMap();  // Element -> Map(blockKey, record)
  var overrideCounts = new WeakMap(); // Element -> { replace, hide }
  var bridgeFn = null;
  var toastFn = null;
  var seq = 0;
  var observer = null;
  var syncTimer = 0;

  function escAttr(text) {
    return String(text == null ? '' : text).replace(/"/g, '&quot;').replace(/\\/g, '\\\\');
  }

  function configure(opts) {
    opts = opts || {};
    if (typeof opts.bridge === 'function') bridgeFn = opts.bridge;
    if (typeof opts.toast === 'function') toastFn = opts.toast;
  }

  function callPlugin(pluginId, action, payload) {
    if (!bridgeFn) return Promise.resolve(null);
    try {
      var result = bridgeFn(pluginId, action, payload || {});
      return Promise.resolve(result).catch(function () { return null; });
    } catch (e) {
      return Promise.resolve(null);
    }
  }

  function scopeCss(css, scope) {
    var text = String(css || '');
    if (!text.trim()) return '';
    // 含 @media / @keyframes 等嵌套规则时保持原样，由插件自己加前缀
    if (text.indexOf('@') >= 0) return text;
    return text.replace(/([^{}]+)\{/g, function (match, sel) {
      var parts = String(sel || '').split(',').map(function (one) {
        var s = one.trim();
        if (!s) return '';
        if (s.indexOf(scope) === 0) return s;
        if (s.indexOf('&') === 0) return scope + s.slice(1);
        return scope + ' ' + s;
      }).filter(Boolean);
      if (!parts.length) return match;
      return parts.join(', ') + '{';
    });
  }

  function makeApi(block, state, getRoot) {
    var pid = block.plugin_id;
    function addStyle(css) {
      var node = document.createElement('style');
      node.setAttribute('data-plugin-ui', pid + ':' + block.id);
      node.textContent = String(css || '');
      document.head.appendChild(node);
      state.nodes.push(node);
      return function () { if (node.parentNode) node.parentNode.removeChild(node); };
    }
    return {
      pluginId: pid,
      pluginName: block.plugin_name || pid,
      id: block.id,
      label: block.label || block.title || block.id,
      root: getRoot ? getRoot() : null,
      onCleanup: function (fn) { if (typeof fn === 'function') state.cleanups.push(fn); },
      addStyle: addStyle,
      listen: function (target, type, handler, opts) {
        var el = target;
        if (typeof target === 'string' && getRoot) el = getRoot().querySelector(target);
        if (!el || !el.addEventListener) return function () {};
        el.addEventListener(type, handler, opts);
        var off = function () { el.removeEventListener(type, handler, opts); };
        state.cleanups.push(off);
        return off;
      },
      interval: function (fn, ms) {
        var id = setInterval(fn, Math.max(16, Number(ms) || 1000));
        state.cleanups.push(function () { clearInterval(id); });
        return id;
      },
      timeout: function (fn, ms) {
        var id = setTimeout(fn, Math.max(0, Number(ms) || 0));
        state.cleanups.push(function () { clearTimeout(id); });
        return id;
      },
      callPlugin: function (action, payload) { return callPlugin(pid, action, payload); },
      toast: function (msg) { if (toastFn) toastFn(String(msg || '')); },
      config: {
        get: function (k, d) {
          return callPlugin(pid, 'config.get', { key: k, default: d }).then(function (r) { return r && r.value; });
        },
        set: function (k, v) { return callPlugin(pid, 'config.set', { key: k, value: v }); }
      },
      storage: {
        get: function (k, d) {
          return callPlugin(pid, 'storage.get', { key: k, default: d }).then(function (r) { return r && r.value; });
        },
        set: function (k, v) { return callPlugin(pid, 'storage.set', { key: k, value: v }); },
        delete: function (k) { return callPlugin(pid, 'storage.delete', { key: k }); },
        keys: function () { return callPlugin(pid, 'storage.keys').then(function (r) { return (r && r.keys) || []; }); }
      },
      callTool: function (name, args) { return callPlugin(pid, 'call_tool', { name: name, args: args || {} }); },
      activity: function (text) { return callPlugin(pid, 'activity', { text: String(text || '') }); },
      mount: function (surface, opts) {
        return mount(surface, Object.assign({ plugin_id: pid, plugin_name: block.plugin_name }, opts || {}));
      }
    };
  }

  function normalizeBlock(raw, surfaceId) {
    raw = raw || {};
    var action = String(raw.action || 'append').toLowerCase();
    if (['append', 'prepend', 'replace', 'hide'].indexOf(action) < 0) action = 'append';
    return {
      plugin_id: String(raw.plugin_id || 'local'),
      plugin_name: String(raw.plugin_name || raw.plugin_id || '插件'),
      id: String(raw.id || ('block-' + (++seq))),
      surface: String(raw.surface || surfaceId || ''),
      action: action,
      title: String(raw.title || ''),
      label: String(raw.label || raw.title || ''),
      html: String(raw.html || ''),
      css: String(raw.css || ''),
      js: String(raw.js || ''),
      key: String(raw.plugin_id || 'local') + ':' + String(raw.id || '') + ':' + surfaceId + ':' + (raw.__key || '')
    };
  }

  /** 在指定容器里创建一个贡献块（供设置页 / 右侧标签 / 输入框按钮等复用）。 */
  function createBlock(raw, container, options) {
    options = options || {};
    var block = normalizeBlock(raw, options.surface || '');
    var state = { nodes: [], cleanups: [] };
    var scope = '[data-nx-plugin="' + escAttr(block.plugin_id) + '"][data-nx-block="' + escAttr(block.id) + '"]';
    var wrap = document.createElement('div');
    wrap.className = 'nx-contrib' + (options.className ? ' ' + options.className : '');
    wrap.setAttribute('data-nx-plugin', block.plugin_id);
    wrap.setAttribute('data-nx-block', block.id);
    if (block.surface) wrap.setAttribute('data-nx-surface', block.surface);
    if (options.tag) {
      var inner = document.createElement(options.tag);
      inner.className = options.innerClass || '';
      wrap.appendChild(inner);
      inner.innerHTML = block.html || '';
    } else {
      wrap.innerHTML = block.html || '';
    }
    var styleNode = null;
    if (block.css) {
      styleNode = document.createElement('style');
      styleNode.setAttribute('data-plugin-ui', block.plugin_id + ':' + block.id + ':slot');
      styleNode.textContent = scopeCss(block.css, scope);
      document.head.appendChild(styleNode);
    }
    if (container) container.appendChild(wrap);
    var root = options.tag ? wrap.firstChild : wrap;
    if (block.js) {
      try {
        var api = makeApi(block, state, function () { return root; });
        var run = new Function('root', 'NexusUI', '"use strict";\n' + block.js +
          '\n//# sourceURL=' + block.plugin_id + '/' + block.id + '.slot.js');
        run(root, api);
      } catch (err) {
        console.error('slot block js failed', block.plugin_id, block.id, err);
        try { if (bridgeFn) bridgeFn(block.plugin_id, 'log', { message: String(err && err.message || err) }); } catch (e) { /* ignore */ }
      }
    }
    var disposed = false;
    return {
      node: wrap,
      root: root,
      block: block,
      dispose: function () {
        if (disposed) return;
        disposed = true;
        try {
          state.cleanups.slice().reverse().forEach(function (fn) { try { fn(); } catch (e) { /* ignore */ } });
        } catch (e) { /* ignore */ }
        state.nodes.forEach(function (node) { if (node && node.parentNode) node.parentNode.removeChild(node); });
        if (styleNode && styleNode.parentNode) styleNode.parentNode.removeChild(styleNode);
        if (wrap.parentNode) wrap.parentNode.removeChild(wrap);
      }
    };
  }

  function overrideOf(el) {
    var rec = overrideCounts.get(el);
    if (!rec) {
      rec = { replace: 0, hide: 0 };
      overrideCounts.set(el, rec);
    }
    return rec;
  }

  function applyOverrideClass(el) {
    var rec = overrideOf(el);
    el.classList.toggle('nx-slot-replaced', rec.replace > 0);
    el.classList.toggle('nx-slot-hidden', rec.hide > 0);
  }

  function markMounted(el, key, record) {
    var map = elMounts.get(el);
    if (!map) {
      map = new Map();
      elMounts.set(el, map);
    }
    map.set(key, record);
  }

  function unmountRecord(record) {
    if (!record || record.done) return;
    record.done = true;
    try {
      if (record.handle && record.handle.dispose) record.handle.dispose();
    } catch (e) { /* ignore */ }
    var el = record.el;
    if (el) {
      var map = elMounts.get(el);
      if (map) map.delete(record.key);
      if (record.override) {
        var rec = overrideOf(el);
        rec[record.override] = Math.max(0, (rec[record.override] || 0) - 1);
        applyOverrideClass(el);
      }
    }
    var idx = active.indexOf(record);
    if (idx >= 0) active.splice(idx, 1);
  }

  function mountOn(el, block) {
    if (!el || !el.getAttribute) return null;
    var map = elMounts.get(el);
    if (map && map.has(block.key)) return null;
    var record = { el: el, key: block.key, block: block, handle: null, override: '', done: false };
    if (block.action === 'hide') {
      record.override = 'hide';
      overrideOf(el).hide += 1;
      applyOverrideClass(el);
    } else {
      if (block.action === 'replace') {
        record.override = 'replace';
        overrideOf(el).replace += 1;
        applyOverrideClass(el);
      }
      var handle = createBlock(block, null, { surface: block.surface });
      handle.node.classList.add('nx-slot-item');
      record.handle = handle;
      if (block.action === 'prepend') {
        el.insertBefore(handle.node, el.firstChild);
      } else {
        el.appendChild(handle.node);
      }
    }
    active.push(record);
    markMounted(el, block.key, record);
    return record;
  }

  function sync() {
    if (!blocks.length) return;
    blocks.forEach(function (block) {
      var els;
      try {
        els = document.querySelectorAll('[data-nx-slot="' + block.surface + '"]');
      } catch (e) { return; }
      Array.prototype.slice.call(els).forEach(function (el) {
        mountOn(el, block);
      });
    });
  }

  function scheduleSync() {
    if (!blocks.length || syncTimer) return;
    syncTimer = setTimeout(function () {
      syncTimer = 0;
      sync();
    }, 40);
  }

  function ensureObserver() {
    if (observer || typeof MutationObserver !== 'function' || !document.body) return;
    observer = new MutationObserver(function () { scheduleSync(); });
    observer.observe(document.body, { childList: true, subtree: true });
  }

  function reset() {
    // 先回滚声明式挂载；运行时 ad-hoc 挂载由各自 handle 负责
    active.slice().reverse().forEach(unmountRecord);
    active = [];
    elMounts = new WeakMap();
    overrideCounts = new WeakMap();
    // 兼容：清理可能残留的头部样式与覆盖类
    Array.prototype.slice.call(document.querySelectorAll('style[data-plugin-ui$=":slot"]'))
      .forEach(function (node) { node.remove(); });
    Array.prototype.slice.call(document.querySelectorAll('.nx-slot-replaced, .nx-slot-hidden'))
      .forEach(function (el) { el.classList.remove('nx-slot-replaced', 'nx-slot-hidden'); });
    blocks = [];
  }

  /** 应用插件的声明式贡献（只处理 surfaces 挂载；其他类型由 app.js 渲染）。 */
  function apply(contributions) {
    reset();
    var list = (contributions && contributions.surfaces) || [];
    list.forEach(function (item, idx) {
      var block = normalizeBlock(item, item.surface);
      block.key = block.plugin_id + ':' + block.id + ':' + block.surface + ':' + idx;
      blocks.push(block);
    });
    ensureObserver();
    if (!blocks.length) return { count: 0 };
    sync();
    return { count: blocks.length };
  }

  /** 运行时挂载：NexusUI.slots.mount(surface, {...}) 或插件代码直接调用。 */
  function mount(surfaceId, raw) {
    var block = normalizeBlock(raw, surfaceId);
    var key = block.plugin_id + ':' + block.id + ':runtime:' + (++seq);
    block.key = key;
    var records = [];
    function place() {
      var els;
      try {
        els = document.querySelectorAll('[data-nx-slot="' + surfaceId + '"]');
      } catch (e) { return; }
      Array.prototype.slice.call(els).forEach(function (el) {
        var rec = mountOn(el, block);
        if (rec) records.push(rec);
      });
    }
    place();
    return {
      surface: surfaceId,
      id: block.id,
      count: records.length,
      remount: function () {
        records.slice().forEach(function (rec) { if (!rec.el.isConnected) unmountRecord(rec); });
        records = records.filter(function (rec) { return !rec.done; });
        place();
      },
      dispose: function () {
        records.slice().forEach(unmountRecord);
        records = [];
      }
    };
  }

  function slotsOf(surfaceId) {
    return Array.prototype.slice.call(document.querySelectorAll('[data-nx-slot="' + surfaceId + '"]'));
  }

  window.NexusSlots = {
    version: 1,
    configure: configure,
    apply: apply,
    reset: reset,
    sync: sync,
    mount: mount,
    createBlock: createBlock,
    scopeCss: scopeCss,
    slotsOf: slotsOf,
    list: function () {
      return blocks.map(function (b) {
        return { surface: b.surface, id: b.id, action: b.action, plugin_id: b.plugin_id };
      });
    }
  };
})();
