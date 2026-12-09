/* Nexus 前端逻辑：侧栏、对话、工具卡片、命令/引用、设置、历史、确认弹窗 */
(function () {
  'use strict';

  const $ = (sel) => document.querySelector(sel);
  const T = (text) => (window.NexusI18n ? window.NexusI18n.t(text) : text);
  const TF = (text, vars) => (window.NexusI18n ? window.NexusI18n.tf(text, vars) : text);
  const S = {
    booted: false,
    sessionId: null,
    sessionTitle: '新对话',
    workspace: '',
    workspaceLocked: false,
    streaming: false,
    attachments: [],
    scenes: [],
    skills: [],
    activeSkill: null,
    editingSkill: null,
    prompts: [],
    editingPrompt: null,
    plugins: [],
    pluginDir: '',
    pluginCommands: [],
    pluginUi: [],
    pluginUiSignature: null,
    pluginDetailId: null,
    pluginWindows: {},
    pluginWindowZ: 50,
    pluginActiveKey: null,
    memoryLoaded: false,
    dataStatsLoading: false,
    settings: {},
    settingsPage: 'groupAccount',
    settingsProvider: '',
    providerDraftModels: [],
    providerDraftModel: '',
    providerDraftKind: 'openai',
    assistantName: 'Nexus',
    theme: 'light',
    themeMode: 'light',
    accent: 'blue',
    profile: { name: '', avatar: 'default', color: 'blue' },
    profileDraft: null,
    view: 'chat',
    contextTokens: 0,
    contextLimit: 131072,
    contextPercent: 0,
    contextSummarized: false,
    compressing: false,
    updateInfo: null,
    updateReady: false,
    msgs: {},
    current: null,
    typingEl: null,
    chain: null,
    runReason: null,
    reasonIds: {},
    reasonSegments: 0,
    fileGroup: null,
    runHost: null,
    runId: '',
    runHosts: {},
    segments: [],
    confirmId: null,
    askId: null,
    histKind: 'sessions',
    status: 'idle',
    activity: '空闲',
    activityKind: 'idle',
    runUsage: null,
    meta: {},
    sideSessions: [],
    sideLoaded: false,
    sessionSort: (function () {
      try { return localStorage.getItem('nexus.sessionSort') || 'recent'; } catch (e) { return 'recent'; }
    })(),
    fileCache: null,
    lastUserText: '',
    lastAssistant: null,
    runStart: 0,
    runRounds: 0,
    runSteps: 0,
    runDuration: 0,
    trigger: null,
    triggerIndex: 0,
    triggerItems: [],
    dragDepth: 0,
    rightOpen: false,
    rpWidth: 0,
    tree: null,
    treeRoot: '',
    treeSig: '',
    expanded: [],
    treeTimer: null,
    searchTimer: null,
    rpQuery: '',
    rpMode: 'tree',
    rpTabs: [],
    rpActive: '',
    rpSeq: 0,
    shells: null,
    shellsPromise: null,
    embedSuppress: false,
    previewPath: '',
    previewData: null,
    editMode: false,
    mdDirty: false,
    mdDraft: null,
    pdfPage: 0,
    pdfZoom: 1.4,
    docxMode: 'render',
    docxDirty: false,
    docxEdits: {},
    xlsxDirty: false,
    xlsxEdits: {},
    xlsxSheet: '',
    xlsxSel: 'A1',
    pptIndex: 0,
    pptMode: 'render',
    pptDirty: false,
    pptEdits: {},
    pptData: null,
    rpManualClosed: false,
    vd: {
      status: null, files: [], directories: [], inputMaps: {}, busy: false, timer: 0,
      statusBusy: false, attachBusy: false, viewAttached: false, layoutTimer: 0,
      lastFullStatus: 0, hls: null, videoUrl: '', videoRequested: false, videoStarting: false,
      diagTimer: 0,
      logs: [], seenTools: {}, runId: '', lastActionAt: 0, runtimeBusy: false,
      lastVideoW: 0, lastVideoH: 0,
      videoStartedAt: 0,
      displayWidth: 0, displayHeight: 0, is4k: false,
      fullscreen: false,
    },
    voiceActive: false,
    voiceBase: '',
    voicePartial: '',
    voiceStart: 0,
    voiceTimer: null,
    voiceLevel: 0,
    voiceBands: [],
    voiceWaveTimer: null,
  };
  let scrollQueued = false;
  let followBottom = true;
  const BOTTOM_GAP = 80;
  let perfBusy = false;
  let statusHtml = '';

  const MODEL_NAMES = {
    'deepseek-flash': 'DeepSeek Flash',
    'deepseek-v4-pro': 'DeepSeek V4 Pro',
  };
  const EFFORT_NAMES = { high: '高', max: '最高' };
  const TEXT_EXT = ['txt', 'md', 'markdown', 'json', 'py', 'js', 'ts', 'html', 'css',
    'csv', 'log', 'yaml', 'yml', 'ini', 'xml', 'toml', 'bat', 'ps1', 'sh', 'sql'];

  const TOOL_LABELS = {
    fs_read: '读取文件', fs_write: '写入文件', fs_edit: '修改文件',
    fs_list: '查看文件夹', fs_search: '搜索文件',
    shell_run: '执行诊断命令', net_diag: '网络诊断',
    proc_list: '查看进程', sys_info: '系统信息', service_list: '查看服务',
    app_open: '打开文件', app_launch: '打开程序', screenshot_capture: '屏幕截图', todo_write: '更新任务清单',
    ui_windows: '查看窗口', ui_tree: '读取界面', ui_find: '查找控件', ui_act: '操作界面',
    release_control: '交还控制权',
    fs_delete: '删除文件', fs_glob: '查找文件', web_search: '联网搜索', web_fetch: '读取网页',
    ask_user: '向你提问', notify_user: '发送通知', shell_exec: '执行命令',
    subagent: '子代理',
    schedule_task: '创建定时任务', list_schedules: '查看定时任务', cancel_schedule: '取消定时任务',
    office_read: '读取办公文档', docx_write: '生成 Word', xlsx_write: '生成 Excel',
    pptx_write: '生成 PPT', html_to_pptx: 'HTML 转 PPT', office_edit: '编辑办公文档',
  };

  const COMMANDS = [
    { cmd: 'new', label: '新对话', desc: '清空并开始新对话', icon: '+', run: function () { newChat(); } },
    { cmd: 'clear', label: '清空当前对话', desc: '只清空界面，不删除记录', icon: '×', run: clearChat },
    { cmd: 'history', label: '历史记录', desc: '过去的对话、文件与排查记录', icon: '◷', run: function () { switchView('history'); } },
    { cmd: 'settings', label: '设置', desc: '模型、快捷键与数据目录', icon: '⚙', run: function () { switchView('settings'); } },
    { cmd: 'model', label: '切换模型', desc: '模型与推理强度', icon: '◎', run: openModelMenu },
    { cmd: 'shot', label: '截图', desc: '截取整个屏幕并附到对话', icon: '▣', run: function () { capture(); } },
    { cmd: 'region', label: '区域截图', desc: '框选屏幕区域', icon: '▢', run: function () { capture('region'); } },
    { cmd: 'voice', label: '语音输入', desc: '打开 Windows 语音输入', icon: '◉', run: startVoice },
    { cmd: 'file', label: '引用文件', desc: '选择本地文件并插入路径', icon: '@', run: pickFileReference },
    { cmd: 'stop', label: '停止回答', desc: '中断当前生成', icon: '■', run: function () { call('stop'); } },
    { cmd: 'help', label: '快捷键', desc: '查看全部快捷键', icon: '?', run: openHelp },
  ];

  const threadEl = () => $('#thread');

  function api() {
    return window.pywebview && window.pywebview.api;
  }

  async function call(name) {
    const a = api();
    if (!a || typeof a[name] !== 'function') {
      toast('界面还未就绪，请稍等一下');
      return null;
    }
    const args = Array.prototype.slice.call(arguments, 1);
    try {
      return await a[name].apply(a, args);
    } catch (e) {
      const message = e && e.message ? e.message : String(e);
      toast('操作失败：' + message);
      if (name !== 'log_js' && window.reportFrontendError) {
        window.reportFrontendError('api_call', 'API ' + name + ': ' + message, {
          stack: e && e.stack ? e.stack : '',
          source: 'pywebview:' + name,
        });
      }
      return null;
    }
  }

  /* ---------------- Markdown ---------------- */
  function esc(text) {
    return String(text == null ? '' : text)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }

  function mdTableSep(line) {
    const t = String(line || '').trim();
    return t.indexOf('-') >= 0 &&
      /^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?$/.test(t);
  }

  function mdRow(line) {
    let t = String(line || '').trim();
    if (t.charAt(0) === '|') t = t.slice(1);
    if (t.charAt(t.length - 1) === '|') t = t.slice(0, -1);
    return t.split('|').map(function (c) { return c.trim(); });
  }

  function mdCell(tag, content, align) {
    const style = align ? ' style="text-align:' + align + '"' : '';
    return '<' + tag + style + '>' + content + '</' + tag + '>';
  }

  function renderMarkdown(text) {
    const codes = [];
    let s = String(text || '').replace(/```([a-zA-Z0-9_+-]*)\r?\n?([\s\S]*?)(?:```|$)/g,
      function (m, lang, code) {
        codes.push('<pre><code>' + esc(code.replace(/\r?\n$/, '')) + '</code></pre>');
        return '\n@@CODE' + (codes.length - 1) + '@@\n';
      });
    s = esc(s);
    const inlines = [];
    s = s.replace(/`([^`\n]+)`/g, function (m, code) {
      inlines.push('<code>' + code + '</code>');
      return '@@IC' + (inlines.length - 1) + '@@';
    });
    s = s.replace(/!\[([^\]\n]*)\]\((https?:\/\/[^\s)]+)\)/g,
      '<img src="$2" alt="$1" loading="lazy">');
    s = s.replace(/\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g,
      '<a href="$2" target="_blank" rel="noreferrer">$1</a>');
    s = s.replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>');
    s = s.replace(/~~([^~\n]+)~~/g, '<del>$1</del>');
    s = s.replace(/(^|[^*])\*([^*\n]+)\*(?!\*)/g, '$1<em>$2</em>');

    const lines = s.split(/\r?\n/);
    const out = [];
    let list = null;
    let para = [];

    function flushList() {
      if (list) { out.push('</' + list + '>'); list = null; }
    }
    function flushPara() {
      if (para.length) { out.push('<p>' + para.join('<br>') + '</p>'); para = []; }
    }
    function flush() { flushList(); flushPara(); }

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i].trim();
      const cm = line.match(/^@@CODE(\d+)@@$/);
      if (cm) { flush(); out.push(codes[+cm[1]]); continue; }
      if (!line) { flush(); continue; }
      if (line.indexOf('|') >= 0 && i + 1 < lines.length && mdTableSep(lines[i + 1])) {
        flush();
        const head = mdRow(line);
        const aligns = mdRow(lines[i + 1]).map(function (c) {
          const left = c.charAt(0) === ':';
          const right = c.charAt(c.length - 1) === ':';
          return left && right ? 'center' : (right ? 'right' : (left ? 'left' : ''));
        });
        let html = '<div class="md-table-wrap"><table><thead><tr>';
        for (let c = 0; c < head.length; c++) html += mdCell('th', head[c], aligns[c]);
        html += '</tr></thead><tbody>';
        i += 2;
        while (i < lines.length) {
          const row = lines[i].trim();
          if (!row || row.indexOf('|') < 0 || mdTableSep(row)) break;
          const cells = mdRow(row);
          html += '<tr>';
          for (let c = 0; c < cells.length; c++) html += mdCell('td', cells[c], aligns[c]);
          html += '</tr>';
          i++;
        }
        i -= 1;
        out.push(html + '</tbody></table></div>');
        continue;
      }
      if (/^(\*\s*){3,}$/.test(line) || /^(-\s*){3,}$/.test(line) || /^(_\s*){3,}$/.test(line)) {
        flush();
        out.push('<hr>');
        continue;
      }
      const h = line.match(/^(#{1,6})\s+(.*)$/);
      if (h) {
        flush();
        const lv = Math.min(6, h[1].length + 1);
        out.push('<h' + lv + '>' + h[2] + '</h' + lv + '>');
        continue;
      }
      const ul = line.match(/^[-*+]\s+(.*)$/);
      if (ul) {
        if (list !== 'ul') { flushList(); flushPara(); out.push('<ul>'); list = 'ul'; }
        out.push('<li>' + ul[1] + '</li>');
        continue;
      }
      const ol = line.match(/^\d+[.)]\s+(.*)$/);
      if (ol) {
        if (list !== 'ol') { flushList(); flushPara(); out.push('<ol>'); list = 'ol'; }
        out.push('<li>' + ol[1] + '</li>');
        continue;
      }
      if (line.indexOf('&gt;') === 0) {
        flush();
        const quote = [];
        while (i < lines.length) {
          const q = lines[i].trim();
          if (q.indexOf('&gt;') !== 0) break;
          quote.push(q.slice(4).replace(/^\s/, ''));
          i++;
        }
        i -= 1;
        out.push('<blockquote>' + quote.join('<br>') + '</blockquote>');
        continue;
      }
      flushList();
      para.push(line);
    }
    flush();
    return out.join('').replace(/@@IC(\d+)@@/g, function (m, i) { return inlines[+i]; });
  }

  /* ---------------- 消息渲染 ---------------- */
  function hideEmpty() {
    const empty = $('#empty');
    if (empty) empty.style.display = 'none';
  }

  function showEmpty() {
    const empty = $('#empty');
    if (empty) empty.style.display = '';
  }

  function clearMessages() {
    const box = threadEl();
    Array.prototype.slice.call(box.querySelectorAll('.msg')).forEach(function (n) { n.remove(); });
    S.msgs = {};
    S.runHost = null;
    S.runId = '';
    S.runHosts = {};
    S.segments = [];
    S.runUsage = null;
    resetRunGroups();
    S.current = null;
    S.typingEl = null;
    S.lastAssistant = null;
    showEmpty();
  }

  function nowTime() {
    const d = new Date();
    return String(d.getHours()).padStart(2, '0') + ':' + String(d.getMinutes()).padStart(2, '0');
  }

  function addUser(text, attachments, skill) {
    hideEmpty();
    const wrap = document.createElement('div');
    wrap.className = 'msg user';
    const bubble = document.createElement('div');
    bubble.className = 'bubble';
    if (skill && skill.name) {
      const tag = document.createElement('div');
      tag.className = 'bubble-skill';
      tag.textContent = '✦ ' + T('技能') + ' · ' + skill.name;
      bubble.appendChild(tag);
    }
    if (attachments && attachments.length) {
      attachments.forEach(function (a) {
        if (a.type === 'image' && a.data_url) {
          const img = document.createElement('img');
          img.src = a.data_url;
          img.style.cursor = 'zoom-in';
          img.addEventListener('click', function () { openLightbox(a.data_url); });
          bubble.appendChild(img);
        } else if (a.type === 'file') {
          const badge = document.createElement('span');
          badge.className = 'bubble-file';
          badge.textContent = '📄 ' + a.name;
          bubble.appendChild(badge);
        }
      });
    }
    if (text) {
      const span = document.createElement('span');
      span.textContent = text;
      bubble.appendChild(span);
    }
    wrap.appendChild(bubble);
    threadEl().appendChild(wrap);
    scrollBottom(true);
    return wrap;
  }

  // 一次运行（一问一答）只用一个 assistant 气泡：多轮文本、思考、工具都挂在这条消息里，
  // 避免看起来像模型连着发了好几条消息。
  function createAssistantWrap(withMd) {
    hideEmpty();
    const wrap = document.createElement('div');
    wrap.className = 'msg assistant';
    wrap.innerHTML =
      '<div class="msg-avatar"></div>' +
      '<div class="msg-main">' +
      '<details class="msg-reasoning" hidden><summary>' + T('思考过程') + '</summary><div class="reasoning-text"></div></details>' +
      (withMd ? '<div class="md"></div>' : '') +
      '<div class="msg-actions">' +
      '<button class="mini-btn copy-btn">复制</button>' +
      '<button class="mini-btn regen-btn">重新生成</button>' +
      '<button class="mini-btn quote-btn">引用</button>' +
      '<span class="msg-foot"><span class="tok"></span><span class="time"></span></span>' +
      '</div></div>';
    threadEl().appendChild(wrap);
    const avatarEl = wrap.querySelector('.msg-avatar');
    if (avatarEl) avatarEl.title = S.assistantName || 'Nexus';
    const item = {
      wrap: wrap,
      main: wrap.querySelector('.msg-main'),
      md: wrap.querySelector('.md'),
      reason: wrap.querySelector('.msg-reasoning'),
      reasonText: wrap.querySelector('.reasoning-text'),
      actions: wrap.querySelector('.msg-actions'),
      tok: wrap.querySelector('.tok'),
      raw: '',
      finalRaw: '',
      mdTimer: null,
      id: null,
    };
    wrap.querySelector('.time').textContent = nowTime();
    wrap.querySelector('.copy-btn').addEventListener('click', function () {
      copyText(item.finalRaw || item.raw || (item.md ? item.md.innerText : ''));
    });
    wrap.querySelector('.regen-btn').addEventListener('click', function () { regenerate(item); });
    wrap.querySelector('.quote-btn').addEventListener('click', function () {
      quote(item.finalRaw || item.raw || (item.md ? item.md.innerText : ''));
    });
    return item;
  }

  function assistantHost() {
    if (S.runHost && S.runHost.wrap.isConnected) return S.runHost;
    S.runHost = createAssistantWrap(false);
    if (S.runId) {
      S.runHosts[S.runId] = S.runHost;
      const keys = Object.keys(S.runHosts);
      if (keys.length > 12) delete S.runHosts[keys[0]];
    }
    return S.runHost;
  }

  function ensureAssistant(id) {
    if (id && S.msgs[id]) { S.current = S.msgs[id]; return S.msgs[id]; }
    if (!S.streaming) {
      // 历史回放等场景保持一条消息一段内容
      const standalone = createAssistantWrap(true);
      standalone.id = id || null;
      if (id) S.msgs[id] = standalone;
      S.current = standalone;
      S.lastAssistant = standalone;
      return standalone;
    }
    const host = assistantHost();
    const md = document.createElement('div');
    md.className = 'md';
    host.main.insertBefore(md, host.actions);
    const item = {
      wrap: host.wrap,
      main: host.main,
      md: md,
      reason: host.reason,
      reasonText: host.reasonText,
      actions: host.actions,
      tok: host.tok,
      raw: '',
      mdTimer: null,
      id: id || null,
      isSegment: true,
    };
    if (id) S.msgs[id] = item;
    S.segments.push(item);
    S.current = item;
    S.lastAssistant = item;
    return item;
  }

  function scheduleMdRender(item) {
    if (!item || !item.md || item.mdTimer) return;
    // 流式渲染：按文本长度自适应节流，短文本跟手，长文本降低重排频率。
    const delay = item.raw.length > 16000 ? 140 : (item.raw.length > 6000 ? 90 : 55);
    item.mdTimer = setTimeout(function () {
      item.mdTimer = null;
      if (!item.md.isConnected) return;
      item.md.innerHTML = renderMarkdown(item.raw);
    }, delay);
  }

  function copyText(text) {
    if (!text) return;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(function () { toast('已复制'); },
        function () { toast('复制失败'); });
    } else {
      const ta = document.createElement('textarea');
      ta.value = text; document.body.appendChild(ta); ta.select();
      try { document.execCommand('copy'); toast('已复制'); } catch (e) { toast('复制失败'); }
      ta.remove();
    }
  }

  function quote(text) {
    const body = String(text || '').trim();
    if (!body) return;
    const excerpt = body.length > 220 ? body.slice(0, 220) + '…' : body;
    const ta = $('#input');
    const prefix = ta.value.trim() ? ta.value.replace(/\s+$/, '') + '\n\n' : '';
    ta.value = prefix + excerpt.replace(/\n/g, '\n> ').replace(/^/, '> ') + '\n\n';
    autoGrow();
    ta.focus();
    ta.setSelectionRange(ta.value.length, ta.value.length);
    toast('已引用到输入框');
  }

  function regenerate(item) {
    if (S.streaming) { toast('正在回答中，先停止再试'); return; }
    if (!S.lastUserText) { toast('找不到上一条提问'); return; }
    if (item) {
      item.wrap.remove();
      S.lastAssistant = null;
    }
    sendText(S.lastUserText, { skipUser: true });
  }

  function showTyping() {
    if (S.typingEl) return;
    hideEmpty();
    const wrap = document.createElement('div');
    wrap.className = 'msg assistant';
    wrap.innerHTML = '<div class="msg-avatar"></div><div class="msg-main"><div class="typing"><i></i><i></i><i></i></div></div>';
    threadEl().appendChild(wrap);
    S.typingEl = wrap;
    scrollBottom(true);
  }

  function removeTyping() {
    if (S.typingEl) { S.typingEl.remove(); S.typingEl = null; }
  }

  /* ---------------- 长步骤折叠：工具链 / 连续思考 / 生成文件 ---------------- */
  const CHAIN_FOLD = 3;
  const FILE_FOLD = 2;

  function resetRunGroups() {
    S.chain = null;
    S.runReason = null;
    S.fileGroup = null;
    S.reasonIds = {};
    S.reasonSegments = 0;
    S.runHost = null;
    S.segments = [];
  }

  function foldHeadHtml() {
    return '<button type="button" class="fold-head" hidden>' +
      '<span class="fold-dot"></span>' +
      '<span class="fold-label"></span>' +
      '<span class="fold-sub"></span>' +
      '<span class="fold-chev">›</span>' +
      '</button>';
  }

  function createToolChain() {
    const host = (S.runHost && S.runHost.wrap.isConnected) ? S.runHost : assistantHost();
    const wrap = document.createElement('div');
    wrap.className = 'fold-group tool-chain';
    wrap.innerHTML = foldHeadHtml() + '<div class="fold-body"></div>';
    host.main.insertBefore(wrap, host.actions);
    const chain = {
      wrap: wrap,
      body: wrap.querySelector('.fold-body'),
      head: wrap.querySelector('.fold-head'),
      dot: wrap.querySelector('.fold-dot'),
      label: wrap.querySelector('.fold-label'),
      sub: wrap.querySelector('.fold-sub'),
      count: 0,
      running: 0,
      ms: 0,
      failed: false,
      collapsed: false,
      manual: false,
      current: '',
    };
    chain.head.addEventListener('click', function () {
      chain.collapsed = !chain.collapsed;
      chain.manual = true;
      updateChain(chain);
    });
    S.chain = chain;
    return chain;
  }

  function updateChain(chain) {
    if (!chain) return;
    chain.head.hidden = chain.count < 2;
    chain.label.textContent = TF('{n} 个工具调用', { n: chain.count });
    if (chain.running) {
      chain.sub.textContent = TF('正在执行 {name}', { name: chain.current || '' });
    } else if (chain.ms) {
      chain.sub.textContent = chain.ms >= 1000 ? (chain.ms / 1000).toFixed(1) + 's' : chain.ms + 'ms';
    } else {
      chain.sub.textContent = '';
    }
    chain.dot.className = 'fold-dot ' + (chain.failed ? 'fail' : (chain.running ? 'running' : 'ok'));
    if (!chain.manual && chain.count >= CHAIN_FOLD) chain.collapsed = true;
    const folded = chain.collapsed && chain.count >= 2;
    chain.wrap.classList.toggle('collapsed', folded);
    chain.head.setAttribute('aria-expanded', folded ? 'false' : 'true');
  }

  function createFileGroup() {
    const host = (S.runHost && S.runHost.wrap.isConnected) ? S.runHost : assistantHost();
    const wrap = document.createElement('div');
    wrap.className = 'fold-group file-group';
    wrap.innerHTML = foldHeadHtml() + '<div class="fold-body"></div>';
    host.main.insertBefore(wrap, host.actions);
    const group = {
      wrap: wrap,
      body: wrap.querySelector('.fold-body'),
      head: wrap.querySelector('.fold-head'),
      label: wrap.querySelector('.fold-label'),
      count: 0,
      collapsed: false,
      manual: false,
    };
    group.head.addEventListener('click', function () {
      group.collapsed = !group.collapsed;
      group.manual = true;
      updateFileGroup(group);
    });
    S.fileGroup = group;
    return group;
  }

  function updateFileGroup(group) {
    if (!group) return;
    group.head.hidden = group.count < 2;
    group.label.textContent = TF('生成 {n} 个文件', { n: group.count });
    if (!group.manual && group.count >= FILE_FOLD) group.collapsed = true;
    const folded = group.collapsed && group.count >= 2;
    group.wrap.classList.toggle('collapsed', folded);
    group.head.setAttribute('aria-expanded', folded ? 'false' : 'true');
  }

  // 一轮对话里的思考统一收进一个折叠块，避免多轮之间堆出好几行「思考过程」
  function reasoningBlock(id) {
    if (S.runReason && S.runReason.isConnected) return S.runReason;
    const item = ensureAssistant(id);
    const el = item.reason;
    if (!el) return null;
    el.hidden = false;
    const sum = el.querySelector('summary');
    if (sum && !sum.querySelector('.reason-more')) {
      const more = document.createElement('span');
      more.className = 'reason-more';
      more.hidden = true;
      sum.appendChild(more);
    }
    S.runReason = el;
    return el;
  }

  // 一轮任务完成后：思考、工具链、中间说明与生成文件收进同一个气泡里的折叠块，
  // 只保留模型最后给用户的那段输出在外面。
  function collapseRunProcess() {
    const host = S.runHost;
    if (!host || !host.wrap.isConnected) return;
    // 出错时不折叠，避免把错误信息藏起来
    if (host.main.querySelector('.error-note')) return;
    let finalItem = null;
    for (let i = S.segments.length - 1; i >= 0; i--) {
      if ((S.segments[i].raw || '').trim()) { finalItem = S.segments[i]; break; }
    }
    if (!finalItem) return;
    const finalMd = finalItem.md;
    const hasText = function (el) { return (el.textContent || '').trim().length > 0; };
    const others = Array.prototype.slice.call(host.main.children).filter(function (c) {
      if (c === finalMd || c === host.actions) return false;
      if (c === host.reason) return !c.hidden && hasText(c);
      if (c.classList.contains('md')) return hasText(c);
      return true;
    });
    if (!others.length) return;
    const block = document.createElement('div');
    block.className = 'run-process collapsed';
    block.innerHTML =
      '<button type="button" class="fold-head process-head" aria-expanded="false">' +
      '<span class="fold-label"></span>' +
      '<span class="fold-sub"></span>' +
      '<span class="fold-chev">›</span>' +
      '</button>' +
      '<div class="process-body"></div>';
    const body = block.querySelector('.process-body');
    let tools = 0;
    others.forEach(function (child) {
      tools += child.querySelectorAll('.tool').length;
      if (child.classList.contains('md')) child.classList.add('process-md');
      body.appendChild(child);
    });
    host.main.insertBefore(block, host.main.firstChild);
    // 过程块内部不再二次折叠：工具链与文件组直接展开，组头隐藏
    Array.prototype.slice.call(body.querySelectorAll('.fold-group')).forEach(function (g) {
      g.classList.remove('collapsed');
      const gh = g.querySelector('.fold-head');
      if (gh) gh.setAttribute('aria-expanded', 'true');
    });
    block.querySelector('.fold-label').textContent = T('执行过程');
    const bits = [];
    if (tools) bits.push(TF('{n} 个工具', { n: tools }));
    if (S.runDuration >= 0.1) bits.push(S.runDuration.toFixed(1) + 's');
    block.querySelector('.fold-sub').textContent = bits.join(' · ');
    const head = block.querySelector('.process-head');
    head.addEventListener('click', function () {
      const folded = block.classList.toggle('collapsed');
      head.setAttribute('aria-expanded', folded ? 'false' : 'true');
      // 展开过程时，思考与步骤一起展开
      Array.prototype.slice.call(body.querySelectorAll('details.msg-reasoning')).forEach(function (d) {
        d.open = !folded;
      });
    });
    host.finalRaw = finalItem.raw;
    S.current = finalItem;
    S.lastAssistant = finalItem;
  }

  function nearBottom(box) {
    return box.scrollHeight - box.scrollTop - box.clientHeight <= BOTTOM_GAP;
  }

  // force=true 用于用户主动发消息、切换会话等场景；普通流式更新只在用户停留在底部时跟随
  function scrollBottom(force) {
    const box = $('#messages');
    if (!box) return;
    if (force) followBottom = true;
    else if (!followBottom) return;
    box.scrollTop = box.scrollHeight;
  }

  function scrollBottomSoon() {
    if (scrollQueued || !followBottom) return;
    scrollQueued = true;
    requestAnimationFrame(function () {
      scrollQueued = false;
      if (followBottom) scrollBottom();
    });
  }

  function toolLabel(name, args) {
    if (name === 'subagent') {
      const tasks = args && Array.isArray(args.tasks) ? args.tasks : null;
      if (tasks && tasks.length) return T('并行子代理') + ' ×' + tasks.length;
      const kind = (args && args.agent) || 'explore';
      if (kind === 'plan') return T('制定计划');
      if (kind === 'query') return T('联网查询');
      if (kind === 'review') return T('独立审查');
      if (kind === 'build') return T('构建子代理');
      if (kind === 'general') return T('通用子代理');
      return T('只读调研');
    }
    return T(TOOL_LABELS[name] || name || '工具');
  }

  function addToolStart(evt) {
    removeTyping();
    const chain = (S.chain && S.chain.wrap.isConnected) ? S.chain : createToolChain();
    S.runSteps += 1;
    const card = document.createElement('div');
    card.className = 'tool';
    card.dataset.id = evt.id || '';
    const argText = summarizeArgs(evt.args);
    const label = toolLabel(evt.name, evt.args);
    card.innerHTML =
      '<div class="tool-head">' +
      '<span class="tool-dot running"></span>' +
      '<span class="tool-name">' + esc(label) + '</span>' +
      (argText ? '<span class="tool-arg" style="color:var(--text-3);font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:110px;">' + esc(argText) + '</span>' : '') +
      '<span class="tool-ms"></span><span class="tool-chev">›</span></div>' +
      '<div class="tool-body"><pre class="tool-args">' + esc(JSON.stringify(evt.args || {}, null, 2)) + '</pre>' +
      '<div class="tool-summary"></div></div>';
    const head = card.querySelector('.tool-head');
    head.addEventListener('click', function () { card.classList.toggle('open'); });
    card._chain = chain;
    chain.body.appendChild(card);
    chain.count += 1;
    chain.running += 1;
    chain.current = label;
    S.meta['tool_' + evt.id] = card;
    updateChain(chain);
    scrollBottom();
  }

  function addToolEnd(evt) {
    const card = S.meta['tool_' + evt.id];
    if (card) {
      const dot = card.querySelector('.tool-dot');
      dot.className = 'tool-dot ' + (evt.ok ? 'ok' : 'fail');
      card.querySelector('.tool-ms').textContent = (evt.ms || 0) + 'ms';
      card.querySelector('.tool-summary').textContent = evt.summary || '';
      if (!evt.ok) card.classList.add('open');
      const chain = card._chain;
      if (chain) {
        chain.running = Math.max(0, chain.running - 1);
        chain.ms += Number(evt.ms) || 0;
        if (!evt.ok) {
          chain.failed = true;
          // 失败时展开，避免错误被折叠隐藏
          chain.collapsed = false;
          chain.manual = true;
        }
        updateChain(chain);
      }
    }
    if (evt.ok && FILE_TOOLS[evt.name]) scheduleTreeRefresh();
    scrollBottom();
  }

  function summarizeArgs(args) {
    if (!args) return '';
    const keys = Object.keys(args);
    for (let i = 0; i < keys.length; i++) {
      const v = args[keys[i]];
      if (typeof v === 'string' && v) return v.length > 28 ? v.slice(0, 28) + '…' : v;
    }
    return '';
  }

  function addFiles(items) {
    if (!items || !items.length) return;
    S.chain = null;
    const group = (S.fileGroup && S.fileGroup.wrap.isConnected) ? S.fileGroup : createFileGroup();
    items.forEach(function (f) {
      const card = document.createElement('div');
      card.className = 'file-card';
      const ext = (f.name || f.path || '').split('.').pop().slice(0, 4);
      card.innerHTML =
        '<div class="file-icon">' + esc(ext) + '</div>' +
        '<div class="file-meta"><div class="file-name">' + esc(f.name || T('文件')) + '</div>' +
        '<div class="file-path">' + esc(f.path || '') + '</div></div>' +
        '<button class="open-file">' + esc(T('打开')) + '</button><button class="show-file">' + esc(T('位置')) + '</button>';
      card.querySelector('.open-file').addEventListener('click', function () {
        previewFile(f.path);
      });
      card.querySelector('.show-file').addEventListener('click', function () {
        call('reveal_path', f.path);
      });
      group.body.appendChild(card);
    });
    group.count += items.length;
    updateFileGroup(group);
    scrollBottom();
  }

  function deltaTag(added, removed) {
    let html = '';
    if (added) html += '<i class="add">+' + added + '</i>';
    if (removed) html += '<i class="del">−' + removed + '</i>';
    return html || '<i class="none">无变化</i>';
  }

  // 一轮结束：总量单独一行，文件沿用原来的文件卡片外观，只取改动最大的 3 个
  function addChanges(evt) {
    const items = evt.items || [];
    if (!items.length) return;
    // 收尾事件晚于最终回答，直接放到对话流末尾，保证一眼能看到
    hideEmpty();
    const block = document.createElement('div');
    block.className = 'changes-block';
    const total = evt.total || items.length;
    const summary = document.createElement('div');
    summary.className = 'changes-total';
    summary.innerHTML =
      '<div class="changes-total-main">' + esc(TF('本轮改动 {n} 个文件', { n: total })) + '</div>' +
      '<div class="changes-total-sum">' + deltaTag(evt.added, evt.removed) + '</div>';
    block.appendChild(summary);
    items.forEach(function (f) {
      const card = document.createElement('div');
      card.className = 'file-card change-file';
      card.title = f.path || '';
      const ext = (f.name || f.path || '').split('.').pop().slice(0, 4);
      card.innerHTML =
        '<div class="file-icon">' + esc(ext) + '</div>' +
        '<div class="file-meta"><div class="file-name">' + esc(f.name || '文件') + '</div>' +
        '<div class="file-path">' + esc(f.path || '') + '</div></div>';
      card.addEventListener('click', function () { previewFile(f.path); });
      block.appendChild(card);
    });
    const host = evt.run_id ? S.runHosts[evt.run_id] : null;
    if (host && host.wrap && host.wrap.isConnected) {
      // 紧接本轮回答之后，避免晚到的改动块跑到下一轮消息下面
      host.wrap.insertAdjacentElement('afterend', block);
      call('log_js', 'UI-DIAG: changes run=' + evt.run_id +
        ' total=' + total + ' 插入本轮之后');
    } else {
      threadEl().appendChild(block);
      call('log_js', 'UI-DIAG: changes run=' + (evt.run_id || '-') +
        ' total=' + total + ' 插入末尾');
    }
    scrollBottom();
  }

  function renderTodo(items) {
    const panel = $('#todoPanel');
    if (!items || !items.length) { panel.hidden = true; return; }
    panel.hidden = false;
    panel.innerHTML = items.map(function (it) {
      const status = it.status || 'pending';
      return '<div class="todo-item ' + status + '"><span class="tick"></span><span class="todo-text">' +
        esc(it.text) + '</span></div>';
    }).join('');
  }

  function addError(evt) {
    removeTyping();
    S.chain = null;
    S.fileGroup = null;
    const item = (S.runHost && S.runHost.wrap.isConnected) ? S.runHost : ensureAssistant();
    const note = document.createElement('div');
    note.className = 'error-note';
    note.textContent = T(evt.message || '出错了');
    if (evt.hint) {
      const span = document.createElement('span');
      span.textContent = T(evt.hint);
      note.appendChild(span);
    }
    if (evt.detail && S.settings.show_api_errors !== false) {
      const detail = document.createElement('details');
      detail.className = 'error-detail';
      const summary = document.createElement('summary');
      summary.textContent = evt.status ? 'HTTP ' + evt.status : 'API';
      const pre = document.createElement('pre');
      pre.textContent = String(evt.detail);
      detail.appendChild(summary);
      detail.appendChild(pre);
      note.appendChild(detail);
    }
    item.main.insertBefore(note, item.actions || null);
    toast(evt.message || '出错了');
    scrollBottom();
  }

  /* ---------------- 事件入口 ---------------- */
  function onEvent(evt) {
    if (!evt || !evt.type) return;
    const scoped = ['assistant_delta', 'reasoning_delta', 'assistant_done', 'tool_start',
      'tool_end', 'todo', 'files', 'changes', 'error', 'run_end'];
    if (evt.session_id && scoped.indexOf(evt.type) >= 0 &&
        S.sessionId && String(evt.session_id) !== String(S.sessionId)) {
      return;
    }
    // 同一会话里上一轮的流式事件不能写进新一轮；changes 例外，它要插回本轮气泡下方。
    const runScoped = ['assistant_delta', 'reasoning_delta', 'assistant_done',
      'tool_start', 'tool_end', 'files', 'error', 'run_end'];
    if (evt.run_id && S.runId && String(evt.run_id) !== String(S.runId) &&
        runScoped.indexOf(evt.type) >= 0) {
      return;
    }
    switch (evt.type) {
      case 'schedule_start':
        toast(TF('定时任务开始：{title}', { title: evt.title || '' }));
        switchView('chat');
        if (evt.session_id) openSession(evt.session_id);
        loadSideSessions();
        break;
      case 'schedule_done':
        toast(TF('定时任务完成：{title}', { title: evt.title || '' }));
        loadSideSessions();
        if (evt.session_id && String(evt.session_id) === String(S.sessionId)) {
          openSession(evt.session_id);
        }
        break;
      case 'state':
        setStatus(evt.status);
        if (!evt.session_id || !S.sessionId || String(evt.session_id) === String(S.sessionId)) {
          if (evt.status === 'thinking') setActivity('思考', 'think');
          else if (evt.status === 'working') setActivity('执行', 'cmd');
          else if (evt.status === 'error') setActivity('出错', 'error');
          else if (evt.status === 'idle' && !S.streaming) setActivity('空闲', 'idle');
        }
        break;
      case 'assistant_delta': {
        removeTyping();
        setActivity('输出', 'out');
        S.chain = null;
        S.fileGroup = null;
        const item = ensureAssistant(evt.id);
        const piece = evt.text || '';
        item.raw += piece;
        if (piece) scheduleMdRender(item);
        scrollBottomSoon();
        break;
      }
      case 'reasoning_delta': {
        removeTyping();
        setActivity('思考', 'think');
        S.chain = null;
        S.fileGroup = null;
        const piece = evt.text || '';
        if (piece && !S.reasonIds[evt.id]) {
          S.reasonIds[evt.id] = true;
          S.reasonSegments += 1;
        }
        const reason = reasoningBlock(evt.id);
        if (reason) {
          reason.hidden = false;
          const textEl = reason.querySelector('.reasoning-text');
          if (piece && textEl) textEl.appendChild(document.createTextNode(piece));
          const more = reason.querySelector('.reason-more');
          if (more) {
            more.hidden = S.reasonSegments <= 1;
            more.textContent = '+' + (S.reasonSegments - 1);
          }
        }
        scrollBottomSoon();
        break;
      }
      case 'assistant_done': {
        removeTyping();
        S.chain = null;
        S.fileGroup = null;
        const item = ensureAssistant(evt.id);
        if (item.mdTimer) { clearTimeout(item.mdTimer); item.mdTimer = null; }
        item.raw = evt.text || item.raw;
        item.md.innerHTML = renderMarkdown(item.raw);
        applyRunUsage(evt.usage, item);
        S.current = item;
        S.lastAssistant = item;
        S.runRounds += 1;
        scrollBottom();
        break;
      }
      case 'tool_start':
        setToolActivity(evt);
        addToolStart(evt);
        vdToolStart(evt);
        break;
      case 'tool_end':
        addToolEnd(evt);
        vdToolEnd(evt);
        break;
      case 'sandbox_action':
      case 'computer_action':
        vdShowPointer(evt);
        break;
      case 'sandbox_state':
        renderVdStatus(evt);
        break;
      case 'confirm_request':
        openConfirm(evt);
        break;
      case 'ask_request':
        openAsk(evt);
        break;
      case 'notify':
        toast((evt.title ? evt.title + '：' : '') + (evt.message || ''));
        break;
      case 'game_state':
        refreshGameStatus();
        if (evt.state === 'playing') {
          toast(TF('检测到游戏：{name}', { name: evt.game || '' }));
        } else if (evt.state === 'idle') {
          toast(T('游戏结束，已恢复系统设置'));
        } else if (evt.state === 'optimized') {
          toast(T('已开启游戏优化'));
        } else if (evt.state === 'boost_closed') {
          toast(TF('已关闭：{names}', { names: (evt.closed || []).join('、') }));
        }
        break;
      case 'activity':
        if (evt.text) setActivity(String(evt.text), 'plugin');
        break;
      case 'plugins_changed':
        if (evt.plugin) closePluginWindowsFor(evt.plugin);
        loadPlugins();
        break;
      case 'todo':
        renderTodo(evt.items);
        break;
      case 'voice_state':
        handleVoiceState(evt);
        break;
      case 'voice_partial':
        if (evt.target !== 'quick') handleVoicePartial(evt.text);
        break;
      case 'voice_level':
        applyVoiceLevel(evt.level, evt.bands);
        break;
      case 'voice_result':
        if (evt.target !== 'quick') insertVoiceText(evt.text || '');
        break;
      case 'quick_send':
        (function () {
          var text = evt.text || '';
          var incoming = evt.attachments || [];
          if (!text && !incoming.length) return;
          switchView('chat');
          var el = $('#input');
          if (el) { el.value = text; autoGrow(); }
          incoming.forEach(function (a) {
            var data = a.data || a.base64 || '';
            if (!data) return;
            S.attachments.push({
              type: 'image',
              base64: data.replace(/^data:[^,]*,/, ''),
              data_url: data.indexOf('data:') === 0
                ? data : ('data:image/png;base64,' + data),
            });
          });
          sendText(text);
        })();
        break;
      case 'files':
        addFiles(evt.items);
        if ((evt.items || []).length) {
          ensureRightPanel();
          if (S.rpMode === 'tree') loadTree();
        }
        break;
      case 'changes':
        addChanges(evt);
        break;
      case 'term_data':
      case 'term_exit':
        handleTermEvent(evt);
        break;
      case 'attach_image':
        if (evt.data_url || evt.base64) {
          S.attachments.push({
            type: 'image',
            base64: evt.base64 || '',
            data_url: evt.data_url || ('data:image/png;base64,' + evt.base64),
          });
          renderAttachments();
          toast('已添加截图，可以补充问题后发送');
          $('#input').focus();
        }
        break;
      case 'new_chat':
        newChat();
        break;
      case 'open_settings':
        switchView('settings');
        break;
      case 'error':
        addError(evt);
        break;
      case 'run_end':
        finishRun();
        break;
      case 'settings_changed':
        if (evt.settings) applyState({ settings: evt.settings, theme: evt.settings.theme, mode: evt.settings.mode, language: evt.language });
        break;
      case 'context':
        if (evt.session_id && S.sessionId && String(evt.session_id) !== String(S.sessionId)) break;
        if (evt.action === 'compressing') {
          S.compressing = true;
          updateStatusBar();
          setCompressStatus(T('正在压缩上下文…'), '');
          toast('正在压缩上下文…');
        } else if (evt.action === 'compressed') {
          S.compressing = false;
          if (evt.used !== undefined) {
            applyContextStats({ used: evt.used, limit: evt.limit, percent: evt.percent,
                                summarized: evt.summarized });
          } else {
            refreshContextStats();
          }
          if (evt.manual) {
            setCompressStatus(TF('已把 {n} 条消息压缩为摘要', { n: evt.summarized_count || 0 }), 'ok');
            toast('上下文已压缩，历史已统一为摘要');
          } else {
            toast('上下文已压缩，早期对话已生成摘要');
          }
        } else if (evt.action === 'compress_failed') {
          S.compressing = false;
          updateStatusBar();
          setCompressStatus(TF('压缩失败：{msg}', { msg: evt.message || '' }), 'fail');
          toast(TF('上下文压缩失败：{msg}', { msg: evt.message || '' }));
        } else if (evt.action === 'compress_skipped') {
          S.compressing = false;
          updateStatusBar();
          setCompressStatus(evt.message || T('当前会话还没有可压缩的内容'), '');
          toast(evt.message || '当前会话还没有可压缩的内容');
        } else if (evt.action === 'trimmed') {
          toast('上下文已达上限，较早消息已省略');
          refreshContextStats();
        } else if (evt.action === 'usage') {
          applyContextStats(evt);
        }
        break;
      case 'update_available':
        showUpdate(evt.info || {});
        break;
      case 'update_progress':
        updateUpdateProgress(evt);
        break;
      case 'update_failed':
        updateUpdateFailed(evt.message || '');
        break;
      case 'update_simulated':
        showUpdateSimulated(evt);
        break;
      case 'history_cleared':
        newChat();
        loadSideSessions();
        toast('已清空对话历史');
        break;
      case 'settings_reset':
        if (evt.state) applyState(evt.state);
        toast('已恢复默认设置');
        break;
      default:
        break;
    }
  }

  const auditRing = [];
  const auditDeltaCounts = {};
  const auditOriginalEvent = onEvent;
  function auditSummary(event) {
    const item = { ts: Date.now(), type: event.type || '' };
    const keys = ['run_id','session_id','status','action','name','id','ok','ms',
      'before','after','used','limit','percent','threshold','scope','code','manual'];
    keys.forEach(function (key) {
      if (event[key] !== undefined) item[key] = event[key];
    });
    return item;
  }
  window.Nexus = {
    onEvent: function (event) {
      try {
        if (event.type === 'assistant_delta' || event.type === 'reasoning_delta') {
          const rid = event.run_id || '-';
          auditDeltaCounts[rid] = (auditDeltaCounts[rid] || 0) + 1;
        } else {
          auditRing.push(auditSummary(event));
          if (auditRing.length > 240) auditRing.shift();
        }
      } catch (_) { /* 证据采集不得影响对话 */ }
      return auditOriginalEvent.apply(this, arguments);
    },
    focusInput: function () {
      switchView('chat');
      setTimeout(function () { $('#input').focus(); }, 30);
    },
  };
  window.NexusAudit = {
    snapshot: function () {
      const video = $('#vdVideo');
      const rect = video ? video.getBoundingClientRect() : null;
      return {
        ring: auditRing.slice(-80), delta_counts: Object.assign({}, auditDeltaCounts),
        session_id: S.sessionId, run_id: S.runId, streaming: S.streaming,
        compressing: S.compressing, view: S.view, right_tab: S.rpActive,
        viewport: { width: innerWidth, height: innerHeight, dpr: devicePixelRatio },
        right_open: S.rightOpen,
        video: video ? {
          rect: rect ? { w: Math.round(rect.width), h: Math.round(rect.height) } : null,
          videoWidth: video.videoWidth, videoHeight: video.videoHeight,
          readyState: video.readyState, networkState: video.networkState,
          paused: video.paused, currentTime: video.currentTime,
          error: video.error ? { code: video.error.code, message: video.error.message } : null,
          display: { w: S.vd.displayWidth, h: S.vd.displayHeight },
        } : null,
      };
    },
  };

  function setStatus(status) {
    S.status = status || 'idle';
    const dot = $('#modeAvatar .avatar-status');
    if (dot) dot.className = 'avatar-status ' + (S.status === 'idle' ? '' : S.status);
  }

  function finishRun() {
    S.streaming = false;
    S.runDuration = S.runStart ? (Date.now() - S.runStart) / 1000 : 0;
    if (S.chain) {
      S.chain.running = 0;
      updateChain(S.chain);
    }
    collapseRunProcess();
    scrollBottom();
    resetRunGroups();
    removeTyping();
    setStatus('idle');
    setActivity('空闲', 'idle');
    $('#stopBtn').hidden = true;
    $('#sendBtn').disabled = false;
    S.rpManualClosed = false;
    call('log_js', 'UI-DIAG: run_end run=' + (S.runId || '-') +
      ' session=' + (S.sessionId || '-') +
      ' dom=' + threadEl().querySelectorAll('.msg').length);
    loadSideSessions();
    updateStatusBar();
    refreshContextStats();
    scheduleTreeRefresh();
    if (S.view === 'settings') refreshPerfStats(true);
  }

  /* ---------------- 发送 ---------------- */
  async function sendText(text, opts) {
    opts = opts || {};
    if (S.streaming) return;
    text = (text || '').trim();
    if (!text && !S.attachments.length) return;
    let imageCount = 0;
    const attachments = S.attachments.slice().filter(function (a) {
      if (!a || a.type !== 'image') return true;
      imageCount += 1;
      return imageCount <= 4;
    });
    if (imageCount > 4) toast(T('图片最多发送 4 张，已忽略其余图片'));
    const activeSkill = S.activeSkill ? { id: S.activeSkill.id, name: S.activeSkill.name } : null;
    if (!opts.skipUser) addUser(text, attachments, activeSkill);
    $('#input').value = '';
    autoGrow();
    closeTrigger();
    S.attachments = [];
    renderAttachments();
    S.lastUserText = text;
    S.streaming = true;
    S.runStart = Date.now();
    S.runRounds = 0;
    S.runSteps = 0;
    S.runDuration = 0;
    S.runHost = null;
    S.runId = 'run-' + Date.now().toString(36) + '-' +
      Math.random().toString(36).slice(2, 6);
    S.segments = [];
    S.runUsage = null;
    resetRunGroups();
    S.rpManualClosed = false;
    $('#sendBtn').disabled = true;
    $('#stopBtn').hidden = false;
    showTyping();
    setActivity('思考', 'think');
    updateStatusBar();
    if (S.sessionTitle === '新对话' && text) {
      S.sessionTitle = text.slice(0, 18);
      renderTitle();
    }
    const payload = {
      session_id: S.sessionId,
      workspace: S.workspace || '',
      run_id: S.runId,
      text: text || '请看看附件',
      skill: activeSkill ? activeSkill.id : '',
      attachments: attachments.map(function (a) {
        if (a.type === 'file') return { type: 'file', name: a.name, text: a.text };
        return { type: 'image', data: a.base64 };
      }),
    };
    call('log_js', 'UI-DIAG: 发送 run=' + S.runId +
      ' session=' + (S.sessionId || '-') +
      ' text=' + String(text || '').slice(0, 30).replace(/\s+/g, ' '));
    // 技能只作用于这一条消息，发送后立即清空输入框旁的技能 chip。
    if (activeSkill) setActiveSkill(null);
    const res = await call('send', payload);
    if (!res || !res.ok) {
      if (res && res.error) toast(res.error);
      finishRun();
      return;
    }
    S.sessionId = res.session_id;
    if (S.workspace) {
      S.workspaceLocked = true;
      renderWorkspaceChip();
    }
    loadSideSessions();
  }

  /* ---------------- 截图 ---------------- */
  async function capture(mode) {
    const region = mode === 'region';
    toast(region ? '请拖动鼠标框选区域，Esc 取消…' : '正在截图…');
    const res = await call('capture_screen', region ? { mode: 'region' } : undefined);
    if (!res) return;
    if (!res.ok) {
      if (!res.cancelled) toast(res.error || '截图失败');
      return;
    }
    S.attachments.push({ type: 'image', base64: res.base64, data_url: res.data_url });
    renderAttachments();
    toast(region ? '已添加区域截图' : '已添加截图，可以补充问题后发送');
    $('#input').focus();
  }

  function renderAttachments() {
    const bar = $('#attachmentBar');
    bar.innerHTML = '';
    if (!S.attachments.length) { bar.hidden = true; return; }
    bar.hidden = false;
    S.attachments.forEach(function (a, idx) {
      const box = document.createElement('div');
      box.className = 'attachment' + (a.type === 'image' ? ' image' : '');
      if (a.type === 'image') {
        const img = document.createElement('img');
        img.src = a.data_url;
        img.addEventListener('click', function () { openLightbox(a.data_url); });
        box.appendChild(img);
      } else {
        const badge = document.createElement('span');
        badge.className = 'file-badge';
        badge.textContent = (a.name || '').split('.').pop().slice(0, 4);
        const name = document.createElement('span');
        name.className = 'att-name';
        name.textContent = a.name || '文件';
        box.appendChild(badge);
        box.appendChild(name);
      }
      const del = document.createElement('button');
      del.textContent = '×';
      del.title = '移除';
      del.addEventListener('click', function () {
        S.attachments.splice(idx, 1);
        renderAttachments();
      });
      box.appendChild(del);
      bar.appendChild(box);
    });
  }

  /* ---------------- 拖放文件 ---------------- */
  function showDrop(show) {
    const mask = $('#dropMask');
    if (mask) mask.hidden = !show;
  }

  function isTextFile(name) {
    const ext = String(name || '').split('.').pop().toLowerCase();
    return TEXT_EXT.indexOf(ext) >= 0;
  }

  function readAsText(file) {
    return new Promise(function (resolve) {
      const fr = new FileReader();
      fr.onload = function () { resolve(String(fr.result || '')); };
      fr.onerror = function () { resolve(''); };
      fr.readAsText(file);
    });
  }

  function readAsDataUrl(file) {
    return new Promise(function (resolve) {
      const fr = new FileReader();
      fr.onload = function () { resolve(String(fr.result || '')); };
      fr.onerror = function () { resolve(''); };
      fr.readAsDataURL(file);
    });
  }

  async function handleFiles(fileList) {
    const files = Array.prototype.slice.call(fileList || []);
    if (!files.length) return;
    for (let i = 0; i < files.length; i++) {
      const file = files[i];
      const name = file.name || '文件';
      if ((file.type || '').indexOf('image/') === 0) {
        const dataUrl = await readAsDataUrl(file);
        const comma = dataUrl.indexOf(',');
        S.attachments.push({
          type: 'image',
          base64: comma >= 0 ? dataUrl.slice(comma + 1) : dataUrl,
          data_url: dataUrl,
        });
      } else if (isTextFile(name)) {
        const text = await readAsText(file);
        S.attachments.push({ type: 'file', name: name, text: text });
      } else {
        toast(name + '：暂不支持该类型，可用 /file 引用路径');
        continue;
      }
    }
    renderAttachments();
    if (S.attachments.length) toast('已添加 ' + S.attachments.length + ' 个附件');
    $('#input').focus();
  }

  /* ---------------- 模型菜单 ---------------- */
  function providerCatalog() {
    return (S.settings && S.settings.provider_catalog) || [];
  }

  function providerInfo(id) {
    const list = providerCatalog();
    for (let i = 0; i < list.length; i++) {
      if (list[i].id === id) return list[i];
    }
    return null;
  }

  function providerState(id) {
    const all = (S.settings && S.settings.providers) || {};
    return all[id] || { configured: false, models: [], base_url: '', name: id, kind: 'openai' };
  }

  function providerIconPath(id) {
    const info = providerInfo(id);
    return (info && info.icon) ? ('assets/' + info.icon) : '';
  }

  function applyProviderMark(el, id) {
    if (!el) return;
    const info = providerInfo(id);
    const path = providerIconPath(id);
    el.innerHTML = '';
    if (path) {
      el.classList.add('has-icon');
      el.style.background = 'transparent';
      const img = new Image();
      img.src = path;
      img.alt = '';
      img.decoding = 'async';
      img.draggable = false;
      el.appendChild(img);
      return;
    }
    el.classList.remove('has-icon');
    el.textContent = (info && info.mark) || 'AI';
    el.style.background = (info && info.color) || '#64748b';
  }

  function modelLabel(provider, model) {
    const info = providerInfo(provider);
    const list = (info && info.models) || [];
    for (let i = 0; i < list.length; i++) {
      if (list[i].id === model) return list[i].label || model;
    }
    if (MODEL_NAMES[model]) return MODEL_NAMES[model];
    return model;
  }

  function modelPillText() {
    const st = S.settings || {};
    const pid = st.active_provider || st.provider || '';
    if (!pid) return T('未配置模型');
    const model = st.active_model || st.model || '';
    const effort = st.reasoning_effort || 'high';
    const info = providerInfo(pid);
    const state = providerState(pid);
    const provider = pid === 'custom'
      ? (state.name || '自定义')
      : ((info && (info.short || info.name)) || pid);
    const name = modelLabel(pid, model);
    const text = (name && name.toLowerCase().indexOf(String(provider).toLowerCase()) === 0)
      ? name
      : provider + ' · ' + name;
    return text + ' · ' + T(EFFORT_NAMES[effort] || '高');
  }

  function renderModelMenu() {
    const text = $('#modelPillText');
    if (text) text.textContent = modelPillText();
    const st = S.settings || {};
    const activeProvider = st.active_provider || st.provider || '';
    const pillIcon = $('#modelPillIcon');
    if (pillIcon) {
      const path = providerIconPath(activeProvider);
      if (path) {
        pillIcon.src = path;
        pillIcon.hidden = false;
      } else {
        pillIcon.hidden = true;
        pillIcon.removeAttribute('src');
      }
    }
    const menu = $('#modelMenu');
    if (!menu) return;
    const list = $('#modelMenuList');
    if (!list) return;
    const activeModel = st.active_model || st.model || '';
    const providers = st.providers || {};
    list.innerHTML = '';
    let configured = 0;
    providerCatalog().forEach(function (info) {
      const state = providers[info.id] || {};
      if (!state.configured) return;
      const models = (state.models && state.models.length ? state.models : (info.models || []).map(function (m) { return m.id; }));
      if (!models.length) return;
      configured += 1;
      const label = document.createElement('div');
      label.className = 'menu-label';
      const iconPath = providerIconPath(info.id);
      if (iconPath) {
        const icon = new Image();
        icon.src = iconPath;
        icon.alt = '';
        icon.decoding = 'async';
        icon.draggable = false;
        label.appendChild(icon);
      }
      const labelText = document.createElement('span');
      labelText.textContent = info.id === 'custom'
        ? (state.name || info.name)
        : info.name;
      label.appendChild(labelText);
      list.appendChild(label);
      models.forEach(function (model) {
        const row = document.createElement('button');
        row.className = 'menu-row';
        row.dataset.model = model;
        row.dataset.provider = info.id;
        row.dataset.selected = (info.id === activeProvider && model === activeModel) ? '1' : '0';
        const span = document.createElement('span');
        span.textContent = modelLabel(info.id, model);
        const check = document.createElement('b');
        check.className = 'menu-check';
        row.appendChild(span);
        row.appendChild(check);
        row.addEventListener('click', function () {
          setModelTarget(info.id, model);
        });
        list.appendChild(row);
      });
    });
    if (!configured) {
      const empty = document.createElement('button');
      empty.className = 'menu-row';
      empty.innerHTML = '<span>' + esc(T('还没有可用的模型，去配置')) + '</span><b class="menu-check"></b>';
      empty.addEventListener('click', function () {
        closeMenus();
        switchView('settings');
        showSettingsPage('groupModel');
      });
      list.appendChild(empty);
    }
    const effort = st.reasoning_effort || 'high';
    Array.prototype.slice.call(menu.querySelectorAll('[data-effort]')).forEach(function (row) {
      row.dataset.selected = row.dataset.effort === effort ? '1' : '0';
    });
  }

  function syncModelMenu() {
    renderModelMenu();
  }

  function openModelMenu() {
    closeMenus();
    togglePop('#modelMenu');
    renderModelMenu();
  }

  function togglePop(sel) {
    const el = $(sel);
    if (!el) return;
    const willOpen = el.hidden;
    closeMenus();
    el.hidden = !willOpen;
  }

  function closeMenus() {
    ['#modelMenu', '#plusMenu'].forEach(function (sel) {
      const el = $(sel);
      if (el) el.hidden = true;
    });
  }

  async function setModelTarget(provider, model) {
    const res = await call('model_select', { provider: provider, model: model });
    if (res && res.ok) {
      const info = providerInfo(provider);
      S.settings.active_provider = provider;
      S.settings.provider = provider;
      S.settings.active_model = model;
      S.settings.model = model;
      if (res.settings) S.settings = res.settings;
      syncModelMenu();
      toast(TF('已切换到 {provider} · {name}', {
        provider: (info && info.name) || provider,
        name: modelLabel(provider, model),
      }));
    } else {
      toast((res && res.error) || T('切换模型失败'));
    }
    closeMenus();
  }

  async function setEffort(effort) {
    const res = await call('settings_save', { reasoning_effort: effort });
    if (res && res.ok) {
      S.settings.reasoning_effort = effort;
      syncModelMenu();
      toast(TF('推理强度：{name}', { name: T(EFFORT_NAMES[effort] || effort) }));
    } else {
      toast((res && res.error) || T('切换失败'));
    }
    closeMenus();
  }

  /* ---------------- 命令与引用菜单 ---------------- */
  function triggerContext() {
    const ta = $('#input');
    const pos = ta.selectionStart || 0;
    const before = ta.value.slice(0, pos);
    const m = before.match(/(^|[\s\n])([/@])([^\s/@]*)$/);
    if (!m) return null;
    return {
      trigger: m[2],
      query: m[3] || '',
      start: pos - (m[3] || '').length - 1,
      end: pos,
    };
  }

  function openTrigger(ctx) {
    S.trigger = ctx;
    if (ctx.trigger === '/') {
      const q = ctx.query.toLowerCase();
      const skills = (S.skills || []).filter(function (s) {
        if (!s.enabled) return false;
        if (!q) return true;
        return (String(s.id) + ' ' + String(s.name) + ' ' + String(s.description) + ' ' +
          String(s.when_to_use)).toLowerCase().indexOf(q) >= 0;
      }).map(function (s) {
        return {
          kind: 'skill', skill: s, label: s.name,
          desc: s.description || s.when_to_use || '', icon: '✦',
        };
      });
      const pluginCommands = (S.pluginCommands || []).filter(function (c) {
        if (!q) return true;
        return (String(c.name) + ' ' + String(c.description || '') + ' ' +
          String(c.plugin_name || '')).toLowerCase().indexOf(q) >= 0;
      }).map(function (c) {
        return {
          kind: 'plugin_cmd', cmd: c, label: '/' + c.name,
          desc: (c.plugin_name ? c.plugin_name + ' · ' : '') + (c.description || ''),
          icon: '⇢',
        };
      });
      const commands = COMMANDS.filter(function (c) {
        return !q || c.cmd.indexOf(q) === 0 || c.label.toLowerCase().indexOf(q) >= 0;
      }).map(function (c) {
        return { kind: 'cmd', cmd: c, label: T(c.label), desc: T(c.desc), icon: c.icon };
      });
      S.triggerItems = skills.concat(pluginCommands).concat(commands);
      S.triggerIndex = 0;
      renderTrigger();
    } else {
      openReferenceMenu(ctx);
    }
  }

  async function openReferenceMenu(ctx) {
    const menu = $('#triggerMenu');
    menu.hidden = false;
    menu.innerHTML = '<div class="menu-title">正在读取文件…</div>';
    if (!S.fileCache) {
      const res = await call('list_files');
      S.fileCache = (res && res.ok) ? (res.items || []) : [];
    }
    const q = String(ctx.query || '').toLowerCase();
    const files = S.fileCache.filter(function (f) {
      const name = String(f.name || '').toLowerCase();
      const path = String(f.path || '').toLowerCase();
      return !q || name.indexOf(q) >= 0 || path.indexOf(q) >= 0;
    }).slice(0, 30);
    S.triggerItems = files.map(function (f) {
      return { kind: 'file', path: f.path, label: f.name || f.path, desc: f.path, icon: '·' };
    }).concat([{ kind: 'pick', label: '选择本地文件…', desc: '用系统对话框选择', icon: '+' }]);
    S.triggerIndex = 0;
    renderTrigger();
  }

  function renderTrigger() {
    const menu = $('#triggerMenu');
    if (!S.triggerItems.length) {
      menu.hidden = false;
      menu.innerHTML = '<div class="menu-title">没有匹配项</div>';
      return;
    }
    if (S.triggerIndex >= S.triggerItems.length) S.triggerIndex = 0;
    menu.hidden = false;
    menu.innerHTML = S.triggerItems.map(function (item, idx) {
      const desc = item.kind === 'file' ? shortenPath(item.desc) : (item.desc || '');
      return '<button class="menu-row' + (idx === S.triggerIndex ? ' active' : '') + '" data-idx="' + idx + '">' +
        '<span class="trig-icon">' + esc(item.icon || '·') + '</span>' +
        '<span>' + esc(item.label) + '</span>' +
        '<span class="menu-desc">' + esc(desc) + '</span></button>';
    }).join('');
    Array.prototype.slice.call(menu.querySelectorAll('.menu-row')).forEach(function (row) {
      row.addEventListener('mousedown', function (e) {
        e.preventDefault();
        applyTrigger(parseInt(row.dataset.idx, 10));
      });
    });
  }

  function shortenPath(path) {
    const s = String(path || '');
    const parts = s.split(/[\\/]/).filter(function (p) { return p; });
    if (parts.length > 1) return '…\\' + parts.slice(-2).join('\\');
    if (s.length <= 42) return s;
    return '…' + s.slice(-40);
  }

  function closeTrigger() {
    const menu = $('#triggerMenu');
    if (menu) menu.hidden = true;
    S.trigger = null;
    S.triggerItems = [];
    S.triggerIndex = 0;
  }

  function removeTriggerText(ctx) {
    const ta = $('#input');
    const value = ta.value;
    ta.value = value.slice(0, ctx.start) + value.slice(ctx.end);
    const pos = ctx.start;
    ta.setSelectionRange(pos, pos);
    autoGrow();
  }

  async function applyTrigger(idx) {
    const item = S.triggerItems[idx];
    const ctx = S.trigger;
    if (!item || !ctx) return;
    if (item.kind === 'cmd') {
      removeTriggerText(ctx);
      closeTrigger();
      item.cmd.run();
      return;
    }
    if (item.kind === 'skill') {
      removeTriggerText(ctx);
      closeTrigger();
      setActiveSkill(item.skill);
      toast(TF('已选择技能：{name}', { name: item.skill.name }));
      $('#input').focus();
      return;
    }
    if (item.kind === 'plugin_cmd') {
      removeTriggerText(ctx);
      closeTrigger();
      runPluginCommand(item.cmd);
      return;
    }
    if (item.kind === 'file') {
      removeTriggerText(ctx);
      const token = /\s/.test(item.path) ? '@"' + item.path + '"' : '@' + item.path;
      const ta = $('#input');
      const pos = ta.selectionStart || 0;
      ta.value = ta.value.slice(0, pos) + token + ' ' + ta.value.slice(pos);
      const next = pos + token.length + 1;
      ta.setSelectionRange(next, next);
      autoGrow();
      closeTrigger();
      ta.focus();
      return;
    }
    if (item.kind === 'pick') {
      removeTriggerText(ctx);
      closeTrigger();
      await pickFileReference();
    }
  }

  async function pickFileReference() {
    const res = await call('pick_files');
    if (!res || !res.ok) {
      if (res && res.error) toast(res.error);
      return;
    }
    const paths = res.paths || [];
    if (!paths.length) return;
    const ta = $('#input');
    const tokens = paths.map(function (p) {
      return /\s/.test(p) ? '@"' + p + '"' : '@' + p;
    }).join(' ');
    const pos = ta.selectionStart || ta.value.length;
    ta.value = ta.value.slice(0, pos) + tokens + ' ' + ta.value.slice(pos);
    const next = pos + tokens.length + 1;
    ta.setSelectionRange(next, next);
    autoGrow();
    ta.focus();
    toast('已引用 ' + paths.length + ' 个文件');
  }

  /* ---------------- 确认弹窗 ---------------- */
  function openConfirm(evt) {
    S.confirmId = evt.id;
    $('#confirmTitle').textContent = evt.title || '需要你确认';
    $('#confirmDetail').textContent = evt.detail || '';
    const cmd = $('#confirmCmd');
    if (evt.command) { cmd.hidden = false; cmd.textContent = evt.command; }
    else { cmd.hidden = true; cmd.textContent = ''; }
    $('#confirmMask').hidden = false;
  }

  function closeConfirm(allow) {
    const id = S.confirmId;
    S.confirmId = null;
    $('#confirmMask').hidden = true;
    if (id) call('confirm_reply', { id: id, allow: allow });
  }

  /* ---------------- 对话区内联提问 ---------------- */
  function openAsk(evt) {
    hideEmpty();
    const wrap = document.createElement('div');
    wrap.className = 'msg assistant';
    wrap.dataset.askId = evt.id;
    const bubble = document.createElement('div');
    bubble.className = 'bubble ask-inline';
    const q = document.createElement('div');
    q.className = 'ask-inline-q';
    q.textContent = evt.question || '需要你的回答';
    bubble.appendChild(q);
    const opts = document.createElement('div');
    opts.className = 'ask-options';
    (evt.options || []).forEach(function (text) {
      const btn = document.createElement('button');
      btn.className = 'ask-option';
      btn.textContent = text;
      btn.addEventListener('click', function () { replyAsk(wrap, evt.id, text); });
      opts.appendChild(btn);
    });
    bubble.appendChild(opts);
    if (evt.allow_text !== false) {
      const row = document.createElement('div');
      row.className = 'ask-input-row';
      const input = document.createElement('input');
      input.className = 'ask-input';
      input.placeholder = '也可以直接输入回答…';
      const submit = document.createElement('button');
      submit.className = 'ask-send';
      submit.title = '发送回答';
      submit.setAttribute('aria-label', '发送回答');
      submit.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h13M12.5 6.5L19 12l-6.5 5.5"/></svg>';
      function sendTextAnswer() {
        const val = input.value.trim();
        if (!val) return;
        replyAsk(wrap, evt.id, val);
      }
      submit.addEventListener('click', sendTextAnswer);
      input.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' && !e.isComposing) {
          e.preventDefault();
          sendTextAnswer();
        }
      });
      row.appendChild(input);
      row.appendChild(submit);
      bubble.appendChild(row);
      setTimeout(function () { input.focus(); }, 40);
    }
    const skip = document.createElement('button');
    skip.className = 'ask-skip';
    skip.textContent = '跳过';
    skip.addEventListener('click', function () { replyAsk(wrap, evt.id, null); });
    bubble.appendChild(skip);
    wrap.appendChild(bubble);
    const thread = $('#thread') || $('#messages');
    thread.appendChild(wrap);
    scrollBottom();
  }

  function replyAsk(wrap, id, answer) {
    if (wrap.dataset.answered) return;
    wrap.dataset.answered = '1';
    wrap.querySelectorAll('button, input').forEach(function (el) { el.disabled = true; });
    const tip = document.createElement('div');
    tip.className = 'ask-answered';
    tip.textContent = answer === null ? '已跳过' : '已回答：' + String(answer);
    wrap.querySelector('.bubble').appendChild(tip);
    if (answer === null) call('ask_reply', { id: id, cancelled: true });
    else call('ask_reply', { id: id, answer: String(answer) });
    scrollBottom();
  }

  /* ---------------- 右侧文件面板 ---------------- */
  function ensureRightPanel() {
    if (S.rpManualClosed) return;
    if ($('#rightPanel').hidden) openRightPanel();
  }

  async function openRightPanel() {
    if (window.innerWidth < 900) return;
    const panel = $('#rightPanel');
    if (!panel) return;
    // 小窗里优先保证对话区宽度：打开右栏时临时收起左栏
    if (window.innerWidth <= 1100) setSidebar(true, true);
    panel.hidden = false;
    // 宽度从 0 过渡到目标值，内容随宽度一起展开
    void panel.offsetWidth;
    panel.classList.add('open');
    S.rightOpen = true;
    $('#rpToggle').classList.add('active');
    updateVdStreaming();
    startTreePoller();
    // 打开右侧栏时按当前会话重新取根：有工作区显示工作区，否则显示输出目录。
    await loadTree();
    const active = activeInner(rpTabById(S.rpActive));
    if (active && active.kind === 'browser' && active.viewId) {
      setTimeout(function () {
        syncBrowserRect(active);
        syncEmbeds();
      }, 500);
    }
  }

  function closeRightPanel() {
    if (S.previewData) {
      if (S.editMode && S.mdDirty) savePreview(S.mdDraft);
      else if (S.docxDirty || S.xlsxDirty || S.pptDirty) saveOfficeEdits();
    }
    const panel = $('#rightPanel');
    if (panel) {
      panel.classList.remove('open');
      setTimeout(function () {
        if (!panel.classList.contains('open')) panel.hidden = true;
      }, 300);
    }
    S.rightOpen = false;
    updateVdStreaming();
    syncEmbeds();
    const toggle = $('#rpToggle');
    if (toggle) toggle.classList.remove('active');
    if (S.streaming) S.rpManualClosed = true;
  }

  /* ---------------- 右侧面板宽度调整 ---------------- */
  const RP_W_KEY = 'nexus.rpWidth';
  const RP_MIN_W = 320;
  const CHAT_MIN_W = 420;

  function rpWidthLimits() {
    const vw = window.innerWidth;
    if (vw <= 960) return { min: RP_MIN_W, max: Math.max(RP_MIN_W, vw - 240) };
    const side = $('#sidebar');
    const sideW = side ? Math.round(side.getBoundingClientRect().width) : 280;
    return { min: RP_MIN_W, max: Math.max(RP_MIN_W, vw - sideW - CHAT_MIN_W) };
  }

  let rpSyncTimer = null;
  function schedulePanelSync() {
    clearTimeout(rpSyncTimer);
    rpSyncTimer = setTimeout(function () {
      const inner = activeInner(rpTabById(S.rpActive));
      if (inner && inner.kind === 'browser' && inner.viewId && S.rightOpen) syncBrowserRect(inner);
      if (vdVisible()) scheduleVdLayout();
    }, 90);
  }

  function applyRpWidth(px, persist) {
    const panel = $('#rightPanel');
    if (!panel || !px) return;
    const lim = rpWidthLimits();
    const width = Math.round(Math.max(lim.min, Math.min(lim.max, px)));
    panel.style.setProperty('--rp-w', width + 'px');
    if (persist) {
      const actual = Math.round(panel.getBoundingClientRect().width) || width;
      S.rpWidth = actual;
      try { localStorage.setItem(RP_W_KEY, String(actual)); } catch (e) { /* ignore */ }
    }
    schedulePanelSync();
  }

  function resetRpWidth() {
    const panel = $('#rightPanel');
    if (panel) panel.style.removeProperty('--rp-w');
    S.rpWidth = 0;
    try { localStorage.removeItem(RP_W_KEY); } catch (e) { /* ignore */ }
    schedulePanelSync();
  }

  function initRpResizer() {
    const bar = $('#rpResizer');
    const panel = $('#rightPanel');
    if (!bar || !panel) return;
    let dragging = false;
    let startX = 0;
    let startW = 0;
    bar.addEventListener('pointerdown', function (e) {
      if (e.button) return;
      dragging = true;
      startX = e.clientX;
      startW = panel.getBoundingClientRect().width;
      bar.classList.add('dragging');
      document.body.classList.add('rp-resizing');
      try { bar.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
      e.preventDefault();
    });
    bar.addEventListener('pointermove', function (e) {
      if (!dragging) return;
      applyRpWidth(startW + (startX - e.clientX), false);
    });
    function endDrag(e) {
      if (!dragging) return;
      dragging = false;
      bar.classList.remove('dragging');
      document.body.classList.remove('rp-resizing');
      try { bar.releasePointerCapture(e.pointerId); } catch (err) { /* ignore */ }
      applyRpWidth(Math.round(panel.getBoundingClientRect().width), true);
    }
    bar.addEventListener('pointerup', endDrag);
    bar.addEventListener('pointercancel', endDrag);
    bar.addEventListener('dblclick', resetRpWidth);
    bar.addEventListener('keydown', function (e) {
      if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
      const step = e.key === 'ArrowLeft' ? 24 : -24;
      applyRpWidth(panel.getBoundingClientRect().width + step, true);
      e.preventDefault();
    });
  }

  /* ---------------- 右侧栏标签页 ---------------- */
  const RP_TAB_META = {
    editor: {
      name: '编辑器',
      ico: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M5.4 4.4 2.4 8l3 3.6M10.6 4.4 13.6 8l-3 3.6"/></svg>',
    },
    browser: {
      name: '浏览器',
      ico: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><circle cx="8" cy="8" r="5.6"/><path d="M2.4 8h11.2M8 2.4c1.5 1.6 2.2 3.4 2.2 5.6S9.5 12 8 13.6c-1.5-1.6-2.2-3.4-2.2-5.6S6.5 4 8 2.4Z"/></svg>',
    },
    terminal: {
      name: '终端',
      ico: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="2.2" y="3.2" width="11.6" height="9.6" rx="2"/><path d="m5.2 6.6 1.8 1.5-1.8 1.5M8.8 9.8h2.4"/></svg>',
    },
    sandbox: {
      name: '模型电脑',
      ico: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="2.8" width="12" height="9.2" rx="1.6"/><path d="M5.4 14h5.2M8 12v2"/><path d="m6.2 6 2.1 1.6L6.2 9.2"/></svg>',
    },
  };

  function rpTabById(id) {
    for (let i = 0; i < S.rpTabs.length; i++) {
      if (S.rpTabs[i].id === id) return S.rpTabs[i];
    }
    return null;
  }

  function initRpTabs() {
    if (!S.rpTabs.length) {
      S.rpTabs.push({
        id: 'editor', kind: 'editor', title: '编辑器',
        closable: false, view: $('#rpViewEditor'),
      });
      S.rpActive = 'editor';
    }
    renderRpTabs();
  }

  function renderRpTabs() {
    const box = $('#rpTabs');
    if (!box) return;
    box.innerHTML = '';
    S.rpTabs.forEach(function (tab) {
      const meta = RP_TAB_META[tab.kind] || RP_TAB_META.editor;
      const el = document.createElement('div');
      el.className = 'rp-tab' + (S.rpActive === tab.id ? ' active' : '');
      el.title = tab.title;
      el.innerHTML =
        '<span class="rp-tab-ico">' + meta.ico + '</span>' +
        '<span class="rp-tab-name">' + esc(tab.title) + '</span>' +
        (tab.closable ? '<span class="rp-tab-close" title="关闭标签">×</span>' : '');
      el.addEventListener('click', function (e) {
        if (e.target.classList.contains('rp-tab-close')) {
          e.stopPropagation();
          closeRpTab(tab.id);
          return;
        }
        activateRpTab(tab.id);
      });
      box.appendChild(el);
    });
  }

  function activateRpTab(id) {
    const tab = rpTabById(id);
    if (!tab) return;
    S.rpActive = id;
    S.rpTabs.forEach(function (item) {
      if (item.view) item.view.classList.toggle('active', item.id === id);
    });
    renderRpTabs();
    const inner = activeInner(tab);
    if (inner && inner.kind === 'browser' && inner.viewId) {
      syncBrowserRect(inner);
      requestAnimationFrame(function () { syncBrowserRect(inner); });
    }
    if (inner && inner.kind === 'terminal') {
      requestAnimationFrame(function () { fitTerminal(inner); });
    }
    updateVdStreaming();
    syncEmbeds();
  }

  function mountRpTab(tab, view) {
    view.classList.add('rp-view');
    tab.view = view;
    $('#rpViews').appendChild(view);
    S.rpTabs.push(tab);
    activateRpTab(tab.id);
  }

  function closeRpTab(id) {
    const idx = S.rpTabs.findIndex(function (t) { return t.id === id; });
    if (idx < 0) return;
    const tab = S.rpTabs[idx];
    if (!tab.closable) return;
    if (tab.inner) tab.inner.slice().forEach(releaseInner);
    if (tab.view) tab.view.remove();
    if (tab.kind === 'sandbox') {
      stopVdStreaming();
      // 保留标签对象与时间线，下次从 + 菜单重新打开。
      S.vd.detachedTab = tab;
    }
    S.rpTabs.splice(idx, 1);
    if (S.rpActive === id) {
      const next = S.rpTabs[Math.min(idx, S.rpTabs.length - 1)];
      if (next) activateRpTab(next.id);
      else { S.rpActive = ''; renderRpTabs(); }
    } else {
      renderRpTabs();
    }
    syncEmbeds();
  }

  function toggleRpMenu(show) {
    const menu = $('#rpTabMenu');
    if (menu) menu.hidden = !show;
    refreshEmbedSuppress();
  }

  function prettyHost(url) {
    try {
      const u = new URL(url);
      return u.host || url;
    } catch (e) {
      return url;
    }
  }

  // 把面板里的占位区域换算成物理像素，供原生子窗口定位
  function rpHostRect(el) {
    const r = el.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    return {
      x: Math.round(r.left * dpr),
      y: Math.round(r.top * dpr),
      w: Math.max(120, Math.round(r.width * dpr)),
      h: Math.max(80, Math.round(r.height * dpr)),
    };
  }

  function showEmbed(tab, visible) {
    if (tab && tab.kind === 'browser' && tab.viewId) {
      call('browser_embed_show', { id: tab.viewId, show: !!visible });
    }
  }

  function eachBrowserTab(fn) {
    S.rpTabs.forEach(function (ws) {
      if (ws.kind !== 'browser' || !ws.inner) return;
      ws.inner.forEach(function (inner) {
        if (inner.kind === 'browser') fn(inner, ws);
      });
    });
  }

  function activeInner(ws) {
    if (!ws || !ws.inner) return null;
    for (let i = 0; i < ws.inner.length; i++) {
      if (ws.inner[i].id === ws.innerActive) return ws.inner[i];
    }
    return null;
  }

  function rpTabByKind(kind) {
    for (let i = 0; i < S.rpTabs.length; i++) {
      if (S.rpTabs[i].kind === kind) return S.rpTabs[i];
    }
    return null;
  }

  // 原生子窗口永远浮在网页之上：只有「面板打开 + 当前工作区是浏览器 + 当前内标签」才显示
  function syncEmbeds() {
    const ws = rpTabById(S.rpActive);
    eachBrowserTab(function (inner, owner) {
      const visible = !S.embedSuppress && S.rightOpen && !!ws &&
        owner.id === ws.id && inner.id === ws.innerActive;
      showEmbed(inner, visible);
    });
    if (vdVisible() && !vdOverlayOpen()) syncVdViewRect();
    else vdSetViewVisible(false);
  }

  function anyMenuOpen() {
    if ($('#rpTabMenu') && !$('#rpTabMenu').hidden) return true;
    return S.rpTabs.some(function (ws) {
      return ws.shellMenu && !ws.shellMenu.hidden;
    });
  }

  function refreshEmbedSuppress() {
    S.embedSuppress = anyMenuOpen();
    syncEmbeds();
  }

  function syncBrowserRect(tab) {
    if (!tab || !tab.viewId || !tab.host) return;
    if (!tab.host.offsetParent) return; // 所在面板不可见时不要用 0 尺寸去挪窗口
    const rect = rpHostRect(tab.host);
    call('browser_embed_rect', { id: tab.viewId, x: rect.x, y: rect.y, w: rect.w, h: rect.h });
  }

  /* ---------------- 浏览器工作区（自带标签页） ---------------- */
  const RP_PLUS_SVG = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M8 3.4v9.2M3.4 8h9.2"/></svg>';
  const BROWSER_ICO_SMALL = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><circle cx="8" cy="8" r="5.4"/><path d="M2.6 8h10.8M8 2.6c1.4 1.5 2.1 3.3 2.1 5.4S9.4 11.9 8 13.4c-1.4-1.5-2.1-3.3-2.1-5.4S6.6 4.1 8 2.6Z"/></svg>';
  const NAV_BACK_SVG = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M9.8 3.6 5.4 8l4.4 4.4"/></svg>';
  const NAV_FWD_SVG = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M6.2 3.6 10.6 8l-4.4 4.4"/></svg>';
  const NAV_RELOAD_SVG = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M12.9 8A4.9 4.9 0 1 1 11.4 4.5M12.9 2.6v3h-3"/></svg>';
  const BROWSER_ART_SVG =
    '<svg class="rp-browser-art" viewBox="0 0 64 64" fill="none" aria-hidden="true">' +
      '<circle cx="31" cy="33" r="17" stroke="currentColor" stroke-width="1.4" opacity=".62"/>' +
      '<ellipse cx="31" cy="33" rx="7.5" ry="17" stroke="currentColor" stroke-width="1.2" opacity=".42"/>' +
      '<path d="M14 33h34M17.5 23.5h27M17.5 42.5h27" stroke="currentColor" stroke-width="1.1" opacity=".34" stroke-linecap="round"/>' +
      '<circle cx="47" cy="20" r="3.4" fill="var(--accent)"/>' +
    '</svg>';

  function mountBrowserWorkspace() {
    const ws = { id: 'browser', kind: 'browser', title: '浏览器', closable: true,
                 inner: [], innerActive: '' };
    const view = document.createElement('section');
    view.dataset.kind = 'browser';
    view.className = 'rp-work';
    view.innerHTML =
      '<div class="rp-subbar">' +
        '<div class="rp-subtabs"></div>' +
        '<button class="rp-subadd" title="新建标签页">' + RP_PLUS_SVG + '</button>' +
      '</div>' +
      '<div class="rp-panes"></div>';
    ws.subtabs = view.querySelector('.rp-subtabs');
    ws.panes = view.querySelector('.rp-panes');
    view.querySelector('.rp-subadd').addEventListener('click', function () { addBrowserTab(ws); });
    mountRpTab(ws, view);
    addBrowserTab(ws);
    return ws;
  }

  function addBrowserTab(ws) {
    const tab = { id: 'b' + (S.rpSeq += 1), kind: 'browser', title: '新标签页',
                  url: '', viewId: '', host: null, ro: null, timer: null };
    const pane = document.createElement('div');
    pane.className = 'rp-pane rp-browser';
    pane.innerHTML =
      '<div class="rp-browser-bar">' +
        '<button class="rp-nav" data-act="back" title="后退">' + NAV_BACK_SVG + '</button>' +
        '<button class="rp-nav" data-act="forward" title="前进">' + NAV_FWD_SVG + '</button>' +
        '<button class="rp-nav" data-act="reload" title="刷新">' + NAV_RELOAD_SVG + '</button>' +
        '<input class="rp-browser-url" type="text" spellcheck="false" ' +
          'placeholder="输入网址、localhost 或本地 HTML 路径">' +
        '<button class="rp-browser-go">打开</button>' +
      '</div>' +
      '<div class="rp-browser-stage">' +
        '<div class="rp-browser-host"></div>' +
        '<div class="rp-browser-empty">' +
          BROWSER_ART_SVG +
          '<div class="rp-browser-hint">在上面输入地址，回车即在面板内打开</div>' +
          '<div class="rp-browser-sub">内嵌真实浏览器，不受站点禁止嵌入的限制</div>' +
          '<div class="rp-browser-chips"><span>https://…</span><span>localhost:5173</span><span>本地 HTML</span></div>' +
        '</div>' +
      '</div>';
    tab.pane = pane;
    tab.host = pane.querySelector('.rp-browser-host');
    tab.empty = pane.querySelector('.rp-browser-empty');
    tab.input = pane.querySelector('.rp-browser-url');
    ws.panes.appendChild(pane);
    ws.inner.push(tab);
    bindBrowserPane(ws, tab, pane);
    activateInner(ws, tab.id);
    tab.input.focus();
    return tab;
  }

  function bindBrowserPane(ws, tab, pane) {
    const input = tab.input;
    const host = tab.host;
    const empty = tab.empty;

    function startInfoPoll(t) {
      clearInterval(t.timer);
      t.timer = setInterval(function () {
        if (S.rpActive !== ws.id || ws.innerActive !== t.id || !t.viewId || !S.rightOpen) return;
        call('browser_embed_info', { id: t.viewId }).then(function (info) {
          if (!info || !info.ok) return;
          if (info.url && document.activeElement !== input) input.value = info.url;
          if (info.title && info.title !== t.title) {
            t.title = String(info.title).slice(0, 24);
            renderSubTabs(ws);
          }
        });
      }, 2000);
    }

    async function openTarget(raw) {
      const text = String(raw || '').trim();
      if (!text) { input.focus(); return; }
      if (!tab.viewId) {
        if ($('#rightPanel').hidden) return;
        await new Promise(function (r) { setTimeout(r, 260); }); // 等面板展开动画结束
        const rect = rpHostRect(host);
        const res = await call('browser_embed_open',
          { url: text, x: rect.x, y: rect.y, w: rect.w, h: rect.h });
        if (!res || !res.ok) {
          toast(res && res.error ? res.error : '打开失败');
          return;
        }
        tab.viewId = res.id;
        empty.hidden = true;
        if (window.ResizeObserver) {
          tab.ro = new ResizeObserver(function () {
            if (S.rpActive === ws.id && ws.innerActive === tab.id) syncBrowserRect(tab);
          });
          tab.ro.observe(host);
        }
        startInfoPoll(tab);
      } else {
        const res = await call('browser_embed_navigate', { id: tab.viewId, url: text });
        if (!res || !res.ok) {
          toast(res && res.error ? res.error : '打开失败');
          return;
        }
        empty.hidden = true;
      }
      tab.url = text;
      tab.title = prettyHost(text);
      renderSubTabs(ws);
      syncEmbeds();
      if (S.rpActive === ws.id && ws.innerActive === tab.id) syncBrowserRect(tab);
    }

    tab.open = openTarget;
    pane.querySelector('.rp-browser-go').addEventListener('click', function () {
      openTarget(input.value);
    });
    input.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') { e.preventDefault(); openTarget(this.value); }
    });
    pane.querySelectorAll('.rp-nav').forEach(function (btn) {
      btn.addEventListener('click', function () {
        if (!tab.viewId) return;
        call('browser_embed_act', { id: tab.viewId, action: btn.dataset.act });
        setTimeout(function () { startInfoPoll(tab); }, 1200);
      });
    });
  }

  /* ---------------- 终端工作区（自带标签页 + 类型选择） ---------------- */
  const SHELL_FALLBACK = {
    powershell: { id: 'powershell', label: 'PowerShell', hint: '5.1', badge: 'PS' },
    pwsh: { id: 'pwsh', label: 'PowerShell 7', hint: 'pwsh', badge: 'PS7' },
    cmd: { id: 'cmd', label: '命令提示符', hint: 'cmd.exe', badge: 'CMD' },
    gitbash: { id: 'gitbash', label: 'Git Bash', hint: 'Git for Windows', badge: 'GIT' },
    wsl: { id: 'wsl', label: 'WSL', hint: 'Linux', badge: 'WSL' },
  };

  function shellFor(id) {
    const list = S.shells || [];
    for (let i = 0; i < list.length; i++) {
      if (list[i].id === id) return list[i];
    }
    return SHELL_FALLBACK[id] || null;
  }

  function loadShells() {
    if (S.shells) return Promise.resolve(S.shells);
    if (S.shellsPromise) return S.shellsPromise;
    S.shellsPromise = Promise.resolve(call('terminal_shells')).then(function (res) {
      const items = (res && res.ok && res.items) || [];
      S.shells = items.length ? items : [
        { id: 'powershell', label: 'PowerShell', hint: '5.1', badge: 'PS' },
        { id: 'cmd', label: '命令提示符', hint: 'cmd.exe', badge: 'CMD' },
      ];
      return S.shells;
    }).catch(function () {
      S.shells = [SHELL_FALLBACK.powershell, SHELL_FALLBACK.cmd];
      return S.shells;
    });
    return S.shellsPromise;
  }

  function mountTerminalWorkspace() {
    const ws = { id: 'terminal', kind: 'terminal', title: '终端', closable: true,
                 inner: [], innerActive: '' };
    const view = document.createElement('section');
    view.dataset.kind = 'terminal';
    view.className = 'rp-work';
    view.innerHTML =
      '<div class="rp-subbar">' +
        '<div class="rp-subtabs"></div>' +
        '<button class="rp-subadd" title="新建终端">' + RP_PLUS_SVG + '</button>' +
        '<div class="rp-shell-menu" hidden></div>' +
      '</div>' +
      '<div class="rp-panes"></div>';
    ws.subtabs = view.querySelector('.rp-subtabs');
    ws.panes = view.querySelector('.rp-panes');
    ws.addBtn = view.querySelector('.rp-subadd');
    ws.shellMenu = view.querySelector('.rp-shell-menu');
    ws.addBtn.addEventListener('click', function (e) {
      e.stopPropagation();
      toggleShellMenu(ws);
    });
    mountRpTab(ws, view);
    // 先按 PowerShell 立刻开一个会话，类型列表在后台探测（WSL 检测可能慢）
    addTerminalTab(ws, 'powershell');
    loadShells();
    return ws;
  }

  function renderShellMenu(ws) {
    ws.shellMenu.innerHTML = '';
    (S.shells || []).forEach(function (info) {
      const btn = document.createElement('button');
      btn.className = 'rp-menu-item';
      btn.innerHTML =
        '<span class="rp-subtab-badge" data-shell="' + esc(info.id) + '">' +
        esc(info.badge || '&gt;_') + '</span>' +
        '<span>' + esc(T(info.label) || info.label) + '</span>' +
        (info.hint ? '<em>' + esc(info.hint) + '</em>' : '');
      btn.addEventListener('click', function () {
        hideShellMenu(ws);
        addTerminalTab(ws, info.id);
      });
      ws.shellMenu.appendChild(btn);
    });
  }

  function toggleShellMenu(ws) {
    if (!ws.shellMenu) return;
    if (!ws.shellMenu.hidden) { hideShellMenu(ws); return; }
    renderShellMenu(ws);
    ws.shellMenu.hidden = false;
    refreshEmbedSuppress();
  }

  function hideShellMenu(ws) {
    if (!ws || !ws.shellMenu || ws.shellMenu.hidden) return;
    ws.shellMenu.hidden = true;
    refreshEmbedSuppress();
  }

  function addTerminalTab(ws, shellId) {
    const info = shellFor(shellId) || { id: shellId, label: shellId, badge: '>_' };
    const label = T(info.label) || info.label;
    const same = ws.inner.filter(function (t) {
      return t.kind === 'terminal' && t.shell === shellId;
    }).length;
    const tab = { id: 't' + (S.rpSeq += 1), kind: 'terminal',
                  title: label + (same ? ' ' + (same + 1) : ''),
                  shell: shellId, sessionId: '', term: null, fit: null };
    const pane = document.createElement('div');
    pane.className = 'rp-pane rp-term';
    pane.innerHTML = '<div class="rp-term-host"></div>';
    tab.pane = pane;
    ws.panes.appendChild(pane);
    ws.inner.push(tab);
    activateInner(ws, tab.id);

    const host = pane.querySelector('.rp-term-host');
    if (!window.Terminal) {
      host.textContent = '终端组件未加载';
      return tab;
    }
    const term = new window.Terminal({
      fontFamily: '"JetBrains Mono", Consolas, "Cascadia Mono", "Microsoft YaHei UI", monospace',
      fontSize: 12.5,
      lineHeight: 1.2,
      cursorBlink: true,
      scrollback: 5000,
      theme: {
        background: '#0b0d11', foreground: '#dbe1e8', cursor: '#8ab4f8',
        selectionBackground: 'rgba(138,180,248,.28)',
      },
    });
    const fit = new window.FitAddon.FitAddon();
    term.loadAddon(fit);
    term.open(host);
    term.writeln('\x1b[90m正在启动 ' + label + '…\x1b[0m');
    tab.term = term;
    tab.fit = fit;

    Promise.resolve(call('terminal_start', { shell: shellId, cols: term.cols, rows: term.rows }))
      .then(function (res) {
        if (!res || !res.ok) {
          term.writeln('\x1b[31m' + ((res && res.error) || '启动失败') + '\x1b[0m');
          return;
        }
        if (ws.inner.indexOf(tab) < 0) {
          // 启动过程中标签已被关闭，别把会话留在后台
          call('terminal_close', { id: res.id });
          return;
        }
        tab.sessionId = res.id;
        term.onData(function (data) {
          call('terminal_write', { id: res.id, data: data });
        });
        requestAnimationFrame(function () { fitTerminal(tab); });
        if (window.ResizeObserver) {
          tab.ro = new ResizeObserver(function () {
            if (ws.inner.indexOf(tab) < 0) return;
            if (S.rpActive !== ws.id || ws.innerActive !== tab.id) return;
            fitTerminal(tab);
          });
          tab.ro.observe(host);
        }
        term.focus();
      });
    return tab;
  }

  function fitTerminal(tab) {
    if (!tab || !tab.fit || !tab.term || !tab.sessionId) return;
    try {
      tab.fit.fit();
      call('terminal_resize', { id: tab.sessionId, cols: tab.term.cols, rows: tab.term.rows });
    } catch (e) { /* 尚未完成布局 */ }
  }

  function handleTermEvent(evt) {
    S.rpTabs.forEach(function (ws) {
      if (ws.kind !== 'terminal' || !ws.inner) return;
      ws.inner.forEach(function (tab) {
        if (tab.sessionId !== evt.id || !tab.term) return;
        if (evt.type === 'term_data') tab.term.write(evt.data || '');
        else tab.term.writeln('\r\n\x1b[90m[进程已退出]\x1b[0m');
      });
    });
  }

  /* ---------------- 工作区与内标签公共逻辑 ---------------- */
  function ensureWorkspace(kind) {
    const ws = rpTabByKind(kind);
    if (ws) { activateRpTab(ws.id); return ws; }
    if (kind === 'browser') return mountBrowserWorkspace();
    if (kind === 'terminal') return mountTerminalWorkspace();
    if (kind === 'sandbox') return mountSandboxWorkspace();
    return rpTabById('editor');
  }

  function renderSubTabs(ws) {
    if (!ws.subtabs) return;
    ws.subtabs.innerHTML = '';
    ws.inner.forEach(function (t) {
      const el = document.createElement('div');
      el.className = 'rp-subtab' + (ws.innerActive === t.id ? ' active' : '');
      el.title = t.title;
      el.innerHTML = subTabIcon(t) +
        '<span class="rp-subtab-name">' + esc(t.title) + '</span>' +
        '<span class="rp-subtab-close" title="关闭标签">×</span>';
      el.addEventListener('click', function (e) {
        if (e.target.classList.contains('rp-subtab-close')) {
          e.stopPropagation();
          closeInner(ws, t.id);
          return;
        }
        activateInner(ws, t.id);
      });
      ws.subtabs.appendChild(el);
    });
  }

  function subTabIcon(t) {
    if (t.kind === 'browser') {
      return '<span class="rp-subtab-ico">' + BROWSER_ICO_SMALL + '</span>';
    }
    const info = shellFor(t.shell);
    return '<span class="rp-subtab-badge" data-shell="' + esc(t.shell) + '">' +
      esc((info && info.badge) || '>_') + '</span>';
  }

  function activateInner(ws, id) {
    ws.innerActive = id;
    ws.inner.forEach(function (t) {
      if (t.pane) t.pane.classList.toggle('active', t.id === id);
    });
    renderSubTabs(ws);
    const inner = activeInner(ws);
    if (inner && inner.kind === 'browser' && inner.viewId) {
      syncBrowserRect(inner);
      requestAnimationFrame(function () { syncBrowserRect(inner); });
    }
    syncEmbeds();
    if (inner && inner.kind === 'terminal') {
      requestAnimationFrame(function () { fitTerminal(inner); });
    }
  }

  function releaseInner(tab) {
    if (!tab) return;
    if (tab.ro) { try { tab.ro.disconnect(); } catch (e) { /* ignore */ } }
    if (tab.kind === 'terminal') {
      if (tab.term) { try { tab.term.dispose(); } catch (e) { /* ignore */ } }
      tab.term = null;
      if (tab.sessionId) call('terminal_close', { id: tab.sessionId });
    }
    if (tab.kind === 'browser') {
      clearInterval(tab.timer);
      if (tab.viewId) call('browser_embed_close', { id: tab.viewId });
    }
    if (tab.pane) tab.pane.remove();
  }

  function closeInner(ws, id) {
    const idx = ws.inner.findIndex(function (t) { return t.id === id; });
    if (idx < 0) return;
    releaseInner(ws.inner[idx]);
    ws.inner.splice(idx, 1);
    if (!ws.inner.length) { closeRpTab(ws.id); return; }
    if (ws.innerActive === id) {
      activateInner(ws, ws.inner[Math.min(idx, ws.inner.length - 1)].id);
    } else {
      renderSubTabs(ws);
    }
  }

  function toggleRightPanel() {
    if (window.innerWidth < 900) {
      toast('窗口太窄，先放大窗口再看文件面板');
      return;
    }
    if ($('#rightPanel').hidden || !$('#rightPanel').classList.contains('open')) {
      S.rpManualClosed = false;
      openRightPanel();
    } else {
      closeRightPanel();
    }
  }

  function panelContext(extra) {
    const out = Object.assign({}, extra || {});
    if (S.sessionId) out.session_id = S.sessionId;
    if (S.workspace) out.workspace = S.workspace;
    return out;
  }

  async function loadTree(silent) {
    const res = await call('workspace_tree', panelContext());
    const box = $('#rpBody');
    if (!res || !res.ok) {
      if (box && !silent) box.innerHTML = '<div class="rp-empty">读取文件列表失败</div>';
      return;
    }
    const items = res.items || [];
    const sig = JSON.stringify(items);
    // 静默刷新时内容没变就不重绘，避免滚动位置和展开状态被反复重置。
    if (silent && sig === S.treeSig && S.rpMode === 'tree') return;
    S.treeSig = sig;
    S.tree = items;
    S.treeRoot = res.root || '';
    S.rpMode = 'tree';
    const top = box ? box.scrollTop : 0;
    renderTreeView();
    if (box) box.scrollTop = top;
  }

  const FILE_TOOLS = {
    fs_write: 1, fs_edit: 1, fs_delete: 1, shell_exec: 1, shell_run: 1,
    docx_write: 1, xlsx_write: 1, pptx_write: 1, html_to_pptx: 1, office_edit: 1,
    screenshot_capture: 1, app_focus_capture: 1,
  };

  function scheduleTreeRefresh() {
    if (!S.rightOpen || S.rpMode !== 'tree') return;
    clearTimeout(S.treeTimer);
    S.treeTimer = setTimeout(function () { loadTree(true); }, 350);
  }

  let treePoller = null;

  function startTreePoller() {
    if (treePoller) return;
    // 面板打开时定时静默刷新，外部程序或未覆盖的工具改了文件也能及时出现。
    treePoller = setInterval(function () {
      if (!S.rightOpen || S.rpMode !== 'tree' || document.hidden) return;
      loadTree(true);
    }, 2500);
  }

  function renderTreeView() {
    S.rpMode = 'tree';
    const sub = $('#rpSub');
    sub.textContent = S.treeRoot ? shortenPath(S.treeRoot) : '';
    sub.title = S.treeRoot || '';
    const box = $('#rpBody');
    box.innerHTML = '';
    if (!S.tree || !S.tree.length) {
      const where = S.workspace ? '工作区' : '输出目录';
      box.innerHTML = '<div class="rp-empty">' + where +
        '还没有文件<br><span>模型生成的文件会出现在这里</span></div>';
      return;
    }
    const query = (S.rpQuery || '').trim().toLowerCase();
    const items = query ? filterTree(S.tree, query) : S.tree;
    const wrap = document.createElement('div');
    if (!items.length) {
      wrap.innerHTML = '<div class="rp-empty">没有匹配的文件<br><span>换个关键词试试</span></div>';
      box.appendChild(wrap);
      return;
    }
    renderNodes(items, wrap, 0);
    box.appendChild(wrap);
  }

  // 搜索时保留命中项及其所有上级目录
  function filterTree(items, query) {
    const out = [];
    (items || []).forEach(function (it) {
      const hit = String(it.name || '').toLowerCase().indexOf(query) >= 0;
      if (it.type === 'dir') {
        const kids = filterTree(it.children || [], query);
        if (hit || kids.length) {
          out.push({ type: 'dir', name: it.name, path: it.path, children: kids });
        }
      } else if (hit) {
        out.push(it);
      }
    });
    return out;
  }

  const CARET_SVG = '<svg viewBox="0 0 16 16" width="10" height="10" aria-hidden="true">' +
    '<path d="m6 4 4 4-4 4" fill="none" stroke="currentColor" stroke-width="1.8" ' +
    'stroke-linecap="round" stroke-linejoin="round"/></svg>';

  function svgIcon(body) {
    return '<svg viewBox="0 0 16 16" width="15" height="15" fill="none" aria-hidden="true">' +
      body + '</svg>';
  }

  const FOLDER_SVG = svgIcon(
    '<path d="M2 4.6c0-.7.6-1.3 1.3-1.3h2.6l1.4 1.6h4.4c.7 0 1.3.6 1.3 1.3v5.5c0 .7-.6 1.3-1.3 1.3H3.3c-.7 0-1.3-.6-1.3-1.3V4.6Z" ' +
    'stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"/>'
  );
  const FOLDER_OPEN_SVG = svgIcon(
    '<path d="M2 4.6c0-.7.6-1.3 1.3-1.3h2.6l1.4 1.6h4.4c.7 0 1.3.6 1.3 1.3v1.1H2V4.6Z" ' +
    'stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"/>' +
    '<path d="M2.9 7.2h11.2c.5 0 .8.4.7.9l-.8 3.3c-.1.5-.6.9-1.2.9H3.3c-.7 0-1.3-.6-1.3-1.3V8c0-.4.3-.8.9-.8Z" ' +
    'stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"/>'
  );

  const FILE_ICONS = {
    code: svgIcon(
      '<path d="M5.4 5 2.6 8l2.8 3M10.6 5l2.8 3-2.8 3M9.1 3.6 6.9 12.4" ' +
      'stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    doc: svgIcon(
      '<path d="M3.6 2.2h5.4l3.4 3.4v8.2H3.6V2.2Z" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"/>' +
      '<path d="M9 2.3v3.4h3.4M5.6 8.5h4.8M5.6 10.9h3.2" stroke="currentColor" stroke-width="1.2" stroke-linecap="round"/>'
    ),
    media: svgIcon(
      '<rect x="2.2" y="3.2" width="11.6" height="9.6" rx="1.8" stroke="currentColor" stroke-width="1.3"/>' +
      '<circle cx="5.8" cy="6.4" r="1.1" stroke="currentColor" stroke-width="1.2"/>' +
      '<path d="m3 11.8 3.2-3.1 2 1.8 2.1-2.4 2.5 3.7" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    archive: svgIcon(
      '<rect x="2.2" y="3.6" width="11.6" height="9" rx="1.8" stroke="currentColor" stroke-width="1.3"/>' +
      '<path d="M2.2 6.6h11.6M6.9 6.6v2.6" stroke="currentColor" stroke-width="1.2" stroke-linecap="round"/>'
    ),
    other: svgIcon(
      '<path d="M3.6 2.2h5.4l3.4 3.4v8.2H3.6V2.2Z" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"/>' +
      '<path d="M9 2.3v3.4h3.4" stroke="currentColor" stroke-width="1.2" stroke-linejoin="round"/>'
    ),
  };

  const EXT_GROUPS = {
    code: ('py pyw pyc pyo js mjs cjs jsx ts tsx html htm css scss less json jsonc xml ' +
      'yml yaml toml ini cfg conf env bat cmd ps1 sh sql vue svelte').split(' '),
    doc: 'md markdown txt log pdf doc docx rtf ppt pptx xls xlsx csv tsv'.split(' '),
    media: ('png jpg jpeg gif webp bmp ico svg avif mp3 wav flac m4a ogg aac ' +
      'mp4 mov avi mkv webm wmv').split(' '),
    archive: 'zip rar 7z tar gz bz2 xz'.split(' '),
  };
  const EXT_GROUP_MAP = (function () {
    const map = {};
    Object.keys(EXT_GROUPS).forEach(function (group) {
      EXT_GROUPS[group].forEach(function (ext) { map[ext] = group; });
    });
    return map;
  })();

  function fileExt(name) {
    const base = String(name || '');
    const dot = base.lastIndexOf('.');
    return dot > 0 ? base.slice(dot + 1).toLowerCase() : '';
  }

  function fileGroup(name) {
    return EXT_GROUP_MAP[fileExt(name)] || 'other';
  }

  function treeIcon(name, isDir, open) {
    if (isDir) return open ? FOLDER_OPEN_SVG : FOLDER_SVG;
    return FILE_ICONS[fileGroup(name)] || FILE_ICONS.other;
  }

  function setExpanded(path, open) {
    const idx = S.expanded.indexOf(path);
    if (open && idx < 0) S.expanded.push(path);
    if (!open && idx >= 0) S.expanded.splice(idx, 1);
  }

  function renderNodes(items, parent, depth) {
    const filtering = !!(S.rpQuery || '').trim();
    (items || []).forEach(function (it) {
      const isDir = it.type === 'dir';
      const open = isDir && (filtering || S.expanded.indexOf(it.path) >= 0);
      const active = !isDir && !!S.previewPath && it.path === S.previewPath;
      const row = document.createElement('div');
      row.className = 'tree-row ' + (isDir ? 'dir' : 'file') +
        (open ? ' open' : '') + (active ? ' active' : '');
      row.style.paddingLeft = (8 + depth * 13) + 'px';
      row.title = it.path || it.name;
      if (it.path) row.dataset.path = it.path;
      row.innerHTML = '<span class="tree-caret' + (open ? ' open' : '') + '">' +
        (isDir ? CARET_SVG : '') + '</span>' +
        '<span class="tree-icon" data-group="' + (isDir ? 'dir' : fileGroup(it.name)) + '">' +
        treeIcon(it.name, isDir, open) + '</span>' +
        '<span class="tree-name">' + esc(it.name) + '</span>' +
        (!isDir ? '<span class="tree-size">' + fmtSizeShort(it.size) + '</span>' : '');
      if (isDir) {
        const children = document.createElement('div');
        children.className = 'tree-children';
        children.hidden = !open;
        renderNodes(it.children || [], children, depth + 1);
        row.addEventListener('click', function () {
          const next = children.hidden;
          children.hidden = !next;
          row.classList.toggle('open', next);
          row.querySelector('.tree-caret').classList.toggle('open', next);
          row.querySelector('.tree-icon').innerHTML = treeIcon(it.name, true, next);
          setExpanded(it.path, next);
        });
        parent.appendChild(row);
        parent.appendChild(children);
      } else {
        row.addEventListener('click', function () { previewFile(it.path); });
        parent.appendChild(row);
      }
    });
  }

  // 预览成功后同步文件树里的选中态
  function markTreeActive() {
    Array.prototype.slice.call(document.querySelectorAll('.tree-row.file')).forEach(function (row) {
      row.classList.toggle('active', !!S.previewPath && row.dataset.path === S.previewPath);
    });
  }

  async function previewFile(path) {
    if (window.innerWidth < 900) {
      toast('窗口太窄，先放大窗口再看预览');
      return;
    }
    if ($('#rightPanel').hidden) await openRightPanel();
    if (rpTabById('editor')) activateRpTab('editor');
    if (S.editMode && S.previewPath === path) { markTreeActive(); return; }
    if ((S.docxMode === 'edit' || S.pptMode === 'edit') && S.previewPath === path) {
      markTreeActive();
      return;
    }
    if (S.editMode && S.mdDirty) {
      const saved = await savePreview(S.mdDraft);
      if (!saved) return;
    }
    if (S.docxDirty || S.xlsxDirty || S.pptDirty) {
      const saved = await saveOfficeEdits();
      if (!saved) return;
    }
    const res = await call('read_preview', panelContext({ path: path }));
    if (!res) return;
    if (!res.ok) { toast(res.error || '无法预览'); return; }
    S.rpMode = 'preview';
    S.previewPath = res.path || path;
    S.previewData = res;
    S.editMode = false;
    S.mdDirty = false;
    S.mdDraft = null;
    S.pdfPage = 0;
    S.pdfZoom = 1.4;
    S.docxMode = 'render';
    S.docxDirty = false;
    S.docxEdits = {};
    S.xlsxDirty = false;
    S.xlsxEdits = {};
    S.xlsxSheet = '';
    S.pptIndex = 0;
    S.pptMode = 'render';
    S.pptDirty = false;
    S.pptEdits = {};
    S.pptData = null;
    setPreviewHead(res);
    $('#rpPreviewOpen').hidden = false;
    renderPreview(res);
    updatePreviewButtons();
    markTreeActive();
  }

  function setPreviewHead(res) {
    const name = (res && res.name) || '预览';
    $('#rpPreviewHead').hidden = false;
    const title = $('#rpPreviewTitle');
    title.textContent = name;
    title.title = name;
    const badge = $('#rpPreviewBadge');
    const ext = fileExt(name);
    badge.hidden = !ext;
    badge.textContent = ext ? ext.slice(0, 4).toUpperCase() : '';
    badge.dataset.group = fileGroup(name);
    const meta = $('#rpPreviewMeta');
    let metaText = res && res.size ? fmtSize(res.size) : '';
    if (res && res.kind === 'pdf' && res.pages) metaText = res.pages + ' 页 · ' + metaText;
    else if (res && res.kind === 'pptx' && res.slides) metaText = res.slides + ' 页 · ' + metaText;
    else if (res && res.kind === 'docx' && res.paragraphs) metaText = res.paragraphs + ' 段 · ' + metaText;
    else if (res && res.kind === 'xlsx' && res.sheets) metaText = res.sheets.length + ' 个工作表 · ' + metaText;
    meta.textContent = metaText;
    meta.hidden = !metaText;
  }

  function previewModeOf(res) {
    if (!res) return 'render';
    if (res.kind === 'markdown') return S.editMode ? 'edit' : 'render';
    if (res.kind === 'docx') return S.docxMode;
    if (res.kind === 'pptx') return S.pptMode;
    return 'render';
  }

  function previewDirtyOf(res) {
    if (!res) return false;
    if (res.kind === 'markdown') return !!(S.editMode && S.mdDirty);
    if (res.kind === 'docx') return !!(S.docxMode === 'edit' && S.docxDirty);
    if (res.kind === 'xlsx') return !!S.xlsxDirty;
    if (res.kind === 'pptx') return !!(S.pptMode === 'edit' && S.pptDirty);
    return false;
  }

  function updatePreviewButtons() {
    const res = S.previewData || {};
    const editable = !!res.path && (res.kind === 'markdown' || res.kind === 'docx' || res.kind === 'pptx');
    const seg = $('#rpModeSeg');
    if (seg) {
      seg.hidden = !editable;
      if (editable) {
        const mode = previewModeOf(res);
        Array.prototype.slice.call(seg.querySelectorAll('[data-md-mode]')).forEach(function (b) {
          const on = b.dataset.mdMode === mode;
          b.classList.toggle('active', on);
          b.setAttribute('aria-pressed', on ? 'true' : 'false');
        });
      }
    }
    const save = $('#rpSaveBtn');
    if (save) {
      const editing = (res.kind === 'markdown' && S.editMode) ||
        (res.kind === 'docx' && S.docxMode === 'edit') ||
        (res.kind === 'pptx' && S.pptMode === 'edit');
      const dirty = previewDirtyOf(res);
      save.hidden = !(editing || dirty);
      save.disabled = !dirty;
    }
    const web = $('#rpHtmlOpen');
    if (web) web.hidden = !(res.kind === 'html' && res.path);
  }

  function setPreviewMode(mode) {
    const res = S.previewData;
    if (!res) return;
    if (res.kind === 'markdown') setMdMode(mode);
    else if (res.kind === 'docx') setDocxMode(mode);
    else if (res.kind === 'pptx') setPptMode(mode);
  }

  function setMdMode(mode) {
    const res = S.previewData;
    if (!res || res.kind !== 'markdown') return;
    if (mode === 'edit') {
      if (!res.path) { toast('拖入的文件无法直接保存，请从文件列表打开'); return; }
      S.editMode = true;
      buildMdEditor(res);
      updatePreviewButtons();
      return;
    }
    commitMdDraft().then(function (ok) {
      if (!ok) return;
      S.editMode = false;
      renderPreview(res);
      updatePreviewButtons();
    });
  }

  async function commitMdDraft() {
    if (!S.editMode || !S.mdDirty || S.mdDraft == null) return true;
    return await savePreview(S.mdDraft);
  }

  function buildMdEditor(res) {
    const box = $('#rpPreviewBody');
    box.innerHTML = '';
    box.classList.add('editing');
    S.mdDraft = res.content || '';
    S.mdDirty = false;
    const wrap = document.createElement('div');
    wrap.className = 'rp-md-edit';
    wrap.innerHTML =
      '<div class="rp-md-pane">' +
        '<div class="rp-md-pane-head"><span class="rp-md-pane-tag">' + esc(T('Markdown 源码')) + '</span>' +
        '<span class="rp-md-status"></span></div>' +
        '<textarea class="rp-editor" spellcheck="false" wrap="off"></textarea>' +
      '</div>' +
      '<div class="rp-md-pane rp-md-pane-live">' +
        '<div class="rp-md-pane-head"><span class="rp-md-pane-tag">' + esc(T('实时预览')) + '</span>' +
        '<span class="rp-md-pane-tip">Ctrl+S</span></div>' +
        '<div class="rp-md-live md rp-md"></div>' +
      '</div>';
    const area = wrap.querySelector('textarea');
    const live = wrap.querySelector('.rp-md-live');
    const status = wrap.querySelector('.rp-md-status');
    area.value = S.mdDraft;

    function paint() { live.innerHTML = renderMarkdown(area.value); }
    function stats() {
      const val = area.value;
      const lines = val ? val.split(/\r?\n/).length : 1;
      status.textContent = lines + ' ' + T('行') + ' · ' + val.length + ' ' + T('字符');
    }
    let timer = 0;
    area.addEventListener('input', function () {
      S.mdDraft = area.value;
      if (!S.mdDirty) { S.mdDirty = true; updatePreviewButtons(); }
      stats();
      clearTimeout(timer);
      timer = setTimeout(paint, 120);
    });
    area.addEventListener('keydown', function (e) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault();
        savePreview(area.value);
        return;
      }
      if (e.key === 'Tab') {
        e.preventDefault();
        const start = area.selectionStart;
        const end = area.selectionEnd;
        area.value = area.value.slice(0, start) + '  ' + area.value.slice(end);
        area.setSelectionRange(start + 2, start + 2);
        area.dispatchEvent(new Event('input'));
      }
    });
    paint();
    stats();
    box.appendChild(wrap);
    area.focus();
    area.setSelectionRange(area.value.length, area.value.length);
  }

  async function savePreview(content) {
    const res = S.previewData;
    if (!res || !res.path) return false;
    const out = await call('save_preview',
      panelContext({ path: res.path, content: content }));
    if (!out || !out.ok) {
      toast((out && out.error) || '保存失败');
      return false;
    }
    res.content = content;
    S.mdDraft = content;
    S.mdDirty = false;
    toast('已保存');
    updatePreviewButtons();
    return true;
  }

  /* ---------------- 办公文件预览 ---------------- */
  function makeEl(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }

  function officeHint(text) {
    return makeEl('div', 'rp-office-hint', text);
  }

  async function reloadPreview() {
    const res = S.previewData;
    if (!res || !res.path) return;
    const fresh = await call('read_preview', panelContext({ path: res.path }));
    if (!fresh || !fresh.ok) return;
    S.previewData = fresh;
    setPreviewHead(fresh);
    renderPreview(fresh);
    updatePreviewButtons();
  }

  async function saveOfficeEdits(refresh) {
    const res = S.previewData;
    if (!res || !res.path) return true;
    let updates = [];
    if (res.kind === 'docx') {
      updates = Object.keys(S.docxEdits).map(function (k) {
        return { index: +k, text: S.docxEdits[k] };
      });
    } else if (res.kind === 'xlsx') {
      Object.keys(S.xlsxEdits).forEach(function (sheet) {
        const cells = S.xlsxEdits[sheet] || {};
        Object.keys(cells).forEach(function (cell) {
          updates.push({ sheet: sheet, cell: cell, value: cells[cell] });
        });
      });
    } else if (res.kind === 'pptx') {
      updates = Object.keys(S.pptEdits).map(function (k) {
        const parts = k.split(':');
        return { slide: +parts[0], shape: +parts[1], text: S.pptEdits[k] };
      });
    }
    if (!updates.length) return true;
    const out = await call('office_save',
      panelContext({ path: res.path, kind: res.kind, updates: updates }));
    if (!out || !out.ok) {
      toast((out && out.error) || '保存失败');
      return false;
    }
    if (res.kind === 'docx') {
      (res.blocks || []).forEach(function (b) {
        if (Object.prototype.hasOwnProperty.call(S.docxEdits, b.index)) {
          b.text = S.docxEdits[b.index];
        }
      });
      S.docxEdits = {};
      S.docxDirty = false;
    } else if (res.kind === 'xlsx') {
      Object.keys(S.xlsxEdits).forEach(function (sheet) {
        const cells = S.xlsxEdits[sheet] || {};
        Object.keys(cells).forEach(function (cell) {
          const td = document.querySelector('.rp-sheet-cell[data-sheet="' + CSS.escape(sheet) +
            '"][data-ref="' + cell + '"]');
          if (td) td.dataset.orig = cells[cell];
        });
      });
      S.xlsxEdits = {};
      S.xlsxDirty = false;
    } else if (res.kind === 'pptx') {
      S.pptEdits = {};
      S.pptDirty = false;
    }
    toast('已保存');
    updatePreviewButtons();
    if (refresh && res.kind === 'xlsx') {
      await reloadPreview();
    }
    return true;
  }

  /* PDF */
  function renderPdf(res) {
    const box = $('#rpPreviewBody');
    box.innerHTML = '';
    box.classList.remove('editing');
    const wrap = makeEl('div', 'rp-pdf');
    const bar = makeEl('div', 'rp-pdf-bar');
    const prev = makeEl('button', 'rp-pdf-btn');
    prev.type = 'button';
    prev.title = T('上一页');
    prev.innerHTML = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M10 3.5 5.5 8l4.5 4.5"/></svg>';
    const next = makeEl('button', 'rp-pdf-btn');
    next.type = 'button';
    next.title = T('下一页');
    next.innerHTML = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M6 3.5 10.5 8 6 12.5"/></svg>';
    const label = makeEl('span', 'rp-pdf-page', '1 / ' + (res.pages || 1));
    const zoomOut = makeEl('button', 'rp-pdf-btn rp-pdf-zoom', '−');
    zoomOut.type = 'button';
    zoomOut.title = T('缩小');
    const zoomIn = makeEl('button', 'rp-pdf-btn rp-pdf-zoom', '+');
    zoomIn.type = 'button';
    zoomIn.title = T('放大');
    bar.append(prev, next, label, zoomOut, zoomIn);
    const stage = makeEl('div', 'rp-pdf-stage');
    const img = makeEl('img', 'rp-pdf-img');
    stage.appendChild(img);
    wrap.append(bar, stage);
    box.appendChild(wrap);

    const state = { page: res.page ? res.page.page : 0, pages: res.pages || 1,
      zoom: res.page ? res.page.zoom : 1.4 };
    function apply(out) {
      if (!out || !out.ok) return;
      state.page = out.page;
      state.zoom = out.zoom;
      img.src = out.data_url;
      label.textContent = (out.page + 1) + ' / ' + out.pages;
      prev.disabled = out.page <= 0;
      next.disabled = out.page >= out.pages - 1;
    }
    function go(page, zoom) {
      if (page < 0 || page >= state.pages) return;
      const z = Math.max(0.6, Math.min(zoom || state.zoom, 3));
      call('pdf_page', panelContext({ path: res.path, page: page, zoom: z })).then(function (out) {
        if (out && out.ok) apply(out);
      });
    }
    apply(res.page);
    prev.addEventListener('click', function () { go(state.page - 1); });
    next.addEventListener('click', function () { go(state.page + 1); });
    zoomOut.addEventListener('click', function () { go(state.page, state.zoom - 0.2); });
    zoomIn.addEventListener('click', function () { go(state.page, state.zoom + 0.2); });
  }

  /* Word */
  function renderDocx(res) {
    const box = $('#rpPreviewBody');
    box.innerHTML = '';
    box.classList.remove('editing');
    if (S.docxMode === 'edit') { buildDocxEditor(res); return; }
    const wrap = makeEl('div', 'rp-docx');
    const page = makeEl('div', 'rp-docx-page');
    page.innerHTML = res.html || '';
    wrap.appendChild(page);
    box.appendChild(wrap);
  }

  function setDocxMode(mode) {
    const res = S.previewData;
    if (!res || res.kind !== 'docx' || !res.path) return;
    if (mode === 'edit') {
      S.docxMode = 'edit';
      buildDocxEditor(res);
      updatePreviewButtons();
      return;
    }
    if (S.docxDirty) {
      saveOfficeEdits().then(function (ok) {
        if (!ok) return;
        S.docxMode = 'render';
        reloadPreview();
      });
      return;
    }
    S.docxMode = 'render';
    renderDocx(res);
    updatePreviewButtons();
  }

  function buildDocxEditor(res) {
    const box = $('#rpPreviewBody');
    box.innerHTML = '';
    box.classList.add('editing');
    const wrap = makeEl('div', 'rp-docx rp-docx-editing');
    wrap.appendChild(officeHint(T('文本级编辑：只改文字，原有字体、颜色、图片与表格保持不变')));
    const page = makeEl('div', 'rp-docx-page rp-docx-edit');
    (res.blocks || []).forEach(function (b) {
      let tag = String(b.tag || 'p').toLowerCase();
      if (['h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p', 'blockquote'].indexOf(tag) < 0) tag = 'p';
      const node = document.createElement(tag);
      node.className = 'rp-docx-block';
      node.contentEditable = 'true';
      node.spellcheck = false;
      node.dataset.index = b.index;
      if (b.text) node.textContent = b.text;
      else node.innerHTML = '<br>';
      if (b.size) node.style.fontSize = (Math.min(b.size, 40) * 1.333).toFixed(1) + 'px';
      if (b.bold) node.style.fontWeight = '700';
      if (b.align) node.style.textAlign = b.align;
      node.addEventListener('input', function () {
        const text = node.innerText.replace(/\u00a0/g, ' ').replace(/\n$/, '');
        if (text === (b.text || '')) delete S.docxEdits[b.index];
        else S.docxEdits[b.index] = text;
        S.docxDirty = Object.keys(S.docxEdits).length > 0;
        updatePreviewButtons();
      });
      page.appendChild(node);
    });
    wrap.appendChild(page);
    box.appendChild(wrap);
    const first = page.querySelector('.rp-docx-block');
    if (first) first.focus();
  }

  /* Excel：仿 WPS / Excel 的表格视图 */
  function renderXlsx(res) {
    const box = $('#rpPreviewBody');
    box.innerHTML = '';
    box.classList.remove('editing');
    box.classList.add('sheet-mode');
    const wrap = makeEl('div', 'rp-sheet');
    const bar = makeEl('div', 'rp-sheet-bar');
    const nameBox = makeEl('div', 'rp-sheet-name', 'A1');
    const fx = makeEl('span', 'rp-sheet-fx', 'fx');
    const input = document.createElement('input');
    input.className = 'rp-sheet-input';
    input.type = 'text';
    input.spellcheck = false;
    input.autocomplete = 'off';
    bar.append(nameBox, fx, input);
    const scroll = makeEl('div', 'rp-sheet-scroll');
    const tabbar = makeEl('div', 'rp-sheet-tabbar');
    const tabs = makeEl('div', 'rp-sheet-tabs');
    const status = makeEl('span', 'rp-sheet-status', T('单击选中 · 双击编辑'));
    tabbar.append(tabs, status);
    wrap.append(bar, scroll, tabbar);
    box.appendChild(wrap);

    const sheets = res.sheets || [];
    if (!sheets.length) {
      scroll.textContent = '没有工作表';
      return;
    }
    let current = sheets.filter(function (s) { return s.name === S.xlsxSheet; })[0] || sheets[0];
    S.xlsxSheet = current.name;
    let sel = null;
    let editing = null;

    function refreshStatus() {
      status.textContent = S.xlsxDirty ? T('待保存') : T('单击选中 · 双击编辑');
    }

    function cellAt(ref) {
      return scroll.querySelector('.rp-sheet-cell[data-ref="' + ref + '"]');
    }

    function record(ref, value) {
      const td = cellAt(ref);
      const bucket = S.xlsxEdits[current.name] = S.xlsxEdits[current.name] || {};
      const original = td ? (td.dataset.orig || '') : '';
      if (value === original) delete bucket[ref];
      else bucket[ref] = value;
      if (!Object.keys(bucket).length) delete S.xlsxEdits[current.name];
      S.xlsxDirty = Object.keys(S.xlsxEdits).length > 0;
      refreshStatus();
      updatePreviewButtons();
    }

    function selectCell(td) {
      if (!td) return;
      if (editing && editing !== td) commitEdit();
      if (sel) sel.classList.remove('sel');
      Array.prototype.slice.call(scroll.querySelectorAll('.hl')).forEach(function (el) {
        el.classList.remove('hl');
      });
      sel = td;
      td.classList.add('sel');
      try { td.focus({ preventScroll: true }); } catch (e) { td.focus(); }
      S.xlsxSel = td.dataset.ref;
      nameBox.textContent = td.dataset.ref;
      const col = scroll.querySelector('.rp-sheet-col[data-col="' + td.dataset.col + '"]');
      const row = scroll.querySelector('.rp-sheet-row[data-row="' + td.dataset.row + '"]');
      if (col) col.classList.add('hl');
      if (row) row.classList.add('hl');
      input.value = td.dataset.formula || td.dataset.raw || '';
      refreshStatus();
    }

    function selectRef(ref) {
      const td = cellAt(ref);
      if (td) selectCell(td);
    }

    function moveSelection(dr, dc) {
      if (!sel) return;
      const row = Math.max(1, (+sel.dataset.row || 1) + dr);
      const col = Math.max(1, Math.min(28, (+sel.dataset.col || 1) + dc));
      selectRef(colName(col) + row);
    }

    function startEdit(td, initial) {
      if (!td) return;
      if (editing && editing !== td) commitEdit();
      selectCell(td);
      editing = td;
      td.contentEditable = 'true';
      td.classList.add('editing');
      td.textContent = initial != null ? initial : (td.dataset.raw || '');
      if (!td.textContent) td.innerHTML = '<br>';
      td.focus();
      const range = document.createRange();
      range.selectNodeContents(td);
      range.collapse(false);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      input.value = td.textContent;
    }

    function commitEdit(moveDown) {
      if (!editing) return;
      const td = editing;
      editing = null;
      td.contentEditable = 'false';
      td.classList.remove('editing');
      const text = td.innerText.replace(/\u00a0/g, ' ').replace(/\r?\n/g, ' ');
      if (text !== (td.dataset.raw || '')) {
        td.dataset.raw = text;
        td.dataset.disp = text;
        td.dataset.formula = text.charAt(0) === '=' ? text : '';
        td.textContent = text;
        td.classList.toggle('is-formula', text.charAt(0) === '=');
        record(td.dataset.ref, text);
      } else {
        td.textContent = td.dataset.disp || '';
      }
      input.value = td.dataset.formula || td.dataset.raw || '';
      if (moveDown) moveSelection(1, 0);
    }

    function cancelEdit() {
      if (!editing) return;
      const td = editing;
      editing = null;
      td.contentEditable = 'false';
      td.classList.remove('editing');
      td.textContent = td.dataset.disp || '';
      input.value = td.dataset.formula || td.dataset.raw || '';
    }

    function paintTabs() {
      tabs.innerHTML = '';
      sheets.forEach(function (s) {
        const btn = makeEl('button', 'rp-sheet-tab', s.name);
        btn.type = 'button';
        btn.classList.toggle('active', s.name === current.name);
        btn.addEventListener('click', function () {
          commitEdit();
          current = s;
          S.xlsxSheet = s.name;
          S.xlsxSel = 'A1';
          paintTabs();
          paintGrid();
        });
        tabs.appendChild(btn);
      });
      const add = makeEl('button', 'rp-sheet-add', '+');
      add.type = 'button';
      add.title = T('新建工作表');
      add.addEventListener('click', addSheet);
      tabs.appendChild(add);
    }

    async function addSheet() {
      const saved = await saveOfficeEdits();
      if (!saved) return;
      const out = await call('xlsx_add_sheet',
        panelContext({ path: res.path, name: '新工作表' }));
      if (!out || !out.ok) {
        toast((out && out.error) || '新建工作表失败');
        return;
      }
      S.xlsxSheet = out.name;
      S.xlsxSel = 'A1';
      toast('已新建工作表：' + out.name);
      await reloadPreview();
    }

    function paintGrid() {
      scroll.innerHTML = '';
      scroll.appendChild(buildSheetGrid(current, {
        select: selectCell,
        startEdit: startEdit,
        commit: commitEdit,
        cancel: cancelEdit,
        record: record,
        move: moveSelection,
        colName: colName,
      }));
      selectRef(S.xlsxSel || 'A1');
      refreshStatus();
    }

    input.addEventListener('focus', function () {
      if (sel) input.value = sel.dataset.formula || sel.dataset.raw || '';
    });
    input.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') {
        e.preventDefault();
        if (!sel) return;
        const value = input.value;
        sel.dataset.raw = value;
        sel.dataset.disp = value;
        sel.dataset.formula = value.charAt(0) === '=' ? value : '';
        sel.textContent = value;
        sel.classList.toggle('is-formula', value.charAt(0) === '=');
        record(sel.dataset.ref, value);
        moveSelection(1, 0);
        input.blur();
      } else if (e.key === 'Escape') {
        input.value = sel ? (sel.dataset.formula || sel.dataset.raw || '') : '';
        input.blur();
      }
    });

    paintTabs();
    paintGrid();
  }

  function colName(n) {
    let name = '';
    while (n > 0) {
      const r = (n - 1) % 26;
      name = String.fromCharCode(65 + r) + name;
      n = Math.floor((n - 1) / 26);
    }
    return name;
  }

  function colIndex(letters) {
    let n = 0;
    for (let i = 0; i < letters.length; i++) {
      n = n * 26 + (letters.charCodeAt(i) - 64);
    }
    return n;
  }

  function buildSheetGrid(sheet, api) {
    const rows = sheet.rows || [];
    let maxCols = sheet.cols_total || 8;
    rows.forEach(function (r) { maxCols = Math.max(maxCols, (r || []).length); });
    const colCount = Math.min(28, Math.max(12, maxCols));
    const covered = {};
    const spans = {};
    (sheet.merges || []).forEach(function (range) {
      const m = /^([A-Z]+)(\d+):([A-Z]+)(\d+)$/i.exec(range);
      if (!m) return;
      const c1 = colIndex(m[1].toUpperCase());
      const r1 = +m[2];
      const c2 = colIndex(m[3].toUpperCase());
      const r2 = +m[4];
      spans[r1 + ':' + c1] = { rows: r2 - r1 + 1, cols: c2 - c1 + 1 };
      for (let r = r1; r <= r2; r++) {
        for (let c = c1; c <= c2; c++) {
          if (r !== r1 || c !== c1) covered[r + ':' + c] = 1;
        }
      }
    });
    const table = makeEl('table', 'rp-sheet-grid');
    const colgroup = document.createElement('colgroup');
    colgroup.appendChild(makeEl('col', 'rp-sheet-corner-col'));
    for (let c = 1; c <= colCount; c++) {
      const col = document.createElement('col');
      const width = sheet.widths && sheet.widths[api.colName(c)];
      if (width) col.style.width = Math.max(64, Math.min(width, 320)) + 'px';
      colgroup.appendChild(col);
    }
    table.appendChild(colgroup);
    const thead = document.createElement('thead');
    const hr = document.createElement('tr');
    hr.appendChild(makeEl('th', 'rp-sheet-corner'));
    for (let c = 1; c <= colCount; c++) {
      const th = makeEl('th', 'rp-sheet-col', api.colName(c));
      th.dataset.col = String(c);
      hr.appendChild(th);
    }
    thead.appendChild(hr);
    table.appendChild(thead);
    const tbody = document.createElement('tbody');
    const rowCount = Math.max(rows.length, 40);
    for (let r = 1; r <= rowCount; r++) {
      const tr = document.createElement('tr');
      const rowHead = makeEl('th', 'rp-sheet-row', String(r));
      rowHead.dataset.row = String(r);
      tr.appendChild(rowHead);
      const row = rows[r - 1] || [];
      for (let c = 1; c <= colCount; c++) {
        if (covered[r + ':' + c]) continue;
        const cell = row[c - 1] || {};
        const ref = api.colName(c) + r;
        const td = makeEl('td', 'rp-sheet-cell');
        td.tabIndex = -1;
        td.spellcheck = false;
        td.dataset.ref = ref;
        td.dataset.row = String(r);
        td.dataset.col = String(c);
        td.dataset.sheet = sheet.name;
        td.dataset.orig = cell.raw != null ? cell.raw : (cell.v || '');
        td.dataset.raw = td.dataset.orig;
        td.dataset.disp = cell.v || '';
        td.dataset.formula = cell.f || '';
        td.textContent = cell.v || '';
        const span = spans[r + ':' + c];
        if (span) {
          if (span.cols > 1) td.colSpan = span.cols;
          if (span.rows > 1) td.rowSpan = span.rows;
          td.classList.add('merged');
        }
        if (cell.n) td.classList.add('num');
        if (cell.f) td.classList.add('is-formula');
        const style = cell.s || {};
        if (style.b) td.style.fontWeight = '700';
        if (style.i) td.style.fontStyle = 'italic';
        if (style.bg) td.style.background = style.bg;
        if (style.fg) td.style.color = style.fg;
        if (style.fs) td.style.fontSize = Math.max(9, Math.min(style.fs, 20)) + 'px';
        if (style.a) td.style.textAlign = style.a;
        if (style.va) td.style.verticalAlign = style.va;
        if (style.wrap) td.classList.add('wrap');
        td.addEventListener('mousedown', function (e) {
          if (td.contentEditable === 'true') return;
          e.preventDefault();
          api.select(td);
        });
        td.addEventListener('dblclick', function () { api.startEdit(td, td.dataset.raw); });
        td.addEventListener('blur', function () {
          if (td.contentEditable === 'true') api.commit(false);
        });
        td.addEventListener('keydown', function (e) {
          if (td.contentEditable === 'true') {
            if (e.key === 'Enter') { e.preventDefault(); api.commit(true); }
            else if (e.key === 'Escape') { e.preventDefault(); api.cancel(); }
            else if (e.key === 'Tab') {
              e.preventDefault();
              api.commit(false);
              api.move(0, e.shiftKey ? -1 : 1);
            }
            return;
          }
          if (e.key === 'Enter' || e.key === 'F2') {
            e.preventDefault();
            api.startEdit(td, td.dataset.raw);
            return;
          }
          if (e.key === 'Backspace' || e.key === 'Delete') {
            e.preventDefault();
            td.dataset.raw = '';
            td.dataset.disp = '';
            td.dataset.formula = '';
            td.textContent = '';
            td.classList.remove('is-formula');
            api.record(ref, '');
            return;
          }
          if (e.key === 'Tab') {
            e.preventDefault();
            api.move(0, e.shiftKey ? -1 : 1);
            return;
          }
          if (e.key === 'ArrowUp') { e.preventDefault(); api.move(-1, 0); return; }
          if (e.key === 'ArrowDown') { e.preventDefault(); api.move(1, 0); return; }
          if (e.key === 'ArrowLeft') { e.preventDefault(); api.move(0, -1); return; }
          if (e.key === 'ArrowRight') { e.preventDefault(); api.move(0, 1); return; }
          if (e.key.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey) {
            e.preventDefault();
            api.startEdit(td, e.key);
          }
        });
        tr.appendChild(td);
      }
      tbody.appendChild(tr);
    }
    table.appendChild(tbody);
    return table;
  }

  /* PowerPoint */
  function renderPptx(res) {
    const box = $('#rpPreviewBody');
    box.innerHTML = '';
    box.classList.remove('editing');
    const wrap = makeEl('div', 'rp-ppt');
    const stageWrap = makeEl('div', 'rp-ppt-stage-wrap');
    const stage = makeEl('div', 'rp-ppt-stage');
    const strip = makeEl('div', 'rp-ppt-strip');
    wrap.append(stageWrap, strip);
    box.appendChild(wrap);
    stageWrap.appendChild(stage);
    const slide = S.pptData || res.slide;
    S.pptData = slide;
    S.pptIndex = slide ? slide.index : 0;
    renderPptStage(res, slide, stage);
    buildPptStrip(res, strip, stage);
  }

  function setPptMode(mode) {
    const res = S.previewData;
    if (!res || res.kind !== 'pptx' || !res.path) return;
    if (mode === 'edit') {
      S.pptMode = 'edit';
      renderPptx(res);
      updatePreviewButtons();
      return;
    }
    if (S.pptDirty) {
      saveOfficeEdits().then(function (ok) {
        if (!ok) return;
        S.pptMode = 'render';
        const stage = document.querySelector('.rp-ppt-stage');
        if (stage) loadPptSlide(res, S.pptIndex, stage);
        updatePreviewButtons();
      });
      return;
    }
    S.pptMode = 'render';
    renderPptx(res);
    updatePreviewButtons();
  }

  function pptTextOf(shape) {
    return (shape.paras || []).map(function (p) {
      return (p.runs || []).map(function (r) { return r.t || ''; }).join('');
    }).join('\n');
  }

  function renderPptStage(res, slide, stage) {
    if (!slide) return;
    stage.innerHTML = '';
    stage.style.aspectRatio = (slide.width || 13.333) + ' / ' + (slide.height || 7.5);
    stage.style.background = slide.bg || '#ffffff';
    stage.classList.toggle('editing', S.pptMode === 'edit');
    const scale = 100 / ((slide.width || 13.333) * 72);
    (slide.shapes || []).forEach(function (shape) {
      const node = makeEl('div', 'rp-ppt-shape rp-ppt-' + shape.type);
      node.style.left = (shape.x * 100).toFixed(3) + '%';
      node.style.top = (shape.y * 100).toFixed(3) + '%';
      node.style.width = (shape.w * 100).toFixed(3) + '%';
      node.style.height = (shape.h * 100).toFixed(3) + '%';
      if (shape.fill) node.style.background = shape.fill;
      if (shape.line) node.style.boxShadow = 'inset 0 0 0 1px ' + shape.line;
      if (shape.round) node.style.borderRadius = '8px';
      if (shape.type === 'image') {
        const img = makeEl('img');
        img.src = shape.src;
        img.alt = '';
        node.appendChild(img);
      } else if (shape.type === 'table' && shape.table) {
        const table = makeEl('table', 'rp-ppt-table');
        shape.table.forEach(function (row, ri) {
          const tr = document.createElement('tr');
          (row || []).forEach(function (value) {
            const td = makeEl(ri === 0 ? 'th' : 'td', null, value);
            td.style.fontSize = (14 * scale * 1.15).toFixed(3) + 'cqw';
            tr.appendChild(td);
          });
          table.appendChild(tr);
        });
        node.appendChild(table);
      } else if (shape.type === 'chart') {
        node.appendChild(makeEl('div', 'rp-ppt-chart', T('图表')));
      } else if (shape.type === 'text') {
        if (shape.anchor === 'middle') node.style.justifyContent = 'center';
        else if (shape.anchor === 'bottom') node.style.justifyContent = 'flex-end';
        (shape.paras || []).forEach(function (para) {
          const p = makeEl('p', 'rp-ppt-para');
          if (para.align) p.style.textAlign = para.align;
          if (para.level) p.style.paddingLeft = (para.level * 2.2) + '%';
          (para.runs || []).forEach(function (run) {
            const span = makeEl('span', null, run.t || '');
            if (run.b) span.style.fontWeight = '700';
            if (run.i) span.style.fontStyle = 'italic';
            if (run.c) span.style.color = run.c;
            if (run.f) span.style.fontFamily = '"' + run.f + '", "Microsoft YaHei", sans-serif';
            span.style.fontSize = ((run.sz || 18) * scale).toFixed(3) + 'cqw';
            p.appendChild(span);
          });
          if (!p.childNodes.length) p.appendChild(makeEl('span', null, ' '));
          node.appendChild(p);
        });
        if (S.pptMode === 'edit' && pptTextOf(shape)) {
          node.classList.add('rp-ppt-editable');
          node.contentEditable = 'true';
          node.spellcheck = false;
          node.dataset.slide = S.pptIndex;
          node.dataset.shape = shape.id;
          const original = pptTextOf(shape);
          node.addEventListener('input', function () {
            const text = node.innerText.replace(/\u00a0/g, ' ');
            const key = S.pptIndex + ':' + shape.id;
            if (text === original) delete S.pptEdits[key];
            else S.pptEdits[key] = text;
            S.pptDirty = Object.keys(S.pptEdits).length > 0;
            updatePreviewButtons();
          });
        }
      }
      stage.appendChild(node);
    });
  }

  function loadPptSlide(res, index, stage) {
    if (!res || !res.path || !stage) return;
    stage.classList.add('loading');
    call('pptx_slide', panelContext({ path: res.path, index: index })).then(function (out) {
      stage.classList.remove('loading');
      if (!out || !out.ok) { toast((out && out.error) || '读取幻灯片失败'); return; }
      S.pptIndex = out.index;
      S.pptData = out;
      renderPptStage(res, out, stage);
      const strip = document.querySelector('.rp-ppt-strip');
      if (strip) {
        Array.prototype.slice.call(strip.children).forEach(function (btn, i) {
          btn.classList.toggle('active', i === out.index);
        });
      }
    });
  }

  function buildPptStrip(res, strip, stage) {
    strip.innerHTML = '';
    const total = res.slides || 1;
    for (let i = 0; i < total; i++) {
      const btn = makeEl('button', 'rp-ppt-dot', String(i + 1));
      btn.type = 'button';
      btn.classList.toggle('active', i === S.pptIndex);
      btn.addEventListener('click', function () { loadPptSlide(res, i, stage); });
      strip.appendChild(btn);
    }
    strip.title = T('幻灯片');
  }

  async function openBrowser(url) {
    const target = String(url || '').trim();
    if (!target) {
      toast('请输入网址或本地 HTML 路径');
      return;
    }
    if (window.innerWidth < 900) {
      toast('窗口太窄，先放大窗口再看预览');
      return;
    }
    if ($('#rightPanel').hidden) {
      S.rpManualClosed = false;
      await openRightPanel();
    }
    const ws = ensureWorkspace('browser');
    let inner = activeInner(ws);
    if (!inner || inner.kind !== 'browser' || inner.url) inner = addBrowserTab(ws);
    inner.input.value = target;
    inner.open(target);
  }

  function renderPreview(res) {
    const box = $('#rpPreviewBody');
    box.innerHTML = '';
    box.classList.remove('editing', 'sheet-mode');
    if (res.kind === 'image') {
      const img = document.createElement('img');
      img.className = 'rp-image';
      img.src = res.data_url;
      img.addEventListener('click', function () { openLightbox(res.data_url); });
      box.appendChild(img);
    } else if (res.kind === 'markdown') {
      const md = document.createElement('div');
      md.className = 'md rp-md';
      md.innerHTML = renderMarkdown(res.content || '');
      box.appendChild(md);
    } else if (res.kind === 'pdf') {
      renderPdf(res);
    } else if (res.kind === 'docx') {
      renderDocx(res);
    } else if (res.kind === 'xlsx') {
      renderXlsx(res);
    } else if (res.kind === 'pptx') {
      renderPptx(res);
    } else if (res.kind === 'html') {
      const pre = document.createElement('pre');
      pre.className = 'rp-text rp-code';
      pre.textContent = res.content || '';
      box.appendChild(pre);
    } else if (res.kind === 'text') {
      const pre = document.createElement('pre');
      pre.className = 'rp-text';
      pre.textContent = res.content || '';
      box.appendChild(pre);
    } else {
      box.innerHTML = '<div class="rp-placeholder"><div class="rp-ph-title">该类型暂不支持预览</div>' +
        '<div class="rp-ph-sub">' + esc(res.name || '') + ' · ' + fmtSize(res.size) + '</div></div>';
    }
  }

  function showLocalPreview(res) {
    S.rpMode = 'preview';
    S.previewPath = '';
    S.previewData = null;
    S.editMode = false;
    S.mdDirty = false;
    S.mdDraft = null;
    setPreviewHead(res);
    $('#rpPreviewOpen').hidden = true;
    renderPreview(res);
    updatePreviewButtons();
    markTreeActive();
  }

  async function previewDropped(fileList) {
    const files = Array.prototype.slice.call(fileList || []);
    if (!files.length) return;
    const file = files[0];
    const name = file.name || '文件';
    const ext = name.split('.').pop().toLowerCase();
    if ((file.type || '').indexOf('image/') === 0) {
      const url = await readAsDataUrl(file);
      showLocalPreview({ kind: 'image', name: name, data_url: url });
    } else if (ext === 'html' || ext === 'htm') {
      const text = await readAsText(file);
      showLocalPreview({ kind: 'html', name: name, content: text.slice(0, 200000) });
    } else if (TEXT_EXT.indexOf(ext) >= 0) {
      const text = await readAsText(file);
      showLocalPreview({
        kind: (ext === 'md' || ext === 'markdown') ? 'markdown' : 'text',
        name: name,
        content: text.slice(0, 200000),
      });
    } else {
      toast('暂不支持预览该类型');
    }
  }

  /* ---------------- 图片灯箱 ---------------- */
  function openLightbox(src) {
    if (!src) return;
    S.embedSuppress = true;
    syncEmbeds();
    $('#lightboxImg').src = src;
    $('#lightbox').hidden = false;
  }

  function closeLightbox() {
    $('#lightbox').hidden = true;
    $('#lightboxImg').src = '';
    S.embedSuppress = false;
    syncEmbeds();
  }

  /* ---------------- 视图 ---------------- */
  function switchView(view) {
    S.view = view;
    ['chat', 'history', 'settings'].forEach(function (v) {
      const el = $('#view' + v.charAt(0).toUpperCase() + v.slice(1));
      if (el) el.hidden = v !== view;
    });
    Array.prototype.slice.call(document.querySelectorAll('.nav-item[data-view]')).forEach(function (b) {
      b.classList.toggle('active', b.dataset.view === view);
    });
    const skillsBtn = $('#skillsNavBtn');
    if (skillsBtn) skillsBtn.classList.remove('active');
    renderTitle();
    $('#newChatTopBtn').style.visibility = view === 'chat' ? 'visible' : 'hidden';
    const wsChip = $('#wsChip');
    if (wsChip) wsChip.hidden = view !== 'chat';
    if (view === 'history') loadHistory(S.histKind);
    if (view === 'settings') {
      loadSettings();
      refreshPerfStats(true);
      showSettingsPage(S.settingsPage || 'groupAccount');
    }
    if (view === 'chat') setTimeout(function () { $('#input').focus(); }, 30);
  }

  function renderTitle() {
    const text = S.view === 'chat' ? (S.sessionTitle === '新对话' ? T('新对话') : S.sessionTitle)
      : (S.view === 'history' ? T('历史') : T('设置'));
    $('#viewTitle').textContent = text || T('新对话');
    layoutTopbar();
  }

  /* 顶栏按可用宽度从右往左逐级收起，避免窄窗时与右侧窗口按钮重叠 */
  let topbarRaf = 0;
  function layoutTopbar() {
    const bar = $('#topbar');
    if (!bar) return;
    cancelAnimationFrame(topbarRaf);
    topbarRaf = requestAnimationFrame(function () {
      const left = bar.querySelector('.topbar-left');
      if (!left) return;
      bar.removeAttribute('data-compact');
      // 测量时禁止弹性压缩，否则标题与标签会先被挤瘦，收纳顺序就乱了
      bar.setAttribute('data-measuring', '1');
      let level = 0;
      while (level < 5 && left.scrollWidth > left.clientWidth + 1) {
        level += 1;
        bar.setAttribute('data-compact', String(level));
      }
      bar.removeAttribute('data-measuring');
    });
  }

  function playWinAnim() {
    const app = document.querySelector('.app');
    if (!app) return;
    app.classList.remove('win-anim');
    void app.offsetWidth;
    app.classList.add('win-anim');
    setTimeout(function () { app.classList.remove('win-anim'); }, 240);
  }

  function newChat() {
    if (S.streaming) {
      call('stop');
      finishRun();
    }
    S.sessionId = null;
    S.sessionTitle = '新对话';
    S.lastUserText = '';
    setActiveSkill(null);
    resetWorkspace();
    clearMessages();
    renderTodo([]);
    renderTitle();
    S.compressing = false;
    applyContextStats({ used: 0, limit: contextLimitValue(), percent: 0, summarized: false });
    switchView('chat');
    loadSideSessions();
    toast('已开始新对话');
  }

  /* ---------------- 工作区 ---------------- */
  function renderWorkspaceChip() {
    const chip = $('#wsChip');
    if (!chip) return;
    const name = $('#wsChipName');
    const has = !!S.workspace;
    chip.dataset.empty = has ? '0' : '1';
    chip.dataset.locked = S.workspaceLocked && has ? '1' : '0';
    name.textContent = has ? S.workspace : T('选择工作区');
    const title = has
      ? T('工作区') + '：' + S.workspace + (S.workspaceLocked ? '（' + T('已锁定') + '）' : '')
      : T('选择工作区');
    chip.title = title;
    chip.setAttribute('aria-label', title);
  }

  function setWorkspace(path, locked) {
    S.workspace = String(path || '');
    S.workspaceLocked = !!locked && !!S.workspace;
    renderWorkspaceChip();
    // 有工作区时右侧文件面板优先回到工作区树；没有工作区则回默认输出目录。
    if (S.rightOpen) loadTree();
  }

  function resetWorkspace() {
    S.workspace = '';
    S.workspaceLocked = false;
    renderWorkspaceChip();
    if (S.rightOpen) loadTree();
  }

  async function pickWorkspacePath() {
    const res = await call('pick_folder');
    return res && res.ok && res.path ? res.path : '';
  }

  async function onWorkspaceChip() {
    if (S.workspaceLocked && S.workspace) {
      toast('工作区已锁定，不能再修改');
      return;
    }
    const path = await pickWorkspacePath();
    if (!path) return;
    if (S.sessionId) {
      const res = await call('workspace_set', { session_id: S.sessionId, workspace: path });
      if (!res || !res.ok) {
        toast(res && res.error ? res.error : '设置失败');
        return;
      }
    }
    setWorkspace(path, true);
    toast('已设置工作区');
  }

  async function requestNewChat() {
    // 直接调用系统文件夹选择器；取消即视为跳过，按无工作区开始。
    const path = await pickWorkspacePath();
    newChat();
    if (path) setWorkspace(path, true);
  }

  function clearChat() {
    if (S.streaming) call('stop');
    clearMessages();
    renderTodo([]);
    toast('已清空界面');
  }

  /* ---------------- 侧栏 ---------------- */
  function relativeTime(text) {
    const raw = String(text || '').trim();
    if (!raw) return '';
    const t = new Date(raw.replace(' ', 'T'));
    if (isNaN(t.getTime())) return raw.slice(0, 10);
    const diff = Date.now() - t.getTime();
    if (diff < 60 * 1000) return T('刚刚');
    if (diff < 3600 * 1000) return TF('{n} 分钟', { n: Math.floor(diff / 60000) });
    if (diff < 24 * 3600 * 1000) return TF('{n} 小时', { n: Math.floor(diff / 3600000) });
    if (diff < 7 * 24 * 3600 * 1000) return TF('{n} 天', { n: Math.floor(diff / 86400000) });
    return raw.slice(0, 10);
  }

  async function loadSideSessions() {
    const res = await call('history_list', { kind: 'sessions' });
    if (!res || !res.ok) return;
    S.sideSessions = res.items || [];
    S.sideLoaded = true;
    renderSideSessions();
  }

  const SESSION_SORTS = ['recent', 'created', 'az', 'za', 'workspace'];

  function sessionSortMode() {
    const mode = String(S.sessionSort || 'recent');
    return SESSION_SORTS.indexOf(mode) >= 0 ? mode : 'recent';
  }

  function sessionTitle(it) {
    return String((it && it.title) || T('新对话'));
  }

  function sessionStamp(it, key) {
    const fallback = key === 'created_at' ? 'updated_at' : 'created_at';
    return String((it && (it[key] || it[fallback])) || '');
  }

  function compareSessionTitle(a, b) {
    const left = sessionTitle(a);
    const right = sessionTitle(b);
    try {
      return left.localeCompare(right, 'zh-Hans-CN', { numeric: true, sensitivity: 'base' });
    } catch (e) {
      return left < right ? -1 : (left > right ? 1 : 0);
    }
  }

  function sortSideSessions(items) {
    const list = (items || []).slice();
    const mode = sessionSortMode();
    if (mode === 'created') {
      list.sort(function (a, b) {
        return sessionStamp(b, 'created_at').localeCompare(sessionStamp(a, 'created_at'));
      });
    } else if (mode === 'az' || mode === 'za') {
      list.sort(function (a, b) {
        return mode === 'az' ? compareSessionTitle(a, b) : -compareSessionTitle(a, b);
      });
    } else {
      list.sort(function (a, b) {
        return sessionStamp(b, 'updated_at').localeCompare(sessionStamp(a, 'updated_at'));
      });
    }
    return list;
  }

  function workspaceName(path) {
    const text = String(path || '').replace(/[\\/]+$/, '');
    if (!text) return T('未选择工作区');
    const parts = text.split(/[\\/]/);
    return parts[parts.length - 1] || text;
  }

  function sideSessionRow(it) {
    const row = document.createElement('div');
    row.className = 'side-item' + (String(it.id) === String(S.sessionId) ? ' active' : '');
    const stamp = sessionSortMode() === 'created' ? it.created_at : it.updated_at;
    row.innerHTML =
      '<span class="side-item-title">' + esc(it.title || T('新对话')) + '</span>' +
      '<span class="side-item-time">' + esc(relativeTime(stamp)) + '</span>' +
      '<button class="side-item-del" title="' + esc(T('删除')) + '">×</button>';
    row.addEventListener('click', function (e) {
      if (e.target.closest('.side-item-del')) return;
      if (String(it.id) === String(S.sessionId) && S.view === 'chat') return;
      openSession(it.id);
      if (window.innerWidth < 900) setSidebar(true);
    });
    row.querySelector('.side-item-del').addEventListener('click', async function (e) {
      e.stopPropagation();
      await call('history_delete', { id: it.id });
      if (String(it.id) === String(S.sessionId)) newChat();
      loadSideSessions();
    });
    return row;
  }

  function renderSideSessions() {
    const box = $('#sideSessions');
    if (!box) return;
    const items = S.sideSessions || [];
    if (!items.length) {
      box.innerHTML = '<div class="side-empty">' + T('还没有对话') + '</div>';
      return;
    }
    box.innerHTML = '';
    const mode = sessionSortMode();
    if (mode !== 'workspace') {
      sortSideSessions(items).forEach(function (it) {
        box.appendChild(sideSessionRow(it));
      });
      return;
    }
    // 工作区分类：按工作区聚合，组内按最近活跃排序，组之间用分隔线隔开。
    const groups = new Map();
    items.forEach(function (it) {
      const key = String(it.workspace || '');
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(it);
    });
    const ordered = Array.from(groups.entries());
    ordered.sort(function (a, b) {
      if (!a[0]) return 1;
      if (!b[0]) return -1;
      const left = workspaceName(a[0]);
      const right = workspaceName(b[0]);
      try {
        return left.localeCompare(right, 'zh-Hans-CN', { numeric: true, sensitivity: 'base' });
      } catch (e) {
        return left < right ? -1 : 1;
      }
    });
    ordered.forEach(function (entry) {
      const path = entry[0];
      const group = document.createElement('div');
      group.className = 'side-group';
      const label = document.createElement('div');
      label.className = 'side-group-label';
      if (path) label.title = path;
      label.innerHTML =
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">' +
        '<path d="M3.5 7.5A2 2 0 0 1 5.5 5.5h4l2 2h7a2 2 0 0 1 2 2v7.5a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/></svg>' +
        '<span class="side-group-name">' + esc(workspaceName(path)) + '</span>' +
        '<span class="side-group-count">' + entry[1].length + '</span>';
      group.appendChild(label);
      entry[1].slice().sort(function (a, b) {
        return sessionStamp(b, 'updated_at').localeCompare(sessionStamp(a, 'updated_at'));
      }).forEach(function (it) {
        group.appendChild(sideSessionRow(it));
      });
      box.appendChild(group);
    });
  }

  function syncSessionSortMenu() {
    const menu = $('#sessionSortMenu');
    if (!menu) return;
    const mode = sessionSortMode();
    Array.prototype.slice.call(menu.querySelectorAll('[data-sort]')).forEach(function (row) {
      row.dataset.selected = row.dataset.sort === mode ? '1' : '0';
    });
  }

  function closeSessionSortMenu() {
    const menu = $('#sessionSortMenu');
    if (menu) menu.hidden = true;
  }

  function toggleSessionSortMenu() {
    const menu = $('#sessionSortMenu');
    if (!menu) return;
    menu.hidden = !menu.hidden;
    if (!menu.hidden) syncSessionSortMenu();
  }

  function setSidebar(collapsed, transient) {
    const app = $('#app');
    app.classList.toggle('collapsed', !!collapsed);
    if (!transient) {
      try { localStorage.setItem('nexus.sidebar', collapsed ? 'collapsed' : 'expanded'); } catch (e) { /* ignore */ }
    }
    // 展开左栏时若放不下对话区最小宽度，就收起右栏
    if (!collapsed && window.innerWidth <= 1100 && S.rightOpen) closeRightPanel();
  }

  function toggleSidebar() {
    setSidebar(!$('#app').classList.contains('collapsed'));
  }

  /* ---------------- 历史 ---------------- */
  async function loadHistory(kind) {
    S.histKind = kind;
    Array.prototype.slice.call(document.querySelectorAll('#histTabs .seg-btn')).forEach(function (b) {
      b.classList.toggle('active', b.dataset.kind === kind);
    });
    const list = $('#historyList');
    list.innerHTML = '<div class="hist-empty">' + T('加载中…') + '</div>';
    const res = kind === 'schedules'
      ? await call('schedule_list')
      : await call('history_list', { kind: kind });
    if (!res || !res.ok) { list.innerHTML = '<div class="hist-empty">' + T('加载失败') + '</div>'; return; }
    const items = res.items || [];
    if (!items.length) {
      list.innerHTML = '<div class="hist-empty">' + T('还没有记录') + '</div>';
      return;
    }
    list.innerHTML = '';
    items.forEach(function (it) {
      const row = document.createElement('div');
      row.className = 'hist-item';
      if (kind === 'sessions') {
        row.innerHTML = '<button class="hist-del" title="' + esc(T('删除')) + '">×</button>' +
          '<div class="hist-title">' + esc(it.title || T('新对话')) + '</div>' +
          '<div class="hist-sub"><span>' + esc(it.updated_at || '') + '</span><span>' + (it.msg_count || 0) + ' ' + T('条消息') + '</span></div>';
        row.querySelector('.hist-del').addEventListener('click', async function (e) {
          e.stopPropagation();
          await call('history_delete', { id: it.id });
          if (String(it.id) === String(S.sessionId)) newChat();
          loadHistory('sessions');
          loadSideSessions();
        });
        row.addEventListener('click', function () { openSession(it.id); });
      } else if (kind === 'files') {
        row.innerHTML = '<div class="hist-title">' + esc(it.name || it.path) + '</div>' +
          '<div class="hist-sub"><span>' + esc(it.created_at || '') + '</span><span>' + fmtSize(it.size) + '</span></div>' +
          '<div class="hist-sub"><span style="direction:rtl;text-align:left;overflow:hidden;text-overflow:ellipsis;">' + esc(it.path || '') + '</span></div>';
        row.addEventListener('click', function () { previewFile(it.path); });
      } else if (kind === 'tools') {
        row.innerHTML = '<div class="hist-title">' + esc(toolLabel(it.tool)) +
          ' <span style="color:' + (it.ok ? 'var(--success)' : 'var(--error)') + ';font-size:11px;">' + (it.ok ? T('成功') : T('失败')) + '</span></div>' +
          '<div class="hist-sub"><span>' + esc(it.created_at || '') + '</span><span>' + (it.ms || 0) + 'ms</span></div>' +
          '<div class="hist-sub"><span>' + esc((it.summary || '').slice(0, 80)) + '</span></div>';
      } else if (kind === 'schedules') {
        const once = !!it.once;
        const when = once
          ? (it.enabled ? TF('延时任务 · 下次 {time}', { time: it.next_run || '' }) : T('已完成'))
          : TF('每 {n} 分钟', { n: it.interval_minutes || 0 });
        const moment = once
          ? (it.enabled ? T('一次性') : TF('执行于 {time}', { time: it.last_run || '—' }))
          : TF('下次 {time}', { time: it.next_run || '—' });
        row.innerHTML = '<button class="hist-del" title="' + esc(T('删除')) + '">×</button>' +
          (once ? '' : '<button class="mini-btn hist-toggle" style="float:right;margin-left:4px;">' +
            (it.enabled ? T('暂停') : T('启用')) + '</button>') +
          '<div class="hist-title">' + esc(it.title || T('定时任务')) + '</div>' +
          '<div class="hist-sub"><span>' + esc(when) + '</span>' +
          '<span>' + esc(moment) + '</span></div>' +
          '<div class="hist-sub"><span>' + esc((it.prompt || '').slice(0, 90)) + '</span></div>' +
          '<div class="hist-sub"><span>' + esc((it.last_result || T('尚未运行')).slice(0, 90)) + '</span></div>';
        row.querySelector('.hist-del').addEventListener('click', async function (e) {
          e.stopPropagation();
          await call('schedule_delete', { id: it.id });
          loadHistory('schedules');
        });
        const toggle = row.querySelector('.hist-toggle');
        if (toggle) {
          toggle.addEventListener('click', async function (e) {
            e.stopPropagation();
            await call('schedule_toggle', { id: it.id, enabled: !it.enabled });
            loadHistory('schedules');
          });
        }
      }
      list.appendChild(row);
    });
  }

  let sessionLoadSeq = 0;

  function showHistoryLoading() {
    hideHistoryLoading();
    hideEmpty();
    const box = threadEl();
    if (!box) return;
    const el = document.createElement('div');
    el.className = 'history-loading';
    el.id = 'historyLoading';
    el.innerHTML = '<span class="spinner"></span>' +
      '<span class="history-loading-text">' + T('正在提取历史记录…') + '</span>';
    box.appendChild(el);
    scrollBottom(true);
  }

  function updateHistoryLoading(loaded, total) {
    const el = $('#historyLoading .history-loading-text');
    if (!el) return;
    const n = Number(loaded) || 0;
    if (total) {
      el.textContent = TF('正在提取历史记录… {n}/{total}', {
        n: n, total: Number(total) || 0,
      });
    } else {
      el.textContent = TF('正在提取历史记录… 已加载 {n} 条', { n: n });
    }
  }

  function hideHistoryLoading() {
    const el = $('#historyLoading');
    if (el) el.remove();
  }

  async function openSession(id) {
    const seq = ++sessionLoadSeq;
    const firstPage = await call('history_get', { id: id, limit: 200 });
    // 快速连续打开会话时，只接受最后一次请求的结果，避免旧响应覆盖新会话。
    if (seq !== sessionLoadSeq) return;
    if (!firstPage || !firstPage.ok) {
      toast(firstPage && firstPage.error ? firstPage.error : '打开失败');
      return;
    }
    if (S.streaming) {
      // 切换会话时先收掉当前生成，否则回放会复用流式气泡，消息顺序会乱。
      await call('stop');
      finishRun();
    }
    clearMessages();
    S.sessionId = firstPage.session.id;
    S.sessionTitle = firstPage.session.title || '新对话';
    setWorkspace(firstPage.session.workspace || '', !!firstPage.session.workspace);
    S.lastUserText = '';
    // 分段提取全部历史：先显示加载动画，再逐页向更早翻，最后一次性按顺序回放。
    showHistoryLoading();
    let rows = (firstPage.messages || []).slice();
    const total = Number(firstPage.total) || rows.length;
    updateHistoryLoading(rows.length, total);
    let hasMore = !!firstPage.has_more;
    let beforeId = Number(firstPage.oldest_id) || 0;
    let pages = 1;
    while (hasMore && beforeId > 0) {
      const page = await call('history_get', {
        id: id, before_id: beforeId, limit: 200,
      });
      if (seq !== sessionLoadSeq) { hideHistoryLoading(); return; }
      if (!page || !page.ok) break;
      const older = page.messages || [];
      rows = older.concat(rows);
      updateHistoryLoading(rows.length, total);
      hasMore = !!page.has_more;
      const next = Number(page.oldest_id) || (older[0] && older[0].id) || 0;
      if (!next || next === beforeId) break;
      beforeId = next;
      pages += 1;
    }
    hideHistoryLoading();
    if (!rows.length) showEmpty();
    const first = rows[0] || {};
    const last = rows[rows.length - 1] || {};
    call('log_js', 'UI-DIAG: 历史回放 sid=' + id + ' n=' + rows.length +
      ' pages=' + pages + ' total=' + total +
      ' first=' + (first.id || '-') + '/' + (first.role || '-') +
      ' last=' + (last.id || '-') + '/' + (last.role || '-'));
    rows.forEach(function (m) {
      if (m.role === 'user') {
        const skillName = m.meta && m.meta.skill_name;
        const savedAttachments = (m.meta && m.meta.attachments) || [];
        const displayAttachments = savedAttachments.map(function (a) {
          if (a.type === 'image') {
            const data = a.data || a.base64 || '';
            return { type: 'image', data_url: a.data_url || (data.indexOf('data:') === 0 ? data : 'data:image/png;base64,' + data) };
          }
          return { type: 'file', name: a.name || T('文本附件') };
        });
        addUser(m.content || '', displayAttachments, skillName ? { name: skillName } : null);
        S.lastUserText = m.content || S.lastUserText;
      } else if (m.role === 'assistant') {
        const calls = m.meta && m.meta.tool_calls;
        if (!m.content && !(calls && calls.length)) return;
        const item = ensureAssistant(null);
        item.raw = m.content || '';
        item.md.innerHTML = renderMarkdown(item.raw);
        if (m.meta && m.meta.reasoning && item.reason) {
          item.reason.hidden = false;
          const textEl = item.reason.querySelector('.reasoning-text');
          if (textEl) textEl.textContent = m.meta.reasoning;
        }
        if (item.tok) {
          const usage = m.meta && m.meta.usage;
          const real = usageFooter(usage);
          if (real) {
            item.tok.textContent = real;
            item.tok.title = usageTitle(usage);
          } else {
            item.tok.textContent = '~' + estTokens(item.raw) + ' tok';
          }
        }
        if (calls && calls.length) {
          const note = document.createElement('div');
          note.className = 'tool-restored';
          note.textContent = '调用工具：' + calls.join('、');
          item.wrap.querySelector('.msg-main').appendChild(note);
        }
        S.current = item;
      } else if (m.role === 'tool') {
        // 工具调用详情挂在最近的助手气泡里，展开可看参数与完整结果。
        const meta = m.meta || {};
        const host = (S.current && S.current.wrap && S.current.wrap.isConnected)
          ? S.current : ensureAssistant(null);
        const box = document.createElement('details');
        box.className = 'tool-restored';
        const head = document.createElement('summary');
        head.textContent = (meta.tool || '工具') +
          (meta.ok === false ? ' · 失败' : ' · 完成') +
          (meta.ms ? ' · ' + meta.ms + 'ms' : '');
        box.appendChild(head);
        const pre = document.createElement('pre');
        pre.textContent = (meta.args ? '参数：' + meta.args + '\n\n' : '') +
          String(m.content || '');
        box.appendChild(pre);
        host.main.insertBefore(box, host.actions || null);
      }
    });
    // 历史会话不再回放所有产出文件卡片（那是持久记录，容易和“本轮改动”混淆）；
    // 文件仍可在历史页和右侧文件面板里查看。
    switchView('chat');
    renderTitle();
    loadSideSessions();
    S.compressing = false;
    setCompressStatus('', '');
    refreshContextStats(S.sessionId);
    scrollBottom(true);
  }

  function fmtSize(size) {
    const n = Number(size) || 0;
    if (n < 1024) return n + ' B';
    if (n < 1024 * 1024) return (n / 1024).toFixed(1) + ' KB';
    return (n / 1024 / 1024).toFixed(1) + ' MB';
  }

  // 文件树里的紧凑尺寸，给文件名多留点宽度
  function fmtSizeShort(size) {
    const n = Number(size) || 0;
    if (n < 1024) return n + ' B';
    if (n < 1024 * 1024) return Math.round(n / 1024) + 'K';
    return (n / 1024 / 1024).toFixed(1) + 'M';
  }

  /* ---------------- 设置 ---------------- */
  function paintAvatar(el, data, custom) {
    if (!el) return;
    if (custom && data) {
      el.classList.add('has-image');
      el.style.backgroundImage = 'url("' + data + '")';
    } else {
      el.classList.remove('has-image');
      el.style.backgroundImage = '';
    }
  }

  function applyAssistantName(name) {
    S.assistantName = String(name || '').trim() || 'Nexus';
    const avatar = $('#modeAvatar');
    if (avatar) avatar.title = S.assistantName;
    renderAssistantGreeting();
  }

  function renderAssistantGreeting() {
    const el = $('#emptyGreeting');
    if (el) el.textContent = TF('我是{name}，有什么可以帮你？', { name: S.assistantName || 'Nexus' });
  }

  function applyProfile(profile) {
    if (!profile) return;
    S.profile = {
      name: profile.name || '',
      avatar: profile.avatar === 'custom' ? 'custom' : 'default',
      color: profile.color || 'blue',
      avatarData: profile.avatar_data || '',
    };
    S.profileDraft = {
      name: S.profile.name,
      avatar: S.profile.avatar,
      color: S.profile.color,
      avatarData: '',
    };
    const custom = S.profile.avatar === 'custom' && !!S.profile.avatarData;
    paintAvatar($('#modeAvatar'), S.profile.avatarData, custom);
    paintAvatar($('#profilePreview'), S.profile.avatarData, custom);
    const nameInput = $('#setProfileName');
    if (nameInput && document.activeElement !== nameInput) nameInput.value = S.profile.name;
    const identity = $('#profileIdentity');
    if (identity) {
      identity.textContent = S.profile.name
        ? T('本地用户') + ' · ' + S.profile.name
        : T('本地用户');
    }
  }

  function setAccent(accent) {
    S.accent = accent || 'blue';
    document.documentElement.setAttribute('data-accent', S.accent);
    Array.prototype.slice.call(document.querySelectorAll('#accentPicker .color-choice')).forEach(function (btn) {
      btn.classList.toggle('active', btn.dataset.color === S.accent);
    });
  }

  function applyState(st) {
    if (!st) return;
    S.settings = st.settings || S.settings;
    S.scenes = st.scenes || S.scenes;
    const s = st.settings || {};
    if (st.settings) applyAppearance(st.settings);
    if (st.language && window.NexusI18n) window.NexusI18n.setLang(st.language);
    if (st.assistant_name || s.assistant_name) applyAssistantName(st.assistant_name || s.assistant_name);
    if (st.accent || s.accent) setAccent(st.accent || s.accent);
    if (st.profile || s.profile) applyProfile(st.profile || s.profile);
    if (st.theme || s.theme) setTheme(st.theme || s.theme);
    if (st.mode || s.mode) setMode(st.mode || s.mode);
    if (st.version) $('#aboutVersion').textContent = 'v' + st.version;
    if (st.data_dir) $('#aboutData').textContent = st.data_dir;
    if (s.update_info && s.update_info.has_update) showUpdate(s.update_info);
    if (st.scenes) renderScenes(st.scenes);
    if (st.settings) syncModelMenu();
    if (st.settings && S.view === 'settings') loadSettings(st.settings);
  }

  const MODE_META = {
    safe: { side: '安全模式', color: 'var(--success)' },
    supervised: { side: '受限制', color: 'var(--accent)' },
    full: { side: '完全访问', color: 'var(--warn)' },
  };

  function setMode(mode) {
    if (mode === 'online' || mode === 'pro') mode = 'supervised';
    const meta = MODE_META[mode] || MODE_META.supervised;
    const sideText = $('#sideModeBtn .side-mode-text');
    if (sideText) {
      sideText.dataset.i18n = meta.side;
      sideText.textContent = T(meta.side);
    }
    const dot = $('#sideModeBtn .side-mode-dot');
    if (dot) dot.style.background = meta.color;
  }

  /* ---------------- 顶栏当前操作 ----------------
     顶栏不再显示运行模式，改为实时显示模型正在做什么。
     依据工具调用与流式事件切换，空闲时回到「空闲」。 */
  const ACTIVITY_MAP = {
    fs_read: ['读取文件', 'read'],
    fs_list: ['读取目录', 'read'],
    fs_search: ['搜索文件', 'read'],
    fs_glob: ['查找文件', 'read'],
    office_read: ['读取文档', 'read'],
    fs_write: ['写入文件', 'write'],
    fs_edit: ['修改文件', 'write'],
    fs_delete: ['删除文件', 'write'],
    docx_write: ['生成 Word', 'write'],
    xlsx_write: ['生成 Excel', 'write'],
    pptx_write: ['生成 PPT', 'write'],
    html_to_pptx: ['生成 PPT', 'write'],
    office_edit: ['编辑文档', 'write'],
    shell_exec: ['执行命令', 'cmd'],
    shell_run: ['执行命令', 'cmd'],
    web_search: ['联网搜索', 'net'],
    web_fetch: ['读取网页', 'net'],
    subagent: ['子代理', 'read'],
    screenshot_capture: ['屏幕截图', 'screen'],
    app_focus_capture: ['屏幕截图', 'screen'],
    ui_windows: ['查看窗口', 'screen'],
    ui_tree: ['读取界面', 'screen'],
    ui_find: ['查找控件', 'screen'],
    ui_act: ['操作界面', 'screen'],
    release_control: ['交还控制权', 'screen'],
    computer_status: ['查看模型电脑', 'screen'],
    computer_preflight: ['检查模型电脑', 'screen'],
    computer_prepare_runtime: ['准备运行环境', 'cmd'],
    computer_enable: ['启用模型电脑', 'app'],
    computer_start: ['启动模型电脑', 'screen'],
    computer_exec: ['电脑内执行', 'cmd'],
    computer_files: ['管理电脑文件', 'write'],
    computer_pointer: ['操作电脑指针', 'screen'],
    computer_keyboard: ['发送电脑快捷键', 'screen'],
    computer_ui_windows: ['查看电脑窗口', 'screen'],
    computer_ui_tree: ['读取电脑界面', 'screen'],
    computer_ui_find: ['查找电脑控件', 'screen'],
    computer_ui_act: ['操作电脑界面', 'screen'],
    computer_screenshot: ['截取电脑画面', 'screen'],
    computer_stop: ['关闭并清除电脑', 'screen'],
    computer_export: ['导出电脑文件', 'app'],
    sandbox_status: ['查看模型电脑', 'screen'],
    sandbox_preflight: ['检查模型电脑', 'screen'],
    sandbox_enable: ['启用沙箱功能', 'app'],
    sandbox_start: ['启动模型电脑', 'screen'],
    sandbox_exec: ['电脑内执行', 'cmd'],
    sandbox_ui_windows: ['查看电脑窗口', 'screen'],
    sandbox_ui_tree: ['读取电脑界面', 'screen'],
    sandbox_ui_find: ['查找电脑控件', 'screen'],
    sandbox_ui_act: ['操作电脑界面', 'screen'],
    sandbox_screenshot: ['截取电脑画面', 'screen'],
    sandbox_stop: ['关闭并清除电脑', 'screen'],
    sandbox_export: ['导出电脑文件', 'app'],
    app_open: ['打开文件', 'app'],
    app_launch: ['打开程序', 'app'],
    skill_use: ['读取技能', 'skill'],
    todo_write: ['更新任务', 'skill'],
    memory_save: ['写入记忆', 'skill'],
    memory_forget: ['整理记忆', 'skill'],
    schedule_task: ['创建定时任务', 'skill'],
    list_schedules: ['查看定时任务', 'skill'],
    cancel_schedule: ['取消定时任务', 'skill'],
    plugin_list: ['查看插件', 'skill'],
    plugin_create: ['创建插件', 'skill'],
    usage_report: ['统计用量', 'skill'],
    provider_balance: ['查询余额', 'skill'],
    ask_user: ['等待回答', 'ask'],
    notify_user: ['发送通知', 'ask'],
    net_diag: ['网络诊断', 'sys'],
    proc_list: ['查看进程', 'sys'],
    sys_info: ['读取系统信息', 'sys'],
    service_list: ['查看服务', 'sys'],
  };

  function setActivity(label, kind, force) {
    const text = label || '空闲';
    const cls = kind || 'idle';
    if (!force && S.activity === text && S.activityKind === cls) return;
    S.activity = text;
    S.activityKind = cls;
    const badge = $('#modeBadge');
    if (!badge) return;
    badge.dataset.activity = cls;
    const slot = $('#modeBadgeText');
    if (slot) slot.textContent = T(text);
    const tip = TF('当前操作：{name}', { name: T(text) });
    badge.title = tip;
    badge.setAttribute('aria-label', tip);
  }

  function setToolActivity(evt) {
    const name = (evt && evt.name) || '';
    const custom = evt && evt.activity ? String(evt.activity).trim() : '';
    if (custom) { setActivity(custom, 'plugin'); return; }
    const hit = ACTIVITY_MAP[name];
    if (hit) { setActivity(hit[0], hit[1]); return; }
    if (evt && evt.origin && evt.origin !== 'core') {
      setActivity(name ? TF('插件 · {name}', { name: name }) : '插件', 'plugin');
      return;
    }
    setActivity(name || '调用工具', 'skill');
  }

  function loadSettings(st) {
    const data = st || S.settings || {};
    if (!data || (!data.base_url && !data.model && !data.context_limit)) {
      call('settings_get').then(function (res) {
        if (res) loadSettings(res);
      });
      return;
    }
    S.settings = data;
    applyAppearance(data);
    if ($('#setThinking')) {
      const think = String(data.thinking || 'auto').toLowerCase();
      $('#setThinking').value = ['auto', 'enabled', 'disabled'].indexOf(think) >= 0 ? think : 'auto';
    }
    if ($('#setEffort')) $('#setEffort').value = data.reasoning_effort || 'high';
    if ($('#setTimeout')) $('#setTimeout').value = data.timeout || 90;
    if ($('#setMaxTokens')) $('#setMaxTokens').value = Number(data.max_tokens) >= 98304 ? '131072' : '65536';
    if ($('#setAssistantName')) $('#setAssistantName').value = data.assistant_name || 'Nexus';
    if ($('#setOut')) $('#setOut').value = data.output_dir || '';
    if ($('#setTheme')) $('#setTheme').value = data.theme || 'light';
    if ($('#setHotkey')) $('#setHotkey').value = data.hotkey || 'ctrl+alt+space';
    if ($('#setVoiceHotkey')) $('#setVoiceHotkey').value = data.voice_hotkey || 'ctrl+alt+v';
    if ($('#setAutostart')) $('#setAutostart').checked = !!data.autostart;
    if ($('#setMode')) $('#setMode').value = data.mode || 'supervised';
    if ($('#setNotifyDone')) $('#setNotifyDone').checked = data.notify_done !== false;
    if ($('#setShowApiErrors')) $('#setShowApiErrors').checked = data.show_api_errors !== false;
    if ($('#setContextCompress')) $('#setContextCompress').checked = data.context_compress !== false;
    if ($('#setUpdateRepo')) $('#setUpdateRepo').value = data.update_repo || '';
    if ($('#setUpdateBase')) $('#setUpdateBase').value = data.update_base_url || '';
    if ($('#setUpdateAuto')) $('#setUpdateAuto').checked = data.update_auto_check !== false;
    if ($('#setSkillsAuto')) $('#setSkillsAuto').checked = data.skills_auto !== false;
    if ($('#setMemoryEnabled')) $('#setMemoryEnabled').checked = data.memory_enabled !== false;
    if ($('#setPluginsEnabled')) $('#setPluginsEnabled').checked = data.plugins_enabled !== false;
    if ($('#setPluginsAllowUser')) $('#setPluginsAllowUser').checked = data.plugins_allow_user !== false;
    if ($('#setPluginsAutoload')) $('#setPluginsAutoload').checked = data.plugins_autoload !== false;
    if ($('#setPluginsAllowUi')) $('#setPluginsAllowUi').checked = data.plugins_allow_ui !== false;
    if ($('#setPluginsIdle')) $('#setPluginsIdle').value = data.plugins_idle_seconds || 180;
    if ($('#setGameGuard')) $('#setGameGuard').checked = data.game_guard !== false;
    if ($('#setGamePrompt')) $('#setGamePrompt').checked = data.game_prompt !== false;
    if ($('#setGameAuto')) $('#setGameAuto').checked = !!data.game_auto_optimize;
    if ($('#setLanguage')) $('#setLanguage').value = data.language || 'zh';
    if (data.profile) applyProfile(data.profile);
    const limit = Number(data.context_limit || 131072) >= 600000 ? 1048576 : 131072;
    S.contextLimit = limit;
    if ($('#setContextPreset')) $('#setContextPreset').value = String(limit);
    if (data.accent) setAccent(data.accent);
    renderProviderGrid();
    syncModelMenu();
    if (S.sessionId) refreshContextStats();
    else { S.contextTokens = 0; S.contextPercent = 0; updateContextUsage(); updateStatusBar(); }
    refreshVoiceStatus();
  }

  /* ---------------- 技能 ---------------- */
  function setActiveSkill(skill) {
    S.activeSkill = skill ? { id: skill.id, name: skill.name } : null;
    renderSkillBar();
  }

  function renderSkillBar() {
    const bar = $('#skillBar');
    if (!bar) return;
    if (!S.activeSkill) {
      bar.hidden = true;
      bar.innerHTML = '';
      return;
    }
    bar.hidden = false;
    bar.innerHTML = '<span class="skill-chip"><b>' + esc(S.activeSkill.name) +
      '</b><button type="button" id="skillChipClear" data-i18n-title="移除技能" title="移除技能" aria-label="移除技能">×</button></span>';
    const clear = $('#skillChipClear');
    if (clear) clear.addEventListener('click', function () { setActiveSkill(null); });
  }

  function renderPlusSkills() {
    const box = $('#plusSkillList');
    if (!box) return;
    const skills = (S.skills || []).filter(function (s) { return s.enabled; });
    const title = $('#plusSkillTitle');
    const sep = $('#plusSkillSep');
    if (title) title.hidden = !skills.length;
    if (sep) sep.hidden = !skills.length;
    if (!skills.length) {
      box.innerHTML = '';
      return;
    }
    const active = S.activeSkill ? S.activeSkill.id : '';
    box.innerHTML = skills.map(function (s) {
      return '<button class="menu-row" data-skill="' + esc(s.id) + '"' +
        (s.id === active ? ' data-selected="1"' : '') +
        ' title="' + esc(s.description || s.when_to_use || s.name) + '">' +
        '<span class="trig-icon">✦</span><span>' + esc(s.name) + '</span>' +
        '<b class="menu-check"></b>' +
        '</button>';
    }).join('');
    Array.prototype.slice.call(box.querySelectorAll('.menu-row')).forEach(function (row) {
      row.addEventListener('click', function () {
        const id = row.dataset.skill;
        let picked = null;
        for (let i = 0; i < skills.length; i++) {
          if (skills[i].id === id) { picked = skills[i]; break; }
        }
        closeMenus();
        if (!picked) return;
        setActiveSkill(picked);
        toast(TF('已选择技能：{name}', { name: picked.name }));
        $('#input').focus();
      });
    });
  }

  async function loadSkills() {
    const res = await call('skills', 'list');
    if (res && res.ok) S.skills = res.items || [];
    if (res && res.dir) S.skillsDir = res.dir;
    renderSkills();
    renderPlusSkills();
  }

  function skillSourceLabel(skill) {
    return skill.source === 'builtin' ? T('内置') : T('我的');
  }

  function renderSkills() {
    const box = $('#skillList');
    if (!box) return;
    const count = $('#skillCount');
    if (count) count.textContent = S.skills.length ? String(S.skills.length) : '';
    if (!S.skills.length) {
      box.innerHTML = '<div class="skill-empty">' + T('还没有技能。新建一个，或把 SKILL.md 放进技能目录。') + '</div>';
      return;
    }
    box.innerHTML = S.skills.map(function (s) {
      const desc = s.description || s.when_to_use || '';
      const when = s.when_to_use && s.description ? s.when_to_use : '';
      return '<div class="skill-card" data-id="' + esc(s.id) + '">' +
        '<div class="skill-head">' +
          '<span class="skill-name">' + esc(s.name) + '</span>' +
          '<span class="skill-src">' + esc(skillSourceLabel(s)) + '</span>' +
          '<div class="skill-actions">' +
            '<label class="skill-toggle"><input type="checkbox" data-act="toggle"' +
              (s.enabled ? ' checked' : '') + '><i></i></label>' +
            '<button class="icon-btn" data-act="edit" title="' + T('编辑') + '" aria-label="' + T('编辑') + '">✎</button>' +
            (s.source === 'user'
              ? '<button class="icon-btn" data-act="delete" title="' + T('删除') + '" aria-label="' + T('删除') + '">×</button>'
              : '') +
          '</div>' +
        '</div>' +
        (desc ? '<p class="skill-desc">' + esc(desc) + '</p>' : '') +
        (when ? '<p class="skill-when">' + T('什么时候用：') + esc(when) + '</p>' : '') +
      '</div>';
    }).join('');
    Array.prototype.slice.call(box.querySelectorAll('[data-act]')).forEach(function (el) {
      el.addEventListener('change', function () {
        if (el.dataset.act !== 'toggle') return;
        toggleSkill(el.closest('.skill-card').dataset.id, el.checked);
      });
      el.addEventListener('click', function (e) {
        const card = el.closest('.skill-card');
        if (!card) return;
        const id = card.dataset.id;
        if (el.dataset.act === 'edit') {
          e.preventDefault();
          openSkillEditor(S.skills.filter(function (s) { return s.id === id; })[0]);
        } else if (el.dataset.act === 'delete') {
          e.preventDefault();
          deleteSkill(id);
        }
      });
    });
  }

  function openSkillEditor(skill) {
    S.editingSkill = skill || null;
    $('#skillModalTitle').textContent = skill ? T('编辑技能') : T('新建技能');
    $('#skillName').value = skill ? skill.name : '';
    $('#skillDesc').value = skill ? (skill.description || '') : '';
    $('#skillWhen').value = skill ? (skill.when_to_use || '') : '';
    $('#skillBody').value = skill ? (skill.body || '') : '';
    $('#skillEnabled').checked = skill ? !!skill.enabled : true;
    $('#skillMask').hidden = false;
    setTimeout(function () { $('#skillName').focus(); }, 30);
  }

  function closeSkillEditor() {
    $('#skillMask').hidden = true;
    S.editingSkill = null;
  }

  async function saveSkillEditor() {
    const name = ($('#skillName').value || '').trim();
    const body = ($('#skillBody').value || '').trim();
    if (!body) { toast(T('请填写提示词正文')); return; }
    const payload = {
      name: name,
      description: ($('#skillDesc').value || '').trim(),
      when_to_use: ($('#skillWhen').value || '').trim(),
      body: body,
      enabled: $('#skillEnabled').checked,
    };
    if (S.editingSkill) payload.id = S.editingSkill.id;
    const res = await call('skills', 'save', payload);
    if (!res || !res.ok) { toast((res && res.error) || T('保存失败')); return; }
    closeSkillEditor();
    await loadSkills();
    const saved = res.skill && res.skill.name;
    toast(!name && saved ? TF('已按内容命名为：{name}', { name: saved }) : T('技能已保存'));
  }

  async function toggleSkill(id, enabled) {
    const res = await call('skills', 'toggle', { id: id, enabled: enabled });
    if (!res || !res.ok) { toast((res && res.error) || T('操作失败')); }
    await loadSkills();
  }

  async function deleteSkill(id) {
    const skill = S.skills.filter(function (s) { return s.id === id; })[0];
    const name = skill ? skill.name : id;
    if (!window.confirm(TF('删除技能「{name}」？此操作不可撤销。', { name: name }))) return;
    const res = await call('skills', 'delete', { id: id });
    if (!res || !res.ok) { toast((res && res.error) || T('删除失败')); return; }
    if (S.activeSkill && S.activeSkill.id === id) setActiveSkill(null);
    await loadSkills();
    toast(T('技能已删除'));
  }

  /* ---------------- 系统提示词 ---------------- */
  async function loadPrompts() {
    const res = await call('prompts', 'list');
    if (res && res.ok) S.prompts = res.items || [];
    if (res && res.dir) S.promptsDir = res.dir;
    renderPrompts();
  }

  function renderPrompts() {
    const box = $('#promptList');
    if (!box) return;
    const count = $('#promptCount');
    if (count) count.textContent = S.prompts.length ? String(S.prompts.length) : '';
    if (!S.prompts.length) {
      box.innerHTML = '<div class="prompt-empty">' + T('还没有系统提示词。新建一条，写清你希望模型长期遵守的规则。') + '</div>';
      return;
    }
    box.innerHTML = S.prompts.map(function (item) {
      const body = String(item.body || '');
      const excerpt = body.split(/\r?\n/).filter(function (line) {
        return line.trim() && !/^#+\s*/.test(line.trim());
      }).join(' ').replace(/[*`>_~\[\]]/g, '').trim().slice(0, 160);
      const stamp = String(item.updated || '').slice(0, 10);
      return '<div class="prompt-card" data-id="' + esc(item.id) + '">' +
        '<div class="prompt-head">' +
          '<span class="prompt-name">' + esc(item.name) + '</span>' +
          (stamp ? '<span class="prompt-time">' + esc(stamp) + '</span>' : '') +
          '<div class="skill-actions">' +
            '<label class="skill-toggle"><input type="checkbox" data-act="toggle"' +
              (item.enabled ? ' checked' : '') + '><i></i></label>' +
            '<button class="icon-btn" data-act="edit" title="' + T('编辑') + '" aria-label="' + T('编辑') + '">✎</button>' +
            '<button class="icon-btn" data-act="delete" title="' + T('删除') + '" aria-label="' + T('删除') + '">×</button>' +
          '</div>' +
        '</div>' +
        (excerpt ? '<p class="prompt-excerpt">' + esc(excerpt) + '</p>' : '') +
      '</div>';
    }).join('');
    Array.prototype.slice.call(box.querySelectorAll('[data-act]')).forEach(function (el) {
      el.addEventListener('change', function () {
        if (el.dataset.act !== 'toggle') return;
        togglePrompt(el.closest('.prompt-card').dataset.id, el.checked);
      });
      el.addEventListener('click', function (e) {
        const card = el.closest('.prompt-card');
        if (!card) return;
        const id = card.dataset.id;
        if (el.dataset.act === 'edit') {
          e.preventDefault();
          openPromptEditor(S.prompts.filter(function (i) { return i.id === id; })[0]);
        } else if (el.dataset.act === 'delete') {
          e.preventDefault();
          deletePrompt(id);
        }
      });
    });
  }

  function updatePromptPreview() {
    const preview = $('#promptPreview');
    if (!preview) return;
    const body = $('#promptBody').value || '';
    preview.innerHTML = body.trim()
      ? renderMarkdown(body)
      : '<p style="color:var(--text-3)">' + T('左侧输入 Markdown，这里实时预览。') + '</p>';
  }

  function openPromptEditor(item) {
    S.editingPrompt = item || null;
    $('#promptModalTitle').textContent = item ? T('编辑系统提示词') : T('新建系统提示词');
    $('#promptName').value = item ? item.name : '';
    $('#promptEnabled').checked = item ? !!item.enabled : true;
    $('#promptBody').value = item ? (item.body || '') : '';
    updatePromptPreview();
    $('#promptMask').hidden = false;
    setTimeout(function () { $('#promptName').focus(); }, 30);
  }

  function closePromptEditor() {
    $('#promptMask').hidden = true;
    S.editingPrompt = null;
  }

  async function savePromptEditor() {
    const name = ($('#promptName').value || '').trim();
    const body = ($('#promptBody').value || '').trim();
    if (!body) { toast(T('提示词正文不能为空')); return; }
    const payload = {
      name: name,
      body: body,
      enabled: $('#promptEnabled').checked,
    };
    if (S.editingPrompt) payload.id = S.editingPrompt.id;
    const res = await call('prompts', 'save', payload);
    if (!res || !res.ok) { toast((res && res.error) || T('保存失败')); return; }
    closePromptEditor();
    await loadPrompts();
    const saved = res.prompt && res.prompt.name;
    toast(!name && saved ? TF('已按内容命名为：{name}', { name: saved }) : T('系统提示词已保存'));
  }

  async function togglePrompt(id, enabled) {
    const res = await call('prompts', 'toggle', { id: id, enabled: enabled });
    if (!res || !res.ok) toast((res && res.error) || T('操作失败'));
    await loadPrompts();
  }

  async function deletePrompt(id) {
    const item = S.prompts.filter(function (i) { return i.id === id; })[0];
    const name = item ? item.name : id;
    if (!window.confirm(TF('删除系统提示词「{name}」？此操作不可撤销。', { name: name }))) return;
    const res = await call('prompts', 'delete', { id: id });
    if (!res || !res.ok) { toast((res && res.error) || T('删除失败')); return; }
    await loadPrompts();
    toast(T('系统提示词已删除'));
  }

  /* ---------------- 插件 ---------------- */
  function pluginStateLabel(state) {
    const labels = {
      disabled: '已停用', ready: '就绪', running: '运行中',
      stopped: '空闲退出', failed: '失败', waiting: '等待服务'
    };
    return T(labels[state] || state);
  }

  function pluginSourceLabel(p) {
    return p.source === 'builtin' ? T('内置') : T('第三方');
  }

  function pluginBadge(label, count) {
    if (!count) return '';
    return '<span class="plugin-badge">' + T(label) + ' ' + count + '</span>';
  }

  function ensureUserCssNode() {
    let node = document.getElementById('nexusUserCss');
    if (!node) {
      node = document.createElement('style');
      node.id = 'nexusUserCss';
      document.head.appendChild(node);
    }
    return node;
  }

  function syncAppearanceControls(data) {
    const dim = data.ui_background_dim == null ? 35 : Number(data.ui_background_dim);
    const blur = data.ui_background_blur == null ? 0 : Number(data.ui_background_blur);
    if ($('#setBgDim') && document.activeElement !== $('#setBgDim')) $('#setBgDim').value = String(dim);
    if ($('#setBgBlur') && document.activeElement !== $('#setBgBlur')) $('#setBgBlur').value = String(blur);
    if ($('#bgDimValue')) $('#bgDimValue').textContent = dim + '%';
    if ($('#bgBlurValue')) $('#bgBlurValue').textContent = blur + 'px';
    if ($('#setMotion')) $('#setMotion').checked = data.ui_motion !== false;
    if ($('#setCustomCss') && document.activeElement !== $('#setCustomCss')) {
      $('#setCustomCss').value = String(data.ui_custom_css || '');
    }
    if ($('#bgState')) {
      $('#bgState').textContent = data.ui_background_url ? T('已设置背景图片。') : T('未设置背景图片。');
    }
    if ($('#bgClearBtn')) $('#bgClearBtn').disabled = !data.ui_background_url;
  }

  function applyAppearance(data) {
    if (!data) return;
    document.documentElement.setAttribute('data-motion', data.ui_motion !== false ? 'on' : 'off');
    const userCss = ensureUserCssNode();
    const css = String(data.ui_custom_css || '');
    if (userCss.textContent !== css) userCss.textContent = css;
    document.head.appendChild(userCss);

    let layer = document.getElementById('nexusUserBackdrop');
    const url = String(data.ui_background_url || '');
    if (url) {
      if (!layer) {
        layer = document.createElement('div');
        layer.id = 'nexusUserBackdrop';
        layer.setAttribute('aria-hidden', 'true');
        document.body.insertBefore(layer, document.body.firstChild);
      }
      layer.style.backgroundImage = 'url("' + url.replace(/["\\]/g, '') + '")';
      const blur = Math.max(0, Math.min(24, Number(data.ui_background_blur) || 0));
      layer.style.filter = blur ? 'blur(' + blur + 'px)' : '';
      const dim = Math.max(0, Math.min(90, Number(data.ui_background_dim) || 0)) / 100;
      layer.style.setProperty('--custom-bg-dim', String(dim));
      document.documentElement.setAttribute('data-custom-bg', 'on');
    } else {
      if (layer && layer.parentNode) layer.parentNode.removeChild(layer);
      document.documentElement.removeAttribute('data-custom-bg');
    }
    syncAppearanceControls(data);
  }

  async function refreshAppearanceFromBackend() {
    const state = await call('get_state');
    if (state && state.settings) {
      S.settings = state.settings;
      applyAppearance(state.settings);
    }
  }

  function unloadPluginUI() {
    (S.pluginUi || []).forEach(function (state) {
      try {
        state.cleanups.slice().reverse().forEach(function (fn) { fn(); });
      } catch (e) { /* ignore */ }
      state.nodes.forEach(function (node) {
        if (node && node.parentNode) node.parentNode.removeChild(node);
      });
    });
    S.pluginUi = [];
    Array.prototype.slice.call(document.querySelectorAll('style[data-plugin-ui]'))
      .forEach(function (node) { node.remove(); });
  }

  function pluginUiApi(item, state) {
    const pid = item.plugin_id;
    function callPlugin(action, payload) {
      return call('plugins', 'ui_call', { plugin_id: pid, action: action, payload: payload || {} });
    }
    return {
      pluginId: pid,
      pluginName: item.plugin_name,
      id: item.id,
      label: item.label,
      onCleanup: function (fn) { if (typeof fn === 'function') state.cleanups.push(fn); },
      addStyle: function (css) {
        const node = document.createElement('style');
        node.setAttribute('data-plugin-ui', pid + ':' + item.id);
        node.textContent = String(css || '');
        document.head.appendChild(node);
        state.nodes.push(node);
        return function () { if (node.parentNode) node.parentNode.removeChild(node); };
      },
      listen: function (target, type, handler, opts) {
        if (!target || !target.addEventListener) return function () {};
        target.addEventListener(type, handler, opts);
        const off = function () { target.removeEventListener(type, handler, opts); };
        state.cleanups.push(off);
        return off;
      },
      interval: function (fn, ms) {
        const id = setInterval(fn, Math.max(16, Number(ms) || 1000));
        state.cleanups.push(function () { clearInterval(id); });
        return id;
      },
      timeout: function (fn, ms) {
        const id = setTimeout(fn, Math.max(0, Number(ms) || 0));
        state.cleanups.push(function () { clearTimeout(id); });
        return id;
      },
      callPlugin: callPlugin,
      toast: function (msg) { toast(String(msg || '')); },
      config: {
        get: function (k, d) {
          return callPlugin('config.get', { key: k, default: d }).then(function (r) { return r && r.value; });
        },
        set: function (k, v) { return callPlugin('config.set', { key: k, value: v }); },
      },
      storage: {
        get: function (k, d) {
          return callPlugin('storage.get', { key: k, default: d }).then(function (r) { return r && r.value; });
        },
        set: function (k, v) { return callPlugin('storage.set', { key: k, value: v }); },
        delete: function (k) { return callPlugin('storage.delete', { key: k }); },
        keys: function () { return callPlugin('storage.keys').then(function (r) { return (r && r.keys) || []; }); },
      },
      callTool: function (name, args) { return callPlugin('call_tool', { name: name, args: args || {} }); },
      activity: function (text) { return callPlugin('activity', { text: String(text || '') }); },
    };
  }

  function uiHash(text) {
    let h = 2166136261;
    const value = String(text || '');
    for (let i = 0; i < value.length; i++) {
      h ^= value.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return h >>> 0;
  }

  async function loadPluginUI() {
    const res = await call('plugins', 'ui_assets');
    if (!res || !res.ok) {
      unloadPluginUI();
      S.pluginUiSignature = null;
      return;
    }
    const items = res.items || [];
    const signature = items.map(function (item) {
      return item.plugin_id + ':' + item.id + ':' + uiHash(item.css) + ':' + uiHash(item.js);
    }).join('|');
    if (signature === S.pluginUiSignature) return;
    S.pluginUiSignature = signature;
    unloadPluginUI();
    items.forEach(function (item) {
      const state = { nodes: [], cleanups: [] };
      S.pluginUi.push(state);
      if (item.css) {
        const style = document.createElement('style');
        style.setAttribute('data-plugin-ui', item.plugin_id + ':' + item.id);
        style.textContent = item.css;
        document.head.appendChild(style);
        state.nodes.push(style);
      }
      if (!item.js) return;
      try {
        const api = pluginUiApi(item, state);
        const run = new Function('NexusUI', '"use strict";\n' + item.js +
          '\n//# sourceURL=' + item.plugin_id + '/' + item.id + '.js');
        run(api);
      } catch (err) {
        console.error('plugin ui failed', item.plugin_id, err);
        try {
          call('log_js', 'PLUGIN UI: ' + item.plugin_id + ' ' +
            (err && err.message ? err.message : err));
        } catch (e) { /* ignore */ }
      }
    });
    const userCss = ensureUserCssNode();
    if (userCss.parentNode === document.head) document.head.appendChild(userCss);
  }

  async function loadPlugins() {
    const res = await call('plugins', 'list');
    if (res && res.ok) {
      S.plugins = res.items || [];
      S.pluginDir = res.dir || '';
      const drop = $('#pluginDropDir');
      if (drop) drop.textContent = S.pluginDir || '…';
      if ($('#setPluginsAllowUi') && document.activeElement !== $('#setPluginsAllowUi')) {
        $('#setPluginsAllowUi').checked = res.allow_ui !== false;
      }
      if ($('#setPluginsAutoload') && document.activeElement !== $('#setPluginsAutoload')) {
        $('#setPluginsAutoload').checked = res.autoload !== false;
      }
    }
    const cmds = await call('plugins', 'commands');
    if (cmds && cmds.ok) S.pluginCommands = cmds.items || [];
    renderPlugins();
    await loadPluginBar();
    await loadPluginUI();
  }

  function pluginWindowKey(pluginId, panelId) {
    return pluginId + ':' + panelId;
  }

  async function loadPluginBar() {
    const bar = $('#pluginBar');
    if (!bar) return;
    const res = await call('plugins', 'panels', {});
    const items = (res && res.ok ? res.items || [] : []).filter(function (p) {
      return p.toolbar;
    });
    if (!items.length) {
      bar.innerHTML = '';
      bar.hidden = true;
      return;
    }
    bar.innerHTML =
      '<button type="button" class="plugin-plus" id="pluginMenuBtn" title="' + T('插件') +
        '" aria-label="' + T('插件') + '" aria-expanded="false">' +
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round">' +
          '<path d="M12 5v14M5 12h14"/></svg>' +
      '</button>' +
      '<div class="plugin-tabs" id="pluginTabs" hidden></div>' +
      '<div class="plugin-grid-pop" id="pluginGridPop" hidden>' +
        '<div class="plugin-grid-title">' + T('插件') + '</div>' +
        '<div class="plugin-grid">' + items.map(function (p) {
          const key = pluginWindowKey(p.plugin_id, p.id);
          const label = p.title || p.plugin_name || p.id;
          return '<button type="button" class="plugin-grid-item" data-key="' + esc(key) +
            '" data-plugin="' + esc(p.plugin_id) + '" data-panel="' + esc(p.id) +
            '" title="' + esc(label) + '">' +
            '<span class="plugin-grid-icon">' + esc(p.icon || '◈') + '</span>' +
            '<span class="plugin-grid-name">' + esc(label) + '</span></button>';
        }).join('') + '</div>' +
      '</div>';
    bar.hidden = false;
    const pop = bar.querySelector('.plugin-grid-pop');
    if (pop) pop.style.setProperty('--cols', String(Math.min(3, items.length)));
    const menuBtn = $('#pluginMenuBtn');
    if (menuBtn) {
      menuBtn.addEventListener('click', function (e) {
        e.stopPropagation();
        togglePluginMenu();
      });
    }
    Array.prototype.slice.call(bar.querySelectorAll('.plugin-grid-item')).forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        e.stopPropagation();
        closePluginMenu();
        openPluginWindow(btn.dataset.plugin, btn.dataset.panel);
      });
    });
    renderPluginTabs();
    updatePluginBarActive();
  }

  function renderPluginTabs() {
    const box = $('#pluginTabs');
    if (!box) return;
    const keys = Object.keys(S.pluginWindows);
    if (!keys.length) {
      box.innerHTML = '';
      box.hidden = true;
      return;
    }
    box.hidden = false;
    box.innerHTML = keys.map(function (key) {
      const item = S.pluginWindows[key];
      const active = key === S.pluginActiveKey ? ' active' : '';
      const mini = item.minimized ? ' minimized' : '';
      const tip = (item.title || '') + (item.minimized ? ' · ' + T('已最小化') : '');
      return '<div class="plugin-tab' + active + mini + '" role="button" tabindex="0" data-key="' +
          esc(key) + '" title="' + esc(tip) + '">' +
        '<span class="plugin-tab-icon">' + esc(item.icon || '◈') + '</span>' +
        '<span class="plugin-tab-name">' + esc(item.title || T('插件面板')) + '</span>' +
        '<button type="button" class="plugin-tab-close" data-close="' + esc(key) +
          '" title="' + T('关闭窗口') + '" aria-label="' + T('关闭窗口') + '">' +
          '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M7 7l10 10M17 7L7 17"/></svg>' +
        '</button>' +
      '</div>';
    }).join('');
    Array.prototype.slice.call(box.querySelectorAll('.plugin-tab')).forEach(function (tab) {
      const key = tab.dataset.key;
      tab.addEventListener('click', function (e) {
        if (e.target.closest('.plugin-tab-close')) return;
        raisePluginWindow(key);
      });
      tab.addEventListener('keydown', function (e) {
        if (e.key !== 'Enter' && e.key !== ' ') return;
        e.preventDefault();
        raisePluginWindow(key);
      });
    });
    Array.prototype.slice.call(box.querySelectorAll('.plugin-tab-close')).forEach(function (btn) {
      btn.addEventListener('click', function (e) {
        e.stopPropagation();
        closePluginWindow(btn.dataset.close);
      });
    });
    layoutTopbar();
  }

  function updatePluginTabsActive() {
    const box = $('#pluginTabs');
    if (!box) return;
    Array.prototype.slice.call(box.querySelectorAll('.plugin-tab')).forEach(function (tab) {
      tab.classList.toggle('active', tab.dataset.key === S.pluginActiveKey);
    });
    const active = box.querySelector('.plugin-tab.active');
    if (active && active.scrollIntoView) {
      active.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    }
  }

  function togglePluginMenu() {
    const pop = $('#pluginGridPop');
    const btn = $('#pluginMenuBtn');
    if (!pop || !btn) return;
    const open = pop.hidden;
    pop.hidden = !open;
    btn.dataset.open = open ? '1' : '0';
    btn.setAttribute('aria-expanded', open ? 'true' : 'false');
  }

  function closePluginMenu() {
    const pop = $('#pluginGridPop');
    const btn = $('#pluginMenuBtn');
    if (!pop || pop.hidden) return;
    pop.hidden = true;
    if (btn) {
      btn.dataset.open = '0';
      btn.setAttribute('aria-expanded', 'false');
    }
  }

  function updatePluginBarActive() {
    const bar = $('#pluginBar');
    if (!bar) return;
    const openKeys = Object.keys(S.pluginWindows);
    bar.dataset.active = openKeys.length ? '1' : '0';
    Array.prototype.slice.call(bar.querySelectorAll('.plugin-grid-item')).forEach(function (btn) {
      btn.classList.toggle('active', !!S.pluginWindows[btn.dataset.key]);
    });
  }

  function pluginThemeVars() {
    const cs = getComputedStyle(document.documentElement);
    const read = function (name) { return (cs.getPropertyValue(name) || '').trim(); };
    const pairs = {
      'nx-bg': '--bg',
      'nx-layer1': '--layer1',
      'nx-layer2': '--layer2',
      'nx-border1': '--border-1',
      'nx-border2': '--border-2',
      'nx-border3': '--border-3',
      'nx-text': '--text',
      'nx-text2': '--text-2',
      'nx-text3': '--text-3',
      'nx-accent': '--accent',
      'nx-accent-soft': '--accent-soft',
      'nx-success': '--success',
      'nx-warn': '--warn',
      'nx-error': '--error',
      'nx-font': '--font',
    };
    return ':root{' + Object.keys(pairs).map(function (key) {
      return '--' + key + ':' + read(pairs[key]) + ';';
    }).join('') + '}';
  }

  function themedPanelHTML(html) {
    const style = '<style id="nexus-theme">' + pluginThemeVars() + '</style>';
    if (/<\/head>/i.test(html)) return html.replace(/<\/head>/i, style + '</head>');
    return style + html;
  }

  function syncPluginWindowThemes() {
    const css = pluginThemeVars();
    Object.keys(S.pluginWindows).forEach(function (key) {
      const frame = S.pluginWindows[key].el.querySelector('iframe');
      if (frame && frame.contentWindow) {
        frame.contentWindow.postMessage({ source: 'nexus-host', type: 'theme', css: css }, '*');
      }
    });
  }

  async function openPluginWindow(pluginId, panelId) {
    const key = pluginWindowKey(pluginId, panelId);
    if (S.pluginWindows[key]) {
      raisePluginWindow(key);
      return;
    }
    const res = await call('plugins', 'panel_open', {
      plugin_id: pluginId, panel_id: panelId,
    });
    if (!res || !res.ok) {
      toast((res && res.error) || T('打开面板失败'));
      return;
    }
    createPluginWindow(key, res);
  }

  function createPluginWindow(key, res) {
    const layer = $('#pluginWindowLayer');
    if (!layer) return;
    const el = document.createElement('div');
    el.className = 'plugin-window';
    el.dataset.key = key;
    const availW = Math.max(300, layer.clientWidth - 32);
    const availH = Math.max(240, Math.round(layer.clientHeight * 0.66));
    const w = Math.min(availW, Math.max(360, Number(res.width) || 860));
    const h = Math.min(availH, Math.max(240, Number(res.height) || 640));
    const offset = (Object.keys(S.pluginWindows).length % 4) * 18;
    const left = Math.max(12, Math.min(layer.clientWidth - w - 12,
      Math.round((layer.clientWidth - w) / 2) + offset));
    const top = Math.max(12, Math.min(layer.clientHeight - h - 12, 18 + offset));
    el.style.width = w + 'px';
    el.style.height = h + 'px';
    el.style.left = left + 'px';
    el.style.top = top + 'px';
    el.style.zIndex = String(++S.pluginWindowZ);

    const head = document.createElement('div');
    head.className = 'plugin-window-head';
    const icon = document.createElement('span');
    icon.className = 'plugin-window-icon';
    icon.textContent = res.icon || '◈';
    const titles = document.createElement('div');
    titles.className = 'plugin-window-titles';
    const title = document.createElement('span');
    title.className = 'plugin-window-title';
    title.textContent = res.title || T('插件面板');
    titles.appendChild(title);
    if (res.plugin_name) {
      const sub = document.createElement('span');
      sub.className = 'plugin-window-sub';
      sub.textContent = res.plugin_name;
      titles.appendChild(sub);
    }
    const minBtn = document.createElement('button');
    minBtn.type = 'button';
    minBtn.className = 'plugin-window-min';
    minBtn.title = T('最小化窗口');
    minBtn.setAttribute('aria-label', T('最小化窗口'));
    minBtn.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M6 12h12"/></svg>';
    minBtn.addEventListener('click', function () { minimizePluginWindow(key); });
    const resizeBtn = document.createElement('button');
    resizeBtn.type = 'button';
    resizeBtn.className = 'plugin-window-resize-btn';
    resizeBtn.title = T('调整大小');
    resizeBtn.setAttribute('aria-label', T('调整大小'));
    resizeBtn.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M9 15l6-6M15 9v6H9"/></svg>';
    const close = document.createElement('button');
    close.type = 'button';
    close.className = 'plugin-window-close';
    close.title = T('关闭窗口');
    close.setAttribute('aria-label', T('关闭窗口'));
    close.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M7 7l10 10M17 7L7 17"/></svg>';
    close.addEventListener('click', function () { closePluginWindow(key); });
    head.appendChild(icon);
    head.appendChild(titles);
    head.appendChild(minBtn);
    head.appendChild(resizeBtn);
    head.appendChild(close);

    const body = document.createElement('div');
    body.className = 'plugin-window-body';
    const frame = document.createElement('iframe');
    frame.className = 'plugin-window-frame';
    frame.setAttribute('sandbox', 'allow-scripts allow-forms allow-downloads allow-popups');
    frame.title = res.title || '插件面板';
    frame.srcdoc = themedPanelHTML(res.html || '');
    body.appendChild(frame);

    el.appendChild(head);
    el.appendChild(body);
    layer.appendChild(el);

    S.pluginWindows[key] = {
      el: el,
      token: res.token,
      title: res.title || T('插件面板'),
      icon: res.icon || '◈',
      pluginName: res.plugin_name || '',
    };
    S.pluginActiveKey = key;
    bindPluginWindowDrag(key, el, head);
    bindPluginWindowResize(key, el);
    bindPluginWindowResizeButton(key, el, resizeBtn);
    el.addEventListener('pointerdown', function () { raisePluginWindow(key); }, true);
    renderPluginTabs();
    updatePluginBarActive();
  }

  function bindPluginWindowResize(key, el) {
    ['n', 's', 'e', 'w', 'ne', 'nw', 'se', 'sw'].forEach(function (dir) {
      const handle = document.createElement('div');
      handle.className = 'plugin-window-resize ' + dir;
      handle.dataset.dir = dir;
      el.appendChild(handle);
      handle.addEventListener('pointerdown', function (e) {
        if (e.button !== 0) return;
        e.preventDefault();
        e.stopPropagation();
        const layer = $('#pluginWindowLayer');
        if (!layer) return;
        raisePluginWindow(key);
        const start = { x: e.clientX, y: e.clientY };
        const base = {
          left: el.offsetLeft,
          top: el.offsetTop,
          w: el.offsetWidth,
          h: el.offsetHeight,
        };
        const minW = Math.min(320, layer.clientWidth);
        const minH = Math.min(240, layer.clientHeight);
        el.classList.add('resizing');
        try { handle.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }

        function move(ev) {
          const dx = ev.clientX - start.x;
          const dy = ev.clientY - start.y;
          let left = base.left;
          let top = base.top;
          let w = base.w;
          let h = base.h;
          if (dir.indexOf('e') >= 0) {
            w = Math.max(minW, Math.min(layer.clientWidth - base.left, base.w + dx));
          }
          if (dir.indexOf('s') >= 0) {
            h = Math.max(minH, Math.min(layer.clientHeight - base.top, base.h + dy));
          }
          if (dir.indexOf('w') >= 0) {
            const next = Math.max(minW, base.w - dx);
            const maxLeft = base.left + base.w - minW;
            left = Math.max(0, Math.min(maxLeft, base.left + (base.w - next)));
            w = base.left + base.w - left;
          }
          if (dir.indexOf('n') >= 0) {
            const next = Math.max(minH, base.h - dy);
            const maxTop = base.top + base.h - minH;
            top = Math.max(0, Math.min(maxTop, base.top + (base.h - next)));
            h = base.top + base.h - top;
          }
          el.style.left = left + 'px';
          el.style.top = top + 'px';
          el.style.width = w + 'px';
          el.style.height = h + 'px';
        }

        function end() {
          el.classList.remove('resizing');
          handle.removeEventListener('pointermove', move);
          handle.removeEventListener('pointerup', end);
          handle.removeEventListener('pointercancel', end);
        }

        handle.addEventListener('pointermove', move);
        handle.addEventListener('pointerup', end);
        handle.addEventListener('pointercancel', end);
      });
    });
  }

  function bindPluginWindowDrag(key, el, head) {
    let drag = null;
    head.addEventListener('pointerdown', function (e) {
      if (e.button !== 0 || e.target.closest('button')) return;
      drag = { x: e.clientX, y: e.clientY, left: el.offsetLeft, top: el.offsetTop };
      try { head.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
      raisePluginWindow(key);
    });
    head.addEventListener('pointermove', function (e) {
      if (!drag) return;
      const layer = $('#pluginWindowLayer');
      if (!layer) return;
      const maxX = Math.max(0, layer.clientWidth - el.offsetWidth);
      const maxY = Math.max(0, layer.clientHeight - el.offsetHeight);
      const x = Math.max(0, Math.min(maxX, drag.left + e.clientX - drag.x));
      const y = Math.max(0, Math.min(maxY, drag.top + e.clientY - drag.y));
      el.style.left = x + 'px';
      el.style.top = y + 'px';
    });
    function end() { drag = null; }
    head.addEventListener('pointerup', end);
    head.addEventListener('pointercancel', end);
  }

  function bindPluginWindowResizeButton(key, el, btn) {
    btn.addEventListener('pointerdown', function (e) {
      if (e.button !== 0) return;
      e.preventDefault();
      e.stopPropagation();
      const layer = $('#pluginWindowLayer');
      if (!layer) return;
      raisePluginWindow(key);
      const start = { x: e.clientX, y: e.clientY };
      const base = {
        left: el.offsetLeft,
        top: el.offsetTop,
        w: el.offsetWidth,
        h: el.offsetHeight,
      };
      const minW = Math.min(320, layer.clientWidth);
      const minH = Math.min(240, layer.clientHeight);
      el.classList.add('resizing');
      try { btn.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }

      function move(ev) {
        const w = Math.max(minW, Math.min(layer.clientWidth - base.left,
          base.w + ev.clientX - start.x));
        const h = Math.max(minH, Math.min(layer.clientHeight - base.top,
          base.h + ev.clientY - start.y));
        el.style.width = w + 'px';
        el.style.height = h + 'px';
      }

      function end() {
        el.classList.remove('resizing');
        btn.removeEventListener('pointermove', move);
        btn.removeEventListener('pointerup', end);
        btn.removeEventListener('pointercancel', end);
      }

      btn.addEventListener('pointermove', move);
      btn.addEventListener('pointerup', end);
      btn.addEventListener('pointercancel', end);
    });
  }

  function raisePluginWindow(key) {
    const item = S.pluginWindows[key];
    if (!item) return;
    if (item.minimized) {
      item.minimized = false;
      item.el.classList.remove('minimized');
      renderPluginTabs();
    }
    item.el.style.zIndex = String(++S.pluginWindowZ);
    S.pluginActiveKey = key;
    updatePluginTabsActive();
    updatePluginBarActive();
  }

  function minimizePluginWindow(key) {
    const item = S.pluginWindows[key];
    if (!item) return;
    item.minimized = true;
    item.el.classList.add('minimized');
    S.pluginActiveKey = null;
    const rest = Object.keys(S.pluginWindows).filter(function (k) {
      return !S.pluginWindows[k].minimized;
    });
    renderPluginTabs();
    updatePluginBarActive();
    if (rest.length) raisePluginWindow(rest[rest.length - 1]);
    else updatePluginTabsActive();
  }

  function closePluginWindow(key) {
    const item = S.pluginWindows[key];
    if (!item) return;
    const el = item.el;
    delete S.pluginWindows[key];
    if (S.pluginActiveKey === key) {
      const rest = Object.keys(S.pluginWindows).filter(function (k) {
        return !S.pluginWindows[k].minimized;
      });
      S.pluginActiveKey = rest.length ? rest[rest.length - 1] : null;
    }
    renderPluginTabs();
    if (S.pluginActiveKey) raisePluginWindow(S.pluginActiveKey);
    else updatePluginBarActive();
    el.classList.add('closing');
    setTimeout(function () {
      const frame = el.querySelector('iframe');
      if (frame) {
        frame.removeAttribute('srcdoc');
        frame.src = 'about:blank';
      }
      el.remove();
    }, 170);
  }

  function closePluginWindowsFor(pluginId) {
    Object.keys(S.pluginWindows).forEach(function (key) {
      if (key.indexOf(pluginId + ':') === 0) closePluginWindow(key);
    });
  }

  function clampPluginWindows() {
    const layer = $('#pluginWindowLayer');
    if (!layer) return;
    Object.keys(S.pluginWindows).forEach(function (key) {
      const el = S.pluginWindows[key].el;
      const maxX = Math.max(0, layer.clientWidth - el.offsetWidth);
      const maxY = Math.max(0, layer.clientHeight - el.offsetHeight);
      el.style.left = Math.max(0, Math.min(maxX, el.offsetLeft)) + 'px';
      el.style.top = Math.max(0, Math.min(maxY, el.offsetTop)) + 'px';
    });
  }

  function renderPlugins() {
    const box = $('#pluginList');
    if (!box) return;
    const count = $('#pluginCount');
    if (count) count.textContent = S.plugins.length ? String(S.plugins.length) : '';
    if (!S.plugins.length) {
      box.innerHTML = '<div class="skill-empty">' +
        T('还没有插件。内置插件会随 Nexus 一起提供；也可以从文件夹或 ZIP 安装第三方插件。') +
        (S.pluginDir ? '<br><span class="field-note">' + esc(S.pluginDir) + '</span>' : '') +
        '</div>';
      return;
    }
    box.innerHTML = S.plugins.map(function (p) {
      const c = p.contributions || {};
      const badges = [
        pluginBadge('工具', c.tools), pluginBadge('技能', c.skills),
        pluginBadge('提示词', c.prompts), pluginBadge('命令', c.commands),
        pluginBadge('面板', c.panels), pluginBadge('界面', c.ui),
        pluginBadge('钩子', c.hooks),
      ].join('');
      return '<div class="plugin-card" data-id="' + esc(p.id) + '">' +
        '<div class="plugin-head">' +
          '<span class="plugin-name">' + esc(p.name) + '</span>' +
          '<span class="plugin-ver">' + esc(p.version) + '</span>' +
          '<span class="plugin-src">' + esc(pluginSourceLabel(p)) + '</span>' +
          (p.protected ? '<span class="plugin-badge plugin-protected">' + T('受保护') + '</span>' : '') +
          '<span class="plugin-state ' + esc(p.state || '') + '">' +
            esc(pluginStateLabel(p.state)) + '</span>' +
        '</div>' +
        (p.description ? '<p class="plugin-desc">' + esc(p.description) + '</p>' : '') +
        (badges ? '<div class="plugin-badges">' + badges + '</div>' : '') +
        (p.error ? '<div class="plugin-error">' + esc(p.error) + '</div>' : '') +
        '<div class="plugin-actions">' +
          (p.protected
            ? '<span class="plugin-locked">' + T('默认启用') + '</span>'
            : '<label class="skill-toggle" title="' + T('启用') + '">' +
                '<input type="checkbox" data-act="toggle"' + (p.enabled ? ' checked' : '') + '><i></i>' +
              '</label>') +
          '<button class="btn ghost sm" data-act="detail">' + T('详情') + '</button>' +
          '<button class="btn ghost sm" data-act="reload">' + T('重载') + '</button>' +
          (p.has_panel ? '<button class="btn ghost sm" data-act="panel">' + T('打开面板') + '</button>' : '') +
          (p.source === 'user'
            ? '<button class="btn ghost sm danger-text" data-act="uninstall">' + T('卸载') + '</button>'
            : '') +
        '</div>' +
      '</div>';
    }).join('');
    Array.prototype.slice.call(box.querySelectorAll('[data-act]')).forEach(function (el) {
      el.addEventListener('change', function () {
        if (el.dataset.act !== 'toggle') return;
        const card = el.closest('.plugin-card');
        if (card) togglePlugin(card.dataset.id, el.checked, card);
      });
      el.addEventListener('click', function () {
        const card = el.closest('.plugin-card');
        if (!card) return;
        const item = S.plugins.filter(function (p) { return p.id === card.dataset.id; })[0];
        if (!item) return;
        if (el.dataset.act === 'detail') openPluginDetail(item);
        else if (el.dataset.act === 'reload') reloadPlugin(item);
        else if (el.dataset.act === 'uninstall') uninstallPlugin(item);
        else if (el.dataset.act === 'panel') openPluginPanel(item, '');
      });
    });
  }

  async function togglePlugin(id, enabled, card) {
    const item = S.plugins.filter(function (p) { return p.id === id; })[0];
    if (!item || item.protected) return;
    if (enabled && item.source === 'user' &&
        !window.confirm(TF('启用插件「{name}」？\n\n插件是本地程序，拥有与当前用户相同的文件和网络权限，只在信任来源时启用。', { name: item.name }))) {
      if (card) {
        const input = card.querySelector('input[data-act="toggle"]');
        if (input) input.checked = !!item.enabled;
      }
      return;
    }
    const res = await call('plugins', enabled ? 'enable' : 'disable', { id: id });
    if (!res || !res.ok) toast((res && res.error) || T('操作失败'));
    await loadPlugins();
  }

  async function reloadPlugin(item) {
    const res = await call('plugins', 'reload', { id: item.id });
    if (!res || !res.ok) { toast((res && res.error) || T('重载失败')); return; }
    toast(TF('插件已重载：{name}', { name: item.name }));
    await loadPlugins();
  }

  async function uninstallPlugin(item) {
    if (!window.confirm(TF('卸载插件「{name}」？插件目录和插件数据都会被删除，此操作不可撤销。', { name: item.name }))) return;
    const res = await call('plugins', 'uninstall', { id: item.id });
    if (!res || !res.ok) { toast((res && res.error) || T('卸载失败')); return; }
    toast(TF('已卸载插件：{name}', { name: item.name }));
    await loadPlugins();
  }

  async function openPluginDetail(item) {
    const res = await call('plugins', 'detail', { id: item.id });
    if (!res || !res.ok) { toast((res && res.error) || T('读取插件详情失败')); return; }
    S.pluginDetailId = item.id;
    const p = res.plugin || item;
    const rows = [
      ['ID', p.id], ['版本', p.version], ['作者', p.author || '—'],
      ['来源', pluginSourceLabel(p)], ['运行方式', p.runtime === 'inproc' ? T('主进程') : T('子进程')],
      ['激活', p.activation === 'startup' ? T('随对话启动') : T('按需启动')],
      ['状态', pluginStateLabel(p.state)],
      ['保护', p.protected ? T('默认插件，不能停用或删除') : '—'],
    ];
    let html = '<div><h4>' + T('基本信息') + '</h4><ul>' + rows.map(function (r) {
      return '<li>' + T(r[0]) + '：<code>' + esc(r[1] || '—') + '</code></li>';
    }).join('') + '</ul></div>';
    if (p.description) html += '<div><h4>' + T('说明') + '</h4><div>' + esc(p.description) + '</div></div>';
    if (p.error) html += '<div><h4>' + T('最近错误') + '</h4><div class="plugin-error">' + esc(p.error) + '</div></div>';
    const tools = res.tools || [];
    if (tools.length) {
      html += '<div><h4>' + T('工具') + '</h4><ul>' + tools.map(function (t) {
        return '<li><code>' + esc(t.name) + '</code> ' + esc(String(t.description || '').slice(0, 160)) + '</li>';
      }).join('') + '</ul></div>';
    }
    const skills = res.skills || [];
    if (skills.length) {
      html += '<div><h4>' + T('技能') + '</h4><ul>' + skills.map(function (s) {
        return '<li>' + esc(s.name) + ' <code>' + esc(s.id) + '</code></li>';
      }).join('') + '</ul></div>';
    }
    const prompts = res.prompts || [];
    if (prompts.length) {
      html += '<div><h4>' + T('提示词') + '</h4><ul>' + prompts.map(function (x) {
        return '<li>' + esc(x.name) + '</li>';
      }).join('') + '</ul></div>';
    }
    const cmds = res.commands || [];
    if (cmds.length) {
      html += '<div><h4>' + T('命令') + '</h4><ul>' + cmds.map(function (x) {
        return '<li><code>/' + esc(x.name) + '</code> ' + esc(x.description || '') + '</li>';
      }).join('') + '</ul></div>';
    }
    const panels = res.panels || [];
    if (panels.length) {
      html += '<div><h4>' + T('面板') + '</h4><div class="plugin-actions">' + panels.map(function (x) {
        return '<button class="btn ghost sm" data-panel="' + esc(x.id) + '">' + esc(x.title) + '</button>';
      }).join('') + '</div></div>';
    }
    const hooks = res.hooks || [];
    if (hooks.length) {
      html += '<div><h4>' + T('钩子') + '</h4><div>' + hooks.map(esc).join('、') + '</div></div>';
    }
    const ui = res.ui || [];
    if (ui.length) {
      html += '<div><h4>' + T('主界面改动') + '</h4><ul>' + ui.map(function (x) {
        return '<li><code>' + esc(x.id) + '</code> ' + esc(x.label || '');
      }).join('') + '</ul><div class="field-note">' +
        T('样式与脚本会在插件启用时应用到主界面，停用或重载后自动撤销。') + '</div></div>';
    }
    html += '<div><h4>' + T('目录') + '</h4><ul><li><code>' + esc(p.path) + '</code></li>' +
      '<li><code>' + esc(p.data_dir) + '</code></li></ul></div>';
    $('#pluginDetailTitle').textContent = p.name || T('插件详情');
    $('#pluginDetailBody').innerHTML = html;
    $('#pluginDetailMask').hidden = false;
    Array.prototype.slice.call($('#pluginDetailBody').querySelectorAll('[data-panel]')).forEach(function (btn) {
      btn.addEventListener('click', function () {
        openPluginPanel(item, btn.dataset.panel || '');
      });
    });
  }

  function closePluginDetail() {
    $('#pluginDetailMask').hidden = true;
    S.pluginDetailId = null;
  }

  async function openPluginPanel(item, panelId) {
    let id = panelId;
    if (!id) {
      const list = await call('plugins', 'panels', { plugin_id: item.id });
      if (!list || !list.ok || !(list.items || []).length) {
        toast(T('这个插件没有可打开的面板'));
        return;
      }
      id = list.items[0].id;
    }
    await openPluginWindow(item.id, id);
  }

  async function installPlugin(kind) {
    const res = await call('plugins', kind === 'zip' ? 'install_zip' : 'install_folder');
    if (!res) return;
    if (!res.ok) {
      if (!res.cancelled && res.error) toast(res.error);
      return;
    }
    toast(TF('已安装插件：{name}，确认来源后可在列表中启用', { name: res.name || res.id }));
    await loadPlugins();
  }

  async function runPluginCommand(cmd) {
    switchView('chat');
    const res = await call('plugins', 'run_command', {
      plugin_id: cmd.plugin_id, name: cmd.name, text: '', session_id: S.sessionId || 0,
    });
    if (!res) return;
    if (!res.ok) { toast(res.error || T('命令执行失败')); return; }
    if (res.prompt) {
      $('#input').value = res.prompt;
      autoGrow();
      $('#input').focus();
      toast(T('已填入命令结果，可继续编辑后发送'));
      return;
    }
    const output = String(res.output || res.text || '');
    if (output) {
      onEvent({ type: 'assistant_done', id: 'pc' + Date.now(), text: output });
      scrollBottom();
    } else {
      toast(T('命令已完成'));
    }
  }

  window.addEventListener('message', async function (e) {
    const d = e.data || {};
    if (d.source !== 'nexus-plugin') return;
    const res = await call('plugins', 'panel_call', {
      token: d.token, action: d.action, payload: d.payload || {},
    });
    if (e.source) {
      try {
        e.source.postMessage({
          source: 'nexus-host', id: d.id, result: res,
          error: (res && res.ok) ? '' : ((res && res.error) || 'failed'),
        }, '*');
      } catch (err) { /* ignore */ }
    }
  });

  /* ---------------- 记忆：单一 Markdown 文档 ---------------- */
  async function loadMemory(force) {
    const editor = $('#memoryEditor');
    if (!editor) return;
    if (S.memoryLoaded && !force) return;
    const res = await call('memory', 'read');
    if (res && res.ok) {
      editor.value = res.content || '';
      S.memoryLoaded = true;
    } else toast((res && res.error) || T('记忆读取失败'));
  }

  async function saveMemoryDocument() {
    const editor = $('#memoryEditor');
    if (!editor) return;
    const content = editor.value.trim();
    if (!content) { toast(T('记忆内容不能为空；如需清空请点击清空记忆')); return; }
    const res = await call('memory', 'save', { content: content });
    if (!res || !res.ok) { toast((res && res.error) || T('保存失败')); return; }
    editor.value = res.content || content;
    toast(T('记忆已保存'));
  }

  async function clearMemory() {
    const editor = $('#memoryEditor');
    if (!editor || !editor.value.trim()) { toast(T('还没有记忆')); return; }
    if (!window.confirm(T('清空全部长期记忆？此操作不可撤销。'))) return;
    const res = await call('memory', 'clear');
    if (!res || !res.ok) { toast((res && res.error) || T('清空失败')); return; }
    editor.value = '';
    toast(T('记忆已清空'));
  }

  /* ---------------- 数据页与加密备份 ---------------- */
  function setDataStatus(id, text, kind) {
    const el = $(id);
    if (!el) return;
    el.textContent = text || '';
    el.className = 'field-status' + (kind ? ' ' + kind : '');
  }

  async function loadDataStats(force) {
    if (!force && S.dataStatsLoading) return;
    S.dataStatsLoading = true;
    const res = await call('data_stats');
    S.dataStatsLoading = false;
    if (!res || !res.ok) return;
    const usage = res.usage || {};
    $('#dataTokenTotal').textContent = fmtTokens(usage.total || 0);
    $('#dataTokenExact').textContent = fmtNum(usage.total || 0) + ' tokens';
    $('#dataInput').textContent = fmtNum(usage.input || 0);
    $('#dataOutput').textContent = fmtNum(usage.output || 0);
    $('#dataCacheRead').textContent = fmtNum(usage.cache_read || 0);
    $('#dataCacheWrite').textContent = fmtNum(usage.cache_write || 0);
    const counts = res.counts || {};
    $('#dataSessions').textContent = fmtNum(counts.sessions || 0);
    $('#dataMessages').textContent = fmtNum(counts.messages || 0);
    $('#dataTools').textContent = fmtNum(counts.tool_runs || 0);
    $('#dataFiles').textContent = fmtNum(counts.files || 0);
    $('#dataSchedules').textContent = fmtNum(counts.schedules || 0);
    $('#dataAudit').textContent = fmtNum(counts.audit || 0);
    $('#dataDbSize').textContent = fmtSize(res.database_bytes || 0);
    $('#dataUserSize').textContent = fmtSize(res.user_bytes || 0);
    const range = $('#dataUsageRange');
    if (range) {
      const first = res.first_at || '';
      const last = res.last_at || '';
      range.textContent = first
        ? T('统计范围：{first} 至 {last}。真实用量包含主对话、子代理、上下文交接与自动命名；未回传用量的历史不会估算补记。')
          .replace('{first}', first).replace('{last}', last || '—')
        : T('统计供应商返回的真实用量，包含主对话、子代理、上下文交接与自动命名；历史缺失用量不会虚构。');
    }
    const first = $('#dataFirstAt');
    if (first) {
      first.textContent = res.first_at
        ? T('最早消息时间：{time}；数据目录：{dir}')
          .replace('{time}', res.first_at).replace('{dir}', res.data_dir || '')
        : (res.data_dir || '');
      first.title = res.data_dir || '';
    }
    const models = res.models || [];
    $('#dataModelList').innerHTML = models.slice(0, 12).map(function (item) {
      return '<div class="data-model-row"><span title="' + esc(item.model) + '">' +
        esc(item.model || T('未知模型')) + '</span><b>' +
        fmtNum(item.total || 0) + ' tokens</b></div>';
    }).join('');
  }

  async function exportUserData() {
    const password = $('#dataExportPassword').value;
    const confirm = $('#dataExportConfirm').value;
    if (password.length < 12) {
      setDataStatus('#dataExportStatus', T('密码至少需要 12 个字符'), 'fail');
      return;
    }
    if (password !== confirm) {
      setDataStatus('#dataExportStatus', T('两次输入的密码不一致'), 'fail');
      return;
    }
    const btn = $('#dataExportBtn');
    $('#dataExportPassword').value = '';
    $('#dataExportConfirm').value = '';
    btn.disabled = true;
    setDataStatus('#dataExportStatus', T('正在生成加密备份…'));
    try {
      const res = await call('data_export', { password: password, confirm: confirm });
      if (!res) { setDataStatus('#dataExportStatus', ''); return; }
      if (res.cancelled) { setDataStatus('#dataExportStatus', ''); return; }
      if (!res.ok) {
        setDataStatus('#dataExportStatus', res.error || T('导出失败'), 'fail');
        return;
      }
      setDataStatus('#dataExportStatus',
        T('已导出 {size}，共 {count} 个文件').replace('{size}', fmtSize(res.size)).replace('{count}', res.files), 'ok');
      if (window.confirm(T('加密备份已生成。是否在文件夹中显示？'))) {
        call('reveal_path', res.path);
      }
    } finally {
      btn.disabled = false;
    }
  }

  async function importUserData() {
    const path = $('#dataImportPath').value.trim();
    const password = $('#dataImportPassword').value;
    if (!path) { setDataStatus('#dataImportStatus', T('请先选择备份文件'), 'fail'); return; }
    if (!password) { setDataStatus('#dataImportStatus', T('请输入备份密码'), 'fail'); return; }
    if (!window.confirm(T('导入将替换当前全部用户数据。当前数据会先保留可回滚副本，确定继续吗？'))) return;
    const btn = $('#dataImportBtn');
    $('#dataImportPassword').value = '';
    btn.disabled = true;
    setDataStatus('#dataImportStatus', T('正在校验密码、完整性和文件清单…'));
    try {
      const res = await call('data_import', { path: path, password: password });
      if (!res || !res.ok) {
        setDataStatus('#dataImportStatus', (res && res.error) || T('导入失败'), 'fail');
        return;
      }
      setDataStatus('#dataImportStatus', T('验证成功，需要重启 Nexus 完成恢复'), 'ok');
      if (window.confirm(T('备份验证成功。现在退出并自动重启 Nexus 完成导入吗？'))) {
        const restarted = await call('data_restart');
        if (!restarted || !restarted.ok) {
          setDataStatus('#dataImportStatus', (restarted && restarted.error) ||
            T('请手动退出并重新打开 Nexus'), 'fail');
        }
      }
    } finally {
      btn.disabled = false;
    }
  }

  /* ---------------- 设置分页与厂商 ---------------- */
  function showSettingsPage(page) {
    const target = page || 'groupAccount';
    const pages = document.querySelectorAll('.settings-page');
    let found = false;
    Array.prototype.slice.call(pages).forEach(function (el) {
      const on = el.dataset.page === target;
      el.hidden = !on;
      if (on) found = true;
    });
    if (!found) return;
    S.settingsPage = target;
    Array.prototype.slice.call(document.querySelectorAll('.settings-nav-item')).forEach(function (btn) {
      const on = btn.dataset.target === target;
      btn.classList.toggle('active', on);
      if (on && btn.scrollIntoView && btn.parentElement &&
          btn.parentElement.scrollWidth > btn.parentElement.clientWidth) {
        btn.scrollIntoView({ inline: 'nearest', block: 'nearest' });
      }
    });
    const box = $('.settings-pages');
    if (box) box.scrollTop = 0;
    if (target === 'groupPerf') { refreshPerfStats(true); refreshGameStatus(); refreshBoost(); }
    if (target === 'groupModel') renderProviderGrid();
    if (target === 'groupSkills') { loadSkills(); loadPrompts(); }
    if (target === 'groupPlugins') loadPlugins();
    if (target === 'groupAppearance') syncAppearanceControls(S.settings || {});
    if (target === 'groupMemory') loadMemory(true);
    if (target === 'groupFiles') loadDataStats();
    const skillsBtn = $('#skillsNavBtn');
    if (skillsBtn && target !== 'groupSkills') skillsBtn.classList.remove('active');
  }

  /* ---------------- 设置项搜索 ---------------- */
  let settingsSearchTimer = 0;

  function buildSettingsIndex() {
    const out = [];
    const seen = Object.create(null);
    Array.prototype.slice.call(document.querySelectorAll('.settings-page')).forEach(function (page) {
      const pageId = page.dataset.page;
      const nav = document.querySelector('.settings-nav-item[data-target="' + pageId + '"]');
      const pageLabel = nav ? nav.textContent.trim() : '';
      Array.prototype.slice.call(page.querySelectorAll(
        '.group-title, .settings-title, .field > span:first-child, .switch-row > span, .perf-label'
      )).forEach(function (el) {
        const label = (el.textContent || '').trim();
        if (!label) return;
        const key = pageId + '|' + label;
        if (seen[key]) return;
        seen[key] = 1;
        out.push({ page: pageId, pageLabel: pageLabel, label: label, el: el });
      });
    });
    return out;
  }

  function runSettingsSearch(query) {
    const box = $('#settingsSearchResults');
    if (!box) return;
    const q = String(query || '').trim().toLowerCase();
    if (!q) {
      box.hidden = true;
      box.innerHTML = '';
      return;
    }
    const hits = buildSettingsIndex().filter(function (item) {
      return item.label.toLowerCase().indexOf(q) >= 0 ||
        item.pageLabel.toLowerCase().indexOf(q) >= 0;
    }).slice(0, 12);
    if (!hits.length) {
      box.innerHTML = '<div class="settings-search-empty">' + esc(T('没有匹配的设置项')) + '</div>';
      box.hidden = false;
      return;
    }
    box.innerHTML = hits.map(function (item, i) {
      return '<button type="button" class="settings-search-item" data-i="' + i + '">' +
        '<span class="ssi-title">' + esc(item.label) + '</span>' +
        '<span class="ssi-meta">' + esc(item.pageLabel) + '</span></button>';
    }).join('');
    box.hidden = false;
    Array.prototype.slice.call(box.querySelectorAll('.settings-search-item')).forEach(function (btn) {
      btn.addEventListener('click', function () {
        const item = hits[Number(btn.dataset.i)];
        if (!item) return;
        box.hidden = true;
        showSettingsPage(item.page);
        requestAnimationFrame(function () {
          const target = item.el.closest('.group') || item.el;
          try { target.scrollIntoView({ block: 'center', behavior: 'smooth' }); }
          catch (e) { target.scrollIntoView(); }
          target.classList.remove('settings-hit');
          void target.offsetWidth;
          target.classList.add('settings-hit');
          setTimeout(function () { target.classList.remove('settings-hit'); }, 1600);
        });
      });
    });
  }

  function bindSettingsSearch() {
    const input = $('#settingsSearch');
    const box = $('#settingsSearchResults');
    if (!input || !box) return;
    input.addEventListener('input', function () {
      clearTimeout(settingsSearchTimer);
      settingsSearchTimer = setTimeout(function () { runSettingsSearch(input.value); }, 120);
    });
    input.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        input.value = '';
        box.hidden = true;
        input.blur();
      }
      if (e.key === 'Enter') {
        const first = box.querySelector('.settings-search-item');
        if (first) { e.preventDefault(); first.click(); }
      }
    });
    document.addEventListener('click', function (e) {
      if (!e.target.closest('.settings-search')) box.hidden = true;
    });
  }

  function renderProviderGrid() {
    const grid = $('#providerGrid');
    if (!grid) return;
    const st = S.settings || {};
    const active = st.active_provider || st.provider || '';
    grid.innerHTML = '';
    providerCatalog().forEach(function (info) {
      const state = providerState(info.id);
      const configured = !!state.configured;
      const card = document.createElement('button');
      card.type = 'button';
      card.className = 'provider-card' +
        (configured ? ' configured' : '') +
        (S.settingsProvider === info.id ? ' selected' : '') +
        (active === info.id ? ' active' : '');
      card.style.setProperty('--provider-color', info.color || '#64748b');

      const head = document.createElement('div');
      head.className = 'provider-card-head';
      const mark = document.createElement('span');
      mark.className = 'provider-mark';
      applyProviderMark(mark, info.id);
      const name = document.createElement('span');
      name.className = 'provider-card-name';
      name.textContent = info.id === 'custom' ? (state.name || info.name) : info.name;
      head.appendChild(mark);
      head.appendChild(name);

      const note = document.createElement('div');
      note.className = 'provider-card-note';
      note.textContent = info.id === 'custom'
        ? ((state.base_url || '') || T('OpenAI / Anthropic 兼容接口'))
        : (info.note || '');

      const foot = document.createElement('div');
      foot.className = 'provider-card-foot';
      const status = document.createElement('span');
      status.className = 'provider-state' + (configured ? ' on' : '');
      status.textContent = configured ? T('已配置') : T('未配置');
      foot.appendChild(status);
      if (active === info.id) {
        const current = document.createElement('span');
        current.className = 'provider-current';
        current.textContent = T('当前使用');
        foot.appendChild(current);
      }

      card.appendChild(head);
      card.appendChild(note);
      card.appendChild(foot);
      card.addEventListener('click', function () { openProviderDetail(info.id); });
      grid.appendChild(card);
    });
  }

  function openProviderDetail(id) {
    const info = providerInfo(id);
    if (!info) return;
    const state = providerState(id);
    S.settingsProvider = id;
    const savedModels = (state.models && state.models.length)
      ? state.models.slice()
      : (info.models || []).map(function (m) { return m.id; });
    S.providerDraftModels = savedModels;
    const st = S.settings || {};
    S.providerDraftModel = (st.active_provider === id && st.active_model)
      ? st.active_model
      : (savedModels[0] || '');
    S.providerDraftKind = state.kind || info.kind || 'openai';

    const detail = $('#providerDetail');
    if (!detail) return;
    detail.hidden = false;
    applyProviderMark($('#pdMark'), id);
    if ($('#pdName')) $('#pdName').textContent = id === 'custom' ? (state.name || info.name) : info.name;
    if ($('#pdKind')) $('#pdKind').textContent = S.providerDraftKind === 'anthropic' ? 'Anthropic' : 'OpenAI';
    if ($('#pdBase')) $('#pdBase').value = state.base_url || info.base_url || '';
    if ($('#pdKey')) $('#pdKey').value = '';
    if ($('#pdStatus')) { $('#pdStatus').className = 'field-status'; $('#pdStatus').textContent = ''; }
    const customFields = $('#pdCustomFields');
    if (customFields) customFields.hidden = id !== 'custom';
    if (id === 'custom') {
      if ($('#pdDisplayName')) $('#pdDisplayName').value = state.name || '';
      Array.prototype.slice.call(document.querySelectorAll('#pdKindSeg .seg-btn')).forEach(function (btn) {
        btn.classList.toggle('active', btn.dataset.kind === S.providerDraftKind);
      });
    }
    const docs = $('#pdDocs');
    if (docs) {
      const links = [];
      if (info.docs_url) {
        links.push('<a class="link" href="' + esc(info.docs_url) + '" target="_blank" rel="noreferrer">' + esc(T('厂商文档')) + '</a>');
      }
      if (info.key_url) {
        links.push('<a class="link" href="' + esc(info.key_url) + '" target="_blank" rel="noreferrer">' + esc(T('获取 API Key')) + '</a>');
      }
      docs.innerHTML = links.join(' · ');
    }
    renderProviderModels();
    renderProviderGrid();
    if (detail.scrollIntoView) detail.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }

  function renderProviderModels() {
    const box = $('#pdModels');
    if (!box) return;
    box.innerHTML = '';
    if (!S.providerDraftModels.length) {
      box.innerHTML = '<span class="hint">' + esc(T('还没有模型，点「刷新可用模型」或手动添加')) + '</span>';
      return;
    }
    S.providerDraftModels.forEach(function (model) {
      const chip = document.createElement('span');
      chip.className = 'model-chip' + (S.providerDraftModel === model ? ' on' : '');
      const label = document.createElement('span');
      label.textContent = modelLabel(S.settingsProvider, model);
      label.addEventListener('click', function () {
        S.providerDraftModel = model;
        renderProviderModels();
      });
      const del = document.createElement('span');
      del.className = 'chip-x';
      del.textContent = '×';
      del.title = T('移除');
      del.addEventListener('click', function (e) {
        e.stopPropagation();
        S.providerDraftModels = S.providerDraftModels.filter(function (m) { return m !== model; });
        if (S.providerDraftModel === model) S.providerDraftModel = S.providerDraftModels[0] || '';
        renderProviderModels();
      });
      chip.appendChild(label);
      chip.appendChild(del);
      box.appendChild(chip);
    });
  }

  function addProviderModel() {
    const input = $('#pdModelInput');
    if (!input) return;
    const value = input.value.trim();
    if (!value) return;
    if (S.providerDraftModels.indexOf(value) < 0) S.providerDraftModels.push(value);
    if (!S.providerDraftModel) S.providerDraftModel = value;
    input.value = '';
    renderProviderModels();
  }

  async function saveProviderDetail(activate) {
    const id = S.settingsProvider;
    if (!id) return;
    const status = $('#pdStatus');
    const setStatus = function (text, cls) {
      if (!status) return;
      status.className = 'field-status' + (cls ? ' ' + cls : '');
      status.textContent = text || '';
    };
    if (activate && !S.providerDraftModel && S.providerDraftModels.length) {
      S.providerDraftModel = S.providerDraftModels[0];
    }
    const payload = {
      id: id,
      base_url: $('#pdBase') ? $('#pdBase').value.trim() : '',
      models: S.providerDraftModels,
      activate: !!activate,
      model: S.providerDraftModel,
    };
    if (id === 'custom') {
      payload.name = $('#pdDisplayName') ? $('#pdDisplayName').value.trim() : '';
      payload.kind = S.providerDraftKind;
    }
    const key = $('#pdKey') ? $('#pdKey').value.trim() : '';
    if (key) payload.api_key = key;
    setStatus(T('保存中…'), '');
    const res = await call('provider_save', payload);
    if (!res || !res.ok) {
      setStatus((res && res.error) || T('保存失败'), 'fail');
      return false;
    }
    if (res.state) S.settings = res.state;
    if ($('#pdKey')) $('#pdKey').value = '';
    renderProviderGrid();
    renderModelMenu();
    renderProviderModels();
    const state = providerState(id);
    if ($('#pdName') && id === 'custom') $('#pdName').textContent = state.name || '自定义';
    setStatus(activate ? T('已保存并设为当前') : T('已保存'), 'ok');
    toast(activate ? T('已设为当前模型厂商') : T('厂商配置已保存'));
    return true;
  }

  async function testProviderDetail() {
    const id = S.settingsProvider;
    if (!id) return;
    const status = $('#pdStatus');
    if (status) { status.className = 'field-status'; status.textContent = T('测试中…'); }
    const res = await call('provider_test', {
      id: id,
      base_url: $('#pdBase') ? $('#pdBase').value.trim() : '',
      api_key: $('#pdKey') ? $('#pdKey').value.trim() : '',
      model: S.providerDraftModel || S.providerDraftModels[0] || '',
      kind: id === 'custom' ? S.providerDraftKind : providerState(id).kind,
    });
    if (!status) return;
    if (res && res.ok) {
      status.className = 'field-status ok';
      status.textContent = TF('连接正常：{text}', { text: res.text || 'OK' });
    } else {
      status.className = 'field-status fail';
      let detail = '';
      if (res && res.detail && (S.settings.show_api_errors !== false)) {
        detail = ' ' + (res.status ? 'HTTP ' + res.status + ' ' : '') + res.detail;
      }
      status.textContent = ((res && res.error) || T('连接失败')) +
        (res && res.hint ? '（' + res.hint + '）' : '') + detail;
    }
  }

  async function refreshProviderModels() {
    const id = S.settingsProvider;
    if (!id) return;
    const status = $('#pdStatus');
    if (status) { status.className = 'field-status'; status.textContent = T('读取模型列表…'); }
    const res = await call('provider_models', {
      id: id,
      base_url: $('#pdBase') ? $('#pdBase').value.trim() : '',
      api_key: $('#pdKey') ? $('#pdKey').value.trim() : '',
      kind: id === 'custom' ? S.providerDraftKind : providerState(id).kind,
    });
    if (!res || !res.ok) {
      if (status) {
        status.className = 'field-status fail';
        status.textContent = (res && res.error) || T('读取失败');
      }
      return;
    }
    const list = (res.models || []).map(function (m) { return m.id; });
    if (!list.length) {
      if (status) { status.className = 'field-status fail'; status.textContent = T('接口没有返回模型'); }
      return;
    }
    S.providerDraftModels = list;
    if (list.indexOf(S.providerDraftModel) < 0) S.providerDraftModel = list[0];
    renderProviderModels();
    if (status) {
      status.className = 'field-status ok';
      status.textContent = TF('读取到 {n} 个模型，保存后生效', { n: list.length });
    }
  }

  async function clearProviderKey() {
    const id = S.settingsProvider;
    if (!id) return;
    if (!window.confirm(T('确定清除这个厂商的 API Key 吗？'))) return;
    const res = await call('provider_save', { id: id, clear_key: true });
    if (res && res.ok) {
      if (res.state) S.settings = res.state;
      if ($('#pdKey')) $('#pdKey').value = '';
      renderProviderGrid();
      renderModelMenu();
      if ($('#pdStatus')) {
        $('#pdStatus').className = 'field-status ok';
        $('#pdStatus').textContent = T('已清除 Key');
      }
    } else {
      toast((res && res.error) || T('清除失败'));
    }
  }

  function contextLimitValue() {
    const preset = $('#setContextPreset') ? $('#setContextPreset').value : String(S.contextLimit || 131072);
    return parseInt(preset, 10) >= 600000 ? 1048576 : 131072;
  }

  function applyContextStats(res) {
    S.contextTokens = Number(res.used) || 0;
    S.contextLimit = Number(res.limit) || contextLimitValue();
    S.contextPercent = Number(res.percent) || 0;
    S.contextSummarized = !!res.summarized;
    updateContextUsage();
    updateStatusBar();
  }

  async function refreshContextStats(sessionId) {
    const id = sessionId === undefined ? S.sessionId : sessionId;
    if (!id) {
      applyContextStats({ used: 0, limit: contextLimitValue(), percent: 0, summarized: false });
      return;
    }
    const res = await call('context_stats', { session_id: id });
    if (!res || !res.ok) return;
    if (String(id) !== String(S.sessionId)) return;
    applyContextStats(res);
  }

  function updateContextUsage() {
    const text = $('#contextUsageText');
    const pctEl = $('#contextUsagePct');
    const bar = $('#contextUsageBar');
    const limit = S.contextLimit || contextLimitValue();
    const used = S.contextTokens || 0;
    const pct = Math.max(0, Math.min(100, Math.round(used / limit * 1000) / 10));
    if (text) {
      text.textContent = TF('当前约 {used} / {limit} tokens', {
        used: used.toLocaleString(), limit: limit.toLocaleString(),
      });
    }
    if (pctEl) pctEl.textContent = pct + '%';
    if (bar) {
      bar.style.width = Math.min(100, pct) + '%';
      bar.className = 'context-meter-fill' + (pct >= 80 ? ' danger' : (pct >= 50 ? ' warn' : ''));
    }
  }

  function setCompressStatus(text, cls) {
    const el = $('#compressStatus');
    if (!el) return;
    el.className = 'field-status' + (cls ? ' ' + cls : '');
    el.textContent = text || '';
  }

  async function compressNow() {
    if (!S.sessionId) { toast('请先打开一个会话'); return; }
    if (S.streaming || S.compressing) return;
    S.compressing = true;
    updateStatusBar();
    setCompressStatus(T('正在压缩上下文…'), '');
    const res = await call('compress_context', { session_id: S.sessionId });
    if (!res || !res.ok) {
      S.compressing = false;
      updateStatusBar();
      const msg = (res && res.error) || '压缩失败';
      setCompressStatus(msg, 'fail');
      toast(msg);
    }
  }

  function setPerfText(id, text) {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
  }

  function fmtCpu(value) {
    return (Number(value) || 0).toFixed(2) + '%';
  }

  function fmtMem(value) {
    const n = Number(value) || 0;
    return n >= 1000 ? (n / 1024).toFixed(2) + ' GB' : n.toFixed(1) + ' MB';
  }

  async function refreshPerfStats(force) {
    if (perfBusy) return;
    if (!force && S.view !== 'settings') return;
    perfBusy = true;
    try {
      if (force) {
        // 先采样一次建立基线，再短暂等待后取真实增量，避免首次显示 0.00%
        await call('perf_stats');
        await new Promise(function (resolve) { setTimeout(resolve, 300); });
      }
      const res = await call('perf_stats');
      if (!res || !res.ok) return;
      const backend = res.backend || {};
      const app = res.app || {};
      const system = res.system || {};
      setPerfText('perfBackendCpu', fmtCpu(backend.cpu_percent));
      setPerfText('perfBackendMem', fmtMem(backend.mem_mb));
      setPerfText('perfBackendThreads', String(backend.threads || 0));
      setPerfText('perfAppCpu', fmtCpu(app.cpu_percent));
      setPerfText('perfAppMem', fmtMem(app.mem_mb));
      setPerfText('perfAppProcesses', String(app.processes || 0));
      setPerfText('perfSystemCpu', fmtCpu(system.cpu_percent));
      setPerfText('perfSystemMem', TF('{used} / {total}', {
        used: fmtMem(system.mem_used_mb), total: fmtMem(system.mem_total_mb),
      }));
      const last = res.last_run;
      const lastEl = $('#perfLastRun');
      if (lastEl) {
        lastEl.textContent = last
          ? TF('上次对话：平均 CPU {cpu} · 用时 {sec}s · 结束时内存 {mem}', {
              cpu: fmtCpu(last.avg_cpu_percent),
              sec: Number(last.duration_s || 0).toFixed(1),
              mem: fmtMem(last.mem_mb),
            })
          : T('上次对话：—');
        lastEl.className = 'perf-run' + (last
          ? (Number(last.avg_cpu_percent) <= 1 ? ' ok' : ' warn') : '');
      }
      const updated = $('#perfUpdated');
      if (updated) {
        updated.textContent = TF('更新于 {time}', { time: new Date().toLocaleTimeString() });
      }
    } finally {
      perfBusy = false;
    }
  }

  async function refreshGameStatus() {
    const res = await call('game_mode_status');
    if (!res) return;
    const el = $('#gameStatus');
    if (el) {
      let text = T('未检测到游戏');
      if (res.enabled === false) text = T('游戏守护已关闭');
      else if (res.game) text = TF('正在游戏：{name}', { name: res.game });
      else if (res.launcher) text = TF('检测到平台：{name}', { name: res.launcher });
      if (res.optimized) text += ' · ' + T('优化已开启');
      el.textContent = text;
      el.classList.toggle('on', !!res.optimized);
    }
    const status = $('#gameOptimizeStatus');
    if (status) {
      const warnings = (res.warnings || []).join('，');
      const actions = (res.actions || []).join('，');
      status.textContent = warnings || actions || '';
      status.classList.toggle('warn', !!warnings.length);
    }
  }

  async function runGameOptimize() {
    const res = await call('game_mode_optimize');
    if (res && res.ok) {
      const warnings = (res.warnings || []).join('，');
      toast(warnings || T('已开启游戏优化'));
    }
    refreshGameStatus();
  }

  async function runGameRestore() {
    const res = await call('game_mode_restore');
    if (res && res.ok) toast(T('已恢复默认设置'));
    refreshGameStatus();
  }

  let boostItems = [];

  async function refreshBoost() {
    const box = $('#boostList');
    const status = $('#boostStatus');
    if (!box) return;
    if (status) status.textContent = T('扫描中…');
    const res = await call('game_boost_scan', { limit: 6 });
    if (status) status.textContent = '';
    boostItems = (res && res.items) ? res.items : [];
    if (!boostItems.length) {
      box.innerHTML = '<div class="field-note">' + esc(T('没有发现需要关闭的高开销程序。')) + '</div>';
      return;
    }
    box.innerHTML = boostItems.map(function (item, i) {
      return '<label class="boost-row" data-i="' + i + '">' +
        '<input type="checkbox" checked>' +
        '<span class="boost-name">' + esc(item.title || item.name || '') + '</span>' +
        '<span class="boost-meta">' + Number(item.cpu || 0).toFixed(1) + '% · ' +
          fmtMem(item.mem_mb) + '</span></label>';
    }).join('');
  }

  async function closeBoost() {
    const picks = [];
    Array.prototype.slice.call(document.querySelectorAll('#boostList .boost-row')).forEach(function (row) {
      const input = row.querySelector('input');
      if (!input || !input.checked) return;
      const item = boostItems[Number(row.dataset.i)];
      if (item) picks.push({ pid: item.pid, name: item.name });
    });
    const status = $('#boostStatus');
    if (!picks.length) {
      if (status) status.textContent = T('请先勾选要关闭的程序');
      return;
    }
    const res = await call('game_boost_close', {
      items: picks,
      force: $('#boostForce') ? $('#boostForce').checked : true,
    });
    if (!res) return;
    const closed = res.closed || [];
    const failed = res.failed || [];
    if (closed.length) toast(TF('已关闭：{names}', { names: closed.join('、') }));
    if (failed.length) toast(TF('关闭失败：{names}', { names: failed.join('、') }));
    refreshBoost();
  }

  /* ---------------- 右侧模型电脑 ---------------- */
  function mountSandboxWorkspace() {
    const existing = rpTabByKind('sandbox');
    if (existing) { activateRpTab(existing.id); return existing; }
    const view = $('#rpViewSandbox');
    const old = S.vd.detachedTab;
    const tab = old || {
      id: 'sandbox-' + (++S.rpSeq), kind: 'sandbox', title: T('模型电脑'),
      closable: true, view: view,
    };
    S.vd.detachedTab = null;
    if (!tab.view.parentNode) $('#rpViews').appendChild(tab.view);
    mountRpTab(tab, tab.view);
    refreshVdStatus();
    return tab;
  }

  function vdVisible() {
    return S.rightOpen && S.rpActive && S.rpActive.indexOf('sandbox-') === 0 &&
      !document.hidden && rpTabByKind('sandbox');
  }

  function vdOverlayOpen() {
    // 只按实际存在的浮层判断。embedSuppress 是全局标志，菜单或灯箱关闭后
    // 可能残留为 true，会让模型电脑画面被永久隐藏。
    return !!document.querySelector(
      '.modal-mask:not([hidden]), .lightbox:not([hidden]), ' +
      '.plugin-window:not([hidden]), .plugin-grid-pop:not([hidden])'
    );
  }

  function stopVdStreaming() {
    if (S.vd.timer) { clearTimeout(S.vd.timer); S.vd.timer = 0; }
    if (S.vd.layoutTimer) { clearTimeout(S.vd.layoutTimer); S.vd.layoutTimer = 0; }
    vdSetViewVisible(false);
  }

  function updateVdStreaming() {
    if (vdVisible()) {
      refreshVdStatus();
      if (!S.vd.timer) S.vd.timer = setTimeout(vdStatusTick, 250);
      requestAnimationFrame(function () { syncVdViewRect(); });
    } else {
      stopVdStreaming();
    }
  }

  function vdSetViewVisible(visible) {
    const video = $('#vdVideo');
    if (!video) return;
    const shouldShow = !!visible && vdVisible() && !vdOverlayOpen();
    video.style.visibility = shouldShow ? 'visible' : 'hidden';
    if (shouldShow) {
      // 不再回调 syncVdViewRect，避免与布局同步互相递归。
      if (S.vd.hls && video.paused) video.play().catch(function () {});
    } else {
      video.pause();
    }
  }

  function vdViewportSize() {
    const stage = $('#vdStage');
    if (!stage) return { width: 0, height: 0 };
    const available = stage.getBoundingClientRect();
    const display = (S.vd.status && S.vd.status.display) || {};
    let sw = Number(display.width || S.vd.displayWidth || 0);
    let sh = Number(display.height || S.vd.displayHeight || 0);
    if (!sw || !sh) {
      const video = $('#vdVideo');
      sw = Number(video && video.videoWidth || 0) || 16;
      sh = Number(video && video.videoHeight || 0) || 9;
    }
    const width = Math.max(120, available.width);
    const height = Math.max(80, available.height);
    const scale = Math.min(width / sw, height / sh);
    return {
      width: Math.max(120, Math.round(sw * scale)),
      height: Math.max(80, Math.round(sh * scale)),
      screenW: sw, screenH: sh, scale: scale,
    };
  }

  function syncVdViewRect() {
    const wrap = $('#vdScreenWrap');
    const stage = $('#vdStage');
    if (!wrap || !stage) return;
    if (!vdVisible() || vdOverlayOpen() || !(S.vd.status && S.vd.status.active)) {
      vdSetViewVisible(false);
      return;
    }
    const size = vdViewportSize();
    wrap.style.width = size.width + 'px';
    wrap.style.height = size.height + 'px';
    wrap.style.aspectRatio = size.screenW + ' / ' + size.screenH;
    // 关键：面板可见时必须把视频元素恢复为可见。此前只有隐藏分支，
    // 面板打开后视频一直在后台播放却不可见，表现为黑屏且没有任何错误日志。
    const video = $('#vdVideo');
    if (video) {
      video.style.visibility = 'visible';
      if (S.vd.hls && video.paused) video.play().catch(function () {});
    }
    vdAttachView();
    if (S.vd.hls) {
      const connecting = $('#vdConnecting');
      if (connecting && !$('#vdVideo').paused) connecting.hidden = true;
    }
  }

  function vdDestroyPlayer() {
    const vd = S.vd;
    vdStopDiag();
    if (vd.hls) {
      try { vd.hls.destroy(); } catch (e) { /* ignore */ }
      vd.hls = null;
    }
    const video = $('#vdVideo');
    if (video) {
      video.pause();
      video.removeAttribute('src');
      video.load();
      video.hidden = true;
    }
    if (vd.videoRequested) call('sandbox_video_stop', {});
    vd.videoRequested = false;
    vd.videoUrl = '';
    vd.viewAttached = false;
  }

  function vdShowVideoError(message) {
    const connecting = $('#vdConnecting');
    const text = $('#vdConnectingText');
    if (!connecting) return;
    connecting.hidden = false;
    connecting.classList.add('error');
    if (text) text.textContent = message || T('视频画面连接失败，正在重试…');
  }

  function vdStartPlayer(info) {
    const video = $('#vdVideo');
    if (!video || !info || !info.base_url) return;
    const url = info.base_url + info.playlist;
    if (S.vd.videoUrl === url && S.vd.hls) return;
    if (S.vd.hls) { try { S.vd.hls.destroy(); } catch (e) { /* ignore */ } }
    S.vd.videoUrl = url;
    S.vd.viewAttached = true;
    video.hidden = false;
    video.style.visibility = 'visible';
    const connecting = $('#vdConnecting');
    if (connecting) {
      connecting.hidden = false;
      connecting.classList.remove('error');
    }
    if (window.Hls && Hls.isSupported()) {
      let retries = 0;
      const attach = function () {
        const hls = new Hls({
          lowLatencyMode: false,
          // 0.5 秒分片下 TARGETDURATION 仍为 1，同步窗口取 1 个目标时长即可；
          // 之前取 2 时播放器稳定落后 2.7–3.5 秒。
          liveSyncDurationCount: 1,
          liveMaxLatencyDurationCount: 4,
          maxBufferLength: 2,
          backBufferLength: 2,
          enableWorker: true,
          manifestLoadingTimeOut: 15000,
          manifestLoadingMaxRetry: 8,
          levelLoadingMaxRetry: 8,
          fragLoadingMaxRetry: 8,
        });
        S.vd.hls = hls;
        hls.loadSource(url);
        hls.attachMedia(video);
        hls.on(Hls.Events.MANIFEST_PARSED, function () {
          video.play().catch(function () {});
        });
        hls.on(Hls.Events.FRAG_BUFFERED, function () {
          if (connecting) connecting.hidden = true;
          video.hidden = false;
          S.vd.watchdog = 0;
          vdStopDiag();
        });
        hls.on(Hls.Events.ERROR, function (_event, data) {
          if (!data || !data.fatal) return;
          const noLevels = !hls.levels || !hls.levels.length;
          // 等待首个播放列表期间的重复 404 只记录前两次，避免刷爆诊断日志。
          if (window.reportFrontendError && (!noLevels || retries < 2)) {
            window.reportFrontendError('video_hls_' + String(data.type || 'unknown'),
              'HLS fatal: ' + String(data.details || '') + ' ' +
              (data.error && data.error.message ? data.error.message : ''), {
                stack: data.error && data.error.stack,
                source: data.url || url,
              });
          }
          if (data.type === Hls.ErrorTypes.NETWORK_ERROR) {
            if (noLevels) {
              // 播放列表还没生成时首次拉取会 404。hls.js 对 404 不做内部重试，
              // startLoad() 也不会重新请求播放列表，只能重建实例后重试。
              retries += 1;
              if (retries > 12) {
                try { hls.destroy(); } catch (e) { /* ignore */ }
                if (S.vd.hls === hls) S.vd.hls = null;
                S.vd.videoUrl = '';
                S.vd.viewAttached = false;
                S.vd.videoRequested = false;
                S.vd.videoFailedAt = 0;
                vdStopDiag();
                return;
              }
              vdShowVideoError(T('视频流尚未就绪，正在等待编码器…'));
              setTimeout(function () {
                if (S.vd.hls !== hls) return;
                try { hls.destroy(); } catch (e) { /* ignore */ }
                S.vd.hls = null;
                attach();
              }, 1000);
              return;
            }
            vdShowVideoError(T('视频流尚未就绪，正在等待编码器…'));
            setTimeout(function () {
              if (S.vd.hls === hls) hls.startLoad();
            }, 1200);
          } else if (data.type === Hls.ErrorTypes.MEDIA_ERROR) {
            try { hls.recoverMediaError(); } catch (e) { /* ignore */ }
          } else {
            vdShowVideoError(T('视频画面连接失败，正在重试…'));
            hls.destroy();
            if (S.vd.hls === hls) S.vd.hls = null;
            S.vd.videoUrl = '';
            // 允许下一轮状态轮询重新挂载并重启编码器，否则会永久停在失败状态。
            S.vd.viewAttached = false;
            S.vd.videoRequested = false;
            S.vd.videoFailedAt = 0;
            vdStopDiag();
          }
        });
      };
      attach();
      vdStartDiag(url);
    } else if (video.canPlayType('application/vnd.apple.mpegurl')) {
      video.src = url;
      video.play().catch(function () {});
    } else {
      vdShowVideoError(T('当前 WebView2 不支持 HLS 视频播放。'));
    }
    if (!video._vdBound) {
      video._vdBound = true;
      const hideOverlay = function () {
        const box = $('#vdConnecting');
        if (box) box.hidden = true;
        video.hidden = false;
        S.vd.watchdog = 0;
        vdStopDiag();
      };
      video.addEventListener('playing', hideOverlay);
      video.addEventListener('timeupdate', hideOverlay);
    }
  }

  function vdHiddenHint() {
    if (document.hidden) {
      return T('窗口当前不可见（最小化或被遮挡），恢复可见后会自动重新连接画面。');
    }
    if (vdOverlayOpen()) return T('有弹层遮挡画面，关闭后会自动恢复。');
    return T('视频画面连接失败，请查看诊断日志。');
  }

  function vdStopDiag() {
    if (S.vd.diagTimer) {
      clearInterval(S.vd.diagTimer);
      S.vd.diagTimer = 0;
    }
  }

  function vdStartDiag(url) {
    vdStopDiag();
    let ticks = 0;
    S.vd.diagTimer = setInterval(function () {
      ticks += 1;
      const video = $('#vdVideo');
      const wrap = $('#vdScreenWrap');
      const box = $('#vdConnecting');
      if (!video) { vdStopDiag(); return; }
      const playing = !video.paused && video.currentTime > 0;
      if (playing || ticks > 12) { vdStopDiag(); return; }
      const hls = S.vd.hls;
      const rect = wrap ? wrap.getBoundingClientRect() : null;
      if (window.reportFrontendError) {
        window.reportFrontendError('video_diag', 'video not playing yet (' + ticks + ')', {
          source: url,
          video: {
            readyState: video.readyState,
            networkState: video.networkState,
            paused: video.paused,
            currentTime: video.currentTime,
            videoWidth: video.videoWidth,
            videoHeight: video.videoHeight,
            hidden: video.hidden,
            visibility: video.style.visibility,
            overlayHidden: box ? box.hidden : null,
            wrapWidth: rect ? Math.round(rect.width) : 0,
            wrapHeight: rect ? Math.round(rect.height) : 0,
            levels: (hls && hls.levels) ? hls.levels.length : 0,
            mediaAttached: !!(hls && hls.media),
            mediaSourceState: (hls && hls.mediaSource) ? hls.mediaSource.readyState : '',
            pageVisibility: document.visibilityState,
            overlayOpen: vdOverlayOpen(),
            visible: vdVisible(),
          },
        });
      }
      // 页面可见、面板已打开，但 9 秒后仍没有任何分片被缓冲：重建播放器并
      // 重新请求编码器，避免 MediaSource 一直不打开时永久停在“连接中”。
      if (ticks >= 3 && ticks % 3 === 0 && vdVisible() && !vdOverlayOpen()) {
        S.vd.watchdog = (S.vd.watchdog || 0) + 1;
        if (S.vd.watchdog > 3) {
          vdShowVideoError(vdHiddenHint());
          vdStopDiag();
          return;
        }
        if (hls) { try { hls.destroy(); } catch (e) { /* ignore */ } }
        S.vd.hls = null;
        S.vd.videoUrl = '';
        S.vd.viewAttached = false;
        S.vd.videoRequested = false;
        S.vd.videoFailedAt = 0;
        vdStopDiag();
        setTimeout(vdAttachView, 200);
      }
    }, 3000);
  }

  async function vdAttachView() {
    if (S.vd.attachBusy || !vdVisible()) return;
    // 关闭后的自动清理阶段不再挂载画面或重启编码器。
    if (S.vd.status && (S.vd.status.cleaning || S.vd.status.state === 'cleaning')) return;
    S.vd.attachBusy = true;
    // 先隐藏外部窗口，再请求客户机开始编码；不等待视频首帧才隐藏。
    const res = await call('sandbox_view_attach', {});
    S.vd.attachBusy = false;
    if (!res) {
      // API 异常时 call() 返回 null；不能继续启动编码器，否则会在后端
      // 签名/IPC 故障期间形成每轮一次的无效 video_start 请求。
      vdShowVideoError(T('画面挂载接口调用失败，请查看诊断日志。'));
      S.vd.videoFailedAt = Date.now();
      return;
    }
    if (res.ok === false) {
      vdShowVideoError(res.error || T('正在等待沙箱远程会话窗口。'));
      return;
    }
    if (S.vd.videoStarting || S.vd.videoRequested) return;
    if (S.vd.videoFailedAt && Date.now() - S.vd.videoFailedAt < 8000) return;
    S.vd.videoStarting = true;
    const runtime = S.vd.status && (S.vd.status.video ||
      (S.vd.status.runtime && S.vd.status.runtime.video));
    vdShowVideoError((runtime && runtime.progress) ||
      T('正在准备连续视频组件，首次需要从 Nexus 官网下载，请稍候…'));
    const started = await call('sandbox_video_start', {
      fps: S.vd.is4k ? 20 : 18,
      bit_rate: S.vd.is4k ? 12000000 : 8000000,
    });
    S.vd.videoStarting = false;
    if (started && started.ok && started.base_url) {
      S.vd.videoRequested = true;
      S.vd.videoFailedAt = 0;
      vdStartPlayer(started);
    } else if (started && (started.code === 'video_preparing' || started.preparing)) {
      // 后台下载/解压期间保持重试，不按失败冷却，也不重复启动下载。
      S.vd.videoFailedAt = 0;
      vdShowVideoError(started.progress || T('正在下载并校验视频组件…'));
      setTimeout(vdAttachView, 900);
    } else {
      S.vd.videoRequested = false;
      S.vd.videoUrl = '';
      S.vd.videoFailedAt = Date.now();
      const detail = started && started.detail;
      const message = (started && (started.error || started.last_error)) ||
        T('视频编码器启动失败，正在重试…');
      vdShowVideoError(message);
      if (window.reportFrontendError && started && started.code === 'video_runtime_prepare_failed') {
        window.reportFrontendError('video_runtime_prepare_failed', message, {
          source: detail && detail.official_url,
          video: detail || {},
        });
      }
    }
  }

  function vdSetFullscreenFallback(enabled) {
    const root = document.querySelector('#rpViewSandbox .vdesktop');
    if (!root) return;
    root.classList.toggle('vd-fixed-fullscreen', !!enabled);
    S.vd.fullscreen = !!enabled || !!document.fullscreenElement;
    const exit = $('#vdExitFullscreen');
    if (exit) exit.hidden = !S.vd.fullscreen;
    requestAnimationFrame(syncVdViewRect);
    setTimeout(syncVdViewRect, 180);
  }

  function vdToggleFullscreen() {
    const root = document.querySelector('#rpViewSandbox .vdesktop');
    if (!root) return;
    if (document.fullscreenElement) {
      if (document.exitFullscreen) document.exitFullscreen().catch(function () {});
      return;
    }
    if (root.classList.contains('vd-fixed-fullscreen')) {
      vdSetFullscreenFallback(false);
      return;
    }
    const request = root.requestFullscreen && root.requestFullscreen();
    if (request && request.catch) {
      request.catch(function () { vdSetFullscreenFallback(true); });
    } else {
      vdSetFullscreenFallback(true);
    }
  }

  function scheduleVdLayout() {
    if (S.vd.layoutTimer) clearTimeout(S.vd.layoutTimer);
    S.vd.layoutTimer = setTimeout(function () {
      S.vd.layoutTimer = 0;
      syncVdViewRect();
    }, 60);
  }

  function vdSetText(id, text) {
    const el = $('#' + id);
    if (el) el.textContent = text || '';
  }

  function vdRenderStartProgress(res) {
    const box = $('#vdStartProgress');
    if (!box) return;
    const state = String(res.state || '');
    const starting = !!res.active && (state === 'starting' || state === 'preparing');
    box.hidden = !starting;
    if (!starting) return;
    const phases = {
      copy_files: { percent: 22, label: T('第 1/4 步 · 复制选择的文件与项目') },
      runtime: { percent: 45, label: T('第 2/4 步 · 准备客户机运行时') },
      windows: { percent: 62, label: T('第 3/4 步 · 启动 Windows 沙盒') },
      agent: { percent: 82, label: T('第 4/4 步 · 等待客户机代理连接') },
    };
    const phase = phases[res.start_phase] || phases.windows;
    const bar = $('#vdStartBar');
    if (bar) bar.style.width = phase.percent + '%';
    vdSetText('vdStartStep', res.start_detail || phase.label);
    vdSetText('vdStartElapsed', TF('已等待 {sec} 秒', {
      sec: Math.round(Number(res.start_elapsed) || 0),
    }));
    vdSetText('vdActionStatus', res.state_message || phase.label);
  }

  function renderVdStatus(res) {
    if (!res) return;
    const vd = S.vd;
    const previousRun = vd.runId;
    vd.status = res;
    if (res.run_id && previousRun && res.run_id !== previousRun) {
      vd.logs = [];
      vd.seenTools = {};
    }
    vd.runId = res.run_id || '';
    const active = !!res.active || !!res.cleanup_pending ||
      (!!res.run_id && res.state === 'error');
    const enabled = !!res.enabled;
    const state = res.state || '';
    const cleaning = !!res.cleaning || state === 'cleaning';
    vdSetText('vdStateText', res.state_message || res.message || '');
    const dot = $('#vdDot');
    if (dot) dot.dataset.state = active ? (state === 'running' ? 'running' : 'starting') : 'idle';
    const stop = $('#vdStopBtn');
    const exp = $('#vdExportBtn');
    const fullBtn = $('#vdFullscreenBtn');
    if (fullBtn) fullBtn.hidden = !active;
    {
      const display = res.display || {};
      const w = Number(display.width || vd.displayWidth || 0);
      const h = Number(display.height || vd.displayHeight || 0);
      if (w && h && vd.displayWidth && vd.displayHeight &&
          (w !== vd.displayWidth || h !== vd.displayHeight)) {
        // RDP 动态分辨率已改变：让状态轮询重新请求编码。
        // 旧版客户机不会自动重启编码器，这里也能恢复，不要求用户手动重开。
        if (vd.hls) { try { vd.hls.destroy(); } catch (e) { /* ignore */ } }
        vd.hls = null;
        vd.videoUrl = '';
        vd.viewAttached = false;
        vd.videoRequested = false;
        vd.videoFailedAt = 0;
        vd.lastVideoW = w;
        vd.lastVideoH = h;
      }
      vd.displayWidth = w;
      vd.displayHeight = h;
      vd.is4k = w >= 3840 && h >= 2160;
      const resolution = $('#vdResolutionBadge');
      if (resolution) {
        resolution.hidden = !active || !w || !h;
        resolution.textContent = w && h ? (w + '×' + h + (vd.is4k ? ' · 4K' : '')) : '';
        resolution.classList.toggle('is4k', vd.is4k);
      }
    }
    // 客户机重启编码器后播放列表序号归零，旧播放器必须立刻重建。
    // 否则只能等 9 秒看门狗触发，画面表现为长时间卡住。
    const videoStatus = res.video_status || {};
    const encoderStartedAt = Number(videoStatus.started_at || 0);
    if (encoderStartedAt && vd.videoStartedAt &&
        encoderStartedAt !== vd.videoStartedAt) {
      if (vd.hls) { try { vd.hls.destroy(); } catch (e) { /* ignore */ } }
      vd.hls = null;
      vd.videoUrl = '';
      vd.viewAttached = false;
      vd.videoRequested = false;
      vd.videoFailedAt = 0;
      vd.watchdog = 0;
      vdStopDiag();
      setTimeout(vdAttachView, 60);
    }
    if (encoderStartedAt) vd.videoStartedAt = encoderStartedAt;
    if (stop) {
      stop.hidden = !active;
      stop.disabled = cleaning;
      stop.textContent = cleaning ? T('正在清理…') : T('结束并清除');
    }
    if (exp) exp.hidden = !active || !(res.files || []).length || cleaning;
    const setup = $('#vdSetup');
    if (setup) setup.hidden = active;
    const root = document.querySelector('#rpViewSandbox .vdesktop');
    if (root) root.classList.toggle('running', active);
    const empty = $('#vdEmpty');
    const badge = $('#vdScreenBadge');
    const connecting = $('#vdConnecting');
    if (empty) empty.hidden = active;
    if (badge) badge.hidden = !active;
    if (connecting) connecting.hidden = !active || S.vd.viewAttached;
    if (cleaning) {
      // 关闭后系统可能还要几分钟释放映射目录；这里持续显示自动清理提示，
      // 不引导用户去手动结束窗口。
      if (connecting) {
        connecting.hidden = false;
        connecting.classList.remove('error');
      }
      vdSetText('vdConnectingText', res.state_message || T('正在自动清理临时文件…'));
    }
    vdRenderStartProgress(res);
    const recover = $('#vdRecoverBtn');
    if (recover) {
      const candidates = Array.isArray(res.recoverable) ? res.recoverable : [];
      recover.hidden = active || !candidates.length;
      if (candidates.length) {
        recover.textContent = TF('重新连接现有电脑（{sec} 秒前有响应）', {
          sec: Math.max(1, Math.round(Number(candidates[0].heartbeat_age) || 0)),
        });
      }
    }
    const cleanup = $('#vdCleanupBtn');
    if (cleanup) {
      const untracked = Array.isArray(res.untracked_pids) ? res.untracked_pids : [];
      cleanup.hidden = active || !untracked.length;
      if (untracked.length) {
        cleanup.textContent = TF('关闭未托管的沙箱窗口（{n}）', { n: untracked.length });
        vdSetText('vdActionStatus', T('检测到没有控制通道的沙箱窗口，它会占用唯一的沙箱名额，请先关闭。'));
      }
    }
    if (!active) {
      vdDestroyPlayer();
      call('sandbox_view_detach', {});
      const pointer = $('#vdPointer');
      if (pointer) pointer.hidden = true;
      const wrap = $('#vdScreenWrap');
      if (wrap) {
        wrap.style.width = '';
        wrap.style.height = '';
        wrap.style.aspectRatio = '';
      }
    } else {
      requestAnimationFrame(syncVdViewRect);
    }
    const enable = $('#vdEnableBtn');
    if (enable) {
      enable.hidden = enabled || !res.supported;
      enable.textContent = res.code === 'reboot_required' ? T('功能已启用，等待重启') : T('启用 Windows 沙盒');
    }
    const startOnly = $('#vdStartOnly');
    if (startOnly) startOnly.disabled = !enabled || vd.busy;
    vdRenderSelected();
    const runtimeText = $('#vdRuntimeText');
    if (runtimeText) {
      const node = res.node || {};
      const python = res.python || {};
      runtimeText.textContent = 'Node ' + (node.ready ? '✓' : '○') +
        ' · Python ' + (python.ready ? '✓' : '○') +
        (S.vd.runtimeBusy ? ' · ' + T('准备中…') : '');
      runtimeText.classList.toggle('ready', !!node.ready && !!python.ready);
    }
    const prepare = $('#vdPrepareRuntime');
    if (prepare) prepare.disabled = S.vd.runtimeBusy;
    const disk = $('#vdDiskText');
    if (disk) {
      const budget = Number(res.disk_budget_gb || 5);
      if (res.disk_used_gb == null) {
        disk.textContent = TF('本次改动估算暂不可用 · 预算 {gb}GB', { gb: budget });
      } else {
        disk.textContent = TF('本次系统盘变化约 {used} GB / {gb} GB 预算（估算）', {
          used: Number(res.disk_used_gb).toFixed(2), gb: budget,
        });
      }
      disk.classList.toggle('warn', !!res.disk_budget_exceeded);
    }
    const check = $('#vdCheckSummary');
    if (check) {
      const host = res;
      let text = res.message || '';
      if (enabled && host.memory_mb) {
        text = TF('环境就绪 · 自动分配约 {mem} MB 内存 · 关闭后全部清除', { mem: host.memory_mb });
      }
      check.textContent = text;
      check.classList.toggle('warn', !enabled);
    }
    if (!active && !previousRun && !vd.logs.length) {
      vdAddLog('system', res.message || T('模型电脑已就绪'));
    }
  }

  async function refreshVdStatus(lightweight) {
    const res = await call('sandbox_status', { lightweight: !!lightweight });
    if (res) renderVdStatus(res);
  }

  async function vdStatusTick() {
    S.vd.timer = 0;
    if (!vdVisible()) return;
    if (!S.vd.statusBusy) {
      S.vd.statusBusy = true;
      await refreshVdStatus(true);
      S.vd.statusBusy = false;
    }
    const active = !!(S.vd.status && S.vd.status.active);
    if (active) {
      syncVdViewRect();
      // 客户端可能比代理晚出现；尚未挂载时降低重试频率，避免堆积调用。
      if (!S.vd.viewAttached) setTimeout(vdAttachView, 1200);
      if (!S.vd.lastFullStatus || Date.now() - S.vd.lastFullStatus > 30000) {
        S.vd.lastFullStatus = Date.now();
        refreshVdStatus(false);
      }
    }
    S.vd.timer = setTimeout(vdStatusTick, active ? 2500 : 5000);
  }

  function vdAddLog(kind, text, detail, ok) {
    const vd = S.vd;
    const time = new Date();
    vd.logs.push({
      id: Date.now() + '-' + Math.random().toString(36).slice(2, 6),
      kind: kind, text: String(text || ''), detail: String(detail || ''),
      ok: ok, time: time.toLocaleTimeString([], { hour12: false }),
    });
    if (vd.logs.length > 240) vd.logs.shift();
    renderVdLogs();
  }

  function renderVdLogs() {
    const box = $('#vdTimeline');
    if (!box) return;
    if (!S.vd.logs.length) {
      box.innerHTML = '<div class="vdesktop-log-empty">' +
        esc(T('AI 的安装、命令、窗口读取、点击和输入会显示在这里。')) + '</div>';
      return;
    }
    const atBottom = box.scrollTop + box.clientHeight >= box.scrollHeight - 30;
    box.innerHTML = S.vd.logs.map(function (item) {
      return '<div class="vd-log ' + esc(item.kind) + (item.ok === false ? ' failed' : '') + '">' +
        '<span class="vd-log-time">' + esc(item.time) + '</span>' +
        '<span class="vd-log-dot"></span>' +
        '<div class="vd-log-body"><div class="vd-log-text">' + esc(item.text) + '</div>' +
        (item.detail ? '<div class="vd-log-detail">' + esc(item.detail) + '</div>' : '') +
        '</div></div>';
    }).join('');
    if (atBottom) box.scrollTop = box.scrollHeight;
  }

  function vdToolText(name, args) {
    args = args || {};
    if (name === 'computer_start' || name === 'sandbox_start') return T('启动模型电脑');
    if (name === 'computer_stop' || name === 'sandbox_stop') return T('关闭并清除模型电脑');
    if (name === 'computer_prepare_runtime') return T('准备 Node.js / Python 运行环境');
    if (name === 'computer_exec' || name === 'sandbox_exec') {
      return T('电脑内执行') + ' · ' + (args.program || args.command || '');
    }
    if (name === 'computer_files') {
      return T('文件操作') + ' · ' + (args.action || 'list') + ' · ' + (args.path || '');
    }
    if (name === 'computer_pointer') {
      return T('坐标鼠标') + ' · ' + (args.action || 'click') +
        ' · ' + (args.x || 0) + ',' + (args.y || 0);
    }
    if (name === 'computer_keyboard') return T('发送快捷键') + ' · ' + (args.keys || '');
    if (name === 'computer_ui_windows' || name === 'sandbox_ui_windows') return T('读取电脑窗口列表');
    if (name === 'computer_ui_tree' || name === 'sandbox_ui_tree') return T('读取电脑界面结构') + ' · hwnd ' + (args.hwnd || '');
    if (name === 'computer_ui_find' || name === 'sandbox_ui_find') return T('查找电脑控件') + ' · ' +
      [args.name, args.control_type, args.automation_id].filter(Boolean).join(' / ');
    if (name === 'computer_ui_act' || name === 'sandbox_ui_act') {
      const action = ({
        click: T('单击'), double_click: T('双击'), right_click: T('右键单击'),
        focus: T('聚焦'), invoke: T('触发控件'), set_text: T('输入文字'),
        send_keys: T('发送按键'),
      })[args.action] || args.action;
      const detail = args.text || args.keys || (args.path ? 'path ' + args.path : '');
      return T('电脑内') + ' · ' + action + (detail ? ' · ' + detail : '');
    }
    if (name === 'computer_screenshot' || name === 'sandbox_screenshot') return T('截取电脑画面');
    if (name === 'computer_write_output' || name === 'sandbox_write_report') return T('写入电脑输出') + ' · ' + (args.name || 'output.md');
    if (name === 'computer_read_output' || name === 'sandbox_read_output') return T('读取电脑输出') + ' · ' + (args.relative || '');
    if (name === 'computer_export' || name === 'sandbox_export') return T('导出电脑文件');
    if (name === 'computer_preflight' || name === 'sandbox_preflight') return T('检查电脑运行环境');
    if (name === 'computer_enable' || name === 'sandbox_enable') return T('请求启用 Windows 沙盒');
    return name;
  }

  function vdToolStart(evt) {
    if (!evt || !evt.name || (evt.name.indexOf('sandbox_') !== 0 && evt.name.indexOf('computer_') !== 0)) return;
    S.vd.seenTools[evt.id] = { name: evt.name, args: evt.args || {}, at: Date.now() };
    vdAddLog('tool', vdToolText(evt.name, evt.args), '', null);
    if (evt.name === 'computer_ui_act' || evt.name === 'computer_pointer' || evt.name === 'sandbox_ui_act') {
      const action = (evt.args || {}).action;
      if (action === 'click' || action === 'double_click' || action === 'right_click') {
        S.vd.lastActionAt = Date.now();
      }
    }
    if (evt.name === 'computer_start' || evt.name === 'computer_stop' ||
        evt.name === 'sandbox_start' || evt.name === 'sandbox_stop') {
      setTimeout(refreshVdStatus, 800);
    }
    if (evt.name === 'computer_start' || evt.name === 'sandbox_start') {
      openRightPanel().then(function () { ensureWorkspace('sandbox'); });
    }
  }

  function vdToolEnd(evt) {
    if (!evt || !evt.name || (evt.name.indexOf('sandbox_') !== 0 && evt.name.indexOf('computer_') !== 0)) return;
    const start = S.vd.seenTools[evt.id] || {};
    const detail = (evt.summary || '') + (evt.ms != null ? ' · ' + evt.ms + ' ms' : '');
    vdAddLog('result', evt.ok ? T('完成') : T('失败'), detail, !!evt.ok);
    if (evt.name === 'computer_start' || evt.name === 'computer_stop' ||
        evt.name === 'computer_export' || evt.name === 'computer_prepare_runtime' ||
        evt.name === 'sandbox_start' || evt.name === 'sandbox_stop' ||
        evt.name === 'sandbox_export') {
      setTimeout(refreshVdStatus, 300);
    }
  }

  function vdBaseName(path) {
    return String(path || '').split(/[\\/]/).filter(Boolean).pop() || String(path || '');
  }

  function vdRenderSelected() {
    const box = $('#vdSelected');
    if (!box) return;
    const items = [];
    S.vd.files.forEach(function (path, index) {
      items.push({ kind: 'file', index: index, path: path });
    });
    S.vd.directories.forEach(function (path, index) {
      items.push({ kind: 'dir', index: index, path: path });
    });
    box.hidden = !items.length;
    box.innerHTML = '';
    items.forEach(function (item) {
      const row = document.createElement('span');
      row.className = 'vd-selected-item';
      const badge = document.createElement('b');
      badge.textContent = item.kind === 'dir' ? T('项目') : T('文件');
      const name = document.createElement('span');
      name.textContent = vdBaseName(item.path);
      name.title = item.path;
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.textContent = '×';
      remove.title = T('移除');
      remove.addEventListener('click', function () {
        const list = item.kind === 'dir' ? S.vd.directories : S.vd.files;
        list.splice(item.index, 1);
        vdRenderSelected();
      });
      row.appendChild(badge);
      row.appendChild(name);
      row.appendChild(remove);
      box.appendChild(row);
    });
  }

  async function vdPickFiles() {
    const res = await call('pick_files');
    if (!res || !res.ok || !res.paths || !res.paths.length) return;
    S.vd.files = Array.from(new Set(S.vd.files.concat(res.paths)));
    vdRenderSelected();
  }

  async function vdPickDirectories() {
    const res = await call('pick_directories');
    if (!res || !res.ok || !res.paths || !res.paths.length) return;
    S.vd.directories = Array.from(new Set(S.vd.directories.concat(res.paths)));
    vdRenderSelected();
  }

  async function vdPrepareRuntime() {
    if (S.vd.runtimeBusy) return;
    S.vd.runtimeBusy = true;
    vdSetText('vdActionStatus', T('正在准备 Node.js / Python，首次需要下载，请稍候…'));
    renderVdStatus(S.vd.status || {});
    const res = await call('computer_prepare_runtime', { tools: ['node', 'python'] });
    S.vd.runtimeBusy = false;
    if (res && res.ok) {
      vdSetText('vdActionStatus', res.message || T('运行环境已就绪'));
    } else {
      vdSetText('vdActionStatus', (res && (res.errors || []).join(' ')) || T('运行环境准备失败'));
    }
    await refreshVdStatus();
  }

  async function vdStart() {
    if (S.vd.busy) return;
    S.vd.busy = true;
    vdSetText('vdActionStatus', T('正在启动模型电脑；项目较大时复制需要一些时间…'));
    const files = S.vd.files.slice();
    const directories = S.vd.directories.slice();
    const network = !!($('#vdNetwork') && $('#vdNetwork').checked);
    const pre = await call('sandbox_preflight', { files: files, directories: directories });
    if (pre && pre.blockers && pre.blockers.length) {
      vdSetText('vdActionStatus', pre.blockers.join(' '));
      S.vd.busy = false;
      return;
    }
    const res = await call('sandbox_start', {
      files: files, directories: directories, task: '', network: network,
    });
    S.vd.busy = false;
    if (!res || !res.ok) {
      vdSetText('vdActionStatus', (res && (res.error || res.message)) || T('启动失败'));
      if (res && res.code === 'disabled') {
        const enable = $('#vdEnableBtn');
        if (enable) enable.hidden = false;
      }
      return;
    }
    vdSetText('vdActionStatus', T('模型电脑已就绪。关闭后本次修改会全部清除。'));
    S.vd.runId = res.run_id;
    S.vd.inputMaps = {};
    (res.inputs || []).forEach(function (item) {
      S.vd.inputMaps[String(item.host_path || '').split(/[\\/]/).pop()] = item.sandbox_path;
    });
    S.vd.logs = [];
    S.vd.seenTools = {};
    vdAddLog('system', T('模型电脑已启动'), T('网络：') + (network ? T('允许') : T('关闭')));
    await refreshVdStatus();
    if (!rpTabByKind('sandbox')) ensureWorkspace('sandbox');
  }

  async function vdRecover() {
    if (S.vd.busy) return;
    S.vd.busy = true;
    vdSetText('vdActionStatus', T('正在重新连接仍在运行的模型电脑…'));
    const res = await call('sandbox_recover', {});
    S.vd.busy = false;
    if (res && res.ok) {
      S.vd.runId = res.run_id || '';
      vdAddLog('system', T('已重新连接现有模型电脑'), T('未创建新沙箱，原运行目录保持不变'));
      await refreshVdStatus(true);
      vdSetText('vdActionStatus', T('已重新连接现有模型电脑。'));
    } else {
      vdSetText('vdActionStatus', (res && res.error) || T('没有可重新连接的运行'));
    }
  }

  async function vdCleanupUntracked() {
    if (!window.confirm(T('关闭没有控制通道的残留沙箱窗口？里面的临时内容会全部丢失。'))) return;
    vdSetText('vdActionStatus', T('正在关闭残留沙箱窗口…'));
    const res = await call('sandbox_cleanup_untracked', {});
    if (res && res.ok) {
      vdAddLog('system', T('已关闭未托管的沙箱窗口'), TF('关闭 {n} 个进程', { n: res.closed || 0 }));
      vdSetText('vdActionStatus', T('残留沙箱已关闭，可以重新启动模型电脑。'));
    } else {
      vdSetText('vdActionStatus', (res && res.error) || T('关闭失败，请手动结束 Windows Sandbox 窗口'));
    }
    await refreshVdStatus();
  }

  async function vdEnable() {
    if (!window.confirm(T('启用 Windows 沙盒需要管理员授权，完成后通常必须手动重启电脑。Nexus 不会自动重启。继续吗？'))) return;
    vdSetText('vdActionStatus', T('等待管理员授权…'));
    const res = await call('sandbox_enable');
    if (res && res.ok) {
      vdSetText('vdActionStatus', res.message || T('功能已启用，请手动重启电脑。'));
      toast(res.message || T('功能已启用，请手动重启电脑。'));
    } else if (res && !res.cancelled) {
      vdSetText('vdActionStatus', res.error || T('启用失败'));
    } else {
      vdSetText('vdActionStatus', '');
    }
    refreshVdStatus();
  }

  async function vdStop() {
    if (S.vd.busy) return;
    if (!window.confirm(T('结束并关闭沙箱？未导出的安装、文件、截图和报告都会立即删除，且无法恢复。'))) return;
    S.vd.busy = true;
    vdSetText('vdActionStatus', T('正在关闭模型电脑并清理临时文件…'));
    const res = await call('sandbox_stop');
    S.vd.busy = false;
    if (res && res.ok) {
      S.vd.files = [];
      S.vd.directories = [];
      vdRenderSelected();
      // 后端已经停止画面服务；先清掉请求标记，避免销毁播放器时再次调用
      // 正在关机的客户机。
      S.vd.videoRequested = false;
      vdDestroyPlayer();
      vdAddLog('system', res.cleaning
        ? T('模型电脑已关闭，正在自动清理临时文件…')
        : T('模型电脑已关闭，本次改动和临时文件已全部清除'));
      vdSetText('vdActionStatus', res.message || res.output || '');
    } else {
      vdSetText('vdActionStatus', (res && res.error) || T('清理失败'));
    }
    await refreshVdStatus();
  }

  function vdShowPointer(evt) {
    const pointer = evt && evt.pointer;
    const layer = $('#vdPointer');
    const wrap = $('#vdScreenWrap');
    if (!pointer || !layer || !wrap || !S.vd.viewAttached) return;
    const display = (S.vd.status && S.vd.status.display) || {};
    const sw = Number(pointer.screen_w || display.width || 0);
    const sh = Number(pointer.screen_h || display.height || 0);
    if (!sw || !sh) return;
    const host = wrap.getBoundingClientRect();
    if (!host.width || !host.height) return;
    const x = (Number(pointer.x) / sw) * host.width;
    const y = (Number(pointer.y) / sh) * host.height;
    layer.style.left = Math.max(4, Math.min(host.width - 28, x)) + 'px';
    layer.style.top = Math.max(4, Math.min(host.height - 28, y)) + 'px';
    layer.dataset.action = evt.action || 'click';
    const label = $('#vdPointerLabel');
    if (label) label.textContent = evt.control || evt.window || '';
    layer.hidden = false;
    layer.classList.remove('pulse');
    void layer.offsetWidth;
    layer.classList.add('pulse');
    clearTimeout(layer._hideTimer);
    layer._hideTimer = setTimeout(function () { layer.hidden = true; }, 2200);
  }

  async function vdExport() {
    const res = await call('sandbox_export');
    if (res && res.ok) {
      toast(TF('产物已导出：{path}', { path: res.path || '' }));
      vdAddLog('system', T('已显式导出本次测试产物'), res.path || '');
    }
  }

  function bindVdEvents() {
    const fullscreen = $('#vdFullscreenBtn');
    if (fullscreen) fullscreen.addEventListener('click', vdToggleFullscreen);
    const exitFullscreen = $('#vdExitFullscreen');
    if (exitFullscreen) exitFullscreen.addEventListener('click', vdToggleFullscreen);
    document.addEventListener('fullscreenchange', function () {
      S.vd.fullscreen = !!document.fullscreenElement;
      const exit = $('#vdExitFullscreen');
      if (exit) exit.hidden = !S.vd.fullscreen;
      requestAnimationFrame(syncVdViewRect);
      setTimeout(syncVdViewRect, 220);
    });
    // 页面从后台/最小化恢复时重新驱动画面：MediaSource 在页面不可见时不会
    // 打开，恢复可见后必须重新拉流并恢复播放。
    const resume = function () {
      if (document.hidden || !vdVisible()) return;
      updateVdStreaming();
      const video = $('#vdVideo');
      if (S.vd.hls && video && video.paused) video.play().catch(function () {});
      if (S.vd.hls && video && video.readyState === 0) {
        try { S.vd.hls.startLoad(); } catch (e) { /* ignore */ }
      }
    };
    document.addEventListener('visibilitychange', resume);
    window.addEventListener('focus', resume);
    const pick = $('#vdPickFiles');
    if (pick) pick.addEventListener('click', vdPickFiles);
    const addSandbox = document.querySelector('#rpTabMenu [data-kind="sandbox"]');
    if (addSandbox) addSandbox.addEventListener('click', function () {
      ensureWorkspace('sandbox');
      toggleRpMenu(false);
    });
    const startOnly = $('#vdStartOnly');
    if (startOnly) startOnly.addEventListener('click', function () { vdStart(); });
    const pickDirs = $('#vdPickDirs');
    if (pickDirs) pickDirs.addEventListener('click', vdPickDirectories);
    const prepareRuntime = $('#vdPrepareRuntime');
    if (prepareRuntime) prepareRuntime.addEventListener('click', vdPrepareRuntime);
    const recover = $('#vdRecoverBtn');
    if (recover) recover.addEventListener('click', vdRecover);
    const cleanup = $('#vdCleanupBtn');
    if (cleanup) cleanup.addEventListener('click', vdCleanupUntracked);
    const enable = $('#vdEnableBtn');
    if (enable) enable.addEventListener('click', vdEnable);
    const stop = $('#vdStopBtn');
    if (stop) stop.addEventListener('click', vdStop);
    const exp = $('#vdExportBtn');
    if (exp) exp.addEventListener('click', vdExport);
    const clear = $('#vdClearTimeline');
    if (clear) clear.addEventListener('click', function () {
      S.vd.logs = [];
      renderVdLogs();
    });
    document.addEventListener('visibilitychange', updateVdStreaming);
    window.addEventListener('resize', scheduleVdLayout);
    if (window.ResizeObserver) {
      const stage = $('#vdStage');
      if (stage) new ResizeObserver(scheduleVdLayout).observe(stage);
      document.querySelectorAll('.modal-mask, .lightbox, .plugin-window').forEach(function (mask) {
        new MutationObserver(scheduleVdLayout).observe(mask, {
          attributes: true, attributeFilter: ['hidden', 'style', 'class'],
        });
      });
    }
  }

  async function refreshVoiceStatus() {
    const res = await call('voice_status');
    const el = $('#voiceModelState');
    const btn = $('#voiceModelBtn');
    if (!el || !res) return;
    if (res.ready) {
      el.textContent = T('已就绪 · SenseVoice 本地识别');
      el.classList.add('ok');
      if (btn) btn.hidden = true;
    } else if (res.downloading) {
      el.textContent = T('下载中…');
      el.classList.remove('ok');
      if (btn) btn.hidden = true;
    } else {
      el.textContent = T('未下载（约 228MB）');
      el.classList.remove('ok');
      if (btn) btn.hidden = false;
    }
  }

  async function saveSettings() {
    const draft = S.profileDraft || S.profile || {};
    if (S.settingsPage === 'groupModel' && S.settingsProvider &&
        $('#providerDetail') && !$('#providerDetail').hidden) {
      const saved = await saveProviderDetail(false);
      if (!saved) return;
    }
    const payload = {
      thinking: $('#setThinking').value,
      reasoning_effort: $('#setEffort').value,
      timeout: parseInt($('#setTimeout').value, 10) || 90,
      max_tokens: parseInt($('#setMaxTokens').value, 10) || 65536,
      output_dir: $('#setOut').value.trim(),
      theme: $('#setTheme').value,
      accent: S.accent,
      language: $('#setLanguage').value,
      assistant_name: ($('#setAssistantName').value || '').trim() || 'Nexus',
      profile: {
        name: ($('#setProfileName').value || '').trim(),
        avatar: draft.avatar === 'custom' ? 'custom' : 'default',
        color: draft.color || 'blue',
        avatar_data: draft.avatarData || '',
      },
      hotkey: $('#setHotkey').value.trim(),
      voice_hotkey: $('#setVoiceHotkey').value.trim(),
      autostart: $('#setAutostart').checked,
      mode: $('#setMode').value,
      notify_done: $('#setNotifyDone').checked,
      show_api_errors: $('#setShowApiErrors').checked,
      context_limit: contextLimitValue(),
      context_compress: $('#setContextCompress').checked,
      update_repo: $('#setUpdateRepo').value.trim(),
      update_base_url: $('#setUpdateBase') ? $('#setUpdateBase').value.trim() : '',
      update_auto_check: $('#setUpdateAuto').checked,
      skills_auto: $('#setSkillsAuto') ? $('#setSkillsAuto').checked : true,
      memory_enabled: $('#setMemoryEnabled') ? $('#setMemoryEnabled').checked : true,
      plugins_enabled: $('#setPluginsEnabled') ? $('#setPluginsEnabled').checked : true,
      plugins_allow_user: $('#setPluginsAllowUser') ? $('#setPluginsAllowUser').checked : true,
      plugins_autoload: $('#setPluginsAutoload') ? $('#setPluginsAutoload').checked : true,
      plugins_allow_ui: $('#setPluginsAllowUi') ? $('#setPluginsAllowUi').checked : true,
      plugins_idle_seconds: $('#setPluginsIdle') ? Number($('#setPluginsIdle').value || 180) : 180,
      game_guard: $('#setGameGuard') ? $('#setGameGuard').checked : true,
      game_prompt: $('#setGamePrompt') ? $('#setGamePrompt').checked : true,
      game_auto_optimize: $('#setGameAuto') ? $('#setGameAuto').checked : false,
      ui_motion: $('#setMotion') ? $('#setMotion').checked : true,
      ui_custom_css: $('#setCustomCss') ? $('#setCustomCss').value : '',
      ui_background_dim: $('#setBgDim') ? Number($('#setBgDim').value || 35) : 35,
      ui_background_blur: $('#setBgBlur') ? Number($('#setBgBlur').value || 0) : 0,
    };
    const res = await call('settings_save', payload);
    if (!res) return;
    if (!res.ok) { toast(res.error || '保存失败'); return; }
    setTheme(payload.theme);
    setMode(payload.mode);
    setAccent(payload.accent);
    toast('设置已保存');
    const state = await call('get_state');
    if (state) {
      applyState(state);
      if (state.language && window.NexusI18n) window.NexusI18n.setLang(state.language);
      loadSettings(state.settings);
      renderTitle();
    }
    await loadPluginUI();
  }

  let themeMediaBound = false;
  function setTheme(theme) {
    S.themeMode = theme || 'light';
    if (!themeMediaBound && window.matchMedia) {
      const media = window.matchMedia('(prefers-color-scheme: dark)');
      const onChange = function () {
        if (S.themeMode === 'system') setTheme('system');
      };
      if (media.addEventListener) media.addEventListener('change', onChange);
      else if (media.addListener) media.addListener(onChange);
      themeMediaBound = true;
    }
    let dark = false;
    if (S.themeMode === 'system') {
      dark = !!(window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
    } else {
      dark = S.themeMode === 'dark';
    }
    S.theme = dark ? 'dark' : 'light';
    document.documentElement.setAttribute('data-theme', S.theme);
    syncPluginWindowThemes();
  }

  /* ---------------- 更新弹窗 ---------------- */
  function showUpdate(info) {
    S.updateInfo = info || {};
    if (!S.updateInfo.has_update || S.updateInfo.skipped) return;
    S.updateReady = false;
    $('#updateCurrent').textContent = 'v' + (S.updateInfo.current || '');
    $('#updateLatest').textContent = 'v' + (S.updateInfo.latest || '');
    $('#updateNotes').textContent = S.updateInfo.notes || '';
    const sim = $('#updateSimHint');
    if (sim) sim.hidden = !S.updateInfo.simulate;
    const pageBtn = $('#updatePage');
    if (pageBtn) pageBtn.hidden = S.updateInfo.source === 'manifest' || !S.updateInfo.page;
    $('#updateProgress').hidden = true;
    $('#updateBar').style.width = '0%';
    $('#updateProgressText').textContent = '';
    $('#updateNow').disabled = false;
    $('#updateMask').hidden = false;
  }

  function closeUpdate() {
    if (S.updateReady) return;
    $('#updateMask').hidden = true;
  }

  function updateUpdateProgress(evt) {
    S.updateReady = true;
    const box = $('#updateProgress');
    const bar = $('#updateBar');
    const text = $('#updateProgressText');
    if (!box || !bar || !text) return;
    box.hidden = false;
    $('#updateNow').disabled = true;
    if (evt.phase === 'download') {
      const pct = evt.total ? Math.max(0, Math.min(100, Math.round(evt.done / evt.total * 100))) : 0;
      bar.style.width = pct + '%';
      text.textContent = T('正在下载更新…') + (evt.total ? ' ' + pct + '%' : '');
    } else {
      bar.style.width = '100%';
      text.textContent = T('正在安装，完成后会自动重启…');
    }
  }

  function updateUpdateFailed(message) {
    S.updateReady = false;
    const text = $('#updateProgressText');
    if (text) text.textContent = TF('更新失败：{msg}', { msg: message });
    $('#updateNow').disabled = false;
  }

  function showUpdateSimulated(evt) {
    S.updateReady = false;
    const box = $('#updateProgress');
    const bar = $('#updateBar');
    const text = $('#updateProgressText');
    if (box) box.hidden = false;
    if (bar) bar.style.width = '100%';
    if (text) text.textContent = evt.message || T('模拟更新完成：安装包已下载并通过校验，未执行安装。');
    const btn = $('#updateNow');
    if (btn) btn.disabled = true;
    if (evt.path) toast('更新包已保存：' + evt.path);
  }

  function renderScenes(scenes) {
    const box = $('#sceneChips');
    box.innerHTML = '';
    (scenes || []).forEach(function (sc) {
      const btn = document.createElement('button');
      btn.className = 'chip';
      btn.textContent = sc.title;
      btn.addEventListener('click', function () {
        if (sc.screenshot) { capture(); return; }
        if (sc.input) {
          $('#input').value = sc.prompt || '';
          $('#input').focus();
          autoGrow();
          return;
        }
        sendText(sc.prompt || sc.title);
      });
      box.appendChild(btn);
    });
  }

  /* ---------------- 输入框 ---------------- */
  function autoGrow() {
    const ta = $('#input');
    ta.style.height = 'auto';
    ta.style.height = Math.min(ta.scrollHeight, 160) + 'px';
  }

  function estTokens(text) {
    const s = String(text || '');
    let ascii = 0;
    for (let i = 0; i < s.length; i++) { if (s.charCodeAt(i) < 128) ascii += 1; }
    return Math.max(1, Math.round(ascii / 4 + (s.length - ascii) / 1.6));
  }

  function fmtTokens(n) {
    n = Number(n) || 0;
    if (n >= 1000000) return (n / 1000000).toFixed(1) + 'M';
    if (n >= 100000) return Math.round(n / 1000) + 'K';
    if (n >= 1000) return (n / 1000).toFixed(1) + 'K';
    return String(n);
  }

  function fmtNum(n) {
    n = Number(n) || 0;
    try { return n.toLocaleString('en-US'); } catch (e) { return String(n); }
  }

  function usageFooter(usage) {
    if (!usage || typeof usage !== 'object') return '';
    const input = (Number(usage.input) || 0) + (Number(usage.cache_read) || 0);
    const output = Number(usage.output) || 0;
    if (!input && !output) return '';
    return '↑' + fmtTokens(input) + ' ↓' + fmtTokens(output);
  }

  function usageTitle(usage, total) {
    if (!usage || typeof usage !== 'object') return '';
    const u = total || usage;
    return TF('本轮真实用量：输入 {i}，输出 {o}，缓存 {c}，{n} 次请求', {
      i: fmtNum(u.input),
      o: fmtNum(u.output),
      c: fmtNum(u.cache_read),
      n: (total && total.rounds) || 1,
    });
  }

  // 累计本轮真实用量；没有 usage 时退回「回答字数估算」
  function applyRunUsage(usage, item) {
    if (usage && typeof usage === 'object') {
      if (!S.runUsage) S.runUsage = { input: 0, output: 0, cache_read: 0, rounds: 0 };
      S.runUsage.input += Number(usage.input) || 0;
      S.runUsage.output += Number(usage.output) || 0;
      S.runUsage.cache_read += Number(usage.cache_read) || 0;
      S.runUsage.rounds += 1;
    }
    const tokEl = (S.runHost && S.runHost.tok) || (item && item.tok);
    if (!tokEl) return;
    if (S.runUsage) {
      tokEl.textContent = usageFooter(S.runUsage);
      tokEl.title = usageTitle(usage, S.runUsage);
    } else {
      tokEl.textContent = '~' + estTokens(item && item.raw) + ' tok';
      tokEl.title = '';
    }
  }

  function updateStatusBar() {
    const el = $('#composerStatus');
    if (!el) return;
    const ctx = S.contextTokens || 0;
    S.contextTokens = ctx;
    const ctxText = ctx >= 1000 ? (ctx / 1000).toFixed(1) + 'k' : String(ctx);
    const limit = S.contextLimit || contextLimitValue();
    const pct = Math.max(0, Math.min(999, Math.round(ctx / limit * 100)));
    const en = window.NexusI18n && window.NexusI18n.lang === 'en';
    const ready = en ? 'Ready' : '就绪';
    const ctxLabel = (en ? 'Context ~' : '上下文 ~') + ctxText + ' tok';
    const ringPct = Math.min(100, pct);
    const ringLen = 2 * Math.PI * 6;
    const ringDash = ringLen * (1 - ringPct / 100);
    const compressBtn = '<button type="button" class="st-ctx" data-action="compress"' +
      ' title="' + TF('上下文已用 {pct}%，点击压缩', { pct: pct }) + '"' +
      ' aria-label="' + T('压缩上下文') + '"' +
      (S.streaming || S.compressing || !S.sessionId ? ' disabled' : '') + '>' +
      '<svg viewBox="0 0 16 16" aria-hidden="true">' +
      '<circle class="st-ctx-track" cx="8" cy="8" r="6"></circle>' +
      '<circle class="st-ctx-arc" cx="8" cy="8" r="6"' +
      ' stroke-dasharray="' + ringLen.toFixed(2) + '"' +
      ' stroke-dashoffset="' + ringDash.toFixed(2) + '"></circle>' +
      '</svg><span>' + pct + '%</span></button>';
    let html = '';
    if (S.streaming) {
      const sec = S.runStart ? ((Date.now() - S.runStart) / 1000).toFixed(1) : '0.0';
      html = '<span class="st-accent">' + (en ? 'Round ' : '第 ') + Math.max(1, S.runRounds) + (en ? '' : ' 轮') + '</span>' +
        '<span>' + S.runSteps + (en ? ' steps' : ' 步') + '</span>' +
        '<span>' + sec + 's</span>' +
        '<span>' + ctxLabel + '</span>' + compressBtn;
    } else if (S.runDuration) {
      html = '<span>' + ready + '</span>' +
        '<span>' + S.runRounds + (en ? ' rounds · ' : ' 轮 · ') + S.runSteps + (en ? ' steps · ' : ' 步 · ') + S.runDuration.toFixed(1) + 's</span>' +
        '<span>' + ctxLabel + '</span>' + compressBtn;
    } else {
      html = '<span>' + ready + '</span><span>' + ctxLabel + '</span>' + compressBtn;
    }
    if (html !== statusHtml) {
      statusHtml = html;
      el.innerHTML = html;
    }
  }

  function startVoice() {
    call('voice_toggle').then(function (res) {
      if (res && res.ok === false && res.error) toast(res.error);
    });
  }

  function renderVoiceWave() {
    const bars = document.querySelectorAll('#voiceBars i');
    if (!bars.length) return;
    const level = Math.max(0.1, Math.min(1, Number(S.voiceLevel) || 0.1));
    const bands = S.voiceBands && S.voiceBands.length === bars.length ? S.voiceBands : null;
    const t = Date.now() / 190;
    Array.prototype.forEach.call(bars, function (bar, i) {
      const wave = 0.5 + 0.5 * Math.sin(t + i * 0.8);
      const energy = bands ? Math.max(0.08, Math.min(1, Number(bands[i]) || 0)) : level;
      const value = Math.min(1, 0.12 + energy * 1.05 + wave * 0.08);
      bar.style.transform = 'scaleY(' + value.toFixed(3) + ')';
      bar.style.opacity = (0.55 + value * 0.45).toFixed(2);
    });
  }

  function applyVoiceLevel(level, bands) {
    S.voiceLevel = Math.max(0, Math.min(1, Number(level) || 0));
    if (bands && bands.length) S.voiceBands = bands.slice(0, 9);
  }

  function tickVoiceTime() {
    const el = $('#voiceTime');
    if (!el) return;
    const sec = S.voiceStart ? Math.floor((Date.now() - S.voiceStart) / 1000) : 0;
    el.textContent = String(Math.floor(sec / 60)).padStart(2, '0') + ':' +
      String(sec % 60).padStart(2, '0');
  }

  function enterVoiceMode() {
    if (S.voiceActive) return;
    const composer = $('#composer');
    const panel = $('#voicePanel');
    const input = $('#input');
    if (!composer || !panel || !input) return;
    S.voiceActive = true;
    S.voiceBase = input.value || '';
    S.voicePartial = '';
    S.voiceStart = Date.now();
    S.voiceLevel = 0;
    S.voiceBands = [];
    input.readOnly = true;
    composer.classList.add('voice-mode');
    panel.hidden = false;
    const hint = $('#voiceHint');
    if (hint) hint.textContent = '正在聆听…';
    renderVoiceWave();
    tickVoiceTime();
    if (S.voiceTimer) clearInterval(S.voiceTimer);
    if (S.voiceWaveTimer) clearInterval(S.voiceWaveTimer);
    S.voiceTimer = setInterval(tickVoiceTime, 400);
    S.voiceWaveTimer = setInterval(renderVoiceWave, 90);
    autoGrow();
  }

  function exitVoiceMode() {
    if (S.voiceTimer) { clearInterval(S.voiceTimer); S.voiceTimer = null; }
    if (S.voiceWaveTimer) { clearInterval(S.voiceWaveTimer); S.voiceWaveTimer = null; }
    S.voiceActive = false;
    S.voiceStart = 0;
    S.voiceLevel = 0;
    S.voiceBands = [];
    const composer = $('#composer');
    const panel = $('#voicePanel');
    const input = $('#input');
    if (composer) composer.classList.remove('voice-mode');
    if (panel) panel.hidden = true;
    if (input) input.readOnly = false;
    autoGrow();
  }

  function handleVoiceState(evt) {
    if (evt.target === 'quick') return;
    const btn = $('#voiceBtn');
    if (btn) btn.classList.toggle('recording', !!evt.recording);
    if (evt.recording) {
      enterVoiceMode();
      return;
    }
    if (evt.cancelled) {
      exitVoiceMode();
      return;
    }
    if (evt.downloading) {
      toast('语音模型下载中 ' + (evt.percent || 0) + '%');
      refreshVoiceStatus();
      return;
    }
    if (evt.ready) {
      toast('语音模型已就绪，再按一次麦克风开始');
      refreshVoiceStatus();
      return;
    }
    if (evt.error) {
      exitVoiceMode();
      toast(evt.error);
      return;
    }
    if (evt.empty) {
      exitVoiceMode();
      toast('没有识别到内容');
      return;
    }
    if (evt.busy) {
      const hint = $('#voiceHint');
      if (hint) hint.textContent = '正在识别…';
      applyVoiceLevel(0.1);
    }
  }

  function handleVoicePartial(text) {
    if (!S.voiceActive) return;
    const input = $('#input');
    if (!input) return;
    S.voicePartial = String(text || '');
    input.value = S.voiceBase + S.voicePartial;
    autoGrow();
  }

  function insertVoiceText(text) {
    if (!text) return;
    const input = $('#input');
    if (!input) return;
    if (S.voiceActive) {
      input.value = S.voiceBase + text;
      autoGrow();
      exitVoiceMode();
      input.focus();
      toast('已识别语音');
      return;
    }
    const start = input.selectionStart || 0;
    const end = input.selectionEnd || 0;
    const val = input.value || '';
    input.value = val.slice(0, start) + text + val.slice(end);
    input.selectionStart = input.selectionEnd = start + text.length;
    input.focus();
    autoGrow();
    toast('已识别语音');
  }

  function openHelp() {
    $('#helpMask').hidden = false;
  }

  function bind() {
    const msgs = $('#messages');
    if (msgs) {
      msgs.addEventListener('scroll', function () {
        followBottom = nearBottom(msgs);
      }, { passive: true });
    }
    const ta = $('#input');
    ta.addEventListener('input', function () {
      autoGrow();
      const ctx = triggerContext();
      if (ctx) {
        if (!S.trigger || S.trigger.trigger !== ctx.trigger) S.triggerIndex = 0;
        openTrigger(ctx);
      } else {
        closeTrigger();
      }
    });
    ta.addEventListener('keydown', function (e) {
      if (S.trigger) {
        if (e.key === 'ArrowDown') {
          e.preventDefault();
          if (S.triggerItems.length) {
            S.triggerIndex = (S.triggerIndex + 1) % S.triggerItems.length;
            renderTrigger();
          }
          return;
        }
        if (e.key === 'ArrowUp') {
          e.preventDefault();
          if (S.triggerItems.length) {
            S.triggerIndex = (S.triggerIndex - 1 + S.triggerItems.length) % S.triggerItems.length;
            renderTrigger();
          }
          return;
        }
        if (e.key === 'Enter' || e.key === 'Tab') {
          if (S.triggerItems.length) {
            e.preventDefault();
            applyTrigger(S.triggerIndex);
            return;
          }
        }
        if (e.key === 'Escape') {
          e.preventDefault();
          closeTrigger();
          return;
        }
      }
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        if (S.voiceActive) return;
        sendText(ta.value);
      }
    });
    ta.addEventListener('blur', function () {
      setTimeout(function () {
        if ($('#triggerMenu') && !$('#triggerMenu').hidden) closeTrigger();
      }, 120);
    });

    $('#sendBtn').addEventListener('click', function () { sendText(ta.value); });
    $('#stopBtn').addEventListener('click', function () { call('stop'); });
    $('#shotBtn').addEventListener('click', function () { capture(); });
    $('#regionBtn').addEventListener('click', function () { capture('region'); });
    $('#voiceBtn').addEventListener('click', startVoice);
    $('#voiceStopBtn').addEventListener('click', function () { call('voice_toggle'); });
    $('#voiceModelBtn').addEventListener('click', async function () {
      const res = await call('voice_download');
      if (res && res.error) toast(res.error);
      else toast('已开始下载语音模型');
      setTimeout(refreshVoiceStatus, 600);
    });

    $('#plusBtn').addEventListener('click', function (e) {
      e.stopPropagation();
      closeTrigger();
      renderPlusSkills();
      togglePop('#plusMenu');
    });
    Array.prototype.slice.call(document.querySelectorAll('#plusMenu .menu-row')).forEach(function (row) {
      row.addEventListener('click', function () {
        const act = row.dataset.act;
        closeMenus();
        if (act === 'file') pickFileReference();
        else if (act === 'shot') capture();
        else if (act === 'region') capture('region');
      });
    });

    $('#modelPill').addEventListener('click', function (e) {
      e.stopPropagation();
      openModelMenu();
    });
    Array.prototype.slice.call(document.querySelectorAll('#modelMenu [data-effort]')).forEach(function (row) {
      row.addEventListener('click', function () { setEffort(row.dataset.effort); });
    });
    document.addEventListener('mousedown', function (e) {
      if (!e.target.closest('.composer')) closeMenus();
      if (!e.target.closest('.composer')) closeTrigger();
      if (window.innerWidth < 900 && !$('#app').classList.contains('collapsed') &&
          !e.target.closest('.sidebar') && !e.target.closest('#sidebarToggle')) {
        setSidebar(true);
      }
    });

    $('#newChatBtn').addEventListener('click', requestNewChat);
    $('#newChatTopBtn').hidden = true;
    $('#newChatTopBtn').addEventListener('click', requestNewChat);
    $('#wsChip').addEventListener('click', onWorkspaceChip);
    renderWorkspaceChip();
    $('#collapseBtn').addEventListener('click', function () { setSidebar(true); });
    $('#sidebarToggle').addEventListener('click', function () { setSidebar(false); });
    $('#brandBtn').addEventListener('click', newChat);
    $('#allHistoryBtn').addEventListener('click', function () { switchView('history'); });
    $('#sessionSortBtn').addEventListener('click', function (e) {
      e.stopPropagation();
      toggleSessionSortMenu();
    });
    $('#sessionSortMenu').addEventListener('click', function (e) {
      const row = e.target.closest('[data-sort]');
      if (!row) return;
      e.stopPropagation();
      S.sessionSort = row.dataset.sort;
      try { localStorage.setItem('nexus.sessionSort', S.sessionSort); } catch (err) { /* ignore */ }
      closeSessionSortMenu();
      renderSideSessions();
    });
    document.addEventListener('click', function (e) {
      if (e.target.closest('#sessionSortMenu') || e.target.closest('#sessionSortBtn')) return;
      closeSessionSortMenu();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') closeSessionSortMenu();
    });
    $('#sideModeBtn').addEventListener('click', function () {
      switchView('settings');
      setTimeout(function () { showSettingsPage('groupMode'); }, 60);
    });
    $('#closeBtn').addEventListener('click', function () { call('win', 'hide'); });
    $('#minBtn').addEventListener('click', function () { call('win', 'minimize'); });
    $('#helpBtn').addEventListener('click', openHelp);
    $('#rpToggle').addEventListener('click', toggleRightPanel);
    $('#rpClose').addEventListener('click', closeRightPanel);
    initRpResizer();
    initRpTabs();
    $('#rpTabAdd').addEventListener('click', function (e) {
      e.stopPropagation();
      toggleRpMenu($('#rpTabMenu').hidden);
    });
    $('#rpTabMenu').addEventListener('click', function (e) {
      const btn = e.target.closest('.rp-menu-item');
      if (!btn) return;
      toggleRpMenu(false);
      const kind = btn.dataset.kind;
      if (kind === 'editor') activateRpTab('editor');
      else ensureWorkspace(kind);
    });
    document.addEventListener('click', function (e) {
      if (!e.target.closest('#rpTabMenu') && !e.target.closest('#rpTabAdd')) toggleRpMenu(false);
      S.rpTabs.forEach(function (ws) {
        if (!ws.shellMenu || ws.shellMenu.hidden) return;
        if (e.target.closest('.rp-subadd') || e.target.closest('.rp-shell-menu')) return;
        hideShellMenu(ws);
      });
    });
    $('#rpRefresh').addEventListener('click', function () { loadTree(); });
    $('#rpModeSeg').addEventListener('click', function (e) {
      const btn = e.target.closest('.rp-mode-btn');
      if (btn) setPreviewMode(btn.dataset.mdMode);
    });
    $('#rpSaveBtn').addEventListener('click', function () {
      if (S.previewData && S.previewData.kind === 'markdown') {
        if (S.editMode && S.mdDraft != null) savePreview(S.mdDraft);
      } else {
        saveOfficeEdits(true);
      }
    });
    $('#rpHtmlOpen').addEventListener('click', function () {
      if (S.previewData && S.previewData.path) openBrowser(S.previewData.path);
    });
    $('#rpSearch').addEventListener('input', function () {
      S.rpQuery = this.value;
      $('#rpSearchClear').hidden = !this.value;
      clearTimeout(S.searchTimer);
      S.searchTimer = setTimeout(function () { renderTreeView(); }, 90);
    });
    $('#rpSearchClear').addEventListener('click', function () {
      const input = $('#rpSearch');
      input.value = '';
      S.rpQuery = '';
      this.hidden = true;
      input.focus();
      renderTreeView();
    });
    $('#rpPreviewOpen').addEventListener('click', function () {
      if (S.previewPath) call('open_path', S.previewPath);
    });
    $('#lightbox').addEventListener('click', closeLightbox);
    bindPreviewDrop();
    $('#helpClose').addEventListener('click', function () { $('#helpMask').hidden = true; });
    $('#helpMask').addEventListener('click', function (e) {
      if (e.target === $('#helpMask')) $('#helpMask').hidden = true;
    });

    Array.prototype.slice.call(document.querySelectorAll('.nav-item[data-view]')).forEach(function (btn) {
      btn.addEventListener('click', function () {
        switchView(btn.dataset.view);
        if (window.innerWidth < 900) setSidebar(true);
      });
    });

    $('#themeBtn').addEventListener('click', function () {
      const next = S.theme === 'dark' ? 'light' : 'dark';
      setTheme(next);
      call('settings_save', { theme: next }).then(function (res) {
        if (res && res.ok) { $('#setTheme').value = next; toast(next === 'dark' ? '已切换到深色' : '已切换到浅色'); }
      });
    });

    $('#histTabs').addEventListener('click', function (e) {
      const btn = e.target.closest('.seg-btn');
      if (btn) loadHistory(btn.dataset.kind);
    });

    $('#saveBtn').addEventListener('click', saveSettings);
    $('#setProfileName').addEventListener('input', function () {
      if (!S.profileDraft) S.profileDraft = { name: '', avatar: S.profile.avatar, color: S.profile.color, avatarData: '' };
      S.profileDraft.name = this.value;
      const identity = $('#profileIdentity');
      if (identity) {
        identity.textContent = this.value.trim()
          ? T('本地用户') + ' · ' + this.value.trim()
          : T('本地用户');
      }
    });
    $('#setAssistantName').addEventListener('input', function () {
      S.assistantName = this.value.trim() || 'Nexus';
    });
    $('#avatarUploadBtn').addEventListener('click', function () { $('#avatarFile').click(); });
    $('#avatarDefaultBtn').addEventListener('click', function () {
      if (!S.profileDraft) S.profileDraft = { name: S.profile.name, avatar: S.profile.avatar, color: S.profile.color, avatarData: '' };
      S.profileDraft.avatar = 'default';
      S.profileDraft.avatarData = '';
      paintAvatar($('#profilePreview'), '', false);
      toast(T('已选择默认头像，保存后生效'));
    });
    $('#avatarFile').addEventListener('change', function () {
      const input = this;
      const file = input.files && input.files[0];
      if (!file) return;
      if (!window.NexusAvatar) { toast(T('头像组件未加载')); input.value = ''; return; }
      window.NexusAvatar.read(file, function (data) {
        if (!S.profileDraft) S.profileDraft = { name: S.profile.name, avatar: S.profile.avatar, color: S.profile.color, avatarData: '' };
        S.profileDraft.avatar = 'custom';
        S.profileDraft.avatarData = data;
        paintAvatar($('#profilePreview'), data, true);
        toast(T('头像已选择，保存后生效'));
      }, function (reason) {
        if (reason === 'size') toast(T('图片不能超过 8MB'));
        else if (reason === 'type') toast(T('仅支持 PNG / JPG / WebP 图片'));
        else toast(T('无法读取这张图片'));
      });
      input.value = '';
    });
    Array.prototype.slice.call(document.querySelectorAll('#accentPicker .color-choice')).forEach(function (btn) {
      btn.addEventListener('click', function () { setAccent(btn.dataset.color); });
    });
    $('#setContextPreset').addEventListener('change', function () {
      S.contextLimit = contextLimitValue();
      updateContextUsage();
      updateStatusBar();
    });
    $('#compressNowBtn').addEventListener('click', compressNow);
    const statusBox = $('#composerStatus');
    if (statusBox) {
      statusBox.addEventListener('click', function (e) {
        const btn = e.target.closest('[data-action="compress"]');
        if (btn && !btn.disabled) compressNow();
      });
    }
    $('#openDataBtn').addEventListener('click', function () { call('open_data_dir'); });
    const openDiagnostics = $('#openDiagnosticsBtn');
    if (openDiagnostics) openDiagnostics.addEventListener('click', function () {
      call('open_diagnostics_dir');
    });
    $('#dataRefreshBtn').addEventListener('click', function () { loadDataStats(true); });
    $('#dataExportBtn').addEventListener('click', exportUserData);
    $('#dataPickBackupBtn').addEventListener('click', async function () {
      const res = await call('data_pick_backup');
      if (res && res.ok) $('#dataImportPath').value = res.path || '';
    });
    $('#dataImportBtn').addEventListener('click', importUserData);
    $('#clearHistoryBtn').addEventListener('click', async function () {
      if (!window.confirm(T('确定要清空全部对话历史吗？此操作无法恢复。'))) return;
      const res = await call('clear_history');
      if (res && res.ok) newChat();
    });
    $('#resetSettingsBtn').addEventListener('click', async function () {
      if (!window.confirm(T('确定恢复默认设置吗？API Key、账号资料和历史记录会保留。'))) return;
      const res = await call('reset_settings');
      if (res && res.ok) {
        applyState(res.state);
        loadSettings(res.state.settings);
        toast('已恢复默认设置');
      }
    });
    $('#checkUpdateBtn').addEventListener('click', async function () {
      const status = $('#updateStatus');
      status.className = 'field-status';
      status.textContent = T('检查中…');
      const res = await call('check_update', true);
      if (!res) { status.textContent = ''; return; }
      if (!res.ok) {
        status.className = 'field-status fail';
        status.textContent = TF('检查更新失败：{msg}', { msg: res.error || '' });
        return;
      }
      if (res.has_update) {
        status.textContent = 'v' + res.latest;
        showUpdate(res);
      } else {
        status.className = 'field-status ok';
        status.textContent = T('已是最新版本');
      }
    });
    $('#onboardingBtn').addEventListener('click', function () { call('show_onboarding'); });
    $('#whatsnewBtn').addEventListener('click', function () { call('show_whatsnew'); });
    $('#updateLater').addEventListener('click', function () {
      const latest = (S.updateInfo && S.updateInfo.latest) || '';
      call('update_skip', latest).then(function () { closeUpdate(); });
    });
    $('#updatePage').addEventListener('click', function () {
      call('open_release_page', (S.updateInfo && S.updateInfo.page) || '');
    });
    $('#updateNow').addEventListener('click', async function () {
      $('#updateNow').disabled = true;
      const res = await call('update_install');
      if (res && !res.ok) {
        $('#updateNow').disabled = false;
        updateUpdateFailed((res && res.error) || '');
      }
    });
    $('#updateMask').addEventListener('click', function (e) {
      if (e.target === $('#updateMask')) closeUpdate();
    });
    $('#pickDirBtn').addEventListener('click', async function () {
      const res = await call('pick_folder');
      if (res && res.ok) $('#setOut').value = res.path;
    });
    $('#openDirBtn').addEventListener('click', function () { call('open_path', $('#setOut').value.trim()); });
    $('#shortcutBtn').addEventListener('click', async function () {
      const status = $('#shortcutStatus');
      status.className = 'field-status';
      status.textContent = '创建中…';
      const res = await call('create_shortcut');
      if (res && res.ok) {
        status.className = 'field-status ok';
        status.textContent = '已创建';
      } else {
        status.className = 'field-status fail';
        status.textContent = (res && res.error) || '创建失败';
      }
    });

    Array.prototype.slice.call(document.querySelectorAll('.settings-nav-item')).forEach(function (btn) {
      btn.addEventListener('click', function () {
        showSettingsPage(btn.dataset.target);
      });
    });

    if ($('#skillsNavBtn')) $('#skillsNavBtn').addEventListener('click', function () {
      S.settingsPage = 'groupSkills';
      switchView('settings');
      showSettingsPage('groupSkills');
      Array.prototype.slice.call(document.querySelectorAll('.nav-item[data-view]')).forEach(function (b) {
        b.classList.remove('active');
      });
      $('#skillsNavBtn').classList.add('active');
    });
    if ($('#skillNewBtn')) $('#skillNewBtn').addEventListener('click', function () { openSkillEditor(null); });
    if ($('#skillRefreshBtn')) $('#skillRefreshBtn').addEventListener('click', loadSkills);
    if ($('#skillDirBtn')) $('#skillDirBtn').addEventListener('click', async function () {
      const res = await call('skills', 'open_dir');
      if (res && res.error) toast(res.error);
    });
    if ($('#skillMaskClose')) $('#skillMaskClose').addEventListener('click', closeSkillEditor);
    if ($('#skillCancel')) $('#skillCancel').addEventListener('click', closeSkillEditor);
    if ($('#skillSave')) $('#skillSave').addEventListener('click', saveSkillEditor);
    if ($('#skillMask')) $('#skillMask').addEventListener('click', function (e) {
      if (e.target === $('#skillMask')) closeSkillEditor();
    });

    if ($('#promptNewBtn')) $('#promptNewBtn').addEventListener('click', function () { openPromptEditor(null); });
    if ($('#promptDirBtn')) $('#promptDirBtn').addEventListener('click', async function () {
      const res = await call('prompts', 'open_dir');
      if (res && res.error) toast(res.error);
    });
    if ($('#promptMaskClose')) $('#promptMaskClose').addEventListener('click', closePromptEditor);
    if ($('#promptCancel')) $('#promptCancel').addEventListener('click', closePromptEditor);
    if ($('#promptSave')) $('#promptSave').addEventListener('click', savePromptEditor);
    if ($('#promptMask')) $('#promptMask').addEventListener('click', function (e) {
      if (e.target === $('#promptMask')) closePromptEditor();
    });
    if ($('#promptBody')) $('#promptBody').addEventListener('input', updatePromptPreview);

    if ($('#pluginInstallFolderBtn')) $('#pluginInstallFolderBtn').addEventListener('click', function () { installPlugin('folder'); });
    if ($('#pluginInstallZipBtn')) $('#pluginInstallZipBtn').addEventListener('click', function () { installPlugin('zip'); });
    if ($('#pluginDirBtn')) $('#pluginDirBtn').addEventListener('click', async function () {
      const res = await call('plugins', 'open_dir');
      if (res && res.error) toast(res.error);
    });
    if ($('#pluginRefreshBtn')) $('#pluginRefreshBtn').addEventListener('click', async function () {
      await call('plugins', 'rescan');
      await loadPlugins();
      toast(T('插件列表已刷新'));
    });
    if ($('#pluginDetailClose')) $('#pluginDetailClose').addEventListener('click', closePluginDetail);
    if ($('#pluginDetailDone')) $('#pluginDetailDone').addEventListener('click', closePluginDetail);
    if ($('#pluginDetailMask')) $('#pluginDetailMask').addEventListener('click', function (e) {
      if (e.target === $('#pluginDetailMask')) closePluginDetail();
    });
    if ($('#pluginDetailOpenDir')) $('#pluginDetailOpenDir').addEventListener('click', async function () {
      if (!S.pluginDetailId) return;
      const res = await call('plugins', 'open_plugin_dir', { id: S.pluginDetailId });
      if (res && res.error) toast(res.error);
    });

    if ($('#bgPickBtn')) $('#bgPickBtn').addEventListener('click', async function () {
      const res = await call('background_pick');
      if (!res) return;
      if (!res.ok) {
        if (!res.cancelled && res.error) toast(res.error);
        return;
      }
      await refreshAppearanceFromBackend();
      toast(T('背景已更新'));
    });
    if ($('#bgClearBtn')) $('#bgClearBtn').addEventListener('click', async function () {
      const res = await call('background_clear');
      if (!res || !res.ok) { toast((res && res.error) || T('操作失败')); return; }
      await refreshAppearanceFromBackend();
      toast(T('已移除背景'));
    });
    if ($('#setBgDim')) $('#setBgDim').addEventListener('input', function () {
      S.settings.ui_background_dim = Number(this.value || 0);
      applyAppearance(S.settings);
    });
    if ($('#setBgBlur')) $('#setBgBlur').addEventListener('input', function () {
      S.settings.ui_background_blur = Number(this.value || 0);
      applyAppearance(S.settings);
    });
    if ($('#setMotion')) $('#setMotion').addEventListener('change', function () {
      S.settings.ui_motion = this.checked;
      applyAppearance(S.settings);
    });
    if ($('#setCustomCss')) (function () {
      let timer = null;
      $('#setCustomCss').addEventListener('input', function () {
        clearTimeout(timer);
        timer = setTimeout(function () {
          S.settings.ui_custom_css = $('#setCustomCss').value;
          applyAppearance(S.settings);
        }, 180);
      });
    })();
    if ($('#appearanceResetBtn')) $('#appearanceResetBtn').addEventListener('click', async function () {
      if (!window.confirm(T('恢复默认外观？自定义背景、动效与 CSS 都会被清除。'))) return;
      await call('background_clear');
      const res = await call('settings_save', {
        ui_motion: true, ui_custom_css: '',
        ui_background_dim: 35, ui_background_blur: 0,
      });
      if (!res || !res.ok) { toast((res && res.error) || T('操作失败')); return; }
      await refreshAppearanceFromBackend();
      loadSettings(S.settings);
      toast(T('已恢复默认外观'));
    });

    if ($('#memorySaveBtn')) $('#memorySaveBtn').addEventListener('click', saveMemoryDocument);
    if ($('#memoryClearBtn')) $('#memoryClearBtn').addEventListener('click', clearMemory);

    if ($('#pdClose')) $('#pdClose').addEventListener('click', function () {
      const detail = $('#providerDetail');
      if (detail) detail.hidden = true;
      S.settingsProvider = '';
      renderProviderGrid();
    });
    if ($('#pdSave')) $('#pdSave').addEventListener('click', function () { saveProviderDetail(false); });
    if ($('#pdTest')) $('#pdTest').addEventListener('click', testProviderDetail);
    if ($('#pdActivate')) $('#pdActivate').addEventListener('click', function () { saveProviderDetail(true); });
    if ($('#pdClear')) $('#pdClear').addEventListener('click', clearProviderKey);
    if ($('#pdModelAdd')) $('#pdModelAdd').addEventListener('click', addProviderModel);
    if ($('#pdModelRefresh')) $('#pdModelRefresh').addEventListener('click', refreshProviderModels);
    if ($('#pdModelInput')) {
      $('#pdModelInput').addEventListener('keydown', function (e) {
        if (e.key === 'Enter') { e.preventDefault(); addProviderModel(); }
      });
    }
    Array.prototype.slice.call(document.querySelectorAll('#pdKindSeg .seg-btn')).forEach(function (btn) {
      btn.addEventListener('click', function () {
        S.providerDraftKind = btn.dataset.kind === 'anthropic' ? 'anthropic' : 'openai';
        Array.prototype.slice.call(document.querySelectorAll('#pdKindSeg .seg-btn')).forEach(function (b) {
          b.classList.toggle('active', b.dataset.kind === S.providerDraftKind);
        });
        if ($('#pdKind')) $('#pdKind').textContent = S.providerDraftKind === 'anthropic' ? 'Anthropic' : 'OpenAI';
        if ($('#pdBase') && !$('#pdBase').value.trim()) {
          $('#pdBase').value = S.providerDraftKind === 'anthropic'
            ? 'https://api.anthropic.com' : '';
        }
      });
    });

    $('#confirmCancel').addEventListener('click', function () { closeConfirm(false); });
    $('#confirmAllow').addEventListener('click', function () { closeConfirm(true); });
    $('#confirmMask').addEventListener('click', function (e) {
      if (e.target === $('#confirmMask')) closeConfirm(false);
    });
    $('#askCancel').addEventListener('click', function () { closeAsk(null); });
    $('#askSubmit').addEventListener('click', function () {
      const value = $('#askInput').value.trim();
      closeAsk(value || null);
    });
    $('#askInput').addEventListener('keydown', function (e) {
      if (e.key === 'Enter') {
        e.preventDefault();
        const value = $('#askInput').value.trim();
        closeAsk(value || null);
      }
    });
    $('#askMask').addEventListener('click', function (e) {
      if (e.target === $('#askMask')) closeAsk(null);
    });

    document.addEventListener('keydown', function (e) {
      const key = e.key.toLowerCase();
      if (e.key === 'Escape') {
        const vdRoot = $('#rpViewSandbox .vdesktop');
        if (document.fullscreenElement ||
            (vdRoot && vdRoot.classList.contains('vd-fixed-fullscreen'))) {
          e.preventDefault();
          e.stopPropagation();
          if (document.fullscreenElement && document.exitFullscreen) {
            document.exitFullscreen().catch(function () {});
          } else {
            vdSetFullscreenFallback(false);
          }
          return;
        }
        if (!$('#lightbox').hidden) { closeLightbox(); return; }
        if (!$('#confirmMask').hidden) { closeConfirm(false); return; }
        if (!$('#updateMask').hidden) { closeUpdate(); return; }
        if (!$('#helpMask').hidden) { $('#helpMask').hidden = true; return; }
        closeMenus();
        closeTrigger();
      }
      if (e.key === 'F11') { e.preventDefault(); playWinAnim(); call('win', 'fullscreen'); }
      if (e.ctrlKey && key === 'n') { e.preventDefault(); requestNewChat(); }
      if (e.ctrlKey && key === 'b') { e.preventDefault(); toggleSidebar(); }
      if (e.ctrlKey && key === 's') {
        const office = S.previewData && ['docx', 'xlsx', 'pptx'].indexOf(S.previewData.kind) >= 0;
        if (office && (S.docxDirty || S.xlsxDirty || S.pptDirty)) {
          e.preventDefault();
          saveOfficeEdits(true);
          return;
        }
      }
      if (e.ctrlKey && (e.key === '/' || e.key === '?')) { e.preventDefault(); openHelp(); }
    });

    $('#maxBtn').addEventListener('click', function () { playWinAnim(); call('win', 'maximize'); });
    $('#topbar').addEventListener('dblclick', function (e) {
      if (topbarStopTarget(e.target)) return;
      playWinAnim();
      call('win', 'maximize');
    });

    bindDrag($('#topbar'));
    bindWindowResize();
    bindDrop();
    $('#perfRefreshBtn').addEventListener('click', function () { refreshPerfStats(true); });
    if ($('#gameOptimizeBtn')) $('#gameOptimizeBtn').addEventListener('click', runGameOptimize);
    if ($('#gameRestoreBtn')) $('#gameRestoreBtn').addEventListener('click', runGameRestore);
    if ($('#boostScanBtn')) $('#boostScanBtn').addEventListener('click', function () { refreshBoost(); });
    if ($('#boostCloseBtn')) $('#boostCloseBtn').addEventListener('click', closeBoost);
    bindVdEvents();
    bindSettingsSearch();
    setInterval(updateStatusBar, 1000);
    setInterval(function () {
      if (S.view === 'settings') refreshPerfStats();
    }, 2000);
  }

  function bindPreviewDrop() {
    const area = $('#rpPreview');
    if (!area) return;
    let depth = 0;
    function hasFiles(e) {
      return e.dataTransfer &&
        Array.prototype.indexOf.call(e.dataTransfer.types || [], 'Files') >= 0;
    }
    function mark(on) {
      const preview = $('#rpPreview');
      if (preview) preview.classList.toggle('over', on);
    }
    area.addEventListener('dragenter', function (e) {
      if (!hasFiles(e)) return;
      e.preventDefault();
      e.stopPropagation();
      depth += 1;
      mark(true);
    });
    area.addEventListener('dragover', function (e) {
      if (!hasFiles(e)) return;
      e.preventDefault();
      e.stopPropagation();
      e.dataTransfer.dropEffect = 'copy';
    });
    area.addEventListener('dragleave', function (e) {
      if (!hasFiles(e)) return;
      e.stopPropagation();
      depth = Math.max(0, depth - 1);
      if (!depth) mark(false);
    });
    area.addEventListener('drop', function (e) {
      if (!e.dataTransfer || !e.dataTransfer.files || !e.dataTransfer.files.length) return;
      e.preventDefault();
      e.stopPropagation();
      depth = 0;
      mark(false);
      previewDropped(e.dataTransfer.files);
    });
  }

  function bindDrop() {
    window.addEventListener('dragenter', function (e) {
      if (!e.dataTransfer || Array.prototype.indexOf.call(e.dataTransfer.types || [], 'Files') < 0) return;
      e.preventDefault();
      S.dragDepth += 1;
      showDrop(true);
    });
    window.addEventListener('dragover', function (e) {
      if (!e.dataTransfer || Array.prototype.indexOf.call(e.dataTransfer.types || [], 'Files') < 0) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = 'copy';
    });
    window.addEventListener('dragleave', function (e) {
      if (!e.dataTransfer || Array.prototype.indexOf.call(e.dataTransfer.types || [], 'Files') < 0) return;
      S.dragDepth = Math.max(0, S.dragDepth - 1);
      if (!S.dragDepth) showDrop(false);
    });
    window.addEventListener('drop', function (e) {
      if (!e.dataTransfer || !e.dataTransfer.files || !e.dataTransfer.files.length) return;
      e.preventDefault();
      S.dragDepth = 0;
      showDrop(false);
      handleFiles(e.dataTransfer.files);
    });
  }

  /* 顶栏内的交互控件不参与窗口拖动，也不触发双击最大化 */
  function topbarStopTarget(target) {
    return !!(target && target.closest &&
      target.closest('button, a, .plugin-tab, .plugin-plus, .ws-chip, .badge, input, textarea, select'));
  }

  function bindDrag(el) {
    let active = false;
    let last = 0;
    el.addEventListener('pointerdown', function (e) {
      if (e.button !== 0 || topbarStopTarget(e.target)) return;
      active = true;
      try { el.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
      call('win', 'drag_start');
    });
    el.addEventListener('pointermove', function (e) {
      if (!active) return;
      const now = Date.now();
      if (now - last < 16) return;
      last = now;
      call('win', 'drag_move');
    });
    function end() {
      if (!active) return;
      active = false;
      call('win', 'drag_end');
    }
    el.addEventListener('pointerup', end);
    el.addEventListener('pointercancel', end);
  }

  /* 无边框窗口没有系统缩放边框，这里用边缘热区接管缩放 */
  function bindWindowResize() {
    if (document.getElementById('winResizeLayer')) return;
    const layer = document.createElement('div');
    layer.id = 'winResizeLayer';
    layer.className = 'win-resize-layer';
    layer.setAttribute('aria-hidden', 'true');
    ['n', 's', 'e', 'w', 'ne', 'nw', 'se', 'sw'].forEach(function (dir) {
      const grip = document.createElement('div');
      grip.className = 'win-resize-grip ' + dir;
      layer.appendChild(grip);
      let active = false;
      grip.addEventListener('pointerdown', function (e) {
        if (e.button !== 0) return;
        e.preventDefault();
        e.stopPropagation();
        active = true;
        call('win', 'resize_start', { edge: dir });
      });
      function end() {
        if (!active) return;
        active = false;
        call('win', 'resize_end');
      }
      grip.addEventListener('pointerup', end);
      grip.addEventListener('pointercancel', end);
    });
    document.body.appendChild(layer);
  }

  /* ---------------- Toast ---------------- */
  let toastTimer = null;
  let toastHideTimer = null;
  function toast(text) {
    const el = $('#toast');
    el.textContent = T(text || '');
    el.hidden = false;
    requestAnimationFrame(function () { el.classList.add('show'); });
    clearTimeout(toastTimer);
    clearTimeout(toastHideTimer);
    toastTimer = setTimeout(function () {
      el.classList.remove('show');
      toastHideTimer = setTimeout(function () { el.hidden = true; }, 300);
    }, 2400);
  }

  /* ---------------- 启动 ---------------- */
  async function boot() {
    if (S.booted) return;
    if (!api()) {
      window.addEventListener('pywebviewready', boot, { once: true });
      return;
    }
    S.booted = true;
    function reportFrontendError(kind, message, extra) {
      try {
        const video = $('#vdVideo');
        call('log_js', String(message || '').slice(0, 4000), {
          kind: kind,
          stack: extra && extra.stack ? String(extra.stack).slice(0, 8000) : '',
          source: extra && extra.source ? String(extra.source) : '',
          line: extra && extra.line ? extra.line : 0,
          column: extra && extra.column ? extra.column : 0,
          session_id: S.sessionId || '',
          run_id: S.runId || '',
          right_tab: S.rpActive || '',
          viewport: window.NexusAudit ? window.NexusAudit.snapshot().viewport : {},
          recent_events: window.NexusAudit ?
            (window.NexusAudit.snapshot().ring || []).slice(-30) : [],
          video: video ? {
            readyState: video.readyState, networkState: video.networkState,
            paused: video.paused, currentTime: video.currentTime,
            duration: Number.isFinite(video.duration) ? video.duration : 0,
            videoWidth: video.videoWidth, videoHeight: video.videoHeight,
            error: video.error ? { code: video.error.code, message: video.error.message } : null,
            url: S.vd.videoUrl || '',
          } : {},
          user_agent: navigator.userAgent || '',
        });
      } catch (err) { /* 上报失败不能形成新的全局异常循环 */ }
    }
    window.reportFrontendError = reportFrontendError;
    function reportLayout(kind) {
      try {
        const audit = window.NexusAudit ? window.NexusAudit.snapshot() : {};
        call('log_js', 'UI-DIAG: ' + kind, {
          kind: kind,
          session_id: S.sessionId || '', right_tab: S.rpActive || '',
          run_id: S.runId || '',
          viewport: audit.viewport, right_open: audit.right_open,
          video: audit.video || {}, recent_events: (audit.ring || []).slice(-30),
        });
      } catch (_) { /* 诊断失败不影响界面 */ }
    }
    window.reportNexusLayout = reportLayout;
    window.addEventListener('pagehide', function () { reportLayout('frontend_pagehide'); });
    document.addEventListener('visibilitychange', function () {
      if (document.visibilityState === 'hidden') reportLayout('frontend_hidden');
    });
    let layoutReportTimer = 0;
    window.addEventListener('resize', function () {
      clearTimeout(layoutReportTimer);
      layoutReportTimer = setTimeout(function () { reportLayout('frontend_resize'); }, 250);
    });
    const auditVideo = $('#vdVideo');
    if (auditVideo) {
      let lastVideoSignature = '';
      const videoDiagnostic = function (kind) {
        const video = window.NexusAudit ? window.NexusAudit.snapshot().video : null;
        const signature = JSON.stringify(video || {});
        if (kind !== 'error' && signature === lastVideoSignature) return;
        lastVideoSignature = signature;
        reportLayout('video_' + kind);
      };
      ['loadedmetadata','resize','error','stalled','waiting','playing'].forEach(function (name) {
        auditVideo.addEventListener(name, function () { videoDiagnostic(name); });
      });
    }
    window.addEventListener('error', function (e) {
      reportFrontendError('js_error',
        'JS: ' + (e.message || '') + ' @ ' + (e.filename || '') + ':' + (e.lineno || 0), {
          stack: e.error && e.error.stack, source: e.filename,
          line: e.lineno, column: e.colno,
        });
    });
    window.addEventListener('unhandledrejection', function (e) {
      var r = e && e.reason;
      reportFrontendError('unhandled_promise',
        'PROMISE: ' + (r && r.message ? r.message : r), {
          stack: r && r.stack, source: 'unhandledrejection',
        });
    });
    try {
      if (localStorage.getItem('nexus.sidebar') === 'collapsed') setSidebar(true);
      S.rpWidth = parseInt(localStorage.getItem(RP_W_KEY), 10) || 0;
    } catch (e) { /* ignore */ }
    if (window.innerWidth < 900) setSidebar(true);
    let rpResizeTimer = null;
    window.addEventListener('resize', function () {
      clampPluginWindows();
      layoutTopbar();
      if (window.innerWidth < 760) setSidebar(true);
      if (window.innerWidth < 900 && S.rightOpen) closeRightPanel();
      if (S.rpWidth) applyRpWidth(S.rpWidth, false);
      clearTimeout(rpResizeTimer);
      rpResizeTimer = setTimeout(function () {
        const inner = activeInner(rpTabById(S.rpActive));
        if (inner && inner.kind === 'browser' && inner.viewId && S.rightOpen) {
          syncBrowserRect(inner);
        }
      }, 160);
    });
    window.addEventListener('focus', function () {
      if (S.rightOpen && S.rpMode === 'tree') loadTree(true);
    });
    const pluginLayer = $('#pluginWindowLayer');
    if (pluginLayer && window.ResizeObserver) {
      new ResizeObserver(function () { clampPluginWindows(); }).observe(pluginLayer);
    }
    bind();
    layoutTopbar();
    document.addEventListener('pointerdown', function (e) {
      if (!e.target.closest('#pluginBar')) closePluginMenu();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') closePluginMenu();
    });
    if (S.rpWidth) applyRpWidth(S.rpWidth, false);
    // 上一次页面会话可能留下原生浏览器子窗口（例如 WebView 崩溃后自动重载）
    call('browser_embed_close_all');
    const st = await call('get_state');
    if (st && st.ok) {
      if (st.language && window.NexusI18n) window.NexusI18n.setLang(st.language);
      if (st.accent) setAccent(st.accent);
      if (st.profile) applyProfile(st.profile);
      applyState(st);
      setTheme(st.theme);
      loadSettings(st.settings);
      loadSkills();
      loadPrompts();
      loadPlugins();
    }
    window.addEventListener('nexus:lang', function () {
      renderTitle();
      renderAssistantGreeting();
      setMode(S.settings.mode || 'supervised');
      setActivity(S.activity || '空闲', S.activityKind || 'idle', true);
      syncModelMenu();
      renderScenes(S.scenes);
      updateContextUsage();
      updateStatusBar();
      if (S.view === 'settings') loadSettings(S.settings);
      renderSkills();
      renderPrompts();
      renderPlugins();
      loadPluginBar();
    });
    renderTitle();
    updateStatusBar();
    loadSideSessions();
    autoGrow();
    setTimeout(function () { $('#input').focus(); }, 60);
  }

  if (window.pywebview && window.pywebview.api) boot();
  else window.addEventListener('pywebviewready', boot, { once: true });
})();
