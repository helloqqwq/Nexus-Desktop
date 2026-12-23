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
    pluginTree: null,
    pluginDir: '',
    pluginCommands: [],
    team: {
      viewRefreshTimer: 0,
      view: {
        loaded: false, teamId: '', team: null, agentId: 'lead',
        brainstorm: false, repoType: 'none', projectType: 'from_zero',
        focus: 'from_zero', planText: '', planCount: 0,
        pending: null, busy: false, lastUser: '', pollTimer: 0, bootstrapBusy: false,
        attachments: [], onboard: null,
      },
    },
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
    contextBreakdown: null,
    compressing: false,
    updateInfo: null,
    updateReady: false,
    msgs: {},
    current: null,
    typingEl: null,
    typingTl: null,
    sendGlyph: null,
    promptLight: null,
    teamVoicePill: null,
    teamSendGlyph: null,
    teamPromptLight: null,
    effortDrag: null,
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
    turnSummaries: [],
    turnSidebar: null,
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
    runThinkingSeconds: 0,
    runThinkingSessionId: null,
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
      pointerRaf: 0, pointerPos: null, pointerSeq: 0,
    },
    plan: {
      open: false, loaded: false, messages: [], running: false, runId: '',
      draft: '', error: null, renderRaf: 0, openSeq: 0, stick: true, localTouched: false,
      documents: [], streamNode: null, ask: null,
      renderedCount: -1, renderedError: false, renderedDocs: '', renderedRunning: false,
      renderedAsk: '', reasoning: '',
    },
    computer: {
      loaded: false, messages: [], state: 'idle', running: false, active: false,
      mode: '', liveText: '', refreshTimer: 0,
      sessionId: 0, context: null, compressing: false,
      settings: null, tab: 'settings',
    },
    voiceActive: false,
    voiceStopping: false,
    voiceBusy: false,
    voiceBase: '',
    voicePartial: '',
    voiceFieldEl: null,
    voiceStart: 0,
    voiceTimer: null,
    voicePill: null,
    voiceLevel: 0,
    voiceBands: [],
    voiceWaveTimer: null,
  };
  let scrollQueued = false;
  let followBottom = true;
  const BOTTOM_GAP = 80;
  let perfBusy = false;
  let statusHtml = '';
  let contextMeter = null;

  const MODEL_NAMES = {
    'deepseek-flash': 'DeepSeek Flash',
    'deepseek-v4-pro': 'DeepSeek V4 Pro',
    'deepseek-v4-1-flash-261017': 'DeepSeek V4.1 Flash 1017',
    'deepseek-v4-1-flash-261214': 'DeepSeek V4.1 Flash 1214',
    'deepseek-v4.1-flash-1017': 'DeepSeek V4.1 Flash 1017',
    'deepseek-v4.1-flash-1214': 'DeepSeek V4.1 Flash 1214',
    'deepseek-ai/deepseek-v4.1-flash-1017': 'DeepSeek V4.1 Flash 1017',
    'deepseek-ai/deepseek-v4.1-flash-1214': 'DeepSeek V4.1 Flash 1214',
    'deepseek/deepseek-v4.1-flash-1017': 'DeepSeek V4.1 Flash 1017',
    'deepseek/deepseek-v4.1-flash-1214': 'DeepSeek V4.1 Flash 1214',
  };
  const EFFORT_NAMES = {
    off: 'Off',
    minimal: 'Minimal',
    low: 'Low',
    medium: 'Medium',
    high: 'High',
    xhigh: 'XHigh',
    max: 'Max',
    on: 'On',
  };
  const EFFORT_FALLBACK = ['off', 'low', 'medium', 'high', 'max'];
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
    operator_wait: '等待电脑操作代理', operator_status: '查看电脑操作代理',
    operator_stop: '关闭电脑操作代理',
    schedule_task: '创建定时任务', list_schedules: '查看定时任务', cancel_schedule: '取消定时任务',
    office_read: '读取办公文档', docx_write: '生成 Word', xlsx_write: '生成 Excel',
    pptx_write: '生成 PPT', html_to_pptx: 'HTML 转 PPT', office_edit: '编辑办公文档',
  };

  const COMMANDS = [
    { cmd: 'new', label: '新对话', desc: '清空并开始新对话', icon: '+', run: function () { newChat(); } },
    { cmd: 'clear', label: '清空当前对话', desc: '只清空界面，不删除记录', icon: '×', run: clearChat },
    { cmd: 'history', label: '历史记录', desc: '过去的对话、文件与排查记录', icon: '◷', run: function () { switchView('history'); } },
    { cmd: 'settings', label: '设置', desc: '模型、快捷键与数据目录', icon: '⚙', run: function () { switchView('settings'); } },
    { cmd: 'model', label: '切换模型', desc: '模型与思考等级', icon: '◎', run: openModelMenu },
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

  // 插件表面槽位桥：供 slots.js 里的贡献块调用插件桥与 toast
  let slotSeq = 0;
  let pluginContribState = null;
  if (window.NexusSlots && typeof window.NexusSlots.configure === 'function') {
    window.NexusSlots.configure({
      bridge: function (pid, action, payload) {
        return call('plugins', 'ui_call', { plugin_id: pid, action: action, payload: payload || {} });
      },
      toast: function (msg) { toast(String(msg || '')); },
    });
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

  function mdMathHtml(tex, display) {
    const source = String(tex || '');
    if (window.katex && typeof window.katex.renderToString === 'function') {
      try {
        return window.katex.renderToString(source, {
          displayMode: !!display,
          throwOnError: false,
          strict: 'ignore',
          trust: false,
        });
      } catch (e) { /* 回退为普通文本 */ }
    }
    return '<span class="md-math-fallback">' + esc(source) + '</span>';
  }

  function mdHighlightCode(code, lang) {
    const raw = String(code == null ? '' : code);
    const name = String(lang || '').trim().toLowerCase();
    if (window.hljs && typeof window.hljs.highlight === 'function') {
      try {
        if (name && window.hljs.getLanguage && window.hljs.getLanguage(name)) {
          return { html: window.hljs.highlight(raw, { language: name, ignoreIllegals: true }).value, lang: name };
        }
        return { html: window.hljs.highlightAuto(raw).value, lang: name };
      } catch (e) { /* 回退为纯文本 */ }
    }
    return { html: esc(raw), lang: name };
  }

  function renderMarkdown(text) {
    const blocks = [];
    // 1) 围栏代码块：保留语言并用 highlight.js 做语法高亮
    let s = String(text || '').replace(/```([a-zA-Z0-9_+#.-]*)[ \t]*\r?\n?([\s\S]*?)(?:```|$)/g,
      function (m, lang, code) {
        const clean = code.replace(/\r?\n$/, '');
        const hl = mdHighlightCode(clean, lang);
        blocks.push({
          type: 'code',
          html: '<div class="md-code-block"><div class="md-code-head">' +
            '<span class="md-code-lang">' + esc(hl.lang || 'text') + '</span>' +
            '<button type="button" class="md-code-copy" data-md-copy="1">' + esc(T('复制')) + '</button>' +
            '</div><pre><code class="hljs">' + hl.html + '</code></pre></div>',
        });
        return '\n@@BLK' + (blocks.length - 1) + '@@\n';
      });
    // 2) 行内代码先占位，避免里面的 $ 被当作数学公式
    const inlines = [];
    s = s.replace(/`([^`\n]+)`/g, function (m, code) {
      inlines.push('<code>' + esc(code) + '</code>');
      return '@@IC' + (inlines.length - 1) + '@@';
    });
    // 3) 块级公式 $$...$$
    s = s.replace(/\$\$([\s\S]+?)\$\$/g, function (m, tex) {
      blocks.push({
        type: 'math',
        html: '<div class="md-math-block">' + mdMathHtml(tex.trim(), true) + '</div>',
      });
      return '\n@@BLK' + (blocks.length - 1) + '@@\n';
    });
    // 4) 行内公式 $...$（排除货币写法）
    s = s.replace(/(^|[^\\$])\$(?!\s)([^$\n]+?)(?<!\s)\$(?!\d)/g,
      function (m, lead, tex) {
        inlines.push('<span class="md-math-inline">' + mdMathHtml(tex, false) + '</span>');
        return lead + '@@IC' + (inlines.length - 1) + '@@';
      });
    s = esc(s);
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
      const cm = line.match(/^@@BLK(\d+)@@$/);
      if (cm) { flush(); out.push(blocks[+cm[1]].html); continue; }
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

  /* ---------- 对话右侧摘要导航（参考 React Bits components/line-sidebar） ---------- */
  function createLineSidebar(host, options) {
    const opt = Object.assign({
      rowH: 13,
      tilt: 9,
      curve: 1,
      blur: 1.6,
      fade: 0.28,
      minOpacity: 0.06,
      smoothing: 110,
      onItemClick: null,
    }, options || {});
    const nav = document.createElement('nav');
    nav.className = 'turn-timeline';
    nav.setAttribute('aria-label', T('会话摘要'));
    nav.setAttribute('role', 'listbox');
    nav.setAttribute('aria-haspopup', 'dialog');
    nav.setAttribute('aria-expanded', 'false');
    nav.tabIndex = 0;
    const list = document.createElement('ul');
    list.className = 'turn-timeline__list';
    nav.appendChild(list);
    const card = document.createElement('div');
    card.className = 'turn-timeline-card';
    card.setAttribute('role', 'tooltip');
    card.setAttribute('aria-hidden', 'true');
    const cardHead = document.createElement('div');
    cardHead.className = 'turn-timeline-card__head';
    const cardNum = document.createElement('span');
    cardNum.className = 'turn-timeline-card__num';
    const cardMeta = document.createElement('span');
    cardMeta.className = 'turn-timeline-card__meta';
    const cardTime = document.createElement('span');
    cardTime.className = 'turn-timeline-card__time';
    cardHead.append(cardNum, cardMeta, cardTime);
    const cardText = document.createElement('div');
    cardText.className = 'turn-timeline-card__text';
    const cardHint = document.createElement('div');
    cardHint.className = 'turn-timeline-card__hint';
    cardHint.textContent = T('双击展开 · 滚轮旋转 · 点击跳转');
    const cardAction = document.createElement('button');
    cardAction.type = 'button';
    cardAction.className = 'turn-timeline-card__action';
    cardAction.textContent = T('将这段对话的原文增加到上下文');
    card.append(cardHead, cardText, cardHint, cardAction);
    document.body.appendChild(card);

    // 双击滚轮展开的直列摘要列表：显示全部轮次，供快速查找与跳转
    const panel = document.createElement('section');
    panel.className = 'turn-timeline-panel';
    panel.setAttribute('role', 'dialog');
    panel.setAttribute('aria-label', T('会话摘要'));
    panel.setAttribute('aria-hidden', 'true');
    const panelHead = document.createElement('header');
    panelHead.className = 'turn-timeline-panel__head';
    const panelTitle = document.createElement('span');
    panelTitle.className = 'turn-timeline-panel__title';
    panelTitle.textContent = T('会话摘要');
    const panelCount = document.createElement('span');
    panelCount.className = 'turn-timeline-panel__count';
    const panelClose = document.createElement('button');
    panelClose.type = 'button';
    panelClose.className = 'turn-timeline-panel__close';
    panelClose.textContent = '×';
    panelClose.setAttribute('aria-label', T('收起'));
    panelClose.title = T('收起');
    panelHead.append(panelTitle, panelCount, panelClose);
    const panelScroll = document.createElement('nav');
    panelScroll.className = 'line-sidebar line-sidebar--markers line-sidebar--scale-tick turn-timeline-panel__scroll';
    panelScroll.setAttribute('aria-label', T('会话摘要'));
    const panelList = document.createElement('ul');
    panelList.className = 'line-sidebar__list';
    panelList.setAttribute('role', 'listbox');
    panelList.setAttribute('aria-label', T('会话摘要'));
    panelScroll.appendChild(panelList);
    panel.append(panelHead, panelScroll);
    document.body.appendChild(panel);

    let expanded = false;
    let panelItemEls = [];
    let panelCur = [];
    let panelTargets = [];
    let panelRafId = null;
    let panelLastNow = 0;
    let panelHoverIndex = null;
    let cardEl = null;
    let panelClickTimer = 0;
    let restoreClickGuardUntil = 0;
    const LS_PROXIMITY = 110;
    const LS_SMOOTHING = 100;
    let items = [];
    let itemEls = [];
    let hoverCur = [];
    let pos = 0;
    let target = 0;
    let hoverIndex = null;
    let rafId = null;
    let lastNow = 0;
    let hideTimer = 0;
    let cardIndex = null;
    let wheelTimer = 0;
    let dragRef = null;
    let suppressClick = false;
    let pointerIndex = null;

    function clampPos(v) {
      return Math.max(0, Math.min(Math.max(items.length - 1, 0), v));
    }
    function paintCurrent() {
      const idx = items.length ? clampPos(Math.round(target)) : null;
      itemEls.forEach(function (el, i) {
        if (i === idx) {
          el.setAttribute('aria-current', 'true');
          el.setAttribute('aria-selected', 'true');
        } else {
          el.removeAttribute('aria-current');
          el.setAttribute('aria-selected', 'false');
        }
      });
      paintPanelActive();
      return idx;
    }
    function commitIndex(index) {
      const item = items[index];
      if (!item) return;
      pointerIndex = null;
      hoverIndex = null;
      hideCardNow();
      if (opt.onItemClick) opt.onItemClick(index, item, items);
    }
    function applyTarget(value, snap, commit) {
      if (!items.length) return;
      let v = clampPos(value);
      if (snap) v = Math.round(v);
      target = v;
      const idx = paintCurrent();
      if (commit) commitIndex(idx);
      startLoop();
    }

    // 与 Option Wheel 相同的弧线公式：以右缘为轴，越远离中心越向左弯折、倾斜、变淡
    function runFrame(now) {
      const dt = Math.min((now - lastNow) / 1000, 0.05);
      lastNow = now;
      const tau = Math.max(opt.smoothing, 1) / 1000;
      const k = 1 - Math.exp(-dt / tau);
      const settled = Math.abs(target - pos) < 0.001;
      pos = settled ? target : pos + (target - pos) * k;
      let moving = !settled;
      if (pointerIndex != null || cardIndex != null) syncHover();
      const rowH = opt.rowH;
      const tiltRad = (opt.tilt * Math.PI) / 180;
      const R = tiltRad > 0.0005 ? rowH / tiltRad : 0;
      for (let i = 0; i < itemEls.length; i++) {
        const el = itemEls[i];
        if (!el) continue;
        const d = i - pos;
        const dist = Math.abs(d);
        let x = 0;
        let y = d * rowH;
        let rot = 0;
        if (R > 0) {
          const ang = Math.max(-Math.PI / 2, Math.min(Math.PI / 2, d * tiltRad));
          y = R * Math.sin(ang);
          x = -R * (1 - Math.cos(ang)) * opt.curve;
          rot = (-ang * 180) / Math.PI;
        }
        const hTarget = hoverIndex === i ? 1 : 0;
        const hCur = hoverCur[i] || 0;
        const hNext = hCur + (hTarget - hCur) * k;
        const hSettled = Math.abs(hTarget - hNext) < 0.0015;
        hoverCur[i] = hSettled ? hTarget : hNext;
        if (!hSettled) moving = true;
        const p = Math.max(0, 1 - Math.min(dist, 1));
        el.style.transform = 'translate(' + x.toFixed(2) + 'px, calc(' + y.toFixed(2) + 'px - 50%)) rotate(' + rot.toFixed(3) + 'deg)';
        const baseOp = Math.max(opt.minOpacity, 1 - dist * opt.fade);
        el.style.opacity = (baseOp + (1 - baseOp) * hoverCur[i]).toFixed(3);
        const blurPx = dist * opt.blur * (1 - hoverCur[i]);
        el.style.filter = blurPx > 0.02 ? ('blur(' + blurPx.toFixed(2) + 'px)') : 'none';
        el.style.setProperty('--ow-p', p.toFixed(4));
        el.style.setProperty('--ow-h', hoverCur[i].toFixed(4));
        el.style.setProperty('--ow-c', Math.max(p, hoverCur[i]).toFixed(4));
      }
      if (!expanded && cardIndex != null && cardEl) placeCard(cardEl);
      rafId = moving ? requestAnimationFrame(runFrame) : null;
    }
    function startLoop() {
      if (rafId != null) cancelAnimationFrame(rafId);
      lastNow = performance.now();
      rafId = requestAnimationFrame(runFrame);
    }
    function setActive(index) {
      if (index == null || index < 0 || index >= items.length) return;
      target = clampPos(index);
      paintCurrent();
      startLoop();
    }
    function placeCard(el) {
      card.classList.add('is-open');
      card.setAttribute('aria-hidden', 'false');
      const rect = el.getBoundingClientRect();
      const cw = card.offsetWidth;
      const ch = card.offsetHeight;
      let x = rect.left - cw - 14;
      let onLeft = true;
      if (x < 8) {
        x = Math.min(window.innerWidth - cw - 8, rect.right + 14);
        onLeft = false;
      }
      x = Math.max(8, x);
      let y = rect.top + rect.height / 2 - ch / 2;
      y = Math.max(8, Math.min(window.innerHeight - ch - 8, y));
      card.style.left = x + 'px';
      card.style.top = y + 'px';
      card.style.setProperty('--arrow-y', Math.max(12, Math.min(ch - 12, rect.top + rect.height / 2 - y)) + 'px');
      card.classList.toggle('turn-timeline-card--right', !onLeft);
    }
    function hideCardNow() {
      clearTimeout(hideTimer);
      card.classList.remove('is-open');
      card.setAttribute('aria-hidden', 'true');
      cardIndex = null;
      cardEl = null;
    }
    function scheduleHideCard() {
      clearTimeout(hideTimer);
      hideTimer = setTimeout(hideCardNow, 140);
    }
    function showCard(index, item, el) {
      clearTimeout(hideTimer);
      cardIndex = index;
      cardEl = el;
      cardNum.textContent = String(index + 1).padStart(2, '0');
      cardMeta.textContent = TF('第 {n} 轮', { n: index + 1 });
      const rawTime = String(item.created_at || '');
      const tm = rawTime.match(/\d{1,2}:\d{2}/);
      cardTime.textContent = tm ? tm[0] : '';
      cardTime.hidden = !tm;
      cardText.textContent = item.text || '';
      cardHint.textContent = expanded ? T('点击跳转') : T('双击展开 · 滚轮旋转 · 点击跳转');
      cardAction.disabled = false;
      cardAction.textContent = T('将这段对话的原文增加到上下文');
      placeCard(el);
    }
    function nearCenter(index) {
      return Math.abs(index - pos) <= 1.0001;
    }
    // 只有居中指示针与紧邻的上下两条可以展开并显示卡片；
    // 更远的条目要旋转到中心附近后才会展开。直列模式下由标记线悬停单独控制。
    function syncHover() {
      if (expanded) return;
      if (dragRef && dragRef.moved) {
        hoverIndex = null;
        if (cardIndex != null) hideCardNow();
        return;
      }
      if (cardIndex != null && !nearCenter(cardIndex)) hideCardNow();
      if (pointerIndex == null) {
        hoverIndex = null;
        return;
      }
      if (!nearCenter(pointerIndex)) {
        hoverIndex = null;
        if (cardIndex != null) hideCardNow();
        return;
      }
      hoverIndex = pointerIndex;
      if (cardIndex !== pointerIndex) {
        const item = items[pointerIndex];
        const el = itemEls[pointerIndex];
        if (item && el) showCard(pointerIndex, item, el);
      }
    }
    function panelActiveIndex() {
      return items.length ? clampPos(Math.round(target)) : -1;
    }
    // 与 React Bits Line Sidebar 相同的靠近缓动：smooth falloff + 指数平滑 --effect
    function lsFalloff(p) {
      const clamped = Math.max(0, Math.min(1, p));
      return clamped * clamped * (3 - 2 * clamped);
    }
    function panelRunFrame(now) {
      const dt = Math.min((now - panelLastNow) / 1000, 0.05);
      panelLastNow = now;
      const tau = LS_SMOOTHING / 1000;
      const k = 1 - Math.exp(-dt / tau);
      const activeIdx = panelActiveIndex();
      let moving = false;
      for (let i = 0; i < panelItemEls.length; i++) {
        const el = panelItemEls[i];
        if (!el) continue;
        const goal = Math.max(panelTargets[i] || 0, i === activeIdx ? 1 : 0,
          panelHoverIndex === i ? 1 : 0);
        const cur = panelCur[i] || 0;
        const next = cur + (goal - cur) * k;
        const settled = Math.abs(goal - next) < 0.0015;
        const value = settled ? goal : next;
        panelCur[i] = value;
        el.style.setProperty('--effect', value.toFixed(4));
        if (!settled) moving = true;
      }
      panelRafId = moving ? requestAnimationFrame(panelRunFrame) : null;
    }
    function panelStartLoop() {
      if (!expanded || panelRafId != null) return;
      panelLastNow = performance.now();
      panelRafId = requestAnimationFrame(panelRunFrame);
    }
    function panelPointerMove(e) {
      if (!expanded || !panelItemEls.length) return;
      const rect = panelList.getBoundingClientRect();
      const pointerY = e.clientY - rect.top;
      for (let i = 0; i < panelItemEls.length; i++) {
        const el = panelItemEls[i];
        if (!el) { panelTargets[i] = 0; continue; }
        const center = el.offsetTop + el.offsetHeight / 2;
        const dist = Math.abs(pointerY - center);
        panelTargets[i] = lsFalloff(1 - dist / LS_PROXIMITY);
      }
      panelStartLoop();
    }
    function panelPointerLeave() {
      for (let i = 0; i < panelTargets.length; i++) panelTargets[i] = 0;
      panelStartLoop();
    }
    function paintPanelActive() {
      if (!expanded) return;
      const idx = panelActiveIndex();
      panelItemEls.forEach(function (el, i) {
        if (i === idx) el.setAttribute('aria-current', 'true');
        else el.removeAttribute('aria-current');
      });
      panelStartLoop();
    }
    function renderPanel() {
      const keepScroll = panelScroll.scrollTop;
      panelList.innerHTML = '';
      panelItemEls = [];
      panelHoverIndex = null;
      panelCount.textContent = TF('共 {n} 轮', { n: items.length });
      items.forEach(function (item, index) {
        // 直列模式只展示标记线；摘要信息仅在悬停该条时通过卡片显示
        const li = document.createElement('li');
        li.className = 'line-sidebar__item';
        li.dataset.mid = String(item.message_id || '');
        li.setAttribute('role', 'option');
        li.setAttribute('aria-label', TF('第 {n} 轮：{text}', { n: index + 1, text: item.text || '' }));
        const marker = document.createElement('span');
        marker.className = 'line-sidebar__marker';
        marker.setAttribute('aria-hidden', 'true');
        li.append(marker);
        li.addEventListener('pointerenter', function () {
          if (dragRef && dragRef.moved) return;
          panelHoverIndex = index;
          panelStartLoop();
          showCard(index, item, li);
        });
        li.addEventListener('pointerleave', function () {
          if (panelHoverIndex === index) panelHoverIndex = null;
          panelStartLoop();
          scheduleHideCard();
        });
        // 单击标记线跳转；与双击（切回圆环）区分，延迟一小段确认不是双击
        li.addEventListener('click', function (e) {
          e.stopPropagation();
          if (e.detail > 1) return;
          clearTimeout(panelClickTimer);
          panelClickTimer = setTimeout(function () {
            panelClickTimer = 0;
            selectFromPanel(index);
          }, 320);
        });
        panelList.appendChild(li);
        panelItemEls.push(li);
      });
      panelCur = items.map(function () { return 0; });
      panelTargets = items.map(function () { return 0; });
      panelScroll.scrollTop = keepScroll;
      paintPanelActive();
    }
    function scrollPanelToActive() {
      const row = panelItemEls[panelActiveIndex()];
      if (!row) return;
      const rr = row.getBoundingClientRect();
      const sr = panelScroll.getBoundingClientRect();
      if (!sr.height) return;
      panelScroll.scrollTop += (rr.top + rr.height / 2) - (sr.top + sr.height / 2);
    }
    function selectFromPanel(index) {
      if (index < 0 || index >= items.length) return;
      const item = items[index];
      applyTarget(index, true, false);
      closePanel(false);
      if (opt.onItemClick) opt.onItemClick(index, item, items);
    }
    function placePanel() {
      if (!expanded) return;
      const nr = nav.getBoundingClientRect();
      if (!nr.width) {
        closePanel(false);
        return;
      }
      // 不再做成浮窗卡片：直接贴在滚轮原位置（右侧同一边缘）展开成直列
      const view = $('#viewChat');
      const vr = view ? view.getBoundingClientRect() : null;
      const top = vr && vr.height > 160 ? vr.top : 0;
      const bottom = vr && vr.height > 160 ? vr.bottom : window.innerHeight;
      const pad = 8;
      panel.style.maxHeight = Math.max(160, Math.round(bottom - top - pad * 2)) + 'px';
      const pw = panel.offsetWidth;
      const ph = panel.offsetHeight;
      const right = Math.max(8, Math.min(window.innerWidth - pw - 8,
        window.innerWidth - nr.right));
      panel.style.left = 'auto';
      panel.style.right = right + 'px';
      let y = nr.top + nr.height / 2 - ph / 2;
      y = Math.max(top + pad, Math.min(bottom - pad - ph, y));
      panel.style.top = y + 'px';
    }
    // 圆环展开成直列的过渡：每条标记线从圆环上的当前位置飞向直列中的目标位置，
    // 按与当前轮次的远近错开延迟，形成由中间向外展开的舒展感。
    function playMorphOpen(fromRects) {
      const reduce = window.matchMedia &&
        window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      if (reduce || typeof Element === 'undefined' || !Element.prototype.animate) return;
      const activeIdx = panelActiveIndex();
      for (let i = 0; i < panelItemEls.length; i++) {
        const from = fromRects[i];
        const marker = panelItemEls[i].querySelector('.line-sidebar__marker');
        if (!from || !marker) continue;
        const to = marker.getBoundingClientRect();
        if (!to.width || !to.height) continue;
        const dx = (from.left + from.width / 2) - (to.left + to.width / 2);
        const dy = (from.top + from.height / 2) - (to.top + to.height / 2);
        const sx = Math.max(0.2, Math.min(2.5, from.width / to.width));
        const delay = Math.min(Math.abs(i - activeIdx) * 14, 200);
        marker.animate([
          {
            transform: 'translate(' + dx.toFixed(2) + 'px, ' + dy.toFixed(2) + 'px) scaleX(' +
              sx.toFixed(3) + ')',
            opacity: 0.25,
          },
          { transform: 'translate(0px, 0px) scaleX(1)', opacity: 1 },
        ], {
          duration: 430,
          delay: delay,
          easing: 'cubic-bezier(.22, 1, .36, 1)',
          fill: 'backwards',
        });
      }
    }
    function openPanel() {
      if (expanded || !items.length) return;
      // 先记录圆环上每条指示线此刻的位置，作为展开动画的起点
      const fromRects = itemEls.map(function (el) {
        const bar = el ? el.querySelector('.turn-timeline__bar') : null;
        return bar ? bar.getBoundingClientRect() : null;
      });
      expanded = true;
      clearTimeout(hideTimer);
      hideCardNow();
      pointerIndex = null;
      hoverIndex = null;
      renderPanel();
      panel.classList.add('is-open');
      panel.setAttribute('aria-hidden', 'false');
      nav.classList.add('is-expanded');
      nav.setAttribute('aria-expanded', 'true');
      placePanel();
      scrollPanelToActive();
      panelStartLoop();
      playMorphOpen(fromRects);
    }
    function closePanel(restoreFocus) {
      if (!expanded) return;
      expanded = false;
      clearTimeout(panelClickTimer);
      panelClickTimer = 0;
      restoreClickGuardUntil = Date.now() + 420;
      panelHoverIndex = null;
      hideCardNow();
      if (panelRafId != null) {
        cancelAnimationFrame(panelRafId);
        panelRafId = null;
      }
      for (let i = 0; i < panelItemEls.length; i++) {
        panelCur[i] = 0;
        panelTargets[i] = 0;
        panelItemEls[i].style.setProperty('--effect', '0');
      }
      panel.classList.remove('is-open');
      panel.setAttribute('aria-hidden', 'true');
      nav.classList.remove('is-expanded');
      nav.setAttribute('aria-expanded', 'false');
      if (restoreFocus) {
        try { nav.focus({ preventScroll: true }); } catch (err) { nav.focus(); }
      }
    }
    function renderItems() {
      list.innerHTML = '';
      hideCardNow();
      itemEls = [];
      pointerIndex = null;
      hoverIndex = null;
      hoverCur = items.map(function () { return 0; });
      items.forEach(function (item, index) {
        const li = document.createElement('li');
        li.className = 'turn-timeline__item';
        li.setAttribute('role', 'option');
        li.dataset.mid = String(item.message_id || '');
        li.setAttribute('aria-label', TF('第 {n} 轮：{text}', { n: index + 1, text: item.text || '' }));
        li.setAttribute('aria-selected', 'false');
        const bar = document.createElement('span');
        bar.className = 'turn-timeline__bar';
        bar.setAttribute('aria-hidden', 'true');
        li.appendChild(bar);
        li.addEventListener('pointerenter', function () {
          if (dragRef && dragRef.moved) return;
          pointerIndex = index;
          startLoop();
          syncHover();
        });
        li.addEventListener('pointermove', function () {
          if (pointerIndex === index || (dragRef && dragRef.moved)) return;
          pointerIndex = index;
          startLoop();
          syncHover();
        });
        li.addEventListener('pointerleave', function () {
          if (pointerIndex === index) pointerIndex = null;
          if (hoverIndex === index) hoverIndex = null;
          startLoop();
          scheduleHideCard();
        });
        li.addEventListener('click', function (e) {
          if (suppressClick || Date.now() < restoreClickGuardUntil) return;
          if (e.detail > 1) return;
          e.stopPropagation();
          applyTarget(index, true, false);
          commitIndex(index);
        });
        list.appendChild(li);
        itemEls.push(li);
      });
      paintCurrent();
      if (expanded) {
        if (items.length) renderPanel();
        else closePanel(false);
      }
    }

    card.addEventListener('pointerenter', function () { clearTimeout(hideTimer); });
    card.addEventListener('pointerleave', scheduleHideCard);
    cardAction.addEventListener('click', function (e) {
      e.preventDefault();
      e.stopPropagation();
      if (cardIndex == null) return;
      const item = items[cardIndex];
      if (!item || !item.message_id) return;
      addTurnToContext(item, cardAction);
    });
    card.addEventListener('click', function () {
      if (cardIndex == null || !items[cardIndex]) return;
      if (expanded) {
        selectFromPanel(cardIndex);
        return;
      }
      applyTarget(cardIndex, true, false);
      commitIndex(cardIndex);
    });

    // 鼠标滚轮旋转（与 Option Wheel 一致：每次最多一格，停手后吸附）
    nav.addEventListener('wheel', function (e) {
      if (!items.length) return;
      e.preventDefault();
      const delta = e.deltaMode === 1 ? e.deltaY * 24 : e.deltaY;
      const step = Math.max(-1, Math.min(1, delta / opt.rowH));
      applyTarget(target + step, false, false);
      clearTimeout(wheelTimer);
      wheelTimer = setTimeout(function () {
        wheelTimer = 0;
        const idx = paintCurrent();
        applyTarget(idx, true, true);
      }, 140);
    }, { passive: false });

    // 拖动旋转：超过 4px 才进入拖拽，避免与点击冲突
    nav.addEventListener('pointerdown', function (e) {
      if (e.pointerType === 'mouse' && e.button !== 0) return;
      if (Date.now() < restoreClickGuardUntil) return;
      if (!items.length) return;
      dragRef = { y: e.clientY, start: target, id: e.pointerId, moved: false };
      suppressClick = false;
    });
    nav.addEventListener('pointermove', function (e) {
      if (!dragRef) return;
      const dy = e.clientY - dragRef.y;
      if (!dragRef.moved && Math.abs(dy) > 4) {
        dragRef.moved = true;
        nav.classList.add('is-dragging');
        try { nav.setPointerCapture(dragRef.id); } catch (err) { /* 忽略 */ }
      }
      if (dragRef.moved) {
        e.preventDefault();
        applyTarget(dragRef.start - dy / opt.rowH, false, false);
      }
    });
    function endDrag(e) {
      if (!dragRef) return;
      const moved = dragRef.moved;
      const id = dragRef.id;
      dragRef = null;
      nav.classList.remove('is-dragging');
      try { nav.releasePointerCapture(id); } catch (err) { /* 忽略 */ }
      if (moved) {
        suppressClick = true;
        setTimeout(function () { suppressClick = false; }, 60);
        const idx = paintCurrent();
        applyTarget(idx, true, true);
      }
    }
    nav.addEventListener('pointerup', endDrag);
    nav.addEventListener('pointercancel', endDrag);

    // 键盘方向键旋转
    nav.addEventListener('keydown', function (e) {
      if (!items.length) return;
      let delta = 0;
      if (e.key === 'ArrowUp' || e.key === 'ArrowLeft') delta = -1;
      else if (e.key === 'ArrowDown' || e.key === 'ArrowRight') delta = 1;
      else if (e.key === 'PageUp') delta = -5;
      else if (e.key === 'PageDown') delta = 5;
      else if (e.key === 'Home') { e.preventDefault(); applyTarget(0, true, true); return; }
      else if (e.key === 'End') { e.preventDefault(); applyTarget(items.length - 1, true, true); return; }
      if (!delta) return;
      e.preventDefault();
      applyTarget(Math.round(target) + delta, true, true);
    });

    // 双击滚轮展开直列摘要列表；双击列表头部、按 Esc、点关闭按钮或面板外部收起
    nav.addEventListener('dblclick', function (e) {
      e.preventDefault();
      openPanel();
    });
    panelHead.addEventListener('dblclick', function (e) {
      e.preventDefault();
      if (e.target.closest('.turn-timeline-panel__close')) return;
      closePanel(true);
    });
    panelClose.addEventListener('click', function (e) {
      e.stopPropagation();
      closePanel(true);
    });
    // 直列模式下再次双击（任意位置，包括标记线上）切回圆环
    panel.addEventListener('dblclick', function (e) {
      e.preventDefault();
      e.stopPropagation();
      clearTimeout(panelClickTimer);
      panelClickTimer = 0;
      restoreClickGuardUntil = Date.now() + 380;
      closePanel(true);
    });
    panelList.addEventListener('pointermove', panelPointerMove);
    panelList.addEventListener('pointerleave', panelPointerLeave);
    panelScroll.addEventListener('scroll', function () {
      if (expanded) hideCardNow();
    }, { passive: true });
    function onDocPointerDown(e) {
      if (!expanded) return;
      if (panel.contains(e.target) || nav.contains(e.target) || card.contains(e.target)) return;
      closePanel(false);
    }
    function onDocKeyDown(e) {
      if (!expanded || e.key !== 'Escape') return;
      e.preventDefault();
      e.stopPropagation();
      closePanel(true);
    }
    document.addEventListener('pointerdown', onDocPointerDown, true);
    document.addEventListener('keydown', onDocKeyDown, true);

    function onResize() {
      hideCardNow();
      if (expanded) placePanel();
    }
    window.addEventListener('resize', onResize);
    host.appendChild(nav);

    return {
      setItems: function (nextItems, opts) {
        opts = opts || {};
        items = (nextItems || []).slice().sort(function (a, b) {
          return (Number(a.message_id) || 0) - (Number(b.message_id) || 0) ||
            (Number(a.id) || 0) - (Number(b.id) || 0);
        });
        pos = clampPos(pos);
        // 历史补齐摘要时不抢用户的浏览位置；新会话与实时摘要仍自动定位到最新一轮。
        target = opts.keep ? clampPos(target) : (items.length ? items.length - 1 : 0);
        renderItems();
        startLoop();
      },
      setActive: setActive,
      activeIndex: function () { return items.length ? clampPos(Math.round(target)) : null; },
      collapse: function () { closePanel(false); },
      isExpanded: function () { return expanded; },
      destroy: function () {
        clearTimeout(hideTimer);
        clearTimeout(wheelTimer);
        clearTimeout(panelClickTimer);
        if (rafId != null) cancelAnimationFrame(rafId);
        rafId = null;
        if (panelRafId != null) cancelAnimationFrame(panelRafId);
        panelRafId = null;
        document.removeEventListener('pointerdown', onDocPointerDown, true);
        document.removeEventListener('keydown', onDocKeyDown, true);
        window.removeEventListener('resize', onResize);
        card.remove();
        panel.remove();
        nav.remove();
      },
    };
  }

  let turnSidebarLockUntil = 0;

  function ensureTurnSidebar() {
    const rail = $('#turnSidebarRail');
    if (!rail) return null;
    if (!S.turnSidebar) {
      S.turnSidebar = createLineSidebar(rail, {
        onItemClick: function (index, item) {
          if (item && item.message_id) jumpToTurnMessage(item.message_id);
        },
      });
    }
    return S.turnSidebar;
  }

  function layoutTurnSidebar() {
    const view = $('#viewChat');
    const rail = $('#turnSidebarRail');
    if (!view || !rail) return;
    const items = S.turnSummaries || [];
    const enough = view.clientWidth >= 820 && S.view === 'chat';
    const show = items.length > 0 && enough;
    view.classList.toggle('has-turn-sidebar', show);
    rail.hidden = !show;
    if (!show && S.turnSidebar) S.turnSidebar.collapse();
  }

  function renderTurnSummaries(opts) {
    const rail = $('#turnSidebarRail');
    if (!rail) return;
    S.turnSummaries = (S.turnSummaries || []).slice().sort(function (a, b) {
      return (Number(a.message_id) || 0) - (Number(b.message_id) || 0) ||
        (Number(a.id) || 0) - (Number(b.id) || 0);
    });
    const sidebar = ensureTurnSidebar();
    if (sidebar) sidebar.setItems(S.turnSummaries, opts);
    layoutTurnSidebar();
  }

  async function addTurnToContext(item, btn) {
    if (!S.sessionId || !item || !item.message_id) return;
    if (btn && btn.disabled) return;
    if (btn) {
      btn.disabled = true;
      btn.textContent = T('正在加入…');
    }
    const res = await call('add_turn_to_context', {
      session_id: S.sessionId, message_id: item.message_id,
    });
    if (!res || !res.ok) {
      if (btn) {
        btn.disabled = false;
        btn.textContent = T('将这段对话的原文增加到上下文');
      }
      toast((res && res.error) || T('加入上下文失败'));
      return;
    }
    if (res.already) {
      if (btn) {
        btn.disabled = false;
        btn.textContent = T('将这段对话的原文增加到上下文');
      }
      toast(T('这段对话的原文已经在上下文中'));
      return;
    }
    if (btn) {
      btn.disabled = true;
      btn.textContent = T('已增加到上下文');
    }
    toast(res.message || T('已将这段对话的原文增加到上下文'));
    refreshContextStats(S.sessionId);
  }

  function jumpToTurnMessage(messageId) {
    const thread = threadEl();
    if (!thread || !messageId) return;
    const target = thread.querySelector('.msg[data-mid="' + CSS.escape(String(messageId)) + '"]');
    if (!target) return;
    turnSidebarLockUntil = Date.now() + 750;
    target.scrollIntoView({ behavior: 'smooth', block: 'center' });
    target.classList.remove('turn-flash');
    void target.offsetWidth;
    target.classList.add('turn-flash');
    clearTimeout(target._turnFlashTimer);
    target._turnFlashTimer = setTimeout(function () {
      target.classList.remove('turn-flash');
    }, 1500);
  }

  function syncTurnSidebarSpy() {
    if (!S.turnSidebar || !S.turnSummaries.length) return;
    if (Date.now() < turnSidebarLockUntil) return;
    const box = $('#messages');
    const thread = threadEl();
    if (!box || !thread) return;
    const lastIdx = S.turnSummaries.length - 1;
    if (box.scrollTop <= 2) { S.turnSidebar.setActive(0, true); return; }
    if (box.scrollTop + box.clientHeight >= box.scrollHeight - 2) {
      S.turnSidebar.setActive(lastIdx, true);
      return;
    }
    const boxRect = box.getBoundingClientRect();
    const centerY = boxRect.top + boxRect.height / 2;
    let active = 0;
    let best = Infinity;
    S.turnSummaries.forEach(function (item, idx) {
      const el = thread.querySelector('.msg[data-mid="' + CSS.escape(String(item.message_id)) + '"]');
      if (!el) return;
      const rect = el.getBoundingClientRect();
      const midY = rect.top + rect.height / 2;
      const dist = Math.abs(midY - centerY);
      if (dist < best) { best = dist; active = idx; }
    });
    S.turnSidebar.setActive(active, true);
  }

  function addTurnSummaryEvent(evt) {
    const sid = evt && evt.session_id;
    if (sid && S.sessionId && String(sid) !== String(S.sessionId)) return;
    if (!sid && !S.sessionId) return;
    const item = evt && evt.summary;
    if (!item || !item.text) return;
    const mid = String(item.message_id || '');
    const thread = threadEl();
    if (thread && mid &&
        !thread.querySelector('.msg[data-mid="' + CSS.escape(mid) + '"]')) {
      const wraps = thread.querySelectorAll('.msg.assistant:not([data-mid])');
      const last = wraps.length ? wraps[wraps.length - 1] : null;
      if (last) last.dataset.mid = mid;
    }
    S.turnSummaries = (S.turnSummaries || []).filter(function (it) {
      return String(it.id) !== String(item.id) &&
        !(item.message_id && String(it.message_id) === String(item.message_id));
    }).concat([{
      id: item.id,
      session_id: sid || S.sessionId,
      message_id: item.message_id || 0,
      text: item.text,
      created_at: item.created_at || '',
    }]);
    const backfill = !!evt.backfill;
    renderTurnSummaries({ keep: backfill });
    if (!backfill && S.turnSidebar && S.turnSummaries.length) {
      S.turnSidebar.setActive(S.turnSummaries.length - 1, true);
    }
  }

  function initTurnSidebar() {
    const box = $('#messages');
    if (box) {
      let raf = 0;
      box.addEventListener('scroll', function () {
        if (raf) return;
        raf = requestAnimationFrame(function () {
          raf = 0;
          syncTurnSidebarSpy();
        });
      }, { passive: true });
    }
    const viewChatEl = $('#viewChat');
    if (viewChatEl && window.ResizeObserver) {
      let raf = 0;
      new ResizeObserver(function () {
        if (raf) return;
        raf = requestAnimationFrame(function () {
          raf = 0;
          layoutTurnSidebar();
        });
      }).observe(viewChatEl);
    }
    window.addEventListener('resize', layoutTurnSidebar);
    renderTurnSummaries();
  }

  function clearMessages() {
    const box = threadEl();
    if (S.runHost && S.runHost.thoughtTl) {
      try { S.runHost.thoughtTl.destroy(); } catch (err) { /* ignore */ }
      S.runHost.thoughtTl = null;
    }
    if (S.runHost && S.runHost.todoEntries) {
      S.runHost.todoEntries.forEach(function (e) {
        if (e.mark && e.mark.destroy) {
          try { e.mark.destroy(); } catch (err) { /* ignore */ }
        }
      });
    }
    // 清空线程里所有会话内容（消息气泡、本轮改动卡片、提问气泡等），只保留空状态占位。
    // 之前只删 .msg，导致改动卡片这类兄弟节点残留到新会话/空白会话里。
    if (box) {
      Array.prototype.slice.call(box.children).forEach(function (n) {
        if (n.id !== 'empty') n.remove();
      });
    }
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
    S.turnSummaries = [];
    renderTurnSummaries();
    hideChatScrollbar();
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
      '<div class="msg-thought" hidden></div>' +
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
      thoughtEl: wrap.querySelector('.msg-thought'),
      thoughtTl: null,
      thoughtReasonEl: null,
      thoughtReasonText: null,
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
      todoEntry: activeTodoEntry(host),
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

  function thoughtOptions(extra) {
    return Object.assign({
      label: T('正在思考…'),
      doneLabel: T('已思考'),
      glyph: 'sparkle',
      collapsible: false,
      showTimer: true,
      fontSize: 13,
      color: 'var(--text-2)',
      glyphColor: 'var(--accent)',
    }, extra || {});
  }

  /* 思考动画挂在本次任务消息的最上方：思考时播动画并计时，
     任务完成后不消失，定格为「已思考 N.Ns」记录思考总秒数。 */
  function ensureRunThought() {
    const host = (S.runHost && S.runHost.wrap.isConnected) ? S.runHost : null;
    if (!host || !host.thoughtEl) return null;
    if (!host.thoughtTl && window.NexusThoughtLine) {
      S.runThinkingSeconds = 0;
      host.thoughtTl = window.NexusThoughtLine.create(host.thoughtEl, thoughtOptions({
        label: T('正在思考…'),
        doneLabel: T('已思考'),
        collapsible: true,
        collapseOnSettle: true,
        openWhileWorking: false,
        showTimer: true,
        fontSize: 13,
        className: 'run-thought',
        wallStart: S.runStart || null,
        onSettle: function (seconds) {
          S.runThinkingSeconds = Number(seconds) || 0;
          host.thinkingSeconds = S.runThinkingSeconds;
        },
      }));
    }
    return host.thoughtTl || null;
  }

  function startRunThinking() {
    const host = assistantHost();
    const tl = ensureRunThought();
    if (!tl) return;
    host.thoughtEl.hidden = false;
    tl.setWorking(true);
  }

  function settleRunThinking() {
    const host = (S.runHost && S.runHost.wrap.isConnected) ? S.runHost : null;
    if (host && host.thoughtTl && host.thoughtTl.isWorking()) host.thoughtTl.setWorking(false);
  }

  function showTyping() {
    hideEmpty();
    startRunThinking();
    scrollBottom(true);
  }

  function removeTyping() {
    if (S.typingEl) { S.typingEl.remove(); S.typingEl = null; }
    if (S.typingTl) {
      try { S.typingTl.destroy(); } catch (err) { /* ignore */ }
      S.typingTl = null;
    }
  }

  /* 思考状态统一驱动任务消息顶部的思考记录；同一任务内多段思考会累加秒数 */
  function setMessageThinking(item, working) {
    if (working) startRunThinking();
    else settleRunThinking();
  }

  /* 思考动画统一挂在本次运行的 assistant 气泡上（分段内容共用同一个思考块） */
  function runThoughtHost() {
    if (S.runHost && S.runHost.wrap && S.runHost.wrap.isConnected) return S.runHost;
    return S.current || null;
  }

  /* ---------------- 待办清单（挂在思考展开的 trace 中） ---------------- */
  let todoSeq = 0;

  function activeTodoEntry(host) {
    const list = (host && host.todoEntries) || [];
    for (let i = 0; i < list.length; i++) {
      if (list[i].status === 'doing') return list[i];
    }
    for (let i = 0; i < list.length; i++) {
      if (list[i].status === 'pending') return list[i];
    }
    return list.length ? list[list.length - 1] : null;
  }

  function todoWorkTarget() {
    const host = (S.runHost && S.runHost.wrap.isConnected) ? S.runHost : null;
    const entry = activeTodoEntry(host);
    return entry ? entry.workEl : null;
  }

  function syncTodoThought(host) {
    host = host || ((S.runHost && S.runHost.wrap.isConnected) ? S.runHost : null);
    if (!host || !host.thoughtTl) return;
    const entries = host.todoEntries || [];
    host.thoughtTl.setSteps(entries.map(function (e) {
      return {
        key: e.id, text: e.text, status: e.status, work: e.workEl,
        mark: e.mark ? e.mark.root : null,
      };
    }));
  }

  function todoMarkStatus(status) {
    if (status === 'doing') return 'running';
    if (status === 'done') return 'done';
    if (status === 'cancelled') return 'cancelled';
    return 'pending';
  }

  function setTodoMark(entry) {
    if (entry && entry.mark) entry.mark.setStatus(todoMarkStatus(entry.status));
  }

  /* 任务收尾时仍未完成的进行中待办不再继续旋转，转为已取消状态 */
  function finalizeTodoMarks(host) {
    if (!host || !host.todoEntries) return;
    host.todoEntries.forEach(function (e) {
      if (e.status === 'doing') {
        e.status = 'cancelled';
        setTodoMark(e);
      }
    });
    if (host.thoughtTl) syncTodoThought(host);
  }

  /* 模型每次 todo_write 推送完整清单：保留每个待办已收集的工作，
     并让后续工具/思考自动归入当前正在进行的待办。 */
  function applyTodoList(items) {
    const list = Array.isArray(items) ? items : [];
    if (!list.length) return;
    const host = assistantHost();
    if (!host.todoEntries) host.todoEntries = [];
    const pool = host.todoEntries.slice();
    const entries = [];
    list.forEach(function (raw) {
      const text = String(raw && raw.text || '').slice(0, 300);
      let found = null;
      for (let i = 0; i < pool.length; i++) {
        if (pool[i] && pool[i].text === text) { found = pool[i]; pool[i] = null; break; }
      }
      if (!found) {
        const workEl = document.createElement('div');
        workEl.className = 'todo-work';
        const mark = window.NexusStatusMark ? window.NexusStatusMark.create(null, {
          status: 'pending',
          size: 16,
          strokeWidth: 2,
          dashes: 8,
          spinDuration: 1100,
          arcLength: 0.68,
          drawDuration: 240,
        }) : null;
        found = { id: 'todo-' + (++todoSeq), text: text, status: 'pending', workEl: workEl, mark: mark };
      }
      found.text = text;
      found.status = raw && raw.status === 'done' ? 'done'
        : (raw && raw.status === 'doing' ? 'doing' : 'pending');
      setTodoMark(found);
      entries.push(found);
    });
    // 被模型删掉的待办：内部工作转移到第一个待办，避免已做的记录丢失
    pool.filter(Boolean).forEach(function (old) {
      if (!entries.length) return;
      while (old.workEl.firstChild) entries[0].workEl.appendChild(old.workEl.firstChild);
    });
    const firstTodo = !host.todosReady;
    host.todoEntries = entries;
    host.todosReady = true;
    S.chain = null;
    S.fileGroup = null;
    if (firstTodo) {
      // 清单出现前的过程内容（准备阶段的思考/工具）归入当前待办
      const target = activeTodoEntry(host);
      if (target) {
        const keep = [host.thoughtEl, host.actions];
        Array.prototype.slice.call(host.main.children).forEach(function (child) {
          if (keep.indexOf(child) >= 0) return;
          if (child.classList.contains('md')) return;
          target.workEl.appendChild(child);
        });
        // 无待办时挂在思考折叠区的正文，转为当前待办内的思考详情（保留多级折叠）
        if (host.thoughtReasonEl && host.thoughtReasonText) {
          const text = (host.thoughtReasonText.textContent || '').trim();
          if (text) {
            const box = makeReasoningDetails();
            const rt = box.querySelector('.reasoning-text');
            if (rt) rt.textContent = text;
            box.hidden = false;
            target.workEl.appendChild(box);
            S.runReason = box;
          } else {
            S.runReason = null;
          }
        }
        if (host.thoughtTl && typeof host.thoughtTl.setContent === 'function') {
          host.thoughtTl.setContent(null);
        }
        host.thoughtReasonEl = null;
        host.thoughtReasonText = null;
      }
    }
    syncTodoThought(host);
  }

  /* ---------------- 长步骤折叠：工具链 / 连续思考 / 生成文件 ---------------- */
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
    const target = todoWorkTarget();
    if (target) {
      wrap.classList.add('in-todo');
      target.appendChild(wrap);
    } else {
      host.main.insertBefore(wrap, host.actions);
    }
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
      inTodo: !!target,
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
    chain.head.hidden = chain.inTodo || chain.count < 2;
    chain.label.textContent = TF('{n} 个工具调用', { n: chain.count });
    if (chain.running) {
      chain.sub.textContent = TF('正在执行 {name}', { name: chain.current || '' });
    } else if (chain.ms) {
      chain.sub.textContent = chain.ms >= 1000 ? (chain.ms / 1000).toFixed(1) + 's' : chain.ms + 'ms';
    } else {
      chain.sub.textContent = '';
    }
    chain.dot.className = 'fold-dot ' + (chain.failed ? 'fail' : (chain.running ? 'running' : 'ok'));
    // 运行中不自动折叠：长工具链一直保持展开并持续追加最新步骤，直到本轮结束
    // 由 collapseRunProcess 统一收进「执行过程」。只有用户手动点击才折叠。
    if (chain.inTodo) chain.collapsed = false;
    else if (!chain.manual) chain.collapsed = false;
    const folded = !chain.inTodo && chain.collapsed && chain.count >= 2;
    chain.wrap.classList.toggle('collapsed', folded);
    chain.head.setAttribute('aria-expanded', folded ? 'false' : 'true');
  }

  function createFileGroup() {
    const host = (S.runHost && S.runHost.wrap.isConnected) ? S.runHost : assistantHost();
    const wrap = document.createElement('div');
    wrap.className = 'fold-group file-group';
    wrap.innerHTML = foldHeadHtml() + '<div class="fold-body"></div>';
    const target = todoWorkTarget();
    if (target) {
      wrap.classList.add('in-todo');
      target.appendChild(wrap);
    } else {
      host.main.insertBefore(wrap, host.actions);
    }
    const group = {
      wrap: wrap,
      body: wrap.querySelector('.fold-body'),
      head: wrap.querySelector('.fold-head'),
      label: wrap.querySelector('.fold-label'),
      count: 0,
      collapsed: false,
      manual: false,
      inTodo: !!target,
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
    group.head.hidden = group.inTodo || group.count < 2;
    group.label.textContent = TF('生成 {n} 个文件', { n: group.count });
    // 运行中不自动折叠文件组，避免长任务过程中进度被收起
    if (!group.inTodo && !group.manual) group.collapsed = false;
    const folded = !group.inTodo && group.collapsed && group.count >= 2;
    group.wrap.classList.toggle('collapsed', folded);
    group.head.setAttribute('aria-expanded', folded ? 'false' : 'true');
  }

  function makeReasoningDetails() {
    const box = document.createElement('details');
    box.className = 'msg-reasoning';
    box.innerHTML = '<summary>' + T('思考过程') + '</summary><div class="reasoning-text"></div>';
    const more = document.createElement('span');
    more.className = 'reason-more';
    more.hidden = true;
    box.querySelector('summary').appendChild(more);
    return box;
  }

  // 一轮对话里的思考统一收进一个折叠块；有待办清单时归入当前待办的工作区（多级折叠），
  // 没有待办清单时挂在 ThoughtLine 自身的折叠区里（思考单独单级折叠）。
  function reasoningBlock(id) {
    const target = todoWorkTarget();
    if (target) {
      if (S.runReason && S.runReason.isConnected && S.runReason.parentNode === target) {
        return S.runReason;
      }
      const box = makeReasoningDetails();
      target.appendChild(box);
      S.runReason = box;
      return box;
    }
    const tl = ensureRunThought();
    const host = (S.runHost && S.runHost.wrap.isConnected) ? S.runHost : null;
    if (tl && host) {
      if (S.runReason && S.runReason.isConnected &&
          S.runReason.classList.contains('thought-line__reasoning')) {
        return S.runReason;
      }
      const box = document.createElement('div');
      box.className = 'thought-line__reasoning';
      box.innerHTML = '<div class="reasoning-text"></div>';
      host.thoughtReasonEl = box;
      host.thoughtReasonText = box.querySelector('.reasoning-text');
      if (typeof tl.setContent === 'function') tl.setContent(box);
      else host.thoughtEl.appendChild(box);
      S.runReason = box;
      return box;
    }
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
    // 清掉从未产生内容的占位段落，避免残留空节点
    Array.prototype.slice.call(host.main.children).forEach(function (child) {
      if (child.classList && child.classList.contains('md') && child !== finalMd &&
          !(child.textContent || '').trim()) {
        child.remove();
      }
    });
    const entries = host.todoEntries || [];
    if (entries.length) {
      // 有待办清单：全部过程内容归入各自待办的工作区；思考行展开即待办列表，
      // 点击某个待办再展开它内部的工作，最终回答仍留在气泡最外面。
      const fallback = entries[0];
      S.segments.forEach(function (seg) {
        if (!seg || seg === finalItem || !seg.md) return;
        if (!(seg.raw || '').trim()) return;
        const owner = (seg.todoEntry && entries.indexOf(seg.todoEntry) >= 0) ? seg.todoEntry : fallback;
        seg.md.classList.add('process-md');
        owner.workEl.appendChild(seg.md);
      });
      // 尚未归类的过程元素（如清单出现前残留的思考/工具）归入第一个待办
      Array.prototype.slice.call(host.main.children).forEach(function (child) {
        if (child === finalMd || child === host.actions || child === host.thoughtEl) return;
        if (child.classList.contains('md') || child.classList.contains('error-note')) return;
        if (!(child.textContent || '').trim() && !child.querySelector('.tool')) return;
        fallback.workEl.appendChild(child);
      });
      // 待办内部不再嵌套折叠组头，工具卡片直接排列
      Array.prototype.slice.call(host.wrap.querySelectorAll('.todo-work .fold-group')).forEach(function (g) {
        g.classList.remove('collapsed');
        const gh = g.querySelector('.fold-head');
        if (gh) gh.hidden = true;
      });
      finalizeTodoMarks(host);
      host.finalRaw = finalItem.raw;
      S.current = finalItem;
      S.lastAssistant = finalItem;
      return;
    }
    const hasText = function (el) { return (el.textContent || '').trim().length > 0; };
    const others = Array.prototype.slice.call(host.main.children).filter(function (c) {
      if (c === finalMd || c === host.actions || c === host.thoughtEl) return false;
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
    // 思考记录固定在最上方，折叠的过程块放在思考记录与最终回答之间
    host.main.insertBefore(block, finalMd || host.actions || null);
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

  /* ---------- 对话区左侧悬浮滚动条（默认隐藏，滚动时出现） ---------- */
  let chatScrollHideTimer = 0;
  let chatScrollDragging = false;
  let chatScrollHover = false;

  function updateChatScrollbar() {
    const bar = $('#chatScroll');
    const thumb = $('#chatScrollThumb');
    const box = $('#messages');
    if (!bar || !thumb || !box) return;
    const vh = box.clientHeight;
    const sh = box.scrollHeight;
    const trackH = bar.clientHeight;
    if (sh <= vh + 1 || trackH <= 0) {
      thumb.style.height = '0px';
      thumb.style.top = '0px';
      return;
    }
    const thumbH = Math.max(28, Math.round(trackH * vh / sh));
    const maxScroll = sh - vh;
    const top = maxScroll > 0 ? (box.scrollTop / maxScroll) * (trackH - thumbH) : 0;
    thumb.style.height = thumbH + 'px';
    thumb.style.top = Math.max(0, Math.min(trackH - thumbH, top)) + 'px';
  }

  function hideChatScrollbar() {
    clearTimeout(chatScrollHideTimer);
    chatScrollHideTimer = 0;
    const bar = $('#chatScroll');
    if (bar) bar.classList.remove('is-visible');
  }

  function scheduleChatScrollbarHide(delay) {
    clearTimeout(chatScrollHideTimer);
    chatScrollHideTimer = setTimeout(function () {
      chatScrollHideTimer = 0;
      if (chatScrollDragging || chatScrollHover) return;
      const bar = $('#chatScroll');
      if (bar) bar.classList.remove('is-visible');
    }, delay == null ? 900 : delay);
  }

  function revealChatScrollbar() {
    const bar = $('#chatScroll');
    const box = $('#messages');
    if (!bar || !box) return;
    if (box.scrollHeight <= box.clientHeight + 1) {
      hideChatScrollbar();
      return;
    }
    updateChatScrollbar();
    bar.classList.add('is-visible');
    if (!chatScrollDragging) scheduleChatScrollbarHide();
  }

  function bindChatScrollbar() {
    const box = $('#messages');
    const bar = $('#chatScroll');
    const thumb = $('#chatScrollThumb');
    if (!box || !bar || !thumb) return;
    let dragGrab = 0;
    function scrollFromPointer(e) {
      const trackH = bar.clientHeight;
      const thumbH = thumb.offsetHeight;
      const rect = bar.getBoundingClientRect();
      const maxScroll = box.scrollHeight - box.clientHeight;
      if (maxScroll <= 0 || trackH <= 0 || thumbH >= trackH) return;
      const localY = e.clientY - rect.top;
      const ratio = Math.max(0, Math.min(1, (localY - dragGrab) / (trackH - thumbH)));
      box.scrollTop = ratio * maxScroll;
      updateChatScrollbar();
    }
    box.addEventListener('scroll', function () {
      if (chatScrollDragging) return;
      revealChatScrollbar();
    }, { passive: true });
    if (window.ResizeObserver) {
      const ro = new ResizeObserver(function () {
        if (bar.classList.contains('is-visible')) updateChatScrollbar();
        else if (box.scrollHeight <= box.clientHeight + 1) hideChatScrollbar();
      });
      ro.observe(box);
      const thread = $('#thread');
      if (thread) ro.observe(thread);
    }
    bar.addEventListener('pointerenter', function () {
      chatScrollHover = true;
      clearTimeout(chatScrollHideTimer);
    });
    bar.addEventListener('pointerleave', function () {
      chatScrollHover = false;
      if (!chatScrollDragging) scheduleChatScrollbarHide(600);
    });
    bar.addEventListener('pointerdown', function (e) {
      if (e.pointerType === 'mouse' && e.button !== 0) return;
      e.preventDefault();
      chatScrollDragging = true;
      bar.classList.add('is-dragging', 'is-visible');
      clearTimeout(chatScrollHideTimer);
      const thumbRect = thumb.getBoundingClientRect();
      const onThumb = e.clientY >= thumbRect.top && e.clientY <= thumbRect.bottom;
      dragGrab = onThumb ? (e.clientY - thumbRect.top) : thumb.offsetHeight / 2;
      try { bar.setPointerCapture(e.pointerId); } catch (err) { /* 忽略 */ }
      scrollFromPointer(e);
    });
    bar.addEventListener('pointermove', function (e) {
      if (!chatScrollDragging) return;
      scrollFromPointer(e);
    });
    function endDrag(e) {
      if (!chatScrollDragging) return;
      chatScrollDragging = false;
      bar.classList.remove('is-dragging');
      try { bar.releasePointerCapture(e.pointerId); } catch (err) { /* 忽略 */ }
      updateChatScrollbar();
      if (!chatScrollHover) scheduleChatScrollbarHide(500);
    }
    bar.addEventListener('pointerup', endDrag);
    bar.addEventListener('pointercancel', endDrag);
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

  function callChipIcon(name) {
    var n = String(name || '');
    if (n === 'fs_search' || n === 'fs_glob' || n === 'web_search') return 'search';
    if (n === 'fs_read' || n === 'fs_list' || n === 'office_read' || n === 'web_fetch') return 'file';
    if (n === 'fs_write' || n === 'fs_edit' || n === 'fs_delete' || n === 'docx_write' ||
        n === 'xlsx_write' || n === 'pptx_write' || n === 'html_to_pptx' || n === 'office_edit') return 'edit';
    return 'terminal';
  }

  function addToolStart(evt) {
    removeTyping();
    setMessageThinking(runThoughtHost(), false);
    // 待办清单本身就是可见进度，不再重复显示 todo_write 工具卡片
    if (evt.name === 'todo_write') return;
    const chain = (S.chain && S.chain.wrap.isConnected) ? S.chain : createToolChain();
    S.runSteps += 1;
    const card = document.createElement('div');
    card.className = 'tool';
    card.dataset.id = evt.id || '';
    const argText = summarizeArgs(evt.args);
    const label = toolLabel(evt.name, evt.args);
    const chipWrap = document.createElement('div');
    chipWrap.className = 'tool-chip';
    card.appendChild(chipWrap);
    if (window.NexusCallChip) {
      card._chip = window.NexusCallChip.create(chipWrap, {
        icon: callChipIcon(evt.name),
        name: label,
        argument: argText || '',
        status: 'running',
        color: '#f5f5f7',
      });
      card._chip.root.addEventListener('click', function () {
        card.classList.toggle('open');
      });
    } else {
      chipWrap.textContent = label + (argText ? ' ' + argText : '');
      chipWrap.addEventListener('click', function () { card.classList.toggle('open'); });
    }
    const body = document.createElement('div');
    body.className = 'tool-body';
    body.innerHTML = '<pre class="tool-args">' + esc(JSON.stringify(evt.args || {}, null, 2)) + '</pre>' +
      '<div class="tool-summary"></div>';
    card.appendChild(body);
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
      if (card._chip) {
        card._chip.setStatus(evt.ok ? 'done' : 'error', { ms: Number(evt.ms) || 0 });
      }
      const summary = card.querySelector('.tool-summary');
      if (summary) summary.textContent = evt.summary || '';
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

  // 一轮结束：改动汇总做成二级展开的下拉框，默认收起；
  // 一级展开显示改动最大的前 5 个文件，二级展开显示本轮全部改动文件。
  const CHANGES_PREVIEW_LIMIT = 5;
  function buildChangesBlock(data) {
    const items = (data && data.items) || [];
    if (!items.length) return null;
    const block = document.createElement('div');
    block.className = 'changes-block';
    const total = data.total || items.length;
    const header = document.createElement('button');
    header.type = 'button';
    header.className = 'changes-total';
    header.setAttribute('aria-expanded', 'false');
    header.innerHTML =
      '<span class="changes-total-main">' + esc(TF('本轮改动 {n} 个文件', { n: total })) + '</span>' +
      '<span class="changes-total-sum">' + deltaTag(data.added, data.removed) + '</span>' +
      '<span class="changes-chev" aria-hidden="true">' +
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" ' +
      'stroke-linecap="round" stroke-linejoin="round"><path d="M9 6l6 6-6 6"/></svg></span>';
    block.appendChild(header);
    const list = document.createElement('div');
    list.className = 'changes-list';
    items.forEach(function (f, idx) {
      const card = document.createElement('div');
      card.className = 'file-card change-file' + (idx >= CHANGES_PREVIEW_LIMIT ? ' extra' : '');
      card.style.setProperty('--ci', String(idx));
      card.title = f.path || '';
      const ext = (f.name || f.path || '').split('.').pop().slice(0, 4);
      card.innerHTML =
        '<div class="file-icon">' + esc(ext) + '</div>' +
        '<div class="file-meta"><div class="file-name">' + esc(f.name || '文件') + '</div>' +
        '<div class="file-path">' + esc(f.path || '') + '</div></div>' +
        '<div class="change-file-sum">' + deltaTag(f.added, f.removed) + '</div>';
      card.addEventListener('click', function () { previewChangedFile(f, data); });
      list.appendChild(card);
    });
    block.appendChild(list);
    const extraCount = items.length - CHANGES_PREVIEW_LIMIT;
    let moreBtn = null;
    function syncMore() {
      if (!moreBtn) return;
      const all = block.classList.contains('show-all');
      moreBtn.textContent = all
        ? T('收起其余文件')
        : TF('展开其余 {n} 个文件', { n: extraCount });
      moreBtn.setAttribute('aria-expanded', all ? 'true' : 'false');
    }
    if (extraCount > 0) {
      moreBtn = document.createElement('button');
      moreBtn.type = 'button';
      moreBtn.className = 'changes-more';
      block.appendChild(moreBtn);
      syncMore();
      moreBtn.addEventListener('click', function (e) {
        e.stopPropagation();
        block.classList.toggle('show-all');
        syncMore();
      });
    }
    header.addEventListener('click', function () {
      const open = block.classList.toggle('open');
      if (!open) block.classList.remove('show-all');
      header.setAttribute('aria-expanded', open ? 'true' : 'false');
      syncMore();
    });
    return block;
  }

  function addChanges(evt) {
    // 防御：迟到的改动事件只能落在它所属的会话/本轮，绝不能掉进空白会话或别的会话
    if (evt.session_id) {
      if (S.sessionId) {
        if (String(evt.session_id) !== String(S.sessionId)) return;
      } else if (!(S.streaming && S.runId && evt.run_id &&
                   String(evt.run_id) === String(S.runId))) {
        return;
      }
    }
    if (evt.run_id && S.runId && String(evt.run_id) !== String(S.runId)) return;
    const block = buildChangesBlock(evt);
    if (!block) return;
    // 收尾事件晚于最终回答，直接放到对话流末尾，保证一眼能看到
    hideEmpty();
    const items = evt.items || [];
    const total = evt.total || items.length;
    const host = evt.run_id ? S.runHosts[evt.run_id] : null;
    if (host && host.wrap && host.wrap.isConnected) {
      // 紧接本轮回答之后，避免晚到的改动块跑到下一轮消息下面
      host.wrap.insertAdjacentElement('afterend', block);
      call('log_js', 'UI-DIAG: changes run=' + evt.run_id +
        ' total=' + total + ' 插入本轮之后');
    } else if (S.streaming && (!evt.run_id || String(evt.run_id) === String(S.runId))) {
      threadEl().appendChild(block);
      call('log_js', 'UI-DIAG: changes run=' + (evt.run_id || '-') +
        ' total=' + total + ' 插入末尾');
    } else {
      // 找不到所属本轮且不在运行中：丢弃孤立卡片，历史会话回放会按消息 meta 正确还原
      return;
    }
    scrollBottom();
  }

  function addError(evt) {
    removeTyping();
    settleRunThinking();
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
    if (evt.session_id && scoped.indexOf(evt.type) >= 0) {
      if (S.sessionId) {
        if (String(evt.session_id) !== String(S.sessionId)) return;
      } else {
        // 空白会话（新建对话/未打开会话）：只接受刚发送且仍在运行的本轮事件，
        // 其余都是旧会话迟到的事件（典型：上一会话的「本轮改动」卡片漏到空白会话）。
        const activeRun = S.streaming && S.runId && evt.run_id &&
          String(evt.run_id) === String(S.runId);
        if (!activeRun) return;
      }
    }
    // 同一会话里上一轮的流式事件不能写进新一轮；changes 也按 run 隔离，
    // 本轮晚到的改动仍会在 run_end 前到达并插回本轮气泡下方。
    const runScoped = ['assistant_delta', 'reasoning_delta', 'assistant_done',
      'tool_start', 'tool_end', 'files', 'changes', 'error', 'run_end'];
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
        if (evt.assistant_message_id && S.runHost && S.runHost.wrap && S.runHost.wrap.isConnected &&
            (!evt.session_id || !S.sessionId || String(evt.session_id) === String(S.sessionId)) &&
            (!evt.run_id || !S.runId || String(evt.run_id) === String(S.runId))) {
          S.runHost.wrap.dataset.mid = String(evt.assistant_message_id);
        }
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
        setMessageThinking(runThoughtHost(), false);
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
        setMessageThinking(runThoughtHost(), true);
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
        setMessageThinking(runThoughtHost(), false);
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
      case 'island_state':
        applyComputerState(evt.state || 'idle');
        break;
      case 'computer_event':
        if (evt.phase === 'command') {
          setComputerLive(TF('正在执行：{command}', { command: evt.text || '' }));
          scheduleComputerRefresh(520);
        } else if (evt.phase === 'done') {
          setComputerLive('');
          if (S.view === 'computer') loadComputerWorkspace();
        }
        break;
      case 'voiceprint_event': {
        if (S.computer.settings) {
          S.computer.settings.voiceprint = Object.assign({}, S.computer.settings.voiceprint || {}, {
            enabled: evt.enabled, enrolled: evt.enrolled, model_ready: evt.model_ready,
            model_downloading: evt.model_downloading, enrolling: evt.enrolling,
            active: evt.active, threshold: evt.threshold,
          });
          if (S.view === 'computer') renderComputerSettings();
        }
        if (evt.message) {
          if (evt.phase === 'done' || evt.phase === 'error' || evt.phase === 'cleared') toast(evt.message);
          if (evt.phase === 'recording' || evt.phase === 'downloading' || evt.phase === 'processing') {
            setComputerLive(evt.message);
          } else if (evt.phase === 'done' || evt.phase === 'error' || evt.phase === 'state' || evt.phase === 'cleared') {
            setComputerLive('');
          }
        }
        if (evt.phase === 'done' || evt.phase === 'cleared' || evt.phase === 'error') {
          scheduleComputerRefresh(200);
        }
        break;
      }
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
      case 'team_update':
        if (S.view === 'team') scheduleTeamWorkspaceRefresh(240);
        break;
      case 'todo':
        applyTodoList(evt.items);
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
      case 'turn_summary':
        addTurnSummaryEvent(evt);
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
      case 'plan_reasoning':
        if (!planEvtMatch(evt) || !S.plan.running) break;
        S.plan.reasoning += (evt.text || '');
        setOrbState('thinking');
        schedulePlanRender();
        break;
      case 'plan_delta':
        if (!planEvtMatch(evt) || !S.plan.running) break;
        S.plan.draft += (evt.text || '');
        setOrbState('speaking');
        schedulePlanRender();
        break;
      case 'plan_draft_reset':
        if (!planEvtMatch(evt) || !S.plan.running) break;
        S.plan.draft = '';
        S.plan.reasoning = '';
        schedulePlanRender();
        break;
      case 'plan_doc':
        if (!planEvtMatch(evt) || !evt.document) break;
        applyPlanDocuments([evt.document]);
        renderPlanWorkspace(false);
        break;
      case 'plan_ask_request':
        if (!planEvtMatch(evt) || !S.plan.running) break;
        S.plan.ask = {
          id: evt.id, question: evt.question || '',
          options: Array.isArray(evt.options) ? evt.options : [],
          allow_text: evt.allow_text !== false, answered: '',
        };
        S.plan.stick = true;
        renderPlanWorkspace(true);
        break;
      case 'plan_done': {
        if (!planEvtMatch(evt)) break;
        const content = String((evt.message && evt.message.content) || evt.text || S.plan.draft || '').trim();
        const reasoning = String((evt.message && evt.message.reasoning) || evt.reasoning || S.plan.reasoning || '').trim();
        if (content) {
          S.plan.messages.push(evt.message && evt.message.content
            ? evt.message
            : { id: evt.id || ('plan-' + Date.now()), role: 'assistant', content: content,
                stopped: !!evt.stopped, reasoning: reasoning });
        }
        if (evt.documents || (evt.message && evt.message.documents)) {
          applyPlanDocuments(evt.documents || evt.message.documents, true);
        }
        S.plan.running = false;
        S.plan.draft = '';
        S.plan.reasoning = '';
        if (!S.plan.ask || !S.plan.ask.answered) S.plan.ask = null;
        S.plan.error = null;
        S.plan.runId = '';
        S.plan.loaded = true;
        renderPlanWorkspace(true);
        setOrbState('idle');
        if (!S.plan.open) toast(T('规划已完成，可在加号菜单中查看'));
        break;
      }
      case 'plan_error': {
        if (!planEvtMatch(evt)) break;
        const partial = String(evt.partial || '').trim();
        const reasoning = String(evt.reasoning || S.plan.reasoning || '').trim();
        if (partial) {
          S.plan.messages.push({
            id: evt.id || ('plan-partial-' + Date.now()), role: 'assistant',
            content: partial, error: true, reasoning: reasoning,
          });
        }
        S.plan.running = false;
        S.plan.draft = '';
        S.plan.reasoning = '';
        if (!S.plan.ask || !S.plan.ask.answered) S.plan.ask = null;
        S.plan.runId = '';
        S.plan.loaded = true;
        S.plan.error = {
          message: evt.message || T('规划失败'), hint: evt.hint || '',
          status: evt.status || 0, detail: evt.detail || '',
        };
        renderPlanWorkspace(true);
        setOrbState('idle');
        if (S.plan.open) toast(evt.message || T('规划失败'));
        break;
      }
      case 'run_end':
        finishRun();
        break;
      case 'settings_changed':
        if (evt.settings) {
          applySettingsChanged(evt);
          syncComputerPrefs(evt.settings);
        }
        break;
      case 'context': {
        // 电脑控制工作区：内部电脑会话的上下文占用与压缩进度单独处理（与主对话共用同一套容量与 50% 压缩）
        if (S.computer.sessionId && evt.session_id
            && String(evt.session_id) === String(S.computer.sessionId)) {
          if (evt.action === 'compressing') {
            S.computer.compressing = true;
            renderComputerContext();
            if (S.view === 'computer') toast(T('正在压缩上下文…'));
          } else if (evt.action === 'compressed') {
            S.computer.compressing = false;
            if (evt.used !== undefined) {
              S.computer.context = Object.assign({}, S.computer.context || {}, {
                used: evt.used, limit: evt.limit, percent: evt.percent,
                threshold: evt.threshold, summarized: evt.summarized,
                summary_tokens: evt.summary_tokens,
              });
            }
            renderComputerContext();
            if (S.view === 'computer') {
              toast(evt.manual ? '上下文已压缩，历史已统一为摘要' : '上下文已压缩，早期对话已生成摘要');
              scheduleComputerRefresh(160);
            }
          } else if (evt.action === 'compress_failed') {
            S.computer.compressing = false;
            renderComputerContext();
            if (S.view === 'computer') toast(TF('上下文压缩失败：{msg}', { msg: evt.message || '' }));
          } else if (evt.action === 'compress_skipped') {
            S.computer.compressing = false;
            renderComputerContext();
            if (S.view === 'computer') toast(evt.message || T('当前会话还没有可压缩的内容'));
          } else if (evt.action === 'usage') {
            S.computer.context = Object.assign({}, S.computer.context || {}, evt);
            renderComputerContext();
          }
          break;
        }
        if (evt.session_id && S.sessionId && String(evt.session_id) !== String(S.sessionId)) break;
        if (evt.action === 'compressing') {
          S.compressing = true;
          updateStatusBar();
          setCompressStatus(T('正在压缩上下文…'), '');
          toast('正在压缩上下文…');
        } else if (evt.action === 'compressed') {
          S.compressing = false;
          updateStatusBar();
          // 直接拉取压缩后的五类分解，避免先用旧构成按新总量缩放造成一次跳变
          refreshContextStats();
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
      }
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
  }

  function setComposerBusy(busy) {
    const btn = $('#sendBtn');
    if (!btn) return;
    // 录音期间发送键也显示为运行中的圆角方块；此时点击它用于结束录音
    busy = !!busy || !!S.voiceActive;
    const voiceOnly = !!(S.voiceActive && !S.streaming && !S.voiceBusy);
    if (busy) btn.setAttribute('data-busy', '1');
    else btn.removeAttribute('data-busy');
    const stopLabel = T(voiceOnly ? '停止录音' : '停止');
    btn.setAttribute('aria-label', busy ? stopLabel : T('发送'));
    btn.title = busy ? stopLabel : T('发送（Enter）');
    if (S.sendGlyph) S.sendGlyph.setBusy(busy);
  }

  function finishRun() {
    S.streaming = false;
    S.runDuration = S.runStart ? (Date.now() - S.runStart) / 1000 : 0;
    if (S.chain) {
      S.chain.running = 0;
      updateChain(S.chain);
    }
    setMessageThinking(S.runHost, false);
    // 本轮结束：冻结端到端计时，模型停止输出后不再继续走秒
    if (S.runHost && S.runHost.thoughtTl && S.runHost.thoughtTl.freeze) {
      S.runHost.thoughtTl.freeze();
    }
    collapseRunProcess();
    finalizeTodoMarks(S.runHost);
    // 把本轮真实思考秒数持久化到最后一条助手消息，重启后历史回放保持新版展示
    if (S.runThinkingSessionId && S.runThinkingSeconds > 0) {
      call('turn_thinking_save', {
        session_id: S.runThinkingSessionId,
        thinking_seconds: S.runThinkingSeconds,
      });
    }
    S.runThinkingSeconds = 0;
    S.runThinkingSessionId = null;
    scrollBottom();
    resetRunGroups();
    removeTyping();
    setStatus('idle');
    setActivity('空闲', 'idle');
    setComposerBusy(false);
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
    S.runThinkingSeconds = 0;
    S.runThinkingSessionId = null;
    S.runHost = null;
    S.runId = 'run-' + Date.now().toString(36) + '-' +
      Math.random().toString(36).slice(2, 6);
    S.segments = [];
    S.runUsage = null;
    resetRunGroups();
    S.rpManualClosed = false;
    setComposerBusy(true);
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
      if (S.runHost && S.runHost.thoughtEl) S.runHost.thoughtEl.hidden = true;
      return;
    }
    S.sessionId = res.session_id;
    S.runThinkingSessionId = S.sessionId;
    if (S.workspace) {
      S.workspaceLocked = true;
      renderWorkspaceChip();
    }
    loadSideSessions();
  }

  /* ---------------- 截图 ---------------- */
  async function capture(mode, opts) {
    const region = mode === 'region';
    const forTeam = !!(opts && opts.team);
    toast(region ? '请拖动鼠标框选区域，Esc 取消…' : '正在截图…');
    const res = await call('capture_screen', region ? { mode: 'region' } : undefined);
    if (!res) return;
    if (!res.ok) {
      if (!res.cancelled) toast(res.error || '截图失败');
      return;
    }
    const item = { type: 'image', base64: res.base64, data_url: res.data_url };
    if (forTeam) {
      teamViewState().attachments.push(item);
      renderTeamAttachments();
      toast(region ? '已添加区域截图' : '已添加截图，可以补充问题后发送');
      const teamInput = $('#teamChatInput');
      if (teamInput) teamInput.focus();
      return;
    }
    S.attachments.push(item);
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

  function effortLevels() {
    const levels = (S.settings && Array.isArray(S.settings.thinking_levels))
      ? S.settings.thinking_levels.filter(Boolean) : [];
    return levels.length ? levels : EFFORT_FALLBACK;
  }

  function effortIndex(effort) {
    const i = effortLevels().indexOf(effort);
    return i >= 0 ? i : 0;
  }

  function effortKeyAt(index) {
    const levels = effortLevels();
    const i = Math.max(0, Math.min(levels.length - 1, index));
    return levels[i] || 'high';
  }

  function effortLabel(effort) {
    return EFFORT_NAMES[effort] || EFFORT_NAMES.high;
  }

  function syncEffortSelect(data) {
    const select = $('#setEffort');
    if (!select) return;
    const levels = (data && Array.isArray(data.thinking_levels) && data.thinking_levels.length)
      ? data.thinking_levels : EFFORT_FALLBACK;
    select.innerHTML = '';
    levels.forEach(function (key) {
      const option = document.createElement('option');
      option.value = key;
      option.textContent = effortLabel(key);
      select.appendChild(option);
    });
    const current = data && data.reasoning_effort;
    select.value = levels.indexOf(current) >= 0 ? current : levels[0];
  }

  function renderEffortUI() {
    const levels = effortLevels();
    const rawEffort = (S.settings && S.settings.reasoning_effort) || 'high';
    const effort = levels.indexOf(rawEffort) >= 0 ? rawEffort : effortKeyAt(0);
    const idx = effortIndex(effort);
    const lastIdx = levels.length - 1;
    const maxed = idx === lastIdx;
    const label = effortLabel(effort);
    // 主输入框与规划页各有一套思考等级按钮，统一刷新
    Array.prototype.forEach.call(document.querySelectorAll('.effort-pick'), function (btn) {
      const span = btn.querySelector('span');
      if (span && span.textContent !== label) span.textContent = label;
      btn.toggleAttribute('data-max', maxed);
      btn.setAttribute('aria-label', T('思考等级') + '：' + label);
      btn.title = T('思考等级') + '：' + label;
    });
    Array.prototype.forEach.call(document.querySelectorAll('.prompt-bar__menu.effort-menu'), function (menu) {
      menu.toggleAttribute('data-max', maxed);
      menu.setAttribute('data-level', effort);
      const level = menu.querySelector('.prompt-bar__level > span');
      if (level && level.textContent !== label) {
        level.textContent = label;
        // 复刻 PromptBar 文案 key 变化时的弹入动画
        level.style.animation = 'none';
        void level.offsetWidth;
        level.style.animation = '';
      }
      const tint = menu.querySelector('.prompt-bar__tint');
      if (tint) tint.toggleAttribute('data-max', maxed);
      const track = menu.querySelector('.prompt-bar__effort-track');
      if (track) {
        const fraction = (idx / Math.max(1, lastIdx)).toFixed(3);
        track.style.setProperty('--pb-position', 'var(--pb-drag, ' + fraction + ')');
        track.setAttribute('aria-valuemax', String(lastIdx));
        track.setAttribute('aria-valuenow', String(idx));
        track.setAttribute('aria-valuetext', label);
        const rail = track.querySelector('.prompt-bar__rail');
        if (rail) {
          // 刻度数量随厂商 / 模型可选等级动态变化
          Array.prototype.forEach.call(rail.querySelectorAll('.prompt-bar__tick'), function (tick) {
            tick.remove();
          });
          const thumb = rail.querySelector('.prompt-bar__thumb');
          levels.forEach(function (key, i) {
            const tick = document.createElement('span');
            tick.className = 'prompt-bar__tick';
            tick.style.left = (lastIdx > 0 ? (i / lastIdx) * 100 : 0) + '%';
            tick.title = effortLabel(key);
            if (i <= idx) tick.setAttribute('data-on', '');
            if (thumb) rail.insertBefore(tick, thumb);
            else rail.appendChild(tick);
          });
        }
      }
    });
    Array.prototype.forEach.call(document.querySelectorAll('.composer'), function (comp) {
      comp.classList.toggle('effort-max', maxed);
    });
    if (S.promptLight) S.promptLight.setActive(maxed);
    if (S.teamPromptLight) S.teamPromptLight.setActive(maxed);
    if ($('#planWorkspace')) renderPlanModel();
  }

  function modelPillText(includeEffort) {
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
    if (includeEffort === false) return text;
    return text + ' · ' + effortLabel(effort);
  }

  function renderModelMenu() {
    // 主对话与 Agent Team 共用同一份模型状态
    ['#modelPillText', '#teamModelPillText'].forEach(function (sel) {
      const text = $(sel);
      if (text) text.textContent = modelPillText(false);
    });
    const st = S.settings || {};
    const activeProvider = st.active_provider || st.provider || '';
    ['#modelPillIcon', '#teamModelPillIcon'].forEach(function (sel) {
      const pillIcon = $(sel);
      if (!pillIcon) return;
      const path = providerIconPath(activeProvider);
      if (path) {
        pillIcon.src = path;
        pillIcon.hidden = false;
      } else {
        pillIcon.hidden = true;
        pillIcon.removeAttribute('src');
      }
    });
    renderEffortUI();
    const activeModel = st.active_model || st.model || '';
    const providers = st.providers || {};
    // 主输入框与规划页共用同一份模型列表
    Array.prototype.forEach.call(document.querySelectorAll('.model-menu-list'), function (list) {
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
          if (S.plan.open) closePlanWorkspace();
          switchView('settings');
          showSettingsPage('groupModel');
        });
        list.appendChild(empty);
      }
    });
  }

  function syncMenuButtons() {
    const states = [
      ['#modelPill', '#modelMenu'],
      ['#plusBtn', '#plusMenu'],
      ['#effortBtn', '#effortMenu'],
      ['#teamModelPill', '#teamModelMenu'],
      ['#teamPlusBtn', '#teamPlusMenu'],
      ['#teamEffortBtn', '#teamEffortMenu'],
      ['#planModelPill', '#planModelMenu'],
      ['#planEffortBtn', '#planEffortMenu'],
    ];
    states.forEach(function (pair) {
      const btn = $(pair[0]);
      const menu = $(pair[1]);
      if (!btn) return;
      const open = !!(menu && !menu.hidden);
      btn.toggleAttribute('data-on', open);
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
  }

  function syncModelMenu() {
    renderModelMenu();
  }

  function openModelMenu(which) {
    closeMenus();
    togglePop(which === 'team' ? '#teamModelMenu' : '#modelMenu');
    renderModelMenu();
  }

  function openEffortMenu(which) {
    closeMenus();
    const menu = $(which === 'plan' ? '#planEffortMenu'
      : (which === 'team' ? '#teamEffortMenu' : '#effortMenu'));
    if (!menu) return;
    menu.hidden = false;
    renderEffortUI();
    syncMenuButtons();
    const track = menu.querySelector('.prompt-bar__effort-track');
    if (track) {
      setTimeout(function () {
        if (menu.hidden) return;
        try { track.focus({ preventScroll: true }); } catch (err) { track.focus(); }
      }, 20);
    }
  }

  function togglePop(sel) {
    const el = $(sel);
    if (!el) return;
    const willOpen = el.hidden;
    closeMenus();
    el.hidden = !willOpen;
    syncMenuButtons();
  }

  function closeMenus() {
    ['#modelMenu', '#plusMenu', '#effortMenu', '#planModelMenu', '#planEffortMenu',
      '#teamModelMenu', '#teamPlusMenu', '#teamEffortMenu'].forEach(function (sel) {
      const el = $(sel);
      if (el) el.hidden = true;
    });
    syncMenuButtons();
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
      syncEffortSelect(S.settings);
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

  async function setEffort(effort, opts) {
    opts = opts || {};
    const levels = effortLevels();
    if (levels.indexOf(effort) < 0) {
      const fallback = (S.settings && S.settings.thinking_default) || 'high';
      effort = levels.indexOf(fallback) >= 0 ? fallback : levels[levels.length - 1];
    }
    if (!S.settings) S.settings = {};
    const prev = S.settings.reasoning_effort || 'high';
    if (prev !== effort) {
      S.settings.reasoning_effort = effort;
      syncModelMenu();
    }
    const res = await call('settings_save', { reasoning_effort: effort });
    if (res && res.ok) {
      if (res.settings) S.settings = res.settings;
      syncEffortSelect(S.settings);
      syncModelMenu();
      if (!opts.silent) {
        toast(TF('思考等级：{name}', { name: effortLabel(effort) }));
      }
    } else {
      S.settings.reasoning_effort = prev;
      syncModelMenu();
      toast((res && res.error) || T('切换失败'));
    }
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

  async function pickFileReference(targetInput) {
    const res = await call('pick_files');
    if (!res || !res.ok) {
      if (res && res.error) toast(res.error);
      return;
    }
    const paths = res.paths || [];
    if (!paths.length) return;
    const ta = (targetInput && targetInput.nodeType === 1) ? targetInput : $('#input');
    if (!ta) return;
    const tokens = paths.map(function (p) {
      return /\s/.test(p) ? '@"' + p + '"' : '@' + p;
    }).join(' ');
    const pos = ta.selectionStart || ta.value.length;
    ta.value = ta.value.slice(0, pos) + tokens + ' ' + ta.value.slice(pos);
    const next = pos + tokens.length + 1;
    ta.setSelectionRange(next, next);
    if (ta.id === 'teamChatInput') autoGrowTeam(); else autoGrow();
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
    bubble.dataset.nxSlot = 'chat.ask.inline';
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
      submit.innerHTML = '<svg class="prompt-bar__glyph" viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M12 4L19 11L12.35 11L12.35 20L11.65 20L11.65 11L5 11Z"></path></svg>';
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
    const bubble = wrap.querySelector('.bubble');
    const qEl = bubble && bubble.querySelector('.ask-inline-q');
    const question = qEl ? String(qEl.textContent || '') : '';
    const tipText = answer === null ? '已跳过' : '已回答：' + String(answer);
    // 回答后收起整张提问卡片，只保留一行可展开的摘要，避免选项/输入框留在对话里占位
    if (bubble) {
      bubble.innerHTML = '';
      bubble.className = 'ask-collapsed';
      bubble.removeAttribute('data-nx-slot');
      const fold = document.createElement('details');
      fold.className = 'ask-fold';
      const summary = document.createElement('summary');
      summary.textContent = tipText;
      fold.appendChild(summary);
      if (question) {
        const body = document.createElement('div');
        body.className = 'ask-fold-body';
        body.textContent = question;
        fold.appendChild(body);
      }
      bubble.appendChild(fold);
    }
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
    if (S.mdWarmTip) S.mdWarmTip.hide();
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
    plugins: {
      name: '插件',
      ico: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="2.4" y="2.4" width="4.8" height="4.8" rx="1.2"/><rect x="8.8" y="2.4" width="4.8" height="4.8" rx="1.2"/><rect x="2.4" y="8.8" width="4.8" height="4.8" rx="1.2"/><path d="M11.2 8.9v4.5M8.95 11.15h4.5"/></svg>',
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
    if (typeof tab.dispose === 'function') { try { tab.dispose(); } catch (e) { /* ignore */ } }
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
    if (kind === 'plugins') return mountPluginsWorkspace();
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

  // 点击本轮改动卡片：打开该文件本轮改动的字符级对比预览；没有快照时退回普通预览。
  async function previewChangedFile(f, data) {
    if (!f || !f.path) return;
    if (window.innerWidth < 900) {
      toast('窗口太窄，先放大窗口再看预览');
      return;
    }
    if ($('#rightPanel').hidden) await openRightPanel();
    if (rpTabById('editor')) activateRpTab('editor');
    if (S.editMode && S.mdDirty) {
      const saved = await savePreview(S.mdDraft);
      if (!saved) return;
    }
    if (S.docxDirty || S.xlsxDirty || S.pptDirty) {
      const saved = await saveOfficeEdits();
      if (!saved) return;
    }
    const res = await call('file_diff_get', panelContext({
      path: f.path,
      message_id: (data && data.message_id) || 0,
    }));
    if (!res || !res.ok) {
      previewFile(f.path);
      return;
    }
    const payload = {
      kind: 'diff',
      name: res.name || f.name || '文件',
      path: res.path || f.path,
      before: res.before || '',
      after: res.after || '',
      added: f.added || 0,
      removed: f.removed || 0,
      message_id: res.message_id || 0,
    };
    S.rpMode = 'preview';
    S.previewPath = payload.path;
    S.previewData = payload;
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
    setPreviewHead(payload);
    $('#rpPreviewOpen').hidden = false;
    renderPreview(payload);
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
    if (res && res.kind === 'diff') {
      metaText = TF('改动对比 +{a} −{r}', { a: res.added || 0, r: res.removed || 0 });
    } else if (res && res.kind === 'pdf' && res.pages) metaText = res.pages + ' 页 · ' + metaText;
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

  /* ---------- Warm Tooltip（参考 React Bits micro/warm-tooltip） ---------- */
  function createWarmTooltipGroup(host, options) {
    const opt = Object.assign({
      delay: 400, warmWindow: 300, travel: 320, popDuration: 160,
      gap: 8, radius: 8,
    }, options || {});
    if (!host) return { dispose: function () {} };
    const ac = new AbortController();
    const tip = document.createElement('div');
    tip.className = 'warm-tip';
    tip.id = 'warmTip-' + Math.random().toString(36).slice(2, 8);
    tip.setAttribute('role', 'tooltip');
    tip.style.setProperty('--wt-radius', opt.radius + 'px');
    const label = document.createElement('span');
    label.className = 'warm-tip__label';
    const key = document.createElement('kbd');
    key.className = 'warm-tip__key';
    key.hidden = true;
    const arrow = document.createElement('span');
    arrow.className = 'warm-tip__arrow';
    arrow.setAttribute('aria-hidden', 'true');
    tip.append(label, key, arrow);
    document.body.appendChild(tip);

    let openEl = null;
    let visible = false;
    let warmUntil = 0;
    let openTimer = 0;
    let glideTimer = 0;
    let closeTimer = 0;

    function applyContent(el) {
      label.textContent = el.getAttribute('data-warm-tip') || el.getAttribute('aria-label') || '';
      const shortcut = el.getAttribute('data-warm-key') || '';
      key.textContent = shortcut;
      key.hidden = !shortcut;
    }

    function coords(el) {
      const rect = el.getBoundingClientRect();
      const tw = tip.offsetWidth;
      const th = tip.offsetHeight;
      let x = rect.left + rect.width / 2 - tw / 2;
      x = Math.max(8, Math.min(window.innerWidth - tw - 8, x));
      let below = false;
      let y = rect.top - th - opt.gap;
      if (y < 8) {
        below = true;
        y = rect.bottom + opt.gap;
      }
      tip.classList.toggle('warm-tip--below', below);
      return { x: x, y: y };
    }

    function place(el, glide) {
      const pos = coords(el);
      if (glide) {
        tip.classList.add('is-glide');
        tip.classList.add('is-open');
        tip.style.left = pos.x + 'px';
        tip.style.top = pos.y + 'px';
        clearTimeout(glideTimer);
        glideTimer = setTimeout(function () {
          tip.classList.remove('is-glide');
        }, opt.travel + 40);
        return;
      }
      tip.classList.remove('is-glide');
      tip.classList.remove('is-open');
      tip.style.left = pos.x + 'px';
      tip.style.top = pos.y + 'px';
      void tip.offsetWidth;
      tip.classList.add('is-open');
    }

    function reveal(el, glide) {
      clearTimeout(openTimer);
      clearTimeout(closeTimer);
      if (openEl && openEl !== el) openEl.removeAttribute('aria-describedby');
      openEl = el;
      visible = true;
      el.setAttribute('aria-describedby', tip.id);
      applyContent(el);
      place(el, !!glide);
    }

    function close(el) {
      clearTimeout(openTimer);
      if (openEl !== el) return;
      openEl = null;
      visible = false;
      warmUntil = Date.now() + opt.warmWindow;
      el.removeAttribute('aria-describedby');
      tip.classList.remove('is-glide');
      tip.classList.remove('is-open');
    }

    function hideNow() {
      clearTimeout(openTimer);
      clearTimeout(closeTimer);
      if (openEl) openEl.removeAttribute('aria-describedby');
      openEl = null;
      visible = false;
      warmUntil = 0;
      tip.classList.remove('is-glide');
      tip.classList.remove('is-open');
    }

    function onPointerEnter(e) {
      const el = e.currentTarget;
      if (el.disabled) return;
      const warm = visible || Date.now() < warmUntil;
      if (warm) {
        reveal(el, true);
      } else {
        clearTimeout(openTimer);
        openTimer = setTimeout(function () { reveal(el, false); }, opt.delay);
      }
    }

    function onPointerLeave(e) {
      close(e.currentTarget);
    }

    function onFocusIn(e) {
      const el = e.currentTarget;
      if (el.disabled) return;
      reveal(el, visible || Date.now() < warmUntil);
    }

    function onFocusOut(e) {
      close(e.currentTarget);
    }

    function onKeyDown(e) {
      if (e.key === 'Escape') hideNow();
    }

    function reposition() {
      if (!openEl) return;
      const pos = coords(openEl);
      tip.classList.add('is-glide');
      tip.style.left = pos.x + 'px';
      tip.style.top = pos.y + 'px';
      clearTimeout(glideTimer);
      glideTimer = setTimeout(function () { tip.classList.remove('is-glide'); }, opt.travel + 40);
    }

    const targets = Array.prototype.slice.call(host.querySelectorAll('[data-warm-tip]'));
    targets.forEach(function (el) {
      el.addEventListener('pointerenter', onPointerEnter, { signal: ac.signal });
      el.addEventListener('pointerleave', onPointerLeave, { signal: ac.signal });
      el.addEventListener('focus', onFocusIn, { signal: ac.signal });
      el.addEventListener('blur', onFocusOut, { signal: ac.signal });
    });
    document.addEventListener('keydown', onKeyDown, { signal: ac.signal });
    window.addEventListener('resize', reposition, { signal: ac.signal });

    return {
      dispose: function () {
        clearTimeout(openTimer);
        clearTimeout(glideTimer);
        clearTimeout(closeTimer);
        ac.abort();
        tip.remove();
      },
      hide: hideNow,
    };
  }

  /* ---------- Markdown 编辑器工具 ---------- */
  const MD_TOOL_ICON = {
    bold: '<span class="rp-md-glyph rp-md-glyph-b">B</span>',
    italic: '<span class="rp-md-glyph rp-md-glyph-i">I</span>',
    strike: '<span class="rp-md-glyph rp-md-glyph-s">S</span>',
    heading: '<span class="rp-md-glyph rp-md-glyph-h">H</span>',
    quote: '<span class="rp-md-glyph rp-md-glyph-quote">”</span>',
    ul: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><path d="M3 4h.01M3 8h.01M3 12h.01" stroke-width="2.4"/><path d="M6.2 4h6.3M6.2 8h6.3M6.2 12h6.3"/></svg>',
    ol: '<span class="rp-md-glyph rp-md-glyph-ol">1.</span>',
    task: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="2.4" y="2.9" width="11.2" height="11.2" rx="2.4"/><path d="M5.1 8.4l2 2 3.9-4.3"/></svg>',
    code: '<span class="rp-md-glyph rp-md-glyph-code">&lt;/&gt;</span>',
    codeblock: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="2.8" width="12" height="10.4" rx="2.2"/><path d="M4.8 6.3 7 8.1 4.8 9.9M8.5 9.9h2.8"/></svg>',
    link: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M6.7 9.3a2.8 2.8 0 0 0 4 0l1.9-1.9a2.8 2.8 0 0 0-4-4l-1 1"/><path d="M9.3 6.7a2.8 2.8 0 0 0-4 0l-1.9 1.9a2.8 2.8 0 0 0 4 4l1-1"/></svg>',
    image: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="2.8" width="12" height="10.4" rx="2.2"/><circle cx="5.7" cy="6.2" r="1.1"/><path d="M3 11.4l3-2.7 2.4 2.1 1.9-1.6 2.2 2"/></svg>',
    table: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="2.8" width="12" height="10.4" rx="1.8"/><path d="M2 6.3h12M2 9.7h12M6 2.8v10.4M10 2.8v10.4"/></svg>',
    hr: '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><path d="M2.8 8h10.4"/></svg>',
    mathInline: '<span class="rp-md-glyph rp-md-glyph-math">$</span>',
    mathBlock: '<span class="rp-md-glyph rp-md-glyph-math">∑</span>',
  };
  const MD_TOOL_DEFS = [
    { act: 'bold', tip: '加粗', key: 'Ctrl+B', icon: 'bold' },
    { act: 'italic', tip: '斜体', key: 'Ctrl+I', icon: 'italic' },
    { act: 'strike', tip: '删除线', key: 'Ctrl+Shift+X', icon: 'strike' },
    { act: 'heading', tip: '标题', icon: 'heading' },
    { sep: true },
    { act: 'quote', tip: '引用', icon: 'quote' },
    { act: 'ul', tip: '无序列表', icon: 'ul' },
    { act: 'ol', tip: '有序列表', icon: 'ol' },
    { act: 'task', tip: '任务列表', icon: 'task' },
    { sep: true },
    { act: 'code', tip: '行内代码', icon: 'code' },
    { act: 'codeblock', tip: '代码块', icon: 'codeblock' },
    { sep: true },
    { act: 'link', tip: '链接', key: 'Ctrl+K', icon: 'link' },
    { act: 'image', tip: '图片', icon: 'image' },
    { act: 'table', tip: '表格', icon: 'table' },
    { act: 'hr', tip: '分隔线', icon: 'hr' },
    { sep: true },
    { act: 'math-inline', tip: '行内公式', icon: 'mathInline' },
    { act: 'math-block', tip: '块级公式', icon: 'mathBlock' },
  ];

  function mdReplaceRange(area, start, end, text, selStart, selEnd) {
    if (document.activeElement !== area) area.focus();
    area.setSelectionRange(start, end);
    let ok = false;
    try {
      ok = document.execCommand('insertText', false, text);
    } catch (e) { ok = false; }
    if (!ok) {
      area.value = area.value.slice(0, start) + text + area.value.slice(end);
      area.dispatchEvent(new Event('input', { bubbles: true }));
    }
    const a = start + (selStart == null ? text.length : selStart);
    const b = start + (selEnd == null ? text.length : selEnd);
    area.setSelectionRange(a, b);
  }

  function mdWrap(area, before, after, placeholder) {
    const start = area.selectionStart;
    const end = area.selectionEnd;
    const sel = area.value.slice(start, end);
    const inner = sel || placeholder;
    const text = before + inner + after;
    if (sel) mdReplaceRange(area, start, end, text, text.length, text.length);
    else mdReplaceRange(area, start, end, text, before.length, before.length + inner.length);
  }

  function mdLineRange(area) {
    const value = area.value;
    const start = value.lastIndexOf('\n', area.selectionStart - 1) + 1;
    let end = value.indexOf('\n', area.selectionEnd);
    if (end < 0) end = value.length;
    return { start: start, end: end, text: value.slice(start, end) };
  }

  function mdPrefixLines(area, prefix) {
    const range = mdLineRange(area);
    const lines = range.text.split('\n');
    const all = lines.every(function (l) { return l.startsWith(prefix); });
    const next = lines.map(function (l) {
      return all ? l.slice(prefix.length) : prefix + l;
    }).join('\n');
    mdReplaceRange(area, range.start, range.end, next, next.length, next.length);
  }

  function mdOrderedList(area) {
    const range = mdLineRange(area);
    const lines = range.text.split('\n');
    const rx = /^\d+[.)]\s+/;
    const all = lines.every(function (l) { return rx.test(l); });
    const next = lines.map(function (l, i) {
      return all ? l.replace(rx, '') : (i + 1) + '. ' + l.replace(rx, '');
    }).join('\n');
    mdReplaceRange(area, range.start, range.end, next, next.length, next.length);
  }

  function mdToggleHeading(area) {
    const range = mdLineRange(area);
    const lines = range.text.split('\n');
    const rx = /^#{1,6}\s+/;
    const all = lines.every(function (l) { return rx.test(l); });
    const next = lines.map(function (l) {
      return all ? l.replace(rx, '') : '## ' + l.replace(rx, '');
    }).join('\n');
    mdReplaceRange(area, range.start, range.end, next, next.length, next.length);
  }

  function mdInsertLink(area, isImage) {
    const start = area.selectionStart;
    const end = area.selectionEnd;
    const sel = area.value.slice(start, end);
    const label = sel || T(isImage ? '图片描述' : '链接文字');
    const head = (isImage ? '![' : '[') + label + '](';
    const url = 'https://';
    const text = head + url + ')';
    mdReplaceRange(area, start, end, text, head.length, head.length + url.length);
  }

  function mdCodeBlock(area) {
    const start = area.selectionStart;
    const end = area.selectionEnd;
    const sel = area.value.slice(start, end);
    const body = sel || T('代码');
    const before = area.value.slice(0, start);
    const lead = before && !/\n$/.test(before) ? '\n' : '';
    const text = lead + '```\n' + body + '\n```\n';
    const bodyFrom = lead.length + 4;
    mdReplaceRange(area, start, end, text, bodyFrom, bodyFrom + body.length);
  }

  function mdInsertBlock(area, text) {
    const start = area.selectionStart;
    const end = area.selectionEnd;
    const before = area.value.slice(0, start);
    const lead = before && !/\n$/.test(before) ? '\n' : '';
    const full = lead + text;
    mdReplaceRange(area, start, end, full, full.length, full.length);
  }

  function mdContinueList(area) {
    const value = area.value;
    const start = area.selectionStart;
    if (start !== area.selectionEnd) return false;
    const lineStart = value.lastIndexOf('\n', start - 1) + 1;
    const before = value.slice(lineStart, start);
    const mTask = before.match(/^(\s*)([-*+])\s+\[([ xX])\]\s+(.*)$/);
    if (mTask) {
      if (!mTask[4].trim()) mdReplaceRange(area, lineStart, start, '', 0, 0);
      else mdReplaceRange(area, start, start, '\n' + mTask[1] + mTask[2] + ' [ ] ', null, null);
      return true;
    }
    const mUl = before.match(/^(\s*)([-*+])\s+(.*)$/);
    if (mUl) {
      if (!mUl[3].trim()) mdReplaceRange(area, lineStart, start, '', 0, 0);
      else mdReplaceRange(area, start, start, '\n' + mUl[1] + mUl[2] + ' ', null, null);
      return true;
    }
    const mOl = before.match(/^(\s*)(\d+)([.)])\s+(.*)$/);
    if (mOl) {
      if (!mOl[4].trim()) mdReplaceRange(area, lineStart, start, '', 0, 0);
      else mdReplaceRange(area, start, start, '\n' + mOl[1] + (parseInt(mOl[2], 10) + 1) + mOl[3] + ' ', null, null);
      return true;
    }
    const mQuote = before.match(/^(\s*)>\s?(.*)$/);
    if (mQuote) {
      if (!mQuote[2].trim()) mdReplaceRange(area, lineStart, start, '', 0, 0);
      else mdReplaceRange(area, start, start, '\n' + mQuote[1] + '> ', null, null);
      return true;
    }
    return false;
  }

  function buildMdEditor(res) {
    const box = $('#rpPreviewBody');
    if (S.mdWarmTip) { S.mdWarmTip.dispose(); S.mdWarmTip = null; }
    box.innerHTML = '';
    box.classList.add('editing');
    S.mdDraft = res.content || '';
    S.mdDirty = false;
    let toolsHtml = '';
    MD_TOOL_DEFS.forEach(function (def) {
      if (def.sep) {
        toolsHtml += '<span class="rp-md-tool-sep" aria-hidden="true"></span>';
        return;
      }
      const label = esc(T(def.tip));
      toolsHtml +=
        '<button type="button" class="rp-md-tool" data-md-act="' + def.act + '"' +
        ' data-warm-tip="' + label + '"' +
        (def.key ? ' data-warm-key="' + esc(def.key) + '"' : '') +
        ' aria-label="' + label + '">' + MD_TOOL_ICON[def.icon] + '</button>';
    });
    const wrap = document.createElement('div');
    wrap.className = 'rp-md-edit';
    wrap.innerHTML =
      '<div class="rp-md-pane rp-md-pane-src">' +
        '<div class="rp-md-pane-head"><span class="rp-md-pane-tag">' + esc(T('Markdown 源码')) + '</span>' +
        '<span class="rp-md-status"></span></div>' +
        '<div class="rp-md-toolbar" role="toolbar" aria-label="' + esc(T('Markdown 工具栏')) + '">' +
          toolsHtml +
        '</div>' +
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
    function runAction(act) {
      area.focus();
      switch (act) {
        case 'bold': mdWrap(area, '**', '**', T('粗体')); break;
        case 'italic': mdWrap(area, '*', '*', T('斜体')); break;
        case 'strike': mdWrap(area, '~~', '~~', T('删除线')); break;
        case 'heading': mdToggleHeading(area); break;
        case 'quote': mdPrefixLines(area, '> '); break;
        case 'ul': mdPrefixLines(area, '- '); break;
        case 'ol': mdOrderedList(area); break;
        case 'task': mdPrefixLines(area, '- [ ] '); break;
        case 'code': mdWrap(area, '`', '`', T('代码')); break;
        case 'codeblock': mdCodeBlock(area); break;
        case 'link': mdInsertLink(area, false); break;
        case 'image': mdInsertLink(area, true); break;
        case 'table': mdInsertBlock(area, '| 列 1 | 列 2 |\n| --- | --- |\n| 内容 | 内容 |\n'); break;
        case 'hr': mdInsertBlock(area, '---\n'); break;
        case 'math-inline': mdWrap(area, '$', '$', 'E = mc^2'); break;
        case 'math-block': mdWrap(area, '$$\n', '\n$$', '\\sum_{i=1}^{n} i = \\frac{n(n+1)}{2}'); break;
      }
    }
    wrap.querySelector('.rp-md-toolbar').addEventListener('click', function (e) {
      const btn = e.target.closest ? e.target.closest('.rp-md-tool') : null;
      if (!btn || !btn.dataset.mdAct) return;
      runAction(btn.dataset.mdAct);
    });
    S.mdWarmTip = createWarmTooltipGroup(wrap.querySelector('.rp-md-toolbar'));

    let timer = 0;
    area.addEventListener('input', function () {
      S.mdDraft = area.value;
      if (!S.mdDirty) { S.mdDirty = true; updatePreviewButtons(); }
      stats();
      clearTimeout(timer);
      timer = setTimeout(paint, 120);
    });
    area.addEventListener('keydown', function (e) {
      const mod = e.ctrlKey || e.metaKey;
      if (mod && e.key.toLowerCase() === 's') {
        e.preventDefault();
        savePreview(area.value);
        return;
      }
      if (mod && !e.shiftKey && !e.altKey) {
        const k = e.key.toLowerCase();
        if (k === 'b') { e.preventDefault(); runAction('bold'); return; }
        if (k === 'i') { e.preventDefault(); runAction('italic'); return; }
        if (k === 'k') { e.preventDefault(); runAction('link'); return; }
      }
      if (mod && e.shiftKey && e.key.toLowerCase() === 'x') {
        e.preventDefault();
        runAction('strike');
        return;
      }
      if (e.key === 'Tab') {
        e.preventDefault();
        const start = area.selectionStart;
        const end = area.selectionEnd;
        if (e.shiftKey) {
          const range = mdLineRange(area);
          const next = range.text.split('\n').map(function (l) {
            return l.replace(/^ {1,2}/, '');
          }).join('\n');
          mdReplaceRange(area, range.start, range.end, next, next.length, next.length);
        } else if (area.value.slice(start, end).indexOf('\n') >= 0) {
          const range = mdLineRange(area);
          const lines = range.text.split('\n');
          const next = lines.map(function (l) { return '  ' + l; }).join('\n');
          mdReplaceRange(area, range.start, range.end, next, next.length, next.length);
        } else {
          mdReplaceRange(area, start, end, '  ', null, null);
        }
        return;
      }
      if (e.key === 'Enter' && !e.shiftKey && !mod && !e.altKey && !e.isComposing) {
        if (mdContinueList(area)) e.preventDefault();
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

  // ---------- Rewrite Diff：文件内容字符级改动对比 ----------
  // 参考 React Bits Rewrite Diff：按词/标点分词做 LCS 对比，
  // 删除字符红色带删除线、新增字符绿色，均带浅色胶囊与 260ms 模糊回弹入场。
  const RD_MAX_CELLS = 1000000;
  function rdTokenize(text) {
    return String(text || '').match(
      /\s+|[\p{L}\p{N}\p{M}]+(?:['’][\p{L}\p{N}\p{M}]+)*|[^\s]/gu) || [];
  }
  function rdCompare(original, suggestion) {
    const a = rdTokenize(original);
    const b = rdTokenize(suggestion);
    let start = 0;
    while (start < a.length && start < b.length && a[start] === b[start]) start += 1;
    let endA = a.length;
    let endB = b.length;
    while (endA > start && endB > start && a[endA - 1] === b[endB - 1]) {
      endA -= 1;
      endB -= 1;
    }
    const segs = [];
    function pushSeg(kind, tokens) {
      if (!tokens.length) return;
      const last = segs[segs.length - 1];
      if (last && last.kind === kind) last.tokens = last.tokens.concat(tokens);
      else segs.push({ kind: kind, tokens: tokens });
    }
    if (start) pushSeg('same', a.slice(0, start));
    const midA = a.slice(start, endA);
    const midB = b.slice(start, endB);
    if (midA.length || midB.length) {
      const cols = midB.length + 1;
      if (midA.length && midB.length &&
          (midA.length + 1) * (midB.length + 1) <= RD_MAX_CELLS) {
        const dp = new Uint32Array((midA.length + 1) * cols);
        for (let i = midA.length - 1; i >= 0; i -= 1) {
          for (let j = midB.length - 1; j >= 0; j -= 1) {
            dp[i * cols + j] = midA[i] === midB[j]
              ? dp[(i + 1) * cols + j + 1] + 1
              : Math.max(dp[(i + 1) * cols + j], dp[i * cols + j + 1]);
          }
        }
        let i = 0;
        let j = 0;
        let del = [];
        let add = [];
        let same = [];
        function flushSame() {
          if (same.length) { pushSeg('same', same); same = []; }
        }
        function flushChange() {
          if (del.length) { pushSeg('del', del); del = []; }
          if (add.length) { pushSeg('add', add); add = []; }
        }
        while (i < midA.length || j < midB.length) {
          if (i < midA.length && j < midB.length && midA[i] === midB[j]) {
            if (del.length || add.length) flushChange();
            same.push(midA[i]);
            i += 1;
            j += 1;
          } else if (j >= midB.length ||
                     (i < midA.length && dp[(i + 1) * cols + j] >= dp[i * cols + j + 1])) {
            if (same.length) flushSame();
            del.push(midA[i]);
            i += 1;
          } else {
            if (same.length) flushSame();
            add.push(midB[j]);
            j += 1;
          }
        }
        if (del.length || add.length) flushChange();
        if (same.length) flushSame();
      } else {
        pushSeg('del', midA);
        pushSeg('add', midB);
      }
    }
    if (endA < a.length) pushSeg('same', a.slice(endA));
    return segs;
  }
  function rdAppendRun(parent, tokens, kind) {
    const text = tokens.join('');
    if (kind === 'same') {
      parent.appendChild(document.createTextNode(text));
      return;
    }
    // 同色连续改动合并为一整段高亮，字符之间不再出现圆角胶囊的间隙
    const span = document.createElement('span');
    span.className = 'rd-run rd-' + kind;
    span.textContent = text;
    parent.appendChild(span);
  }
  function renderDiffPreview(res, box) {
    const wrap = document.createElement('div');
    wrap.className = 'rd-diff-wrap';
    const head = document.createElement('div');
    head.className = 'rd-diff-head';
    head.innerHTML =
      '<span class="rd-legend">' +
      '<i class="rd-legend-add">+' + esc(T('新增')) + '</i>' +
      '<i class="rd-legend-del">−' + esc(T('删除')) + '</i>' +
      '</span>' +
      '<span class="rd-diff-sum">' + deltaTag(res.added || 0, res.removed || 0) + '</span>';
    wrap.appendChild(head);
    const pre = document.createElement('pre');
    pre.className = 'rd-diff';
    const segs = rdCompare(res.before || '', res.after || '');
    segs.forEach(function (seg) {
      rdAppendRun(pre, seg.tokens, seg.kind);
    });
    wrap.appendChild(pre);
    if (String(res.before || '') === String(res.after || '')) {
      const note = document.createElement('div');
      note.className = 'rd-diff-note';
      note.textContent = T('本轮内容没有净变化');
      wrap.appendChild(note);
    }
    box.appendChild(wrap);
  }

  function renderPreview(res) {
    if (S.mdWarmTip) { S.mdWarmTip.dispose(); S.mdWarmTip = null; }
    const box = $('#rpPreviewBody');
    box.innerHTML = '';
    box.classList.remove('editing', 'sheet-mode');
    if (res.kind === 'diff') {
      renderDiffPreview(res, box);
    } else if (res.kind === 'image') {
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
    if (S.plan && S.plan.open) closePlanWorkspace();
    S.view = view;
    ['chat', 'history', 'settings', 'computer', 'team'].forEach(function (v) {
      const el = $('#view' + v.charAt(0).toUpperCase() + v.slice(1));
      if (el) el.hidden = v !== view;
    });
    if (sideGooey.nav) sideGooey.nav.setActive(view === 'computer' ? 2 : (view === 'team' ? 3 : 0));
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
    if (view === 'computer') loadComputerWorkspace();
    if (view === 'team') loadTeamWorkspace();
    if (view === 'chat') {
      layoutTurnSidebar();
      setTimeout(function () { $('#input').focus(); }, 30);
    } else {
      hideChatScrollbar();
    }
  }

  function renderTitle() {
    let text;
    if (S.view === 'chat') text = S.sessionTitle === '新对话' ? T('新对话') : S.sessionTitle;
    else if (S.view === 'history') text = T('历史');
    else if (S.view === 'computer') text = T('电脑控制');
    else if (S.view === 'team') text = 'Agent Team';
    else text = T('设置');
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
    renderTitle();
    S.compressing = false;
    S.contextBreakdown = null;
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

  /* ---------------- 历史回放：按任务重建新版展示（思考记录 / 待办清单 / 折叠过程） ---------------- */
  function historyToolCard(name, meta, content) {
    const card = document.createElement('div');
    card.className = 'tool';
    const chipWrap = document.createElement('div');
    chipWrap.className = 'tool-chip';
    card.appendChild(chipWrap);
    let args = {};
    try {
      const parsed = meta.args ? (typeof meta.args === 'string' ? JSON.parse(meta.args) : meta.args) : {};
      if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) args = parsed;
    } catch (err) { args = {}; }
    const label = toolLabel(name, args);
    const argText = summarizeArgs(args);
    const ok = meta.ok !== false;
    const ms = Number(meta.ms) || 0;
    if (window.NexusCallChip) {
      const chip = window.NexusCallChip.create(chipWrap, {
        icon: callChipIcon(name),
        name: label,
        argument: argText || '',
        status: 'running',
        color: '#f5f5f7',
      });
      chip.setStatus(ok ? 'done' : 'error', { ms: ms });
      chip.root.addEventListener('click', function () { card.classList.toggle('open'); });
      card._chip = chip;
    } else {
      chipWrap.textContent = label + (argText ? ' ' + argText : '');
      chipWrap.addEventListener('click', function () { card.classList.toggle('open'); });
    }
    let pretty = '';
    try { pretty = JSON.stringify(args, null, 2); } catch (err) { pretty = String(meta.args || ''); }
    let summary = '';
    try {
      const res = JSON.parse(content || '{}');
      if (res && typeof res === 'object') {
        summary = res.summary || res.message || (res.ok === false ? (res.error || '') : '');
      }
    } catch (err) { summary = String(content || '').slice(0, 400); }
    const body = document.createElement('div');
    body.className = 'tool-body';
    body.innerHTML = '<pre class="tool-args">' + esc(pretty) + '</pre>' +
      '<div class="tool-summary">' + esc(summary) + '</div>';
    card.appendChild(body);
    return card;
  }

  function historyWorkTarget(task) {
    const entry = activeTodoEntry(task);
    return entry ? entry.workEl : null;
  }

  function applyHistoryTodo(task, items) {
    if (!task.todoEntries) task.todoEntries = [];
    const pool = task.todoEntries.slice();
    const entries = [];
    items.forEach(function (raw) {
      const text = String(raw && raw.text || '').slice(0, 300);
      let found = null;
      for (let i = 0; i < pool.length; i++) {
        if (pool[i] && pool[i].text === text) { found = pool[i]; pool[i] = null; break; }
      }
      if (!found) {
        const workEl = document.createElement('div');
        workEl.className = 'todo-work';
        const mark = window.NexusStatusMark ? window.NexusStatusMark.create(null, {
          status: 'pending', size: 16, strokeWidth: 2, dashes: 8,
          spinDuration: 1100, arcLength: 0.68, drawDuration: 240,
        }) : null;
        found = { id: 'todo-' + (++todoSeq), text: text, status: 'pending', workEl: workEl, mark: mark };
      }
      found.text = text;
      found.status = raw && raw.status === 'done' ? 'done'
        : (raw && raw.status === 'doing' ? 'doing' : 'pending');
      setTodoMark(found);
      entries.push(found);
    });
    pool.filter(Boolean).forEach(function (old) {
      if (!entries.length) return;
      while (old.workEl.firstChild) entries[0].workEl.appendChild(old.workEl.firstChild);
    });
    task.todoEntries = entries;
  }

  function createHistoryTask() {
    const item = createAssistantWrap(false);
    if (item.reason && item.reason.parentNode) item.reason.remove();
    item.reason = null;
    item.reasonText = null;
    item.historySegments = [];
    item.historyTools = 0;
    item.hasHistoryProcess = false;
    item.todoEntries = [];
    item.thinkingSeconds = null;
    item.changes = null;
    item.changeMap = {};
    item.lastReasonTarget = null;
    item.lastReasonBox = null;
    return item;
  }

  function addHistoryReasoning(task, text) {
    const target = historyWorkTarget(task);
    task.hasHistoryProcess = true;
    let box = null;
    if (target) {
      if (task.lastReasonBox && task.lastReasonTarget === target && task.lastReasonBox.isConnected) {
        box = task.lastReasonBox;
      } else {
        box = makeReasoningDetails();
        box.querySelector('.reasoning-text').textContent = '';
        target.appendChild(box);
      }
    } else if (task.lastReasonBox && task.lastReasonTarget === null && task.lastReasonBox.isConnected) {
      box = task.lastReasonBox;
    } else {
      box = makeReasoningDetails();
      box.querySelector('.reasoning-text').textContent = '';
      task.main.insertBefore(box, task.actions);
    }
    const textEl = box.querySelector('.reasoning-text');
    if (textEl) {
      textEl.textContent = (textEl.textContent ? textEl.textContent + '\n\n' : '') + String(text || '');
    }
    task.lastReasonTarget = target || null;
    task.lastReasonBox = box;
  }

  function addHistoryChange(task, item) {
    if (!item || typeof item !== 'object') return;
    const path = String(item.path || '').trim();
    if (!path || !task.changeMap) return;
    const added = Number(item.lines_added != null ? item.lines_added : item.added) || 0;
    const removed = Number(item.lines_removed != null ? item.lines_removed : item.removed) || 0;
    if (!added && !removed) return;
    const entry = task.changeMap[path] || (task.changeMap[path] = {
      path: path,
      name: String(item.name || path.split(/[\\/]/).pop() || '文件'),
      added: 0,
      removed: 0,
    });
    entry.added += added;
    entry.removed += removed;
  }

  function addHistoryRow(task, m) {
    if (m.role === 'tool') {
      const meta = m.meta || {};
      const name = String(meta.tool || '工具');
      try {
        const res = JSON.parse(m.content || '{}');
        if (res && res.ok !== false && typeof res === 'object') {
          if (Array.isArray(res.changes)) {
            res.changes.forEach(function (change) { addHistoryChange(task, change); });
          } else {
            addHistoryChange(task, res);
          }
        }
      } catch (err) { /* 非 JSON 工具输出无需还原改动 */ }
      if (name === 'todo_write') {
        let items = [];
        try {
          const res = JSON.parse(m.content || '{}');
          if (res && res.ok !== false && Array.isArray(res.items)) items = res.items;
        } catch (err) { items = []; }
        if (items.length) {
          applyHistoryTodo(task, items);
          return;
        }
      }
      task.historyTools += 1;
      task.hasHistoryProcess = true;
      const card = historyToolCard(name, meta, m.content || '');
      const target = historyWorkTarget(task);
      if (target) target.appendChild(card);
      else task.main.insertBefore(card, task.actions);
      return;
    }
    if (m.role !== 'assistant') return;
    const meta = m.meta || {};
    if (meta.reasoning) addHistoryReasoning(task, meta.reasoning);
    const content = String(m.content || '');
    if (content.trim()) {
      const md = document.createElement('div');
      md.className = 'md';
      md.innerHTML = renderMarkdown(content);
      task.main.insertBefore(md, task.actions);
      task.historySegments.push({ md: md, raw: content, entry: activeTodoEntry(task) });
    }
    if (meta.usage) task.usage = meta.usage;
    if (typeof meta.thinking_seconds === 'number' && isFinite(meta.thinking_seconds)) {
      task.thinkingSeconds = Number(meta.thinking_seconds);
    }
    if (meta.changes && Array.isArray(meta.changes.items) && meta.changes.items.length) {
      task.changes = meta.changes;
    }
    if (m.created_at) task.lastAt = m.created_at;
  }

  function createHistoryThought(host, entries, reasoningText) {
    if (!host.thoughtEl || !window.NexusThoughtLine) return;
    const hasSeconds = typeof host.thinkingSeconds === 'number' && isFinite(host.thinkingSeconds);
    host.thoughtEl.hidden = false;
    host.thoughtTl = window.NexusThoughtLine.create(host.thoughtEl, thoughtOptions({
      label: T('正在思考…'),
      doneLabel: T('已思考'),
      collapsible: true,
      collapseOnSettle: true,
      openWhileWorking: false,
      showTimer: hasSeconds,
      elapsed: hasSeconds ? host.thinkingSeconds : null,
      working: false,
      fontSize: 13,
      className: 'run-thought',
    }));
    if (entries && entries.length) {
      host.thoughtTl.setSteps(entries.map(function (e) {
        return {
          key: e.id, text: e.text, status: e.status, work: e.workEl,
          mark: e.mark ? e.mark.root : null,
        };
      }));
    } else if (reasoningText && typeof host.thoughtTl.setContent === 'function') {
      const box = document.createElement('div');
      box.className = 'thought-line__reasoning';
      const text = document.createElement('div');
      text.className = 'reasoning-text';
      text.textContent = reasoningText;
      box.appendChild(text);
      host.thoughtReasonEl = box;
      host.thoughtReasonText = text;
      host.thoughtTl.setContent(box);
    }
  }

  function finishHistoryTask(task) {
    // 兼容旧会话：没有持久化改动汇总，或旧汇总只存了前 3 个时，从工具结果重建全部改动。
    if (task.changeMap) {
      const all = Object.keys(task.changeMap).map(function (key) { return task.changeMap[key]; });
      const savedCount = task.changes && Array.isArray(task.changes.items)
        ? task.changes.items.length : 0;
      if (all.length && all.length > savedCount) {
        const sorted = all.slice().sort(function (a, b) {
          return (b.added + b.removed) - (a.added + a.removed);
        });
        task.changes = {
          items: sorted,
          total: all.length,
          more: 0,
          added: all.reduce(function (sum, it) { return sum + it.added; }, 0),
          removed: all.reduce(function (sum, it) { return sum + it.removed; }, 0),
        };
      }
    }
    const entries = task.todoEntries || [];
    // 历史中未完成的进行中待办转为已取消，避免回放时一直旋转
    entries.forEach(function (e) {
      if (e.status === 'doing') {
        e.status = 'cancelled';
        setTodoMark(e);
      }
    });
    let finalSeg = null;
    for (let i = task.historySegments.length - 1; i >= 0; i--) {
      if ((task.historySegments[i].raw || '').trim()) { finalSeg = task.historySegments[i]; break; }
    }
    const finalMd = finalSeg ? finalSeg.md : null;
    Array.prototype.slice.call(task.main.children).forEach(function (child) {
      if (child.classList && child.classList.contains('md') && child !== finalMd &&
          !(child.textContent || '').trim()) {
        child.remove();
      }
    });
    let hasProcess = entries.length > 0 || task.hasHistoryProcess;
    if (entries.length) {
      const fallback = entries[0];
      task.historySegments.forEach(function (seg) {
        if (!seg || seg === finalSeg) return;
        const owner = (seg.entry && entries.indexOf(seg.entry) >= 0) ? seg.entry : fallback;
        seg.md.classList.add('process-md');
        owner.workEl.appendChild(seg.md);
      });
      Array.prototype.slice.call(task.main.children).forEach(function (child) {
        if (child === finalMd || child === task.actions || child === task.thoughtEl) return;
        if (child.classList.contains('md') || child.classList.contains('error-note')) return;
        if (!(child.textContent || '').trim() && !child.querySelector('.tool')) return;
        fallback.workEl.appendChild(child);
      });
      Array.prototype.slice.call(task.wrap.querySelectorAll('.todo-work .fold-group')).forEach(function (g) {
        g.classList.remove('collapsed');
        const gh = g.querySelector('.fold-head');
        if (gh) gh.hidden = true;
      });
      createHistoryThought(task, entries);
    } else {
      // 无待办清单：思考正文单独进入 ThoughtLine 折叠区（单级折叠），
      // 工具、中间说明与文件组仍收进「执行过程」。
      const reasonTexts = [];
      Array.prototype.slice.call(task.main.children).forEach(function (child) {
        if (child.classList && child.classList.contains('msg-reasoning')) {
          const rt = child.querySelector('.reasoning-text');
          const txt = String((rt && rt.textContent) || '').trim();
          if (txt) reasonTexts.push(txt);
          child.remove();
        }
      });
      const reasoningText = reasonTexts.join('\n\n');
      const processItems = [];
      task.historySegments.forEach(function (seg) {
        if (seg !== finalSeg) {
          seg.md.classList.add('process-md');
          processItems.push(seg.md);
        }
      });
      Array.prototype.slice.call(task.main.children).forEach(function (child) {
        if (child === finalMd || child === task.actions || child === task.thoughtEl) return;
        if (child.classList.contains('md') || child.classList.contains('error-note')) return;
        if (!(child.textContent || '').trim() && !child.querySelector('.tool')) return;
        processItems.push(child);
      });
      if (processItems.length) {
        const block = document.createElement('div');
        block.className = 'run-process collapsed';
        block.innerHTML =
          '<button type="button" class="fold-head process-head" aria-expanded="false">' +
          '<span class="fold-label"></span><span class="fold-sub"></span><span class="fold-chev">›</span>' +
          '</button><div class="process-body"></div>';
        const body = block.querySelector('.process-body');
        let tools = 0;
        processItems.forEach(function (child) {
          tools += child.querySelectorAll('.tool').length;
          body.appendChild(child);
        });
        task.main.insertBefore(block, finalMd || task.actions || null);
        block.querySelector('.fold-label').textContent = T('执行过程');
        block.querySelector('.fold-sub').textContent = tools ? TF('{n} 个工具', { n: tools }) : '';
        const head = block.querySelector('.process-head');
        head.addEventListener('click', function () {
          const folded = block.classList.toggle('collapsed');
          head.setAttribute('aria-expanded', folded ? 'false' : 'true');
          Array.prototype.slice.call(body.querySelectorAll('details.msg-reasoning')).forEach(function (d) {
            d.open = !folded;
          });
        });
        hasProcess = true;
      }
      if (hasProcess || reasoningText || typeof task.thinkingSeconds === 'number') {
        createHistoryThought(task, null, reasoningText);
      }
    }
    if (finalSeg) {
      task.raw = finalSeg.raw;
      task.finalRaw = finalSeg.raw;
    }
    if (task.tok) {
      const usage = task.usage;
      const real = usageFooter(usage);
      if (real) {
        task.tok.textContent = real;
        task.tok.title = usageTitle(usage);
      } else if (finalSeg) {
        task.tok.textContent = '~' + estTokens(finalSeg.raw) + ' tok';
      }
    }
    if (task.lastAt) {
      const timeEl = task.wrap.querySelector('.time');
      if (timeEl && /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}/.test(String(task.lastAt))) {
        timeEl.textContent = String(task.lastAt).slice(11, 16);
      }
    }
    if (task.changes) {
      const changesBlock = buildChangesBlock(task.changes);
      if (changesBlock && task.wrap && task.wrap.isConnected) {
        task.wrap.insertAdjacentElement('afterend', changesBlock);
      }
    }
    S.current = task;
    S.lastAssistant = task;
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
    S.turnSummaries = Array.isArray(firstPage.turn_summaries)
      ? firstPage.turn_summaries.slice() : [];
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
    let historyTask = null;
    rows.forEach(function (m) {
      if (m.role === 'user') {
        if (historyTask) { finishHistoryTask(historyTask); historyTask = null; }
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
        const meta = m.meta || {};
        const calls = meta.tool_calls;
        if (!String(m.content || '').trim() && !meta.reasoning && !(calls && calls.length)) return;
        if (!historyTask) historyTask = createHistoryTask();
        addHistoryRow(historyTask, m);
        if (m.id) historyTask.wrap.dataset.mid = String(m.id);
      } else if (m.role === 'tool') {
        if (!historyTask) historyTask = createHistoryTask();
        addHistoryRow(historyTask, m);
      }
    });
    if (historyTask) finishHistoryTask(historyTask);
    // 历史会话不再回放所有产出文件卡片（那是持久记录，容易和“本轮改动”混淆）；
    // 文件仍可在历史页和右侧文件面板里查看。
    switchView('chat');
    renderTurnSummaries();
    renderTitle();
    loadSideSessions();
    S.compressing = false;
    setCompressStatus('', '');
    refreshContextStats(S.sessionId);
    scrollBottom(true);
    // 历史会话可能有没有摘要的轮次：后台补齐后通过 turn_summary 事件逐个补到时间线。
    call('turn_summary_backfill', { session_id: S.sessionId });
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
    renderAssistantGreeting();
  }

  function renderAssistantGreeting() {
    const el = $('#emptyGreeting');
    if (el) el.textContent = TF('我是{name}，有什么可以帮你？', { name: S.assistantName || 'Nexus' });
  }

  function applyProfile(profile) {
    if (!profile) return;
    const prev = S.profile || {};
    const avatar = profile.avatar === 'custom' ? 'custom' : 'default';
    let avatarData = '';
    if (profile.avatar_data !== undefined && profile.avatar_data !== null) {
      avatarData = profile.avatar_data || '';
    } else if (avatar === 'custom' && prev.avatar === 'custom') {
      // settings.profile 不带头像数据时保留已加载的自定义头像，避免被清空
      avatarData = prev.avatarData || '';
    }
    S.profile = {
      name: profile.name || '',
      avatar: avatar,
      color: profile.color || 'blue',
      avatarData: avatarData,
    };
    S.profileDraft = {
      name: S.profile.name,
      avatar: S.profile.avatar,
      color: S.profile.color,
      avatarData: '',
    };
    const custom = S.profile.avatar === 'custom' && !!S.profile.avatarData;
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

  /* 设置实时保存后的轻量同步：不回填整页，避免打断正在输入的控件 */
  function syncSettingsControls(st) {
    if (!st) return;
    const setValue = function (sel, value) {
      const el = $(sel);
      if (!el || document.activeElement === el) return;
      if (el.value !== value) el.value = value;
    };
    setValue('#setTheme', st.theme || 'light');
    setValue('#setMode', st.mode || 'supervised');
    setValue('#setLanguage', st.language || 'zh');
    setValue('#setMaxTokens', Number(st.max_tokens) >= 98304 ? '131072' : '65536');
    setValue('#setContextPreset', Number(st.context_limit || 131072) >= 600000 ? '1048576' : '131072');
    if ($('#setEffort') && st.reasoning_effort && $('#setEffort').value !== st.reasoning_effort) {
      syncEffortSelect(st);
    }
  }

  function applySettingsChanged(evt) {
    const st = (evt && evt.settings) || {};
    S.settings = st;
    if (st.theme) setTheme(st.theme);
    if (st.mode) setMode(st.mode);
    if (st.accent) setAccent(st.accent);
    if (st.assistant_name) applyAssistantName(st.assistant_name);
    if (st.profile) applyProfile(st.profile);
    const lang = evt.language || '';
    if (lang && window.NexusI18n && window.NexusI18n.lang !== lang) window.NexusI18n.setLang(lang);
    syncModelMenu();
    syncSettingsControls(st);
    if (st.update_info && st.update_info.has_update) showUpdate(st.update_info);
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
    computer_keyboard: ['发送电脑键盘输入', 'screen'],
    computer_browser: ['操作电脑浏览器', 'screen'],
    computer_wait: ['等待电脑状态', 'screen'],
    computer_ui_windows: ['查看电脑窗口', 'screen'],
    computer_ui_tree: ['读取电脑界面', 'screen'],
    computer_ui_find: ['查找电脑控件', 'screen'],
    computer_ui_act: ['操作电脑界面', 'screen'],
    computer_screenshot: ['截取电脑画面', 'screen'],
    computer_stop: ['关闭并清除电脑', 'screen'],
    computer_export: ['导出电脑文件', 'app'],
    operator_wait: ['等待电脑操作代理', 'screen'],
    operator_status: ['查看电脑操作代理', 'screen'],
    operator_stop: ['关闭电脑操作代理', 'screen'],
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
    syncEffortSelect(data);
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
    else { S.contextTokens = 0; S.contextPercent = 0; S.contextBreakdown = null; updateContextUsage(); updateStatusBar(); }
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
    unloadPluginContributions();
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

  /* ---------------- 插件声明式贡献：表面挂载 / 设置页 / 输入框动作 / 灵动岛动作 / 右侧标签 ---------------- */
  function unloadPluginContributions() {
    const state = pluginContribState;
    if (!state) {
      if (window.NexusSlots) { try { window.NexusSlots.reset(); } catch (e) { /* ignore */ } }
      return;
    }
    // 右侧标签页：先从标签数组移除，再释放视图
    if (state.rightTabs.length) {
      state.rightTabs.forEach(function (item) {
        const idx = S.rpTabs.findIndex(function (t) { return t.id === item.tabId; });
        if (idx >= 0) S.rpTabs.splice(idx, 1);
      });
      const activeGone = state.rightTabs.some(function (item) { return item.tabId === S.rpActive; });
      if (activeGone) S.rpActive = S.rpTabs.length ? S.rpTabs[0].id : '';
      state.rightTabs.forEach(function (item) {
        try { item.tab.dispose(); } catch (e) { /* ignore */ }
      });
      try { renderRpTabs(); } catch (e) { /* ignore */ }
    }
    state.settings.forEach(function (item) {
      if (item.block) { try { item.block.dispose(); } catch (e) { /* ignore */ } }
      if (item.page && item.page.parentNode) item.page.parentNode.removeChild(item.page);
      if (item.nav && item.nav.parentNode) item.nav.parentNode.removeChild(item.nav);
    });
    if (state.settings.length && String(S.settingsPage || '').indexOf('plugin:') === 0) {
      S.settingsPage = 'groupAccount';
      try { showSettingsPage('groupAccount'); } catch (e) { /* ignore */ }
    }
    state.actions.forEach(function (item) {
      if (typeof item.dispose === 'function') { try { item.dispose(); } catch (e) { /* ignore */ } }
      if (item.btn && item.btn.parentNode) item.btn.parentNode.removeChild(item.btn);
    });
    if (window.NexusSlots) { try { window.NexusSlots.reset(); } catch (e) { /* ignore */ } }
    pluginContribState = null;
  }

  function pluginRunAction(item, kind) {
    const pid = item.plugin_id;
    if (item.action === 'insert') {
      let input = null;
      if (kind === 'island') input = $('#computerInput');
      else if (item.surface === 'team.composer') input = $('#teamChatInput');
      else input = $('#input');
      if (!input) return;
      const text = String(item.text || '');
      const cur = String(input.value || '');
      input.value = cur && !/\s$/.test(cur) ? (cur + ' ' + text) : (cur + text);
      try { input.focus(); } catch (e) { /* ignore */ }
      try { input.dispatchEvent(new Event('input', { bubbles: true })); } catch (e) { /* ignore */ }
      if (kind !== 'island') {
        if (item.surface === 'team.composer' && typeof autoGrowTeam === 'function') autoGrowTeam();
        else if (typeof autoGrow === 'function') autoGrow();
      }
      return;
    }
    if (item.action === 'tool') {
      call('plugins', 'ui_call', {
        plugin_id: pid, action: 'call_tool',
        payload: { name: item.tool, args: item.args || {} },
      }).then(function (res) {
        if (res && res.ok) {
          const msg = res.output || res.text || T('已完成');
          toast(String(msg).slice(0, 160));
        } else {
          toast((res && res.error) || T('调用失败'));
        }
      });
      return;
    }
    try {
      window.dispatchEvent(new CustomEvent(item.event || ('nexus:action:' + item.id), {
        detail: { plugin_id: pid, id: item.id, surface: item.surface || '', kind: kind, item: item },
      }));
    } catch (e) { /* ignore */ }
  }

  function renderPluginSettings(list) {
    if (!list.length) return;
    const nav = $('#settingsNav');
    const pages = $('.settings-pages');
    if (!nav || !pages) return;
    list.forEach(function (item) {
      const target = 'plugin:' + item.plugin_id + ':' + item.id;
      const navBtn = document.createElement('button');
      navBtn.type = 'button';
      navBtn.className = 'settings-nav-item';
      navBtn.dataset.target = target;
      navBtn.dataset.nxPluginPage = '1';
      navBtn.textContent = (item.icon ? item.icon + ' ' : '') + (item.title || item.id);
      navBtn.title = (item.plugin_name || item.plugin_id) + ' · ' + (item.title || item.id);
      navBtn.addEventListener('click', function () { showSettingsPage(target); });
      nav.appendChild(navBtn);
      const page = document.createElement('section');
      page.className = 'settings-page';
      page.dataset.page = target;
      page.dataset.nxPluginPage = 'page';
      page.hidden = true;
      pages.appendChild(page);
      let block = null;
      if (window.NexusSlots && window.NexusSlots.createBlock) {
        try {
          block = window.NexusSlots.createBlock(item, page, {
            surface: 'settings.body', className: 'nx-settings-block',
          });
        } catch (e) { console.error('plugin settings page failed', item.plugin_id, e); }
      }
      if (!block) page.innerHTML = String(item.html || '');
      pluginContribState.settings.push({ nav: navBtn, page: page, block: block });
    });
  }

  function renderPluginComposerActions(list) {
    list.forEach(function (item) {
      const isTeam = item.surface === 'team.composer';
      const row = isTeam ? $('#teamComposer .composer-actions') : $('#composer .composer-actions');
      if (!row) return;
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'quick-pill nx-contrib-action';
      btn.dataset.nxPlugin = item.plugin_id;
      btn.dataset.nxPluginAction = '1';
      btn.title = item.title || item.label || '';
      btn.innerHTML = (item.icon ? '<span class="nx-contrib-action-icon">' + esc(item.icon) + '</span>' : '') +
        '<span>' + esc(item.label || item.title || item.id) + '</span>';
      const onClick = function () {
        pluginRunAction(Object.assign({}, item, { surface: isTeam ? 'team.composer' : 'composer' }), 'composer');
      };
      btn.addEventListener('click', onClick);
      const sendBtn = row.querySelector('.send-btn');
      if (sendBtn && sendBtn.parentNode === row) row.insertBefore(btn, sendBtn);
      else row.appendChild(btn);
      pluginContribState.actions.push({
        btn: btn,
        dispose: function () { btn.removeEventListener('click', onClick); },
      });
    });
  }

  function renderPluginIslandActions(list) {
    if (!list.length) return;
    const host = document.querySelector('[data-nx-slot="computer.island"]');
    if (!host) return;
    const row = document.createElement('div');
    row.className = 'nx-island-actions';
    host.appendChild(row);
    list.forEach(function (item) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'nx-island-action';
      btn.dataset.nxPlugin = item.plugin_id;
      btn.dataset.nxPluginAction = '1';
      btn.title = item.title || item.label || '';
      btn.textContent = (item.icon ? item.icon + ' ' : '') + (item.label || item.title || item.id);
      const onClick = function () { pluginRunAction(item, 'island'); };
      btn.addEventListener('click', onClick);
      row.appendChild(btn);
      pluginContribState.actions.push({
        btn: btn,
        dispose: function () { btn.removeEventListener('click', onClick); },
      });
    });
    pluginContribState.actions.push({ btn: row, dispose: null });
  }

  function renderPluginRightTabs(list) {
    if (!list.length) return;
    const views = $('#rpViews');
    if (!views) return;
    // 确保默认编辑器标签先行存在，避免 initRpTabs 因已有插件标签而跳过
    if (!S.rpTabs.some(function (t) { return t.id === 'editor'; }) && $('#rpViewEditor')) {
      S.rpTabs.unshift({
        id: 'editor', kind: 'editor', title: '编辑器', closable: false, view: $('#rpViewEditor'),
      });
      if (!S.rpActive) S.rpActive = 'editor';
    }
    list.forEach(function (item) {
      const tabId = 'plugin:' + item.plugin_id + ':' + item.id;
      if (S.rpTabs.some(function (t) { return t.id === tabId; })) return;
      const view = document.createElement('section');
      view.className = 'rp-view';
      view.dataset.kind = 'plugin';
      view.dataset.nxPluginRightTab = '1';
      views.appendChild(view);
      let block = null;
      if (window.NexusSlots && window.NexusSlots.createBlock) {
        try {
          block = window.NexusSlots.createBlock(item, view, {
            surface: 'right.tabs', className: 'nx-right-tab-body',
          });
        } catch (e) { console.error('plugin right tab failed', item.plugin_id, e); }
      }
      if (!block) view.innerHTML = String(item.html || '');
      const tab = {
        id: tabId, kind: 'plugin', title: (item.icon ? item.icon + ' ' : '') + (item.title || item.id),
        closable: true, view: view,
        dispose: function () {
          if (block) { try { block.dispose(); } catch (e) { /* ignore */ } }
          if (view.parentNode) view.parentNode.removeChild(view);
        },
      };
      S.rpTabs.push(tab);
      pluginContribState.rightTabs.push({ tabId: tabId, tab: tab });
    });
    try { renderRpTabs(); } catch (e) { /* ignore */ }
  }

  function applyPluginContributions(contribs) {
    contribs = contribs || {};
    pluginContribState = { settings: [], actions: [], rightTabs: [] };
    if (window.NexusSlots) {
      try { window.NexusSlots.apply({ surfaces: contribs.surfaces || [] }); }
      catch (err) { console.error('plugin surfaces failed', err); }
    }
    renderPluginSettings(contribs.settings || []);
    renderPluginComposerActions(contribs.composer_actions || []);
    renderPluginIslandActions(contribs.island_actions || []);
    renderPluginRightTabs(contribs.right_tabs || []);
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
      slots: {
        mount: function (surface, opts) {
          if (!window.NexusSlots) return { dispose: function () {} };
          const handle = window.NexusSlots.mount(surface, Object.assign({
            plugin_id: pid, plugin_name: item.plugin_name, id: 'adhoc-' + (++slotSeq),
          }, opts || {}));
          state.cleanups.push(function () { try { handle.dispose(); } catch (e) { /* ignore */ } });
          return handle;
        },
        list: function () { return window.NexusSlots ? window.NexusSlots.list() : []; },
        els: function (surface) { return window.NexusSlots ? window.NexusSlots.slotsOf(surface) : []; },
      },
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
    const contribs = res.contributions || {};
    const signature = items.map(function (item) {
      return item.plugin_id + ':' + item.id + ':' + uiHash(item.css) + ':' + uiHash(item.js);
    }).join('|') + '#C#' + uiHash(JSON.stringify(contribs));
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
    applyPluginContributions(contribs);
    const userCss = ensureUserCssNode();
    if (userCss.parentNode === document.head) document.head.appendChild(userCss);
  }

  async function loadPlugins() {
    const res = await call('plugins', 'list');
    if (res && res.ok) {
      S.plugins = res.items || [];
      S.pluginTree = res.tree || null;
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
    renderPluginPanel();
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

  /* ---------------- 右侧面板：插件树（0.5.0） ---------------- */
  function pluginNodeName(id) {
    let found = '';
    (function walk(node) {
      if (!node || found) return;
      if (node.id === id) { found = node.name || id; return; }
      (node.children || []).forEach(walk);
    })(S.pluginTree && S.pluginTree.root);
    return found || id;
  }

  function panelDependentNames(ids) {
    return (ids || []).map(function (id) {
      return pluginNodeName(id) + '（' + id + '）';
    }).join('、');
  }

  function pluginKindIcon(kind, source) {
    if (kind === 'root') {
      return '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M8 2 13 4.6v5.2L8 12.4 3 9.8V4.6L8 2z"/><path d="M3 4.8 8 7.4l5-2.6M8 7.4v5"/></svg>';
    }
    if (kind === 'missing') {
      return '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"><circle cx="8" cy="8" r="5.6" stroke-dasharray="2.4 2.2"/><path d="M8 5.6v4.8M5.6 8h4.8"/></svg>';
    }
    if (source === 'builtin') {
      return '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><path d="M8 2.4 13 5v6L8 13.6 3 11V5L8 2.4z"/><path d="M3 5.2 8 7.8l5-2.6M8 7.8v5.6"/></svg>';
    }
    return '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"><rect x="2.6" y="2.6" width="4.6" height="4.6" rx="1.2"/><rect x="8.8" y="2.6" width="4.6" height="4.6" rx="1.2"/><rect x="2.6" y="8.8" width="4.6" height="4.6" rx="1.2"/><path d="M11.1 8.9v4.5M8.85 11.15h4.5"/></svg>';
  }

  function mountPluginsWorkspace() {
    const ws = { id: 'plugins', kind: 'plugins', title: '插件', closable: true, selected: 'nexus' };
    const view = document.createElement('section');
    view.dataset.kind = 'plugins';
    view.className = 'rp-work rp-plugins-work';
    view.innerHTML =
      '<div class="pp-head">' +
        '<div class="pp-title-row">' +
          '<div class="pp-title-wrap">' +
            '<div class="pp-title">' + T('插件') + '</div>' +
            '<div class="pp-sub" id="ppSub"></div>' +
          '</div>' +
          '<button class="icon-btn" data-pp="refresh" title="' + T('刷新插件列表') + '">' +
            '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M20 12a8 8 0 1 1-2.3-5.7M20 4v5h-5"/></svg>' +
          '</button>' +
        '</div>' +
        '<div class="pp-actions">' +
          '<button class="btn primary sm" data-pp="zip">' + T('从 ZIP 安装') + '</button>' +
          '<button class="btn ghost sm" data-pp="folder">' + T('从文件夹安装') + '</button>' +
          '<button class="btn text sm" data-pp="dir">' + T('打开插件目录') + '</button>' +
        '</div>' +
        '<div class="pp-url">' +
          '<input class="pp-url-input" id="ppUrlInput" type="text" spellcheck="false" autocomplete="off" placeholder="' + T('粘贴插件 ZIP 链接下载安装') + '">' +
          '<button class="btn ghost sm" data-pp="url">' + T('下载安装') + '</button>' +
        '</div>' +
      '</div>' +
      '<div class="pp-dir" id="ppDir"></div>' +
      '<div class="pp-graph-wrap" id="ppGraphWrap"><div class="pp-graph-canvas" id="ppGraph"></div></div>' +
      '<div class="pp-detail" id="ppDetail"></div>';
    ws.view = view;
    ws.graphEl = view.querySelector('#ppGraph');
    ws.wrapEl = view.querySelector('#ppGraphWrap');
    ws.detailEl = view.querySelector('#ppDetail');
    ws.subEl = view.querySelector('#ppSub');
    ws.dirEl = view.querySelector('#ppDir');
    ws.urlInput = view.querySelector('#ppUrlInput');
    ws.urlBtn = view.querySelector('[data-pp="url"]');
    view.querySelector('[data-pp="refresh"]').addEventListener('click', function () { loadPlugins(); });
    view.querySelector('[data-pp="zip"]').addEventListener('click', function () { panelInstall('zip'); });
    view.querySelector('[data-pp="folder"]').addEventListener('click', function () { panelInstall('folder'); });
    view.querySelector('[data-pp="dir"]').addEventListener('click', async function () {
      const res = await call('plugins', 'open_dir');
      if (res && !res.ok) toast(res.error || T('操作失败'));
    });
    ws.urlBtn.addEventListener('click', function () { panelInstallUrl(); });
    ws.urlInput.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') { e.preventDefault(); panelInstallUrl(); }
    });
    ws._lastWrapW = 0;
    if (window.ResizeObserver) {
      new ResizeObserver(function () {
        const w = ws.wrapEl ? ws.wrapEl.clientWidth : 0;
        if (w !== ws._lastWrapW) {
          ws._lastWrapW = w;
          renderPluginGraph();
        }
      }).observe(ws.wrapEl);
    }
    mountRpTab(ws, view);
    loadPlugins();
    return ws;
  }

  function pluginInstallToast(res) {
    let msg = TF('已安装插件：{name}', { name: res.name || res.id });
    const auto = res.auto_installed || [];
    if (auto.length) msg += TF('，并自动安装前置依赖：{deps}', { deps: auto.join('、') });
    const missing = res.missing_dependencies || [];
    if (missing.length) msg += TF('；仍缺少前置依赖：{deps}', { deps: missing.join('、') });
    toast(msg);
  }

  async function panelInstall(kind) {
    const res = await call('plugins', kind === 'zip' ? 'install_zip' : 'install_folder');
    if (!res) return;
    if (!res.ok) {
      if (!res.cancelled && res.error) toast(res.error);
      return;
    }
    pluginInstallToast(res);
    await loadPlugins();
  }

  async function panelInstallUrl() {
    const ws = rpTabByKind('plugins');
    if (!ws || !ws.urlInput || !ws.urlBtn) return;
    const url = (ws.urlInput.value || '').trim();
    if (!url) { toast(T('请输入插件 ZIP 下载链接')); ws.urlInput.focus(); return; }
    if (ws.urlBtn.disabled) return;
    const oldText = ws.urlBtn.textContent;
    ws.urlBtn.disabled = true;
    ws.urlBtn.textContent = T('下载中…');
    const res = await call('plugins', 'install_url', { url: url });
    ws.urlBtn.disabled = false;
    ws.urlBtn.textContent = oldText;
    if (!res) return;
    if (!res.ok) { toast(res.error || T('下载安装失败')); return; }
    ws.urlInput.value = '';
    pluginInstallToast(res);
    await loadPlugins();
  }

  async function panelInstallMissing(depNode, kind) {
    const res = await call('plugins', kind === 'zip' ? 'install_zip' : 'install_folder');
    if (!res) return;
    if (!res.ok) {
      if (!res.cancelled && res.error) toast(res.error);
      return;
    }
    pluginInstallToast(res);
    const parent = (depNode.dependents || [])[0];
    if (parent) {
      const en = await call('plugins', 'enable', { id: parent });
      if (en && en.ok) {
        const auto = en.auto_enabled || [];
        if (auto.length) toast(TF('已自动启用前置依赖：{deps}', { deps: auto.join('、') }));
      } else if (en && en.error) {
        toast(en.error);
      }
    }
    await loadPlugins();
  }

  async function panelTogglePlugin(node, enabled, input) {
    if (!node || node.protected) return;
    if (enabled && node.source === 'user' &&
        !window.confirm(TF('启用插件「{name}」？\n\n插件是本地程序，拥有与当前用户相同的文件和网络权限，只在信任来源时启用。', { name: node.name }))) {
      if (input) input.checked = !!node.enabled;
      return;
    }
    let res = await call('plugins', enabled ? 'enable' : 'disable', { id: node.id });
    if (!enabled && res && !res.ok && res.needs_cascade) {
      const deps = panelDependentNames(res.dependents);
      if (window.confirm(TF('以下插件依赖「{name}」：{deps}\n\n停用它将同时停用这些插件，是否继续？', { name: node.name, deps: deps }))) {
        res = await call('plugins', 'disable', { id: node.id, cascade: true });
        if (res && res.ok && (res.disabled_dependents || []).length) {
          toast(TF('已同时停用依赖插件：{deps}', { deps: res.disabled_dependents.join('、') }));
        }
      } else {
        if (input) input.checked = true;
        return;
      }
    }
    if (!res || !res.ok) {
      if (res && res.error) toast(res.error);
      if (input) input.checked = !!node.enabled;
      await loadPlugins();
      return;
    }
    const auto = res.auto_enabled || [];
    if (enabled && auto.length) {
      toast(TF('已自动启用前置依赖：{deps}', { deps: auto.join('、') }));
    }
    await loadPlugins();
  }

  async function panelUninstall(node) {
    if (!node || node.source !== 'user') return;
    if (!window.confirm(TF('卸载插件「{name}」？插件目录和插件数据都会被删除，此操作不可撤销。', { name: node.name }))) return;
    let res = await call('plugins', 'uninstall', { id: node.id });
    if (res && !res.ok && res.needs_cascade) {
      const deps = panelDependentNames(res.dependents);
      if (!window.confirm(TF('以下插件依赖「{name}」：{deps}\n\n继续卸载将同时停用这些依赖插件，是否继续？', { name: node.name, deps: deps }))) return;
      res = await call('plugins', 'uninstall', { id: node.id, cascade: true });
    }
    if (!res || !res.ok) { toast((res && res.error) || T('卸载失败')); return; }
    toast(TF('已卸载插件：{name}', { name: node.name }));
    await loadPlugins();
  }

  /* ---------------- 插件依赖图（0.5.0：自底向上，多依赖多连线） ---------------- */
  const PPG = { NW: 126, NH: 50, GAP_X: 22, GAP_Y: 78, PAD_X: 26, PAD_Y: 22 };

  function collectPluginGraph() {
    const list = (S.plugins || []).slice();
    const tree = S.pluginTree || {};
    const rootInfo = tree.root || {};
    const nodes = [];
    const byId = {};
    const root = {
      id: 'nexus',
      kind: 'root',
      name: rootInfo.name || '原版',
      version: rootInfo.version || '',
      description: rootInfo.description || '',
      depends: [],
      dependents: [],
      source: 'core',
      state: 'ready',
      enabled: true,
      protected: true,
    };
    nodes.push(root);
    byId.nexus = root;
    list.forEach(function (p) {
      const node = Object.assign({}, p, { kind: 'plugin' });
      nodes.push(node);
      byId[node.id] = node;
    });
    /* 缺失的前置依赖：每人一个虚线占位节点 */
    const missing = {};
    list.forEach(function (p) {
      (p.depends || []).forEach(function (d) {
        if (d.installed && byId[d.id]) return;
        if (!missing[d.id]) {
          missing[d.id] = {
            id: d.id,
            kind: 'missing',
            name: d.name || d.id,
            version: d.version || '',
            description: '缺少前置依赖插件，尚未安装',
            source: 'missing',
            state: 'missing',
            enabled: false,
            protected: false,
            depends: [],
            dependents: [],
          };
          nodes.push(missing[d.id]);
          byId[d.id] = missing[d.id];
        }
        if (missing[d.id].dependents.indexOf(p.id) === -1) missing[d.id].dependents.push(p.id);
      });
    });
    nodes.forEach(function (n) { n.level = -1; });
    root.level = 0;

    /* 层级：依赖在下，依赖者在上；root 为第 0 层 */
    function levelOf(node, stack) {
      if (node.kind === 'root') return 0;
      if (node.level >= 0) return node.level;
      if (stack.indexOf(node.id) !== -1) return 1;
      stack.push(node.id);
      let lv = 1;
      if (node.kind !== 'missing') {
        const deps = node.depends || [];
        if (deps.length) {
          let maxDep = 0;
          deps.forEach(function (d) {
            const target = byId[d.id];
            if (target) maxDep = Math.max(maxDep, levelOf(target, stack));
          });
          lv = maxDep + 1;
        }
      }
      stack.pop();
      node.level = lv;
      return lv;
    }
    nodes.forEach(function (n) { levelOf(n, []); });

    /* 边：依赖者 -> 每个被依赖插件各画一条；原版 -> 每个一级节点 */
    const edges = [];
    nodes.forEach(function (n) {
      if (n.kind !== 'plugin') return;
      (n.depends || []).forEach(function (d) {
        const target = byId[d.id];
        if (!target) return;
        const ok = d.installed && d.satisfied;
        edges.push({
          from: n.id,
          to: target.id,
          state: !ok ? 'bad' : (d.enabled ? 'ok' : 'off'),
          missing: !ok,
        });
      });
    });
    nodes.forEach(function (n) {
      if (n.kind === 'root' || n.level !== 1) return;
      edges.push({
        from: 'nexus',
        to: n.id,
        state: n.kind === 'missing' ? 'bad' : 'root',
        missing: n.kind === 'missing',
      });
    });
    return { nodes: nodes, byId: byId, edges: edges, root: root };
  }

  function graphLayout(g) {
    const levels = {};
    let maxLevel = 0;
    g.nodes.forEach(function (n) {
      n.level = Math.max(0, n.level | 0);
      maxLevel = Math.max(maxLevel, n.level);
      if (!levels[n.level]) levels[n.level] = [];
      levels[n.level].push(n);
    });
    let maxCount = 1;
    Object.keys(levels).forEach(function (key) {
      const row = levels[key];
      row.sort(function (a, b) {
        const ka = (a.kind === 'root' ? 0 : a.kind === 'plugin' ? (a.source === 'builtin' ? 1 : 2) : 3) + ':' + (a.id || '');
        const kb = (b.kind === 'root' ? 0 : b.kind === 'plugin' ? (b.source === 'builtin' ? 1 : 2) : 3) + ':' + (b.id || '');
        return ka < kb ? -1 : ka > kb ? 1 : 0;
      });
      maxCount = Math.max(maxCount, row.length);
    });
    const graphW = Math.max(360, maxCount * PPG.NW + (maxCount - 1) * PPG.GAP_X + PPG.PAD_X * 2);
    Object.keys(levels).forEach(function (key) {
      const lv = parseInt(key, 10);
      const row = levels[key];
      const rowW = row.length * PPG.NW + (row.length - 1) * PPG.GAP_X;
      const startX = (graphW - rowW) / 2;
      row.forEach(function (n, i) {
        n.x = startX + i * (PPG.NW + PPG.GAP_X);
        n.y = PPG.PAD_Y + (maxLevel - lv) * (PPG.NH + PPG.GAP_Y);
      });
    });
    return {
      w: graphW,
      h: PPG.PAD_Y * 2 + (maxLevel + 1) * PPG.NH + maxLevel * PPG.GAP_Y,
    };
  }

  function graphEdgePath(sx, sy, tx, ty) {
    const midY = (sy + ty) / 2;
    return 'M ' + sx.toFixed(1) + ' ' + sy.toFixed(1) +
      ' C ' + sx.toFixed(1) + ' ' + midY.toFixed(1) + ', ' +
      tx.toFixed(1) + ' ' + midY.toFixed(1) + ', ' +
      tx.toFixed(1) + ' ' + ty.toFixed(1);
  }

  function pluginStateColor(node) {
    if (node.kind === 'missing') return 'var(--warn)';
    if (node.kind === 'root') return 'var(--accent)';
    if (node.state === 'failed') return 'var(--error)';
    if (!node.enabled || node.state === 'disabled') return '#9aa3b2';
    if (node.state === 'waiting') return 'var(--warn)';
    return 'var(--success)';
  }

  function fitSvgText(str, max) {
    const s = String(str || '');
    return s.length <= max ? s : s.slice(0, Math.max(1, max - 1)) + '…';
  }

  function renderPluginDetail(g, node, ws, animate) {
    const el = ws.detailEl;
    if (!el) return;
    if (!animate) el.classList.remove('ppd-anim');
    el.innerHTML = '';
    if (!node) {
      el.innerHTML = '<div class="ppd-empty">' + T('点击上方节点查看插件详情与操作') + '</div>';
      return;
    }
    const head = document.createElement('div');
    head.className = 'ppd-head';
    let sub = '';
    if (node.kind === 'root') sub = 'v' + (node.version || '');
    else if (node.kind === 'missing') sub = T('缺少的前置依赖');
    else sub = 'v' + (node.version || '0.0.0') + ' · ' + pluginSourceLabel(node) + ' · ' + pluginStateLabel(node.state);
    head.innerHTML = '<div class="ppd-title"><span class="ppd-name">' + esc(node.name || node.id) +
      '</span><span class="ppd-sub">' + esc(sub) + '</span></div>';
    el.appendChild(head);

    const meta = document.createElement('div');
    meta.className = 'ppd-meta';
    if (node.description) {
      const desc = document.createElement('div');
      desc.className = 'ppd-desc';
      desc.textContent = node.description;
      meta.appendChild(desc);
    }
    if (node.error) {
      const err = document.createElement('div');
      err.className = 'pp-error';
      err.textContent = node.error;
      meta.appendChild(err);
    }
    const deps = node.depends || [];
    if (deps.length) {
      const row = document.createElement('div');
      row.className = 'pp-depends';
      row.innerHTML = deps.map(function (d) {
        const ok = d.installed && d.satisfied;
        return '<span class="pp-dep ' + (ok ? 'ok' : 'bad') + '">' +
          esc(T('依赖') + ' ' + d.id + (d.version ? ' ' + d.version : '')) + '</span>';
      }).join('');
      meta.appendChild(row);
    }
    const depsOn = node.dependents || [];
    if (depsOn.length) {
      const row = document.createElement('div');
      row.className = 'ppd-dependents';
      row.textContent = TF('被 {n} 个插件依赖：{list}', {
        n: depsOn.length,
        list: depsOn.map(function (id) { return pluginNodeName(id); }).join('、'),
      });
      meta.appendChild(row);
    }
    el.appendChild(meta);

    const acts = document.createElement('div');
    acts.className = 'ppd-acts';
    if (node.kind === 'plugin') {
      if (node.protected) {
        const locked = document.createElement('span');
        locked.className = 'pp-locked';
        locked.textContent = T('默认启用 · 受保护');
        acts.appendChild(locked);
      } else {
        const toggleBtn = document.createElement('button');
        toggleBtn.type = 'button';
        toggleBtn.className = 'btn ' + (node.enabled ? 'ghost' : 'primary') + ' sm';
        toggleBtn.textContent = node.enabled ? T('停用') : T('启用');
        toggleBtn.addEventListener('click', function () { panelTogglePlugin(node, !node.enabled, null); });
        acts.appendChild(toggleBtn);
      }
      const detailBtn = document.createElement('button');
      detailBtn.type = 'button';
      detailBtn.className = 'btn ghost sm';
      detailBtn.textContent = T('详情');
      detailBtn.addEventListener('click', function () { openPluginDetail(node); });
      acts.appendChild(detailBtn);
      const reloadBtn = document.createElement('button');
      reloadBtn.type = 'button';
      reloadBtn.className = 'btn ghost sm';
      reloadBtn.textContent = T('重载');
      reloadBtn.addEventListener('click', function () { reloadPlugin(node); });
      acts.appendChild(reloadBtn);
      if (node.source === 'user') {
        const unBtn = document.createElement('button');
        unBtn.type = 'button';
        unBtn.className = 'btn ghost sm danger-text';
        unBtn.textContent = T('卸载');
        unBtn.addEventListener('click', function () { panelUninstall(node); });
        acts.appendChild(unBtn);
      }
    } else if (node.kind === 'missing') {
      const zipBtn = document.createElement('button');
      zipBtn.type = 'button';
      zipBtn.className = 'btn primary sm';
      zipBtn.textContent = T('从 ZIP 安装');
      zipBtn.addEventListener('click', function () { panelInstallMissing(node, 'zip'); });
      acts.appendChild(zipBtn);
      const folderBtn = document.createElement('button');
      folderBtn.type = 'button';
      folderBtn.className = 'btn ghost sm';
      folderBtn.textContent = T('从文件夹安装');
      folderBtn.addEventListener('click', function () { panelInstallMissing(node, 'folder'); });
      acts.appendChild(folderBtn);
    }
    if (acts.children.length) el.appendChild(acts);
    if (animate) {
      el.classList.remove('ppd-anim');
      void el.offsetWidth;
      el.classList.add('ppd-anim');
      clearTimeout(el._ppdAnimTimer);
      el._ppdAnimTimer = setTimeout(function () { el.classList.remove('ppd-anim'); }, 420);
    }
  }

  function renderPluginGraph() {
    const ws = rpTabByKind('plugins');
    if (!ws || ws.kind !== 'plugins' || !ws.graphEl) return;
    const g = collectPluginGraph();
    const size = graphLayout(g);
    const selectedId = ws.selected && g.byId[ws.selected] ? ws.selected : 'nexus';
    ws.selected = selectedId;
    const selected = g.byId[selectedId];
    /* 自动缩放适配面板宽度；节点太多时保留最小可读比例并横向滚动 */
    const wrapW = ws.wrapEl ? ws.wrapEl.clientWidth : 0;
    const scale = wrapW > 80 ? Math.max(0.68, Math.min(1, (wrapW - 14) / size.w)) : 1;
    const NS = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('viewBox', '0 0 ' + size.w + ' ' + size.h);
    /* 只在插件节点集合/状态变化时播放入场动画，避免选中节点或缩放时重复闪烁 */
    const graphSig = g.nodes.map(function (n) {
      return n.id + ':' + (n.state || '') + ':' + (n.enabled ? '1' : '0') + ':' + n.level;
    }).join('|') + '#' + g.edges.length + '#' + g.edges.map(function (e) { return e.state; }).join(',');
    const enterGraph = ws._graphSig !== graphSig;
    ws._graphSig = graphSig;
    svg.setAttribute('class', 'ppg-svg' + (enterGraph ? ' ppg-enter' : ''));
    svg.style.width = Math.round(size.w * scale) + 'px';
    svg.style.height = Math.round(size.h * scale) + 'px';

    /* 同一节点发出的多条边在起点处扇形错开，保证「一个插件依赖多个插件」有清晰的多条连线 */
    const outMap = {};
    const inMap = {};
    g.edges.forEach(function (e) {
      (outMap[e.from] = outMap[e.from] || []).push(e);
      (inMap[e.to] = inMap[e.to] || []).push(e);
    });

    const edgeLayer = document.createElementNS(NS, 'g');
    edgeLayer.setAttribute('class', 'ppg-edges');
    g.edges.forEach(function (e) {
      const src = g.byId[e.from];
      const dst = g.byId[e.to];
      if (!src || !dst) return;
      const outs = outMap[e.from];
      const ins = inMap[e.to];
      const oi = outs.indexOf(e);
      const ii = ins.indexOf(e);
      const outSpread = Math.min(PPG.NW * 0.66, 18 * Math.max(0, outs.length - 1));
      const outStep = outs.length > 1 ? outSpread / (outs.length - 1) : 0;
      const inSpread = Math.min(PPG.NW * 0.5, 14 * Math.max(0, ins.length - 1));
      const inStep = ins.length > 1 ? inSpread / (ins.length - 1) : 0;
      let sx, sy, tx, ty;
      if (src.kind === 'root') {
        sx = src.x + PPG.NW / 2 + (outs.length > 1 ? -outSpread / 2 + oi * outStep : 0);
        sy = src.y;
        tx = dst.x + PPG.NW / 2 + (ins.length > 1 ? -inSpread / 2 + ii * inStep : 0);
        ty = dst.y + PPG.NH;
      } else {
        sx = src.x + PPG.NW / 2 + (outs.length > 1 ? -outSpread / 2 + oi * outStep : 0);
        sy = src.y + PPG.NH;
        tx = dst.x + PPG.NW / 2 + (ins.length > 1 ? -inSpread / 2 + ii * inStep : 0);
        ty = dst.y;
      }
      const path = document.createElementNS(NS, 'path');
      path.setAttribute('d', graphEdgePath(sx, sy, tx, ty));
      let cls = 'ppg-edge ' + e.state;
      if (e.from === selectedId || e.to === selectedId) cls += ' sel';
      if (e.missing) cls += ' missing';
      path.setAttribute('class', cls);
      edgeLayer.appendChild(path);
    });
    svg.appendChild(edgeLayer);

    const nodeLayer = document.createElementNS(NS, 'g');
    nodeLayer.setAttribute('class', 'ppg-nodes');
    g.nodes.forEach(function (n, ni) {
      const grp = document.createElementNS(NS, 'g');
      grp.style.setProperty('--ppg-i', String(Math.min(ni, 14)));
      grp.setAttribute('class', 'ppg-node kind-' + n.kind + (n.id === selectedId ? ' selected' : '') +
        (n.kind === 'plugin' && !n.enabled ? ' off' : '') + (n.state === 'failed' ? ' failed' : ''));
      grp.setAttribute('transform', 'translate(' + n.x.toFixed(1) + ' ' + n.y.toFixed(1) + ')');
      grp.style.cursor = 'pointer';

      const rect = document.createElementNS(NS, 'rect');
      rect.setAttribute('width', String(PPG.NW));
      rect.setAttribute('height', String(PPG.NH));
      rect.setAttribute('rx', '12');
      rect.setAttribute('class', 'ppg-box');
      grp.appendChild(rect);

      const bar = document.createElementNS(NS, 'rect');
      bar.setAttribute('x', '0');
      bar.setAttribute('y', '10');
      bar.setAttribute('width', '3');
      bar.setAttribute('height', String(PPG.NH - 20));
      bar.setAttribute('rx', '1.5');
      bar.setAttribute('fill', pluginStateColor(n));
      grp.appendChild(bar);

      const dot = document.createElementNS(NS, 'circle');
      dot.setAttribute('cx', '17');
      dot.setAttribute('cy', '18');
      dot.setAttribute('r', '3.6');
      dot.setAttribute('fill', pluginStateColor(n));
      grp.appendChild(dot);

      const name = document.createElementNS(NS, 'text');
      name.setAttribute('x', '27');
      name.setAttribute('y', '22');
      name.setAttribute('class', 'ppg-name');
      name.textContent = fitSvgText(n.name || n.id, n.kind === 'root' ? 9 : 10);
      grp.appendChild(name);

      const sub = document.createElementNS(NS, 'text');
      sub.setAttribute('x', '27');
      sub.setAttribute('y', '39');
      sub.setAttribute('class', 'ppg-sub');
      let subText;
      if (n.kind === 'root') subText = 'v' + (n.version || '');
      else if (n.kind === 'missing') subText = T('缺少依赖');
      else {
        subText = 'v' + (n.version || '0.0.0');
        if ((n.depends || []).length) subText += ' · ' + TF('依赖 {n} 个', { n: n.depends.length });
        else if (n.source === 'builtin') subText += ' · ' + T('内置');
      }
      sub.textContent = subText;
      grp.appendChild(sub);

      const title = document.createElementNS(NS, 'title');
      title.textContent = (n.name || n.id) + (n.version ? ' v' + n.version : '') +
        (n.description ? '\n' + n.description : '');
      grp.appendChild(title);

      grp.addEventListener('click', function (ev) {
        ev.stopPropagation();
        ws.selected = n.id;
        renderPluginGraph();
      });
      nodeLayer.appendChild(grp);
    });
    svg.appendChild(nodeLayer);
    svg.addEventListener('click', function () {
      if (ws.selected !== 'nexus') {
        ws.selected = 'nexus';
        renderPluginGraph();
      }
    });

    ws.graphEl.innerHTML = '';
    ws.graphEl.appendChild(svg);
    const selChanged = ws._detailSel !== selectedId;
    ws._detailSel = selectedId;
    renderPluginDetail(g, selected, ws, selChanged);
  }

  function renderPluginPanel() {
    const ws = rpTabByKind('plugins');
    if (!ws || ws.kind !== 'plugins' || !ws.graphEl) return;
    const tree = S.pluginTree;
    if (!tree || !tree.root || !S.plugins) {
      ws.graphEl.innerHTML = '<div class="pp-empty">' + T('正在读取插件…') + '</div>';
      if (ws.detailEl) ws.detailEl.innerHTML = '';
      return;
    }
    const c = tree.counts || {};
    let sub = TF('{total} 个插件 · 内置 {builtin} · 第三方 {user}', {
      total: c.total || 0, builtin: c.builtin || 0, user: c.user || 0,
    });
    if (c.missing) sub += TF(' · 缺少依赖 {n}', { n: c.missing });
    ws.subEl.textContent = sub;
    ws.dirEl.textContent = tree.dir ? T('插件目录：') + tree.dir : '';
    ws.dirEl.title = tree.dir || '';
    renderPluginGraph();
  }

  /* ---------------- Agent Team 工作区公共逻辑 ---------------- */
  function teamKindLabel(kind) {
    const map = { explore: '只读调研', plan: '制定计划', query: '联网查询',
      review: '独立审查', general: '通用任务', build: '构建实现' };
    return T(map[kind] || kind || '');
  }

  function teamInitial(name) {
    const s = String(name || '').trim();
    if (!s) return '?';
    if (/^[A-Za-z0-9]/.test(s)) return s.slice(0, 2).toUpperCase();
    return s.slice(0, 1);
  }

  async function teamApi(action, payload) {
    return await call('team', action, payload || {});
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
    syncEffortSelect(S.settings);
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

  function contextMeterLabel(zh, en) {
    return (window.NexusI18n && window.NexusI18n.lang === 'en') ? en : zh;
  }

  // 上下文卡片固定展示五类存量：文件、对话、工具、提示词、摘要。
  // 后端已把五类按真实总用量等比校准并保证之和等于 used，前端不再改变构成。
  const CONTEXT_METER_CATEGORIES = [
    { key: 'files', zh: '文件', en: 'Files', color: '#3ec8ab' },
    { key: 'conversation', zh: '对话', en: 'Conversation', color: '#688dff' },
    { key: 'tools', zh: '工具', en: 'Tools', color: '#ffb254' },
    { key: 'prompt', zh: '提示词', en: 'Prompt', color: '#c68fff' },
    { key: 'summary', zh: '摘要', en: 'Summary', color: '#e46f9d' },
  ];

  function contextMeterItems() {
    const b = S.contextBreakdown || {};
    const used = Math.max(0, Number(S.contextTokens) || 0);
    const items = CONTEXT_METER_CATEGORIES.map(function (c) {
      return {
        key: c.key,
        label: contextMeterLabel(c.zh, c.en),
        tokens: Math.max(0, Number(b[c.key]) || 0),
        color: c.color,
      };
    });
    const sum = items.reduce(function (n, it) { return n + it.tokens; }, 0);
    if (used <= 0) {
      items.forEach(function (it) { it.tokens = 0; });
    } else if (sum <= 0) {
      // 后端尚未返回分解（如旧数据）时把总量记入提示词，保证卡片与状态栏一致
      items[3].tokens = used;
    } else if (sum !== used) {
      // 兼容只带 used 的事件：按当前构成等比补齐到真实总用量
      let acc = 0;
      const scaled = items.map(function (it) {
        const v = Math.round(it.tokens * used / sum);
        acc += v;
        return v;
      });
      const diff = used - acc;
      if (diff) {
        let biggest = 0;
        for (let i = 1; i < scaled.length; i += 1) {
          if (scaled[i] > scaled[biggest]) biggest = i;
        }
        scaled[biggest] = Math.max(0, scaled[biggest] + diff);
      }
      items.forEach(function (it, i) { it.tokens = scaled[i]; });
    }
    return items;
  }

  // 宽屏时把上下文卡片浮在输入框右侧；空间不足时收进输入框操作区。
  function layoutContextHost() {
    const host = $('#composerContext');
    if (!host) return;
    const wrap = document.querySelector('.composer-wrap');
    const actions = document.querySelector('.composer-actions');
    const send = $('#sendBtn');
    if (!wrap || !actions || !send) return;
    const float = wrap.clientWidth >= 1540;
    const inWrap = host.parentElement === wrap;
    if (float && !inWrap) {
      wrap.appendChild(host);
      host.classList.add('floating');
      host.classList.remove('inline');
    } else if (!float && inWrap) {
      actions.insertBefore(host, send);
      host.classList.remove('floating');
      host.classList.add('inline');
      if (contextMeter) contextMeter.close();
    } else if (float) {
      host.classList.add('floating');
      host.classList.remove('inline');
    }
    // 小卡片高度与输入框保持一致，并在右侧与输入框上下对齐
    const composer = $('#composer');
    if (composer) {
      const cr = composer.getBoundingClientRect();
      const wr = wrap.getBoundingClientRect();
      wrap.style.setProperty('--cm-h', cr.height.toFixed(2) + 'px');
      if (float) host.style.bottom = Math.max(0, wr.bottom - cr.bottom).toFixed(2) + 'px';
      else host.style.bottom = '';
      host.classList.toggle('mini', !float);
      let hidden = false;
      if (!float) {
        const miniH = cr.height / 2;
        const messages = $('#messages');
        const topLimit = messages ? messages.getBoundingClientRect().top : 0;
        const availH = cr.top - topLimit - 10;
        hidden = availH < miniH || wrap.clientWidth < 48 + 32;
      }
      host.classList.toggle('is-hidden', hidden);
      if (hidden && contextMeter) contextMeter.close();
    }
  }

  function updateContextMeter() {
    const host = $('#composerContext');
    if (!host || !window.NexusContextMeter) return;
    if (!contextMeter) {
      contextMeter = window.NexusContextMeter.create(host, {
        onCompress: function () {
          compressNow();
        },
        canCompress: function () { return !(S.streaming || S.compressing || !S.sessionId); },
      });
    }
    contextMeter.set({
      limit: S.contextLimit || contextLimitValue(),
      items: contextMeterItems(),
    });
    if (contextMeter.setLoading) contextMeter.setLoading(!!S.compressing);
  }

  function applyContextStats(res) {
    S.contextTokens = Number(res.used) || 0;
    S.contextLimit = Number(res.limit) || contextLimitValue();
    S.contextPercent = Number(res.percent) || 0;
    if (res.breakdown) S.contextBreakdown = res.breakdown;
    updateContextUsage();
    updateStatusBar();
  }

  async function refreshContextStats(sessionId) {
    const id = sessionId === undefined ? S.sessionId : sessionId;
    if (!id) {
      resetContextStats();
      return;
    }
    const res = await call('context_stats', { session_id: id });
    if (!res || !res.ok) return;
    if (String(id) !== String(S.sessionId)) return;
    applyContextStats(res);
  }

  function resetContextStats() {
    S.contextBreakdown = null;
    applyContextStats({ used: 0, limit: contextLimitValue(), percent: 0 });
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
    if (contextMeter && contextMeter.setLoading) contextMeter.setLoading(true);
    setCompressStatus(T('正在压缩上下文…'), '');
    const res = await call('compress_context', { session_id: S.sessionId });
    if (!res || !res.ok) {
      S.compressing = false;
      updateStatusBar();
      if (contextMeter && contextMeter.setLoading) contextMeter.setLoading(false);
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
      vdSetText('vdConnectingText', T('正在连接连续视频画面…'));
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
    // 启动准备阶段（导入档案、等待代理）不请求视频，避免把启动进度当成画面错误。
    if (S.vd.status && S.vd.status.state && S.vd.status.state !== 'running') return;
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
    const previousState = vd.status && vd.status.state;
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
    if (connecting && state === 'running' && previousState !== 'running') {
      // 启动完成后清除启动阶段遗留的文字与错误色。
      connecting.classList.remove('error');
      vdSetText('vdConnectingText', T('正在连接连续视频画面…'));
    }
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
      S.vd.pointerSeq = (S.vd.pointerSeq || 0) + 1;
      if (S.vd.pointerRaf) { cancelAnimationFrame(S.vd.pointerRaf); S.vd.pointerRaf = 0; }
      S.vd.pointerPos = null;
      const pointer = $('#vdPointer');
      if (pointer) {
        if (pointer._hideTimer) { clearTimeout(pointer._hideTimer); pointer._hideTimer = 0; }
        pointer.hidden = true;
      }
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
      if (!S.vd.viewAttached && S.vd.status && S.vd.status.state === 'running') {
        setTimeout(vdAttachView, 1200);
      }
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
      const action = args.action || 'click';
      if (action === 'batch_click' || action === 'click_many') {
        const count = Array.isArray(args.clicks) ? args.clicks.length : 0;
        return T('批量点击') + ' · ' + count + T(' 次');
      }
      if (action === 'sequence') {
        const count = Array.isArray(args.actions) ? args.actions.length : 0;
        return T('指针动作序列') + ' · ' + count + T(' 步');
      }
      return T('坐标鼠标') + ' · ' + action + ' · ' + (args.x || 0) + ',' + (args.y || 0);
    }
    if (name === 'computer_keyboard') {
      if (args.action === 'type' || args.text != null) {
        return T('输入文字') + ' · ' + String(args.text || '').slice(0, 40);
      }
      return T('发送快捷键') + ' · ' + (args.keys || '');
    }
    if (name === 'computer_browser') {
      const action = args.action || 'status';
      return T('电脑浏览器') + ' · ' + action + (args.url ? ' · ' + args.url : '');
    }
    if (name === 'computer_wait') {
      return T('等待电脑状态') + ' · ' + (args.title || args.name || args.file || '');
    }
    if (name === 'computer_ui_windows' || name === 'sandbox_ui_windows') return T('读取电脑窗口列表');
    if (name === 'computer_ui_tree' || name === 'sandbox_ui_tree') return T('读取电脑界面结构') + ' · hwnd ' + (args.hwnd || '');
    if (name === 'computer_ui_find' || name === 'sandbox_ui_find') return T('查找电脑控件') + ' · ' +
      [args.name, args.control_type, args.automation_id].filter(Boolean).join(' / ');
    if (name === 'computer_ui_act' || name === 'sandbox_ui_act') {
      const action = ({
        click: T('单击'), double_click: T('双击'), right_click: T('右键单击'),
        focus: T('聚焦'), invoke: T('触发控件'), set_text: T('输入文字'),
        send_keys: T('发送按键'), click_many: T('批量点击'),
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
    if (evt.name === 'computer_ui_act' || evt.name === 'computer_pointer' ||
        evt.name === 'computer_browser' || evt.name === 'sandbox_ui_act') {
      const action = (evt.args || {}).action;
      if (action === 'click' || action === 'double_click' || action === 'right_click' ||
          action === 'click_many' || action === 'batch_click' || action === 'sequence') {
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

  function vdPointerAction(action) {
    action = String(action || '').toLowerCase();
    if (!action || action === 'invoke' || action === 'set_text' || action === 'focus' ||
        action === 'send_keys' || action === 'batch_click' ||
        action === 'click_many' || action === 'sequence') return 'click';
    return action;
  }

  function vdPulsePointer(layer, labelText, action) {
    layer.dataset.action = vdPointerAction(action);
    const label = $('#vdPointerLabel');
    if (label) {
      label.textContent = labelText || '';
      label.hidden = !labelText;
    }
    layer.classList.remove('pulse');
    void layer.offsetWidth;
    layer.classList.add('pulse');
  }

  // 模拟光标：没有真实鼠标位移的操作（UI 树批量点击、浏览器/文件树点击、
  // invoke/set_text 等）按点击轨迹播放平滑移动和点击波纹，让模型电脑画面
  // 能看清每一步操作落在哪里。
  function vdShowPointer(evt) {
    const pointer = evt && evt.pointer;
    const layer = $('#vdPointer');
    const wrap = $('#vdScreenWrap');
    if (!layer || !wrap || !S.vd.viewAttached) return;
    const display = (S.vd.status && S.vd.status.display) || {};
    const sw = Number((pointer && pointer.screen_w) || display.width || 0);
    const sh = Number((pointer && pointer.screen_h) || display.height || 0);
    if (!sw || !sh) return;
    const host = wrap.getBoundingClientRect();
    if (!host.width || !host.height) return;
    const project = function (sx, sy) {
      return {
        x: Math.max(4, Math.min(host.width - 28, (sx / sw) * host.width)),
        y: Math.max(4, Math.min(host.height - 28, (sy / sh) * host.height)),
      };
    };
    const steps = [];
    const trace = Array.isArray(evt && evt.pointer_trace) ? evt.pointer_trace : [];
    trace.forEach(function (step) {
      if (!step) return;
      const sx = Number(step.x), sy = Number(step.y);
      if (!isFinite(sx) || !isFinite(sy)) return;
      const p = project(sx, sy);
      steps.push({
        x: p.x, y: p.y,
        label: String(step.label || ''),
        action: step.action || evt.action || 'click',
      });
    });
    if (!steps.length && pointer) {
      const sx = Number(pointer.x), sy = Number(pointer.y);
      if (isFinite(sx) && isFinite(sy)) {
        const p = project(sx, sy);
        steps.push({
          x: p.x, y: p.y,
          label: String(evt.control || evt.window || ''),
          action: evt.action || 'click',
        });
      }
    }
    if (!steps.length) return;

    const seq = (S.vd.pointerSeq || 0) + 1;
    S.vd.pointerSeq = seq;
    if (S.vd.pointerRaf) { cancelAnimationFrame(S.vd.pointerRaf); S.vd.pointerRaf = 0; }
    if (layer._hideTimer) { clearTimeout(layer._hideTimer); layer._hideTimer = 0; }
    layer.hidden = false;

    const moveTo = function (x, y) {
      layer.style.left = x.toFixed(1) + 'px';
      layer.style.top = y.toFixed(1) + 'px';
      S.vd.pointerPos = { x: x, y: y };
    };
    const scheduleHide = function () {
      layer._hideTimer = setTimeout(function () {
        if (S.vd.pointerSeq !== seq) return;
        layer.hidden = true;
        S.vd.pointerPos = null;
      }, 2400);
    };
    const reduced = window.matchMedia &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduced) {
      const last = steps[steps.length - 1];
      moveTo(last.x, last.y);
      vdPulsePointer(layer, last.label || evt.control || evt.window || '', last.action);
      scheduleHide();
      return;
    }
    let origin = S.vd.pointerPos;
    if (!origin || !isFinite(origin.x) || !isFinite(origin.y)) {
      const first = steps[0];
      origin = { x: Math.max(4, first.x - 28), y: Math.max(4, first.y - 20) };
      moveTo(origin.x, origin.y);
    }
    const total = steps.length;
    const stepBudget = total <= 1 ? 0 : Math.max(12, Math.min(130, 2600 / total));
    let index = 0;
    const next = function () {
      if (S.vd.pointerSeq !== seq) return;
      if (index >= total) {
        S.vd.pointerRaf = 0;
        scheduleHide();
        return;
      }
      const target = steps[index++];
      const from = { x: S.vd.pointerPos.x, y: S.vd.pointerPos.y };
      const dx = target.x - from.x;
      const dy = target.y - from.y;
      const dist = Math.hypot(dx, dy);
      const dur = stepBudget || Math.max(110, Math.min(260, 96 + dist * 0.24));
      const bend = dist > 22 ? Math.min(18, dist * 0.08) * (index % 2 ? 1 : -1) : 0;
      const nx = -dy / (dist || 1);
      const ny = dx / (dist || 1);
      const cpx = from.x + dx / 2 + nx * bend;
      const cpy = from.y + dy / 2 + ny * bend;
      const started = performance.now();
      const frame = function (now) {
        if (S.vd.pointerSeq !== seq) return;
        const p = dur <= 0 ? 1 : Math.min(1, (now - started) / dur);
        const e = 1 - Math.pow(1 - p, 3);
        const q = 1 - e;
        const x = q * q * from.x + 2 * q * e * cpx + e * e * target.x;
        const y = q * q * from.y + 2 * q * e * cpy + e * e * target.y;
        moveTo(x, y);
        if (p < 1) {
          S.vd.pointerRaf = requestAnimationFrame(frame);
          return;
        }
        moveTo(target.x, target.y);
        vdPulsePointer(layer, target.label || evt.control || evt.window || '', target.action);
        next();
      };
      S.vd.pointerRaf = requestAnimationFrame(frame);
    };
    next();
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

  /* ---------------- 设置实时保存 ----------------
     设置页控件改动后立即保存对应字段；文本/数字输入在防抖或失焦后保存，
     不再依赖“保存设置”按钮。 */
  let saveHintTimer = 0;
  function showSaveHint(text, cls) {
    const el = $('#saveHint');
    if (!el) return;
    el.textContent = text || '';
    el.className = 'field-status' + (cls ? ' ' + cls : '');
    clearTimeout(saveHintTimer);
    if (text) {
      saveHintTimer = setTimeout(function () {
        if (el.textContent === text) {
          el.textContent = '';
          el.className = 'field-status';
        }
      }, 2000);
    }
  }

  async function patchSettings(patch, opts) {
    opts = opts || {};
    const res = await call('settings_save', patch);
    if (!res || !res.ok) {
      if (res && res.error) toast(res.error);
      else if (!res) toast(T('保存失败'));
      if (opts.onFail) opts.onFail(res || null);
      return null;
    }
    if (res.settings) {
      S.settings = res.settings;
      if ('theme' in patch) setTheme(res.settings.theme || patch.theme);
      if ('mode' in patch) setMode(res.settings.mode || patch.mode);
      if ('accent' in patch) setAccent(res.settings.accent || patch.accent);
      if ('assistant_name' in patch) applyAssistantName(res.settings.assistant_name);
    }
    if ('plugins_allow_ui' in patch || 'plugins_enabled' in patch) loadPluginUI();
    if (!opts.silent) showSaveHint(T('已自动保存'), 'ok');
    if (opts.onDone) opts.onDone(res);
    return res;
  }

  let profileSaveTimer = 0;
  let assistantSaveTimer = 0;

  function profilePayload() {
    const draft = S.profileDraft || S.profile || {};
    const nameInput = $('#setProfileName');
    const rawName = nameInput ? nameInput.value : (draft.name || '');
    return {
      name: String(rawName || '').trim(),
      avatar: draft.avatar === 'custom' ? 'custom' : 'default',
      color: draft.color || 'blue',
      avatar_data: draft.avatarData || '',
    };
  }

  function saveProfileNow() {
    clearTimeout(profileSaveTimer);
    profileSaveTimer = 0;
    const payload = profilePayload();
    const saved = (S.settings && S.settings.profile) || {};
    const same = payload.name === (saved.name || '')
      && payload.avatar === (saved.avatar || 'default')
      && !payload.avatar_data;
    if (same) return Promise.resolve(null);
    return patchSettings({ profile: payload }, {
      silent: true,
      onDone: function (res) {
        if (!res || !res.settings || !res.settings.profile) return;
        const p = res.settings.profile;
        const avatar = p.avatar === 'custom' ? 'custom' : 'default';
        S.profile = {
          name: p.name || '',
          avatar: avatar,
          color: p.color || 'blue',
          avatarData: avatar === 'custom'
            ? (payload.avatar_data || (S.profile && S.profile.avatarData) || '')
            : '',
        };
        S.profileDraft = {
          name: S.profile.name,
          avatar: S.profile.avatar,
          color: S.profile.color,
          avatarData: '',
        };
      },
    });
  }

  function saveAssistantNameNow() {
    clearTimeout(assistantSaveTimer);
    assistantSaveTimer = 0;
    const el = $('#setAssistantName');
    if (!el) return Promise.resolve(null);
    const value = el.value.trim();
    const saved = (S.settings && S.settings.assistant_name) || 'Nexus';
    if (!value) {
      if (document.activeElement !== el) el.value = saved;
      return Promise.resolve(null);
    }
    if (value === saved) {
      if (document.activeElement !== el) el.value = saved;
      return Promise.resolve(null);
    }
    return patchSettings({ assistant_name: value }, {
      silent: true,
      onDone: function (res) {
        const name = (res && res.settings && res.settings.assistant_name) || value;
        if (document.activeElement !== el) el.value = name;
      },
    });
  }

  function bindLiveSettings() {
    const bindSelect = function (sel, handler) {
      const el = $(sel);
      if (!el) return;
      el.addEventListener('change', function () { handler(el.value, el); });
    };
    const bindCheck = function (sel, field) {
      const el = $(sel);
      if (!el) return;
      el.addEventListener('change', function () {
        const checked = el.checked;
        patchSettings({ [field]: checked }, {
          silent: true,
          onFail: function () { el.checked = !checked; },
        });
      });
    };
    const bindText = function (sel, field, opts) {
      opts = opts || {};
      const el = $(sel);
      if (!el) return;
      const format = function (value) { return value == null ? '' : String(value); };
      el.addEventListener('change', function () {
        let value;
        if (opts.number) {
          value = Number(el.value);
          if (!isFinite(value) || value <= 0) {
            el.value = format(S.settings && S.settings[field]);
            return;
          }
          if (String(value) === format(S.settings ? S.settings[field] : '')) return;
        } else {
          value = el.value.trim();
          if (!value && !opts.allowEmpty) {
            el.value = format(S.settings && S.settings[field]);
            return;
          }
          if (value === format(S.settings ? S.settings[field] : '')) return;
        }
        patchSettings({ [field]: value }, {
          silent: true,
          onFail: function () { if (S.settings) el.value = format(S.settings[field]); },
          onDone: function (res) {
            if (!res || !res.settings || res.settings[field] === undefined) return;
            if (document.activeElement !== el) el.value = format(res.settings[field]);
          },
        });
      });
    };

    bindSelect('#setTheme', function (value) {
      setTheme(value);
      patchSettings({ theme: value }, {
        silent: true,
        onFail: function () {
          const el = $('#setTheme');
          const saved = (S.settings && S.settings.theme) || 'light';
          if (el) el.value = saved;
          setTheme(saved);
        },
      });
    });
    bindSelect('#setMode', function (value) {
      setMode(value);
      patchSettings({ mode: value }, {
        silent: true,
        onFail: function () {
          const el = $('#setMode');
          const saved = (S.settings && S.settings.mode) || 'supervised';
          if (el) el.value = saved;
          setMode(saved);
        },
      });
    });
    bindSelect('#setLanguage', function (value) {
      patchSettings({ language: value }, {
        silent: true,
        onFail: function () {
          const el = $('#setLanguage');
          if (el) el.value = (S.settings && S.settings.language) || 'zh';
        },
      });
    });
    bindSelect('#setMaxTokens', function (value) {
      patchSettings({ max_tokens: parseInt(value, 10) || 65536 }, {
        silent: true,
        onDone: function (res) {
          const el = $('#setMaxTokens');
          if (!el || !res || !res.settings) return;
          const saved = Number(res.settings.max_tokens) >= 98304 ? '131072' : '65536';
          if (document.activeElement !== el) el.value = saved;
        },
      });
    });
    bindSelect('#setEffort', function (value) {
      setEffort(value, { silent: true });
    });

    [['#setShowApiErrors', 'show_api_errors'],
     ['#setContextCompress', 'context_compress'],
     ['#setSkillsAuto', 'skills_auto'],
     ['#setMemoryEnabled', 'memory_enabled'],
     ['#setPluginsEnabled', 'plugins_enabled'],
     ['#setPluginsAllowUser', 'plugins_allow_user'],
     ['#setPluginsAutoload', 'plugins_autoload'],
     ['#setPluginsAllowUi', 'plugins_allow_ui'],
     ['#setNotifyDone', 'notify_done'],
     ['#setAutostart', 'autostart'],
     ['#setGameGuard', 'game_guard'],
     ['#setGamePrompt', 'game_prompt'],
     ['#setGameAuto', 'game_auto_optimize'],
     ['#setUpdateAuto', 'update_auto_check'],
    ].forEach(function (pair) { bindCheck(pair[0], pair[1]); });

    bindText('#setTimeout', 'timeout', { number: true });
    bindText('#setPluginsIdle', 'plugins_idle_seconds', { number: true });
    bindText('#setOut', 'output_dir');
    bindText('#setHotkey', 'hotkey');
    bindText('#setVoiceHotkey', 'voice_hotkey');
    bindText('#setUpdateBase', 'update_base_url', { allowEmpty: true });
    bindText('#setUpdateRepo', 'update_repo', { allowEmpty: true });

    const profileName = $('#setProfileName');
    if (profileName) {
      profileName.addEventListener('input', function () {
        clearTimeout(profileSaveTimer);
        profileSaveTimer = setTimeout(function () { saveProfileNow(); }, 500);
      });
      profileName.addEventListener('blur', function () { saveProfileNow(); });
    }
    const assistantName = $('#setAssistantName');
    if (assistantName) {
      assistantName.addEventListener('input', function () {
        clearTimeout(assistantSaveTimer);
        assistantSaveTimer = setTimeout(function () { saveAssistantNameNow(); }, 500);
      });
      assistantName.addEventListener('blur', function () { saveAssistantNameNow(); });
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
      reasoning_effort: $('#setEffort') ? $('#setEffort').value : '',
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
  function autoGrowField(ta) {
    if (!ta) return;
    // 空输入框固定单行高度，避免启动布局/占位符换行把空白输入框撑高。
    if (!ta.value) { ta.style.height = ''; return; }
    ta.style.height = 'auto';
    ta.style.height = Math.min(ta.scrollHeight, 160) + 'px';
  }

  function autoGrow() {
    autoGrowField($('#input'));
  }

  function autoGrowTeam() {
    autoGrowField($('#teamChatInput'));
  }

  function bindAutoGrowObserver() {
    if (!window.ResizeObserver) {
      window.addEventListener('resize', function () { autoGrow(); autoGrowPlan(); });
      return;
    }
    let lastW = -1;
    const ro = new ResizeObserver(function (entries) {
      const w = entries[0].contentRect.width;
      if (Math.abs(w - lastW) < 0.5) return;
      lastW = w;
      autoGrow();
      autoGrowPlan();
    });
    const ta = $('#input');
    if (ta) ro.observe(ta);
    const pta = $('#planInput');
    if (pta) ro.observe(pta);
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
    const en = window.NexusI18n && window.NexusI18n.lang === 'en';
    const ready = en ? 'Ready' : '就绪';
    let html = '';
    if (S.streaming) {
      const sec = S.runStart ? ((Date.now() - S.runStart) / 1000).toFixed(1) : '0.0';
      html = '<span class="st-accent">' + (en ? 'Round ' : '第 ') + Math.max(1, S.runRounds) + (en ? '' : ' 轮') + '</span>' +
        '<span>' + S.runSteps + (en ? ' steps' : ' 步') + '</span>' +
        '<span>' + sec + 's</span>';
    } else if (S.runDuration) {
      html = '<span>' + ready + '</span>' +
        '<span>' + S.runRounds + (en ? ' rounds · ' : ' 轮 · ') + S.runSteps + (en ? ' steps · ' : ' 步 · ') + S.runDuration.toFixed(1) + 's</span>';
    } else {
      html = '<span>' + ready + '</span>';
    }
    if (html !== statusHtml) {
      statusHtml = html;
      el.innerHTML = html;
    }
    updateContextMeter();
  }

  /* ---------------- 规划工作区语音球（Signal Orb 原版移植） ---------------- */
  const orb = { plan: null, state: 'idle' };
  const sideGooey = { nav: null };
  const ORB_HINTS = {
    idle: '点击说话，或直接打字',
    listening: '正在聆听…',
    thinking: '正在思考…',
    speaking: '正在回答…',
  };

  function initSignalOrb() {
    if (!window.NexusSignalOrb) return;
    const host = $('#orbPlan');
    if (host && !orb.plan) {
      orb.plan = window.NexusSignalOrb.create(host, {
        color: '#2852f5',
        highlight: '#7ec9ff',
      });
    }
    setOrbState(orb.state);
  }

  /* 左侧栏竖向 Gooey Nav（React Bits Gooey Nav 原生移植）：主对话 / 规划两种模式 + 一个占位项 */
  /* 规划模式图标：带有折叠页角、清单线与引导星的规划文档 */
  const SIDE_PLAN_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" ' +
    'stroke-linecap="round" stroke-linejoin="round">' +
    '<path d="M4.5 6.6A2.6 2.6 0 0 1 7.1 4h5.8l3.6 3.6v9.8a2.6 2.6 0 0 1-2.6 2.6H7.1a2.6 2.6 0 0 1-2.6-2.6z" opacity=".55"/>' +
    '<path d="M12.8 4.2v3.4a1 1 0 0 0 1 1h3.2" opacity=".8"/>' +
    '<path d="M7.4 11.2h4.9M7.4 14.4h3.1" opacity=".9"/>' +
    '<path d="M18.3 10.3l.82 1.98 1.98.82-1.98.82-.82 1.98-.82-1.98-1.98-.82 1.98-.82z" fill="currentColor" stroke="none"/>' +
    '</svg>';
  /* 电脑控制（灵动岛）图标：显示器 + 顶部灵动岛胶囊 */
  const SIDE_COMPUTER_ICON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" ' +
    'stroke-linecap="round" stroke-linejoin="round">' +
    '<rect x="3.5" y="4.5" width="17" height="11.5" rx="2.6" opacity=".55"/>' +
    '<rect x="8" y="6.4" width="8" height="2.8" rx="1.4" fill="currentColor" stroke="none"/>' +
    '<path d="M9 19.5h6M12 16v3.5" opacity=".8"/>' +
    '</svg>';

  function initSideGooeyNav() {
    if (!window.NexusGooeyNav) return;
    const host = $('#sideGooey');
    if (!host || host.dataset.ready) return;
    host.dataset.ready = '1';
    const icon = function (body) {
      return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" ' +
        'stroke-linecap="round" stroke-linejoin="round">' + body + '</svg>';
    };
    sideGooey.nav = window.NexusGooeyNav.create(host, {
      initialActiveIndex: 0,
      spread: 26,
      particleCount: 15,
      items: [
        {
          label: T('主对话模式'),
          icon: icon('<path d="M4.2 7.4A3.4 3.4 0 0 1 7.6 4h8.8a3.4 3.4 0 0 1 3.4 3.4v6a3.4 3.4 0 0 1-3.4 3.4H9.4l-4.1 3.1v-3.2a3.4 3.4 0 0 1-1.1-2.5z" opacity=".85"/><path d="M8 9.2h8M8 12.4h5.4" opacity=".55"/>'),
        },
        {
          label: T('规划模式'),
          icon: SIDE_PLAN_ICON,
        },
        {
          label: T('电脑控制'),
          icon: SIDE_COMPUTER_ICON,
        },
        {
          label: 'Agent Team',
          icon: icon('<circle cx="6.2" cy="6" r="2.1"/><path d="M2.6 13.2c.4-2 1.9-3.2 3.6-3.2s3.2 1.2 3.6 3.2"/><circle cx="12" cy="5.2" r="2.3"/><path d="M8.4 13.6c.5-2.3 1.9-3.6 3.6-3.6s3.1 1.3 3.6 3.6"/><circle cx="17.8" cy="6" r="2.1"/><path d="M13.8 13.2c.4-2 1.9-3.2 3.6-3.2s3.2 1.2 3.6 3.2"/>'),
        },
      ],
      onSelect: function (index) {
        if (index === 0) {
          closePlanWorkspace();
          switchView('chat');
          return true;
        }
        if (index === 1) {
          openPlanWorkspace();
          return true;
        }
        if (index === 3) {
          switchView('team');
          return true;
        }
        switchView('computer');
        return true;
      },
    });
  }

  /* 语言切换后同步 Gooey Nav 文案（主列表与叠加反色列表都要更新） */
  function syncSideGooeyLabels() {
    const host = $('#sideGooey');
    if (!host) return;
    const keys = ['主对话模式', '规划模式', '电脑控制', 'Agent Team'];
    Array.prototype.forEach.call(host.querySelectorAll('.gooey-nav__item'), function (li, i) {
      const text = T(keys[i % keys.length]);
      const label = li.querySelector('.gooey-nav__label');
      if (label) label.textContent = text;
      const btn = li.querySelector('button.gooey-nav__link');
      if (btn) {
        btn.title = text;
        btn.setAttribute('aria-label', text);
      }
    });
  }

  function orbResize() {
    if (orb.plan) orb.plan.resize();
  }

  function setOrbState(state) {
    const next = ['idle', 'listening', 'thinking', 'speaking'].indexOf(state) >= 0
      ? state : 'idle';
    orb.state = next;
    if (orb.plan) orb.plan.setState(next);
    const host = $('#orbPlan');
    if (host) host.dataset.state = next;
    const hint = $('#orbPlanHint');
    if (hint) {
      const text = T(ORB_HINTS[next] || ORB_HINTS.idle);
      if (hint.textContent !== text) hint.textContent = text;
      hint.dataset.state = next;
    }
  }

  function setOrbLevel(level) {
    if (orb.plan) orb.plan.setLevel(level);
  }

  function voiceField() {
    if (S.plan && S.plan.open) return $('#planInput');
    if (S.view === 'team') {
      const teamInput = $('#teamChatInput');
      if (teamInput) return teamInput;
    }
    return $('#input');
  }

  function startVoice() {
    call('voice_toggle').then(function (res) {
      if (res && res.ok === false && res.error) toast(res.error);
    });
  }

  /* 录音时麦克风按钮切换为停止方块，同步无障碍提示；结束后恢复为语音输入 */
  function syncVoiceButtonLabel(active) {
    const titleKey = active ? '结束语音输入' : '语音输入（本地识别）';
    const ariaKey = active ? '结束语音输入' : '语音输入';
    ['#voiceBtn', '#teamVoiceBtn'].forEach(function (sel) {
      const btn = $(sel);
      if (!btn) return;
      btn.setAttribute('data-i18n-title', titleKey);
      btn.setAttribute('data-i18n-aria', ariaKey);
      btn.title = T(titleKey);
      btn.setAttribute('aria-label', T(ariaKey));
    });
  }

  function stopVoiceCapture() {
    if (!S.voiceActive || S.voiceStopping || S.voiceBusy) return;
    S.voiceStopping = true;
    call('voice_toggle').then(function (res) {
      if (res && res.ok === false && res.error) {
        S.voiceStopping = false;
        toast(res.error);
      }
    });
  }

  function applyVoiceLevel(level, bands) {
    S.voiceLevel = Math.max(0, Math.min(1, Number(level) || 0));
    if (bands && bands.length) S.voiceBands = bands.slice(0, 9);
    setOrbLevel(S.voiceLevel);
    if (S.voicePill) S.voicePill.setLevel(S.voiceLevel, S.voiceBands);
    if (S.teamVoicePill) S.teamVoicePill.setLevel(S.voiceLevel, S.voiceBands);
  }

  function enterVoiceMode() {
    if (S.voiceActive) return;
    const input = voiceField();
    if (!input) return;
    const composer = input.closest('.composer') || $('#composer');
    S.voiceActive = true;
    S.voiceStopping = false;
    S.voiceBusy = false;
    S.voiceFieldEl = input;
    S.voiceBase = input.value || '';
    S.voicePartial = '';
    S.voiceStart = Date.now();
    S.voiceLevel = 0;
    S.voiceBands = [];
    // 规划工作区里语音识别结果直接发送，不经过输入框，因此不锁定输入
    if (input.id !== 'planInput') input.readOnly = true;
    if (composer) composer.classList.add('voice-mode');
    syncVoiceButtonLabel(true);
    [S.voicePill, S.teamVoicePill].forEach(function (pill) {
      if (!pill) return;
      pill.setBusy(false);
      pill.setListening(true);
    });
    setComposerBusy(!!S.streaming);
    if (input.id === 'teamChatInput') setTeamComposerBusy(false);
    setOrbState('listening');
    if (input.id === 'planInput') autoGrowPlan(); else autoGrowField(input);
  }

  function exitVoiceMode() {
    S.voiceActive = false;
    S.voiceStopping = false;
    S.voiceBusy = false;
    S.voiceStart = 0;
    S.voiceLevel = 0;
    S.voiceBands = [];
    // 只恢复本次录音实际占用的输入框，避免规划语音结束后主输入框或规划输入框被永久锁定
    const field = S.voiceFieldEl;
    S.voiceFieldEl = null;
    const composer = (field && field.closest('.composer')) || $('#composer');
    if (composer) composer.classList.remove('voice-mode');
    syncVoiceButtonLabel(false);
    [S.voicePill, S.teamVoicePill].forEach(function (pill) {
      if (!pill) return;
      pill.setBusy(false);
      pill.setListening(false);
    });
    if (field) field.readOnly = false;
    if (field && field.id === 'planInput') autoGrowPlan();
    else if (field) autoGrowField(field);
    else autoGrow();
    setComposerBusy(!!S.streaming);
    setTeamComposerBusy(false);
    setOrbLevel(0);
    setOrbState('idle');
  }

  function handleVoiceState(evt) {
    if (evt.target === 'quick') return;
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
      S.voiceBusy = true;
      if (S.voicePill) S.voicePill.setBusy(true);
      if (S.teamVoicePill) S.teamVoicePill.setBusy(true);
      setComposerBusy(!!S.streaming);
      applyVoiceLevel(0.1);
      setOrbState('thinking');
    }
  }

  function handleVoicePartial(text) {
    if (!S.voiceActive) return;
    S.voicePartial = String(text || '');
    // 规划工作区以语音为主：识别中的文字不写入输入框，最终结果直接发送给模型
    if (S.plan.open) return;
    const input = voiceField();
    if (!input) return;
    input.value = S.voiceBase + S.voicePartial;
    autoGrowField(input);
  }

  function insertVoiceText(text) {
    const clean = String(text || '').trim();
    if (!clean) return;
    // 规划工作区：识别完成后直接发送，不再经过输入框
    if (S.plan && S.plan.open) {
      exitVoiceMode();
      if (S.plan.running) { toast(T('正在规划，请稍候')); return; }
      const ta = $('#planInput');
      const draft = ta ? String(ta.value || '').trim() : '';
      if (ta) { ta.value = ''; autoGrowPlan(); }
      sendPlanText(draft ? (draft + ' ' + clean) : clean);
      return;
    }
    const input = voiceField();
    if (!input) return;
    if (S.voiceActive) {
      input.value = S.voiceBase + text;
      autoGrowField(input);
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
    autoGrowField(input);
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
      if (S.settings && effortIndex(S.settings.reasoning_effort) === effortLevels().length - 1 &&
          S.promptLight) {
        S.promptLight.charge(0.38);
      }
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

    if (window.NexusPromptBar) {
      S.sendGlyph = window.NexusPromptBar.sendGlyph($('#sendBtn'));
      S.promptLight = window.NexusPromptBar.light($('#composerLight'));
      S.teamSendGlyph = window.NexusPromptBar.sendGlyph($('#teamChatSendBtn'));
      S.teamPromptLight = window.NexusPromptBar.light($('#teamComposerLight'));
    }
    $('#sendBtn').addEventListener('click', function () {
      if (S.voiceActive) { stopVoiceCapture(); return; }
      if (S.streaming) { call('stop'); return; }
      sendText($('#input').value);
    });
    $('#shotBtn').addEventListener('click', function () { capture(); });
    $('#regionBtn').addEventListener('click', function () { capture('region'); });
    if (window.NexusVoicePill) {
      S.voicePill = window.NexusVoicePill.create($('#voiceBtn'), {
        size: 28,
        onStart: function () { startVoice(); },
        onStop: function (reason) {
          // 原版入口：录音中麦克风变为停止方块，点击/松开/失焦均可结束录音；发送键方块入口同样保留
          if (reason === 'blur' || reason === 'tap' || reason === 'release' || reason === 'key') {
            stopVoiceCapture();
          }
        },
        onCancel: function () {
          call('voice_cancel');
          exitVoiceMode();
        },
      });
      if ($('#teamVoiceBtn')) {
        S.teamVoicePill = window.NexusVoicePill.create($('#teamVoiceBtn'), {
          size: 28,
          onStart: function () { startVoice(); },
          onStop: function (reason) {
            if (reason === 'blur' || reason === 'tap' || reason === 'release' || reason === 'key') {
              stopVoiceCapture();
            }
          },
          onCancel: function () {
            call('voice_cancel');
            exitVoiceMode();
          },
        });
      }
    }
    const orbPlan = $('#orbPlan');
    if (orbPlan) orbPlan.addEventListener('click', startVoice);
    window.addEventListener('resize', orbResize);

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
    const effortBtn = $('#effortBtn');
    if (effortBtn) {
      effortBtn.addEventListener('click', function (e) {
        e.stopPropagation();
        const menu = $('#effortMenu');
        if (menu && !menu.hidden) { closeMenus(); return; }
        openEffortMenu();
      });
    }
    // 主输入框与规划页各有一条思考等级滑块
    Array.prototype.forEach.call(document.querySelectorAll('.prompt-bar__effort-track'), function (track) {
      const pickFromClientX = function (clientX) {
        const rect = track.getBoundingClientRect();
        const k = (clientX - rect.left - 14) / Math.max(1, rect.width - 28);
        const position = Math.max(0, Math.min(1, k));
        track.style.setProperty('--pb-drag', String(position));
        const key = effortKeyAt(Math.round(position * (effortLevels().length - 1)));
        if (((S.settings && S.settings.reasoning_effort) || 'high') !== key) {
          setEffort(key, { silent: true });
        }
      };
      track.addEventListener('pointerdown', function (e) {
        if (e.button !== 0 || !e.isPrimary) return;
        e.preventDefault();
        try { track.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
        try { track.focus({ preventScroll: true }); } catch (err) { /* ignore */ }
        pickFromClientX(e.clientX);
      });
      track.addEventListener('pointermove', function (e) {
        if (typeof track.hasPointerCapture === 'function' &&
            !track.hasPointerCapture(e.pointerId)) return;
        pickFromClientX(e.clientX);
      });
      const endEffortDrag = function () {
        track.style.removeProperty('--pb-drag');
        renderEffortUI();
      };
      track.addEventListener('lostpointercapture', endEffortDrag);
      track.addEventListener('pointercancel', endEffortDrag);
      track.addEventListener('keydown', function (e) {
        const current = (S.settings && S.settings.reasoning_effort) || 'high';
        let next = null;
        if (e.key === 'ArrowRight' || e.key === 'ArrowUp') next = effortIndex(current) + 1;
        else if (e.key === 'ArrowLeft' || e.key === 'ArrowDown') next = effortIndex(current) - 1;
        else if (e.key === 'Home') next = 0;
        else if (e.key === 'End') next = effortLevels().length - 1;
        else if (e.key === 'Escape' || e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          e.stopPropagation();
          const host = track.closest('.composer') || track.closest('#planEffortMenu');
          closeMenus();
          const input = host ? host.querySelector('textarea') : $('#input');
          if (input) input.focus();
          return;
        }
        if (next === null) return;
        e.preventDefault();
        const key = effortKeyAt(next);
        if (key !== current) setEffort(key, { silent: true });
        renderEffortUI();
      });
    });
    renderEffortUI();
    const planModelBtn = $('#planModelPill');
    if (planModelBtn) {
      planModelBtn.addEventListener('click', function (e) {
        e.stopPropagation();
        const menu = $('#planModelMenu');
        if (menu && !menu.hidden) { closeMenus(); return; }
        closeMenus();
        renderModelMenu();
        if (menu) menu.hidden = false;
        syncMenuButtons();
      });
    }
    const planEffortBtn = $('#planEffortBtn');
    if (planEffortBtn) {
      planEffortBtn.addEventListener('click', function (e) {
        e.stopPropagation();
        const menu = $('#planEffortMenu');
        if (menu && !menu.hidden) { closeMenus(); return; }
        openEffortMenu('plan');
      });
    }
    document.addEventListener('mousedown', function (e) {
      if (!e.target.closest('.composer') && !e.target.closest('.plan-head-controls')) closeMenus();
      const effortMenu = $('#effortMenu');
      if (effortMenu && !effortMenu.hidden &&
          !e.target.closest('#effortMenu') && !e.target.closest('#effortBtn')) {
        closeMenus();
      }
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
    document.addEventListener('click', function (e) {
      const btn = e.target && e.target.closest ? e.target.closest('.md-code-copy') : null;
      if (!btn) return;
      const block = btn.closest('.md-code-block');
      const code = block ? block.querySelector('code') : null;
      if (code) copyText(code.textContent || '');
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

    if ($('#saveBtn')) $('#saveBtn').addEventListener('click', saveSettings);
    bindLiveSettings();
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
      if (S.profile) { S.profile.avatar = 'default'; S.profile.avatarData = ''; }
      paintAvatar($('#profilePreview'), '', false);
      saveProfileNow().then(function (res) {
        if (res) toast(T('已使用默认头像'));
      });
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
        if (S.profile) { S.profile.avatar = 'custom'; S.profile.avatarData = data; }
        paintAvatar($('#profilePreview'), data, true);
        saveProfileNow().then(function (res) {
          if (res) {
            if (S.profileDraft) S.profileDraft.avatarData = '';
            toast(T('头像已更新'));
          }
        });
      }, function (reason) {
        if (reason === 'size') toast(T('图片不能超过 8MB'));
        else if (reason === 'type') toast(T('仅支持 PNG / JPG / WebP 图片'));
        else toast(T('无法读取这张图片'));
      });
      input.value = '';
    });
    Array.prototype.slice.call(document.querySelectorAll('#accentPicker .color-choice')).forEach(function (btn) {
      btn.addEventListener('click', function () {
        const color = btn.dataset.color;
        if (color === S.accent) return;
        setAccent(color);
        patchSettings({ accent: color }, {
          silent: true,
          onFail: function () { setAccent((S.settings && S.settings.accent) || 'blue'); },
        });
      });
    });
    $('#setContextPreset').addEventListener('change', function () {
      S.contextLimit = contextLimitValue();
      updateContextUsage();
      updateStatusBar();
      patchSettings({ context_limit: S.contextLimit }, {
        silent: true,
        onFail: function () {
          const el = $('#setContextPreset');
          if (el) el.value = String(Number((S.settings && S.settings.context_limit) || 131072) >= 600000 ? 1048576 : 131072);
          S.contextLimit = contextLimitValue();
          updateContextUsage();
          updateStatusBar();
        },
      });
    });
    $('#compressNowBtn').addEventListener('click', compressNow);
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
      if (res && res.ok) {
        $('#setOut').value = res.path;
        patchSettings({ output_dir: res.path }, {
          silent: true,
          onFail: function () { if (S.settings) $('#setOut').value = S.settings.output_dir || ''; },
        });
      }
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
        if (S.plan.open) { e.preventDefault(); closePlanWorkspace(); return; }
        closeMenus();
        closeTrigger();
      }
      if (e.key === 'F11') { e.preventDefault(); playWinAnim(); call('win', 'fullscreen'); }
      if (S.plan.open) return;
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
    bindPlanWorkspace();
    bindComputerWorkspace();
    bindTeamWorkspace();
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

  /* ---------------- 规划工作区（全屏预规划对话） ---------------- */
  const PLAN_SPARK_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3.5l1.9 4.6 4.6 1.9-4.6 1.9L12 16.5l-1.9-4.6L5.5 10l4.6-1.9z"/><path d="M18.5 15.5l.8 1.9 1.9.8-1.9.8-.8 1.9-.8-1.9-1.9-.8 1.9-.8z"/></svg>';
  const PLAN_SUGGESTIONS = [
    { title: '做一个 SaaS 产品', desc: '业务定位、多租户架构与上线路线',
      prompt: '我想从零规划一个 SaaS 产品，帮我先审查需求、梳理整体架构和开发路线。' },
    { title: '设计一份 AI 架构', desc: '模型服务、数据流与扩展性取舍',
      prompt: '我想设计一套 AI 应用的整体架构，帮我先理清目标、模块划分、数据流和技术选型。' },
    { title: '设计一个推理框架', desc: '调度、批处理、KV 缓存与显存管理',
      prompt: '我想设计一个 LLM 推理框架，帮我先规划架构、核心模块、关键取舍和实现步骤。' },
    { title: '搭建一个数据平台', desc: '采集、存储、计算与治理方案',
      prompt: '我想规划一个数据平台，帮我先梳理目标范围、整体架构、模块划分和实施路线。' },
  ];

  function planEvtMatch(evt) {
    return !!(S.plan.runId && evt && evt.run_id &&
      String(evt.run_id) === String(S.plan.runId));
  }

  function renderPlanSuggestions() {
    const box = $('#planSuggestions');
    if (!box) return;
    box.innerHTML = '';
    PLAN_SUGGESTIONS.forEach(function (item) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'plan-suggest';
      const title = document.createElement('b');
      title.textContent = T(item.title);
      const desc = document.createElement('span');
      desc.textContent = T(item.desc);
      btn.appendChild(title);
      btn.appendChild(desc);
      btn.addEventListener('click', function () { sendPlanText(T(item.prompt)); });
      box.appendChild(btn);
    });
  }

  function renderPlanModel() {
    const el = $('#planModelText');
    const label = modelPillText(false);
    if (el && el.textContent !== label) el.textContent = label;
    const pill = $('#planModelPill');
    if (pill) {
      const effort = effortLabel((S.settings && S.settings.reasoning_effort) || 'high');
      pill.title = T('当前模型') + '：' + label + ' · ' + effort;
      pill.setAttribute('aria-label', T('当前模型') + '：' + label);
    }
  }

  function autoGrowPlan() {
    const ta = $('#planInput');
    if (!ta) return;
    if (!ta.value) { ta.style.height = ''; return; }
    ta.style.height = 'auto';
    ta.style.height = Math.min(ta.scrollHeight, 160) + 'px';
  }

  function scrollPlanBottom(force) {
    const el = $('#planScroll');
    if (!el) return;
    if (!force && !S.plan.stick) return;
    el.scrollTop = el.scrollHeight;
  }

  function planMessageNode(msg, streaming) {
    const wrap = document.createElement('div');
    wrap.className = 'plan-msg ' + (msg.role === 'user' ? 'user' : 'assistant') +
      (streaming ? ' streaming' : '');
    if (msg.role === 'user') {
      const bubble = document.createElement('div');
      bubble.className = 'plan-bubble';
      bubble.textContent = msg.content || '';
      wrap.appendChild(bubble);
      return wrap;
    }
    const avatar = document.createElement('div');
    avatar.className = 'plan-avatar';
    avatar.innerHTML = PLAN_SPARK_SVG;
    wrap.appendChild(avatar);
    const body = document.createElement('div');
    body.className = 'plan-msg-body';
    const reason = document.createElement('details');
    reason.className = 'plan-reasoning';
    reason.hidden = true;
    const reasonSummary = document.createElement('summary');
    reasonSummary.textContent = T('思考过程');
    const reasonText = document.createElement('div');
    reasonText.className = 'reasoning-text';
    reason.appendChild(reasonSummary);
    reason.appendChild(reasonText);
    body.appendChild(reason);
    const reasoning = String(msg.reasoning || '').trim();
    if (reasoning) {
      reason.hidden = false;
      reasonText.textContent = reasoning;
    }
    const content = String(msg.content || '');
    if (!(streaming && !content)) {
      const md = document.createElement('div');
      md.className = 'md';
      md.innerHTML = renderMarkdown(content) +
        (streaming ? '<span class="plan-caret"></span>' : '');
      body.appendChild(md);
    }
    if (!streaming && content) {
      const actions = document.createElement('div');
      actions.className = 'plan-msg-actions';
      const copy = document.createElement('button');
      copy.type = 'button';
      copy.className = 'mini-btn';
      copy.textContent = T('复制');
      copy.addEventListener('click', function () { copyText(content); });
      actions.appendChild(copy);
      if (msg.stopped) {
        const note = document.createElement('span');
        note.className = 'plan-stopped';
        note.textContent = T('已停止');
        actions.appendChild(note);
      }
      body.appendChild(actions);
    }
    wrap.appendChild(body);
    return wrap;
  }

  function planErrorNode(error) {
    const box = document.createElement('div');
    box.className = 'plan-error';
    const title = document.createElement('div');
    title.className = 'plan-error-title';
    title.textContent = error.message || T('规划失败');
    box.appendChild(title);
    if (error.hint) {
      const hint = document.createElement('div');
      hint.className = 'plan-error-hint';
      hint.textContent = error.hint;
      box.appendChild(hint);
    }
    if (error.detail && S.settings.show_api_errors !== false) {
      const detail = document.createElement('details');
      const summary = document.createElement('summary');
      summary.textContent = error.status ? 'HTTP ' + error.status : 'API';
      const pre = document.createElement('pre');
      pre.textContent = String(error.detail);
      detail.appendChild(summary);
      detail.appendChild(pre);
      box.appendChild(detail);
    }
    return box;
  }

  function schedulePlanRender() {
    if (!S.plan.open) return;
    if (S.plan.renderRaf) return;
    S.plan.renderRaf = requestAnimationFrame(function () {
      S.plan.renderRaf = 0;
      renderPlanWorkspace(false);
    });
  }

  function applyPlanDocuments(items, replace) {
    const list = Array.isArray(items) ? items : [];
    if (replace) S.plan.documents = [];
    list.forEach(function (doc) {
      if (!doc || !doc.path) return;
      const idx = S.plan.documents.findIndex(function (item) {
        return item && item.path === doc.path;
      });
      if (idx >= 0) S.plan.documents[idx] = doc;
      else S.plan.documents.push(doc);
    });
  }

  function planDocsNode() {
    const box = document.createElement('div');
    box.className = 'plan-docs';
    const title = document.createElement('div');
    title.className = 'plan-docs-title';
    title.textContent = T('已写入默认工作区');
    box.appendChild(title);
    S.plan.documents.forEach(function (doc) {
      const row = document.createElement('button');
      row.type = 'button';
      row.className = 'plan-doc';
      row.title = doc.path || '';
      const name = document.createElement('span');
      name.className = 'plan-doc-name';
      name.textContent = doc.name || '文档';
      const size = document.createElement('span');
      size.className = 'plan-doc-size';
      const kb = Math.max(1, Math.round((Number(doc.bytes) || 0) / 1024));
      size.textContent = kb + ' KB';
      row.appendChild(name);
      row.appendChild(size);
      row.addEventListener('click', function () {
        copyText(doc.path || '');
        toast(T('已复制文档路径'));
      });
      box.appendChild(row);
    });
    return box;
  }

  function disposePlanStream() {
    if (S.plan.streamNode && S.plan.streamNode._thoughtTl) {
      try { S.plan.streamNode._thoughtTl.destroy(); } catch (err) { /* ignore */ }
      S.plan.streamNode._thoughtTl = null;
    }
  }

  function updatePlanStreamNode(node, text, reasoning) {
    if (!node) return;
    const body = node.querySelector('.plan-msg-body');
    if (!body) return;
    // ThoughtLine 思考动画：位于消息体顶部，进入回答后收束为「已思考 + 用时」
    let host = node._thoughtHost;
    if (!host || !host.isConnected) {
      host = document.createElement('div');
      host.className = 'plan-thought';
      host.hidden = true;
      body.insertBefore(host, body.firstChild);
      node._thoughtHost = host;
      node._thoughtTl = null;
    }
    if (!text) {
      if (window.NexusThoughtLine) {
        if (node._thoughtTl && !node._thoughtTl.isWorking()) {
          // 工具调用后的新一轮思考：重置计时并从 0 开始
          node._thoughtTl.destroy();
          node._thoughtTl = null;
        }
        if (!node._thoughtTl) {
          host.hidden = false;
          host.innerHTML = '';
          node._thoughtTl = window.NexusThoughtLine.create(host, thoughtOptions());
        }
      }
    } else if (node._thoughtTl && node._thoughtTl.isWorking()) {
      node._thoughtTl.setWorking(false);
    }
    let reason = body.querySelector('.plan-reasoning');
    if (!reason) {
      reason = document.createElement('details');
      reason.className = 'plan-reasoning';
      reason.hidden = true;
      const summary = document.createElement('summary');
      summary.textContent = T('思考过程');
      const rt = document.createElement('div');
      rt.className = 'reasoning-text';
      reason.appendChild(summary);
      reason.appendChild(rt);
      const anchor = (host && host.parentNode === body) ? host.nextSibling : body.firstChild;
      body.insertBefore(reason, anchor);
    }
    const reasonStr = String(reasoning || '');
    if (reasonStr) {
      reason.hidden = false;
      const rt = reason.querySelector('.reasoning-text');
      if (rt && rt.textContent !== reasonStr) rt.textContent = reasonStr;
    } else {
      reason.hidden = true;
    }
    if (!text) {
      const oldMd = body.querySelector('.md');
      if (oldMd) oldMd.remove();
      if (!window.NexusThoughtLine && !body.querySelector('.plan-thinking')) {
        const thinking = document.createElement('div');
        thinking.className = 'plan-thinking';
        thinking.innerHTML = '<i></i><i></i><i></i><span>' +
          esc(T('正在思考…')) + '</span>';
        body.appendChild(thinking);
      }
      return;
    }
    const oldThink = body.querySelector('.plan-thinking');
    if (oldThink) oldThink.remove();
    let md = body.querySelector('.md');
    if (!md) {
      md = document.createElement('div');
      md.className = 'md';
      body.appendChild(md);
    }
    md.innerHTML = renderMarkdown(text) + '<span class="plan-caret"></span>';
  }

  function planAskNode(ask) {
    const wrap = document.createElement('div');
    wrap.className = 'plan-ask';
    const answered = !!ask.answered;
    if (answered) {
      // 回答后自动收起为一行摘要，点击可展开回看问题
      const fold = document.createElement('details');
      fold.className = 'plan-ask-fold';
      const summary = document.createElement('summary');
      const skipped = ask.answered === T('已跳过') || ask.answered === '已跳过';
      summary.textContent = skipped ? T('已跳过') : (T('已回答：') + ask.answered);
      const body = document.createElement('div');
      body.className = 'plan-ask-fold-body';
      body.textContent = ask.question || '';
      fold.appendChild(summary);
      fold.appendChild(body);
      wrap.appendChild(fold);
      return wrap;
    }
    const bubble = document.createElement('div');
    bubble.className = 'bubble ask-inline';
    bubble.dataset.nxSlot = 'plan.ask.inline';
    const q = document.createElement('div');
    q.className = 'ask-inline-q';
    q.textContent = ask.question || T('需要你的回答');
    bubble.appendChild(q);
    const opts = document.createElement('div');
    opts.className = 'ask-options';
    (ask.options || []).forEach(function (text) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'ask-option';
      btn.textContent = text;
      btn.addEventListener('click', function () { replyPlanAsk(ask, text); });
      opts.appendChild(btn);
    });
    if (opts.children.length) bubble.appendChild(opts);
    let input = null;
    if (ask.allow_text !== false) {
      const row = document.createElement('div');
      row.className = 'ask-input-row';
      input = document.createElement('input');
      input.className = 'ask-input';
      input.placeholder = T('也可以直接输入回答…');
      const submit = document.createElement('button');
      submit.type = 'button';
      submit.className = 'ask-send';
      submit.title = T('发送回答');
      submit.setAttribute('aria-label', T('发送回答'));
      submit.innerHTML = '<svg class="prompt-bar__glyph" viewBox="0 0 24 24" fill="currentColor" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M12 4L19 11L12.35 11L12.35 20L11.65 20L11.65 11L5 11Z"></path></svg>';
      const sendTextAnswer = function () {
        const val = String(input.value || '').trim();
        if (!val) return;
        replyPlanAsk(ask, val);
      };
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
    }
    const skip = document.createElement('button');
    skip.type = 'button';
    skip.className = 'ask-skip';
    skip.textContent = T('跳过');
    skip.addEventListener('click', function () { replyPlanAsk(ask, null); });
    bubble.appendChild(skip);
    wrap.appendChild(bubble);
    if (input) setTimeout(function () { if (input.isConnected) input.focus(); }, 40);
    return wrap;
  }

  function replyPlanAsk(ask, answer) {
    if (!ask || ask.answered) return;
    ask.answered = answer === null ? '已跳过' : String(answer);
    renderPlanWorkspace(false);
    const payload = answer === null
      ? { id: ask.id, cancelled: true }
      : { id: ask.id, answer: String(answer) };
    call('ask_reply', payload).then(function (res) {
      if (res && res.ok === false && res.error) toast(res.error);
    });
  }

  function renderPlanWorkspace(forceScroll) {
    const thread = $('#planThread');
    const hero = $('#planHero');
    if (!thread) return;
    const runningEl = $('#planRunning');
    const has = S.plan.messages.length > 0 || S.plan.running ||
      !!S.plan.draft || !!S.plan.error || S.plan.documents.length > 0 || !!S.plan.ask;
    if (hero) hero.hidden = has;
    thread.hidden = !has;
    const docSig = S.plan.documents.map(function (doc) {
      return doc && doc.path;
    }).join('|');
    const askSig = S.plan.ask
      ? (String(S.plan.ask.id || '') + '|' + String(S.plan.ask.answered || ''))
      : '';
    if (has) {
      // 流式输出期间只更新最后一条草稿节点，避免整段对话重建导致画面抖动
      const rebuild = S.plan.renderedCount !== S.plan.messages.length ||
        S.plan.renderedError !== !!S.plan.error ||
        S.plan.renderedDocs !== docSig ||
        S.plan.renderedAsk !== askSig ||
        S.plan.renderedRunning !== S.plan.running;
      if (rebuild) {
        disposePlanStream();
        thread.innerHTML = '';
        S.plan.messages.forEach(function (msg) {
          thread.appendChild(planMessageNode(msg, false));
        });
        S.plan.streamNode = null;
        if (S.plan.running) {
          S.plan.streamNode = planMessageNode({
            role: 'assistant', content: S.plan.draft || '',
            reasoning: S.plan.reasoning || '',
          }, true);
          thread.appendChild(S.plan.streamNode);
          updatePlanStreamNode(S.plan.streamNode, S.plan.draft || '', S.plan.reasoning || '');
        }
        if (S.plan.ask) thread.appendChild(planAskNode(S.plan.ask));
        if (S.plan.error) thread.appendChild(planErrorNode(S.plan.error));
        if (S.plan.documents.length) thread.appendChild(planDocsNode());
        S.plan.renderedCount = S.plan.messages.length;
        S.plan.renderedError = !!S.plan.error;
        S.plan.renderedDocs = docSig;
        S.plan.renderedAsk = askSig;
        S.plan.renderedRunning = S.plan.running;
      } else if (S.plan.running) {
        updatePlanStreamNode(S.plan.streamNode, S.plan.draft || '', S.plan.reasoning || '');
      }
    } else {
      disposePlanStream();
      thread.innerHTML = '';
      S.plan.streamNode = null;
      S.plan.renderedCount = -1;
      S.plan.renderedError = false;
      S.plan.renderedDocs = '';
      S.plan.renderedAsk = '';
      S.plan.renderedRunning = false;
    }
    if (runningEl) runningEl.hidden = !S.plan.running;
    const sendBtn = $('#planSendBtn');
    if (sendBtn) sendBtn.hidden = S.plan.running;
    const stopBtn = $('#planStopBtn');
    if (stopBtn) stopBtn.hidden = !S.plan.running;
    const resetBtn = $('#planResetBtn');
    if (resetBtn) resetBtn.disabled = !has;
    const carryBtn = $('#planCarryBtn');
    if (carryBtn) carryBtn.disabled = !S.plan.documents.length || S.plan.running;
    if (forceScroll) S.plan.stick = true;
    const scroller = $('#planScroll');
    if (!has && scroller) scroller.scrollTop = 0;
    else scrollPlanBottom(!!forceScroll || S.plan.stick);
  }

  async function openPlanWorkspace() {
    closeMenus();
    const ws = $('#planWorkspace');
    if (!ws) return;
    S.plan.open = true;
    if (sideGooey.nav) sideGooey.nav.setActive(1);
    // 直接替换主对话区：隐藏普通视图，仅显示规划区；左侧栏与右侧栏保持可用
    ['chat', 'history', 'settings', 'computer', 'team'].forEach(function (v) {
      const el = $('#view' + v.charAt(0).toUpperCase() + v.slice(1));
      if (el) el.hidden = true;
    });
    ws.hidden = false;
    ws.setAttribute('aria-hidden', 'false');
    renderPlanModel();
    // 规划区与主对话共用同一份模型与思考等级配置：打开时同步后端最新设置。
    call('settings_get').then(function (settings) {
      if (!S.plan.open || !settings || settings.error) return;
      S.settings = settings;
      syncEffortSelect(S.settings);
      syncModelMenu();
      renderPlanModel();
    });
    renderPlanSuggestions();
    S.plan.stick = true;
    renderPlanWorkspace(true);
    orbResize();
    if (!S.plan.loaded) {
      const seq = ++S.plan.openSeq;
      const st = await call('plan_state');
      if (st && st.ok) {
        if (S.plan.open && S.plan.openSeq === seq && !S.plan.localTouched) {
          S.plan.messages = Array.isArray(st.messages) ? st.messages : [];
          S.plan.running = !!st.running;
          S.plan.runId = st.run_id || '';
          S.plan.draft = st.draft || '';
          S.plan.reasoning = st.reasoning || '';
          S.plan.documents = Array.isArray(st.documents) ? st.documents : [];
          S.plan.ask = (st.ask && st.ask.id) ? {
            id: st.ask.id, question: st.ask.question || '',
            options: Array.isArray(st.ask.options) ? st.ask.options : [],
            allow_text: st.ask.allow_text !== false, answered: '',
          } : null;
          S.plan.error = (st.error && (st.error.message || st.error.hint)) ? st.error : null;
          S.plan.loaded = true;
          renderPlanWorkspace(true);
        } else {
          S.plan.loaded = true;
        }
      }
    }
    setTimeout(function () {
      if (!S.plan.open) return;
      const ta = $('#planInput');
      if (ta) ta.focus();
    }, 40);
  }

  function closePlanWorkspace() {
    if (!S.plan.open) return;
    closeMenus();
    // 规划语音的结果只能落在规划输入框；退出规划时先结束正在进行的录音，
    // 避免识别结果被写到主对话输入框。
    if (S.voiceActive) call('voice_toggle');
    S.plan.open = false;
    if (sideGooey.nav) sideGooey.nav.setActive(S.view === 'computer' ? 2 : (S.view === 'team' ? 3 : 0));
    const ws = $('#planWorkspace');
    if (ws) { ws.hidden = true; ws.setAttribute('aria-hidden', 'true'); }
    // 恢复当前视图显示（规划区退出后回到原主对话/历史/设置/电脑控制/Agent Team 视图）
    const view = S.view || 'chat';
    ['chat', 'history', 'settings', 'computer', 'team'].forEach(function (v) {
      const el = $('#view' + v.charAt(0).toUpperCase() + v.slice(1));
      if (el) el.hidden = v !== view;
    });
    if (S.view === 'chat') {
      setTimeout(function () { const input = $('#input'); if (input) input.focus(); }, 30);
    }
    if (view === 'computer') loadComputerWorkspace();
    if (view === 'team') loadTeamWorkspace();
  }

  async function sendPlanText(preset) {
    if (S.plan.running) return;
    const ta = $('#planInput');
    const text = String(typeof preset === 'string' ? preset : (ta ? ta.value : '')).trim();
    if (!text) { if (ta) ta.focus(); return; }
    if (text.length > 8000) { toast(T('规划消息最多 8000 字')); return; }
    if (ta && typeof preset !== 'string') { ta.value = ''; autoGrowPlan(); }
    S.plan.localTouched = true;
    S.plan.loaded = true;
    const runId = 'plan-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 6);
    S.plan.runId = runId;
    S.plan.running = true;
    S.plan.draft = '';
    S.plan.reasoning = '';
    S.plan.ask = null;
    S.plan.error = null;
    S.plan.stick = true;
    S.plan.messages.push({
      id: 'local-' + runId, role: 'user', content: text, at: Date.now() / 1000,
    });
    renderPlanWorkspace(true);
    setOrbState('thinking');
    const res = await call('plan_chat', { text: text, run_id: runId });
    if (!res || !res.ok) {
      if (S.plan.runId === runId) {
        S.plan.running = false;
        S.plan.runId = '';
        S.plan.error = {
          message: (res && res.error) || T('发送失败'),
          hint: (res && res.hint) || '',
        };
        renderPlanWorkspace(true);
      }
    }
  }

  async function stopPlanChat() {
    if (!S.plan.running) return;
    const res = await call('plan_stop');
    if (res && !res.ok && res.error) toast(res.error);
  }

  async function resetPlanWorkspace() {
    const busy = S.plan.running || S.plan.messages.length > 0 ||
      !!S.plan.draft || !!S.plan.error || S.plan.documents.length > 0 || !!S.plan.ask;
    if (busy && !window.confirm(T('清空当前规划对话？'))) return;
    S.plan.runId = '';
    S.plan.running = false;
    S.plan.messages = [];
    S.plan.draft = '';
    S.plan.reasoning = '';
    S.plan.ask = null;
    S.plan.error = null;
    S.plan.documents = [];
    S.plan.loaded = true;
    S.plan.localTouched = true;
    S.plan.stick = true;
    renderPlanWorkspace(true);
    setOrbState('idle');
    await call('plan_reset');
    toast(T('已清空规划对话'));
    setTimeout(function () {
      const ta = $('#planInput');
      if (ta && S.plan.open) ta.focus();
    }, 30);
  }

  function carryPlanToChat() {
    // 只带入规划文档，不带入规划对话上下文：主对话完全以文档为准
    const docs = S.plan.documents || [];
    if (!docs.length) {
      toast(T('还没有可带入的规划文档，先让模型生成三份规划文档'));
      return;
    }
    const order = ['架构设计文档', '进度文档', '开发规划文档'];
    const rank = function (doc) {
      const name = String((doc && (doc.name || doc.path)) || '').replace(/\.md$/i, '');
      const idx = order.indexOf(name);
      return idx >= 0 ? idx : order.length;
    };
    const sorted = docs.slice().sort(function (a, b) { return rank(a) - rank(b); });
    const lines = sorted.map(function (doc) {
      const p = String(doc.path || doc.name || '');
      return '- ' + (/\s/.test(p) ? '@"' + p + '"' : (doc.path ? '@' + p : p));
    }).join('\n');
    const text = T('请严格按照以下规划文档执行（只以文档为准，不带入规划对话上下文）：') +
      '\n' + lines;
    closePlanWorkspace();
    switchView('chat');
    const input = $('#input');
    if (input) {
      const current = String(input.value || '').replace(/\s+$/, '');
      input.value = current ? (current + '\n\n' + text) : text;
      autoGrow();
      setTimeout(function () { input.focus(); }, 30);
    }
    toast(T('三份规划文档已带入主对话，可修改后发送'));
  }

  function bindPlanWorkspace() {
    const closeBtn = $('#planCloseBtn');
    if (closeBtn) closeBtn.addEventListener('click', closePlanWorkspace);
    const resetBtn = $('#planResetBtn');
    if (resetBtn) resetBtn.addEventListener('click', resetPlanWorkspace);
    const carryBtn = $('#planCarryBtn');
    if (carryBtn) carryBtn.addEventListener('click', carryPlanToChat);
    const sendBtn = $('#planSendBtn');
    if (sendBtn) sendBtn.addEventListener('click', function () { sendPlanText(); });
    const stopBtn = $('#planStopBtn');
    if (stopBtn) stopBtn.addEventListener('click', stopPlanChat);
    const input = $('#planInput');
    if (input) {
      input.addEventListener('input', autoGrowPlan);
      input.addEventListener('keydown', function (e) {
        if (e.isComposing || e.keyCode === 229) return;
        if (e.key === 'Enter' && !e.shiftKey) {
          e.preventDefault();
          sendPlanText();
        }
      });
    }
    const scroller = $('#planScroll');
    if (scroller) {
      scroller.addEventListener('scroll', function () {
        S.plan.stick = scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 90;
      });
    }
    renderPlanSuggestions();
  }

  /* ---------------- 电脑控制工作区（灵动岛，实验性） ---------------- */
  const COMPUTER_ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect x="3.5" y="4.5" width="17" height="11.5" rx="2.6" opacity=".55"/><rect x="8" y="6.4" width="8" height="2.8" rx="1.4" fill="currentColor" stroke="none"/><path d="M8.5 19.5h7M12 16v3.5" opacity=".8"/></svg>';

  function computerStateLabel(state) {
    if (state === 'waiting') return T('待命聆听');
    if (state === 'listening') return T('聆听中');
    if (state === 'thinking') return T('处理中');
    if (state === 'acting') return T('执行中');
    return T('空闲');
  }

  function computerIslandHint(state) {
    if (state === 'waiting') return T('持续聆听中，点击结束');
    if (state === 'listening') return T('正在聆听，再次点击立即发送');
    if (state === 'thinking' || state === 'acting') return T('正在处理，说话可打断或点击取消');
    return T('点击说话');
  }

  function applyComputerState(state) {
    const next = ['idle', 'waiting', 'listening', 'thinking', 'acting'].indexOf(state) >= 0 ? state : 'idle';
    S.computer.state = next;
    const pill = $('#computerState');
    if (pill) pill.dataset.state = next;
    const text = $('#computerStateText');
    if (text) text.textContent = computerStateLabel(next);
    const btn = $('#computerIslandBtn');
    if (btn) {
      btn.dataset.state = next;
      btn.setAttribute('aria-label', computerIslandHint(next));
    }
    const hint = $('#computerIslandHint');
    if (hint) hint.textContent = computerIslandHint(next);
    if (next === 'listening') setComputerLive('');
  }

  function computerMessageNode(msg) {
    const wrap = document.createElement('div');
    wrap.className = 'computer-msg ' + (msg.role === 'user' ? 'user' : 'assistant');
    if (msg.role === 'user') {
      const bubble = document.createElement('div');
      bubble.className = 'computer-bubble';
      bubble.textContent = msg.content || '';
      wrap.appendChild(bubble);
      return wrap;
    }
    const avatar = document.createElement('div');
    avatar.className = 'computer-avatar';
    avatar.innerHTML = COMPUTER_ICON_SVG;
    wrap.appendChild(avatar);
    const body = document.createElement('div');
    body.className = 'computer-msg-body';
    const md = document.createElement('div');
    md.className = 'md';
    md.innerHTML = renderMarkdown(String(msg.content || ''));
    body.appendChild(md);
    const actions = document.createElement('div');
    actions.className = 'computer-msg-actions';
    const copy = document.createElement('button');
    copy.type = 'button';
    copy.className = 'mini-btn';
    copy.textContent = T('复制');
    copy.addEventListener('click', function () { copyText(msg.content || ''); });
    actions.appendChild(copy);
    if (msg.stopped) {
      const note = document.createElement('span');
      note.className = 'computer-msg-stopped';
      note.textContent = T('已停止');
      actions.appendChild(note);
    }
    body.appendChild(actions);
    wrap.appendChild(body);
    return wrap;
  }

  function renderComputerContext() {
    const stat = $('#computerCtxStat');
    const btn = $('#computerCompressBtn');
    const ctx = S.computer.context;
    if (stat) {
      if (ctx && ctx.limit) {
        const pct = Math.round(Number(ctx.percent || 0) * 10) / 10;
        stat.hidden = false;
        stat.textContent = TF('上下文已用 {pct}%', { pct: pct });
      } else {
        stat.hidden = true;
      }
    }
    if (btn) {
      btn.disabled = !ctx || !ctx.messages || !!S.computer.running || !!S.computer.compressing;
    }
  }

  const COMPUTER_PALETTE_NAMES = {
    classic: '经典', blue: '冰蓝', green: '极光绿', purple: '霓虹紫',
    orange: '日落橙', pink: '玫瑰粉', white: '月光白',
  };
  const COMPUTER_PREF_KEYS = [
    'mode', 'reasoning_effort', 'thinking_levels', 'thinking_default',
    'context_compress', 'context_limit', 'wake_word', 'perms', 'island_wave_palette',
    'island_recording_support', 'voiceprint',
  ];

  function hexToRgba(hex, alpha) {
    const raw = String(hex || '').replace('#', '').trim();
    if (raw.length !== 6) return '';
    const r = parseInt(raw.slice(0, 2), 16);
    const g = parseInt(raw.slice(2, 4), 16);
    const b = parseInt(raw.slice(4, 6), 16);
    if ([r, g, b].some(function (v) { return isNaN(v); })) return '';
    return 'rgba(' + r + ',' + g + ',' + b + ',' + alpha + ')';
  }

  // 电脑控制工作区的灵动岛复制品与真实灵动岛保持同一套波浪 / 呼吸环配色
  function applyComputerIslandPalette(prefs) {
    const btn = $('#computerIslandBtn');
    if (!btn || !prefs) return;
    const palettes = prefs.wave_palettes || [];
    const targetId = prefs.wave_palette || 'classic';
    let pal = palettes.filter(function (p) { return p.id === targetId; })[0]
      || palettes.filter(function (p) { return p.id === 'classic'; })[0] || palettes[0];
    if (!pal) return;
    const cols = pal.colors || [];
    for (let i = 0; i < 5; i++) {
      btn.style.setProperty('--island-wave-' + (i + 1), cols[i % Math.max(1, cols.length)] || '#7aa7ff');
    }
    const ring = pal.ring || '#7aa7ff';
    btn.style.setProperty('--island-ring', ring);
    btn.style.setProperty('--island-ring-soft', hexToRgba(ring, 0.28));
    btn.dataset.palette = pal.id || targetId;
  }

  function renderComputerSettings() {
    const prefs = S.computer.settings;
    if (!prefs) return;
    applyComputerIslandPalette(prefs);
    const wrap = $('#computerWaveSwatches');
    if (wrap) {
      wrap.innerHTML = '';
      (prefs.wave_palettes || []).forEach(function (pal) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'wave-swatch' + (pal.id === prefs.wave_palette ? ' is-active' : '');
        btn.setAttribute('data-palette', pal.id);
        const dot = document.createElement('span');
        dot.className = 'wave-swatch__dot';
        const cols = (pal.colors || []).slice(0, 4);
        if (cols.length) {
          dot.style.background = 'conic-gradient(' + cols.map(function (c, i) {
            return c + ' ' + (i * 25) + '% ' + ((i + 1) * 25) + '%';
          }).join(',') + ')';
        }
        btn.appendChild(dot);
        const label = document.createElement('span');
        label.textContent = T(COMPUTER_PALETTE_NAMES[pal.id] || pal.id);
        btn.appendChild(label);
        btn.addEventListener('click', function () {
          // 实时设置：复制品先行换色，真实灵动岛随后热更新并自动展开预览
          if (S.computer.settings) {
            S.computer.settings.wave_palette = pal.id;
            applyComputerIslandPalette(S.computer.settings);
          }
          saveComputerSetting({ island_wave_palette: pal.id }, { palette: pal.id });
        });
        wrap.appendChild(btn);
      });
    }
    document.querySelectorAll('#computerModeSeg button').forEach(function (b) {
      b.classList.toggle('is-active', b.getAttribute('data-mode') === prefs.mode);
    });
    const perms = prefs.perms || {};
    const checks = {
      '#computerWakeWord': prefs.wake_word !== false,
      '#computerIslandRecording': prefs.island_recording_support === true,
      '#permDesktop': perms.desktop !== false,
      '#permFsRead': perms.fs_read !== false,
      '#permFsWrite': perms.fs_write !== false,
      '#permShell': perms.shell !== false,
      '#permWeb': perms.web !== false,
      '#computerAutoCompress': prefs.context_compress !== false,
    };
    Object.keys(checks).forEach(function (sel) {
      const el = $(sel);
      if (el) el.checked = !!checks[sel];
    });
    const preset = $('#computerContextPreset');
    if (preset) preset.value = Number(prefs.context_limit || 131072) >= 600000 ? '1048576' : '131072';
    const vp = prefs.voiceprint || {};
    const vpEnabled = $('#computerVoiceprintEnabled');
    if (vpEnabled) vpEnabled.checked = vp.enabled !== false;
    const vpStatus = $('#computerVoiceprintStatus');
    if (vpStatus) {
      if (vp.enrolling) vpStatus.textContent = T('正在录入声纹…');
      else if (vp.enrolled && !vp.model_ready) vpStatus.textContent = T('已录入 · 声纹模型未就绪');
      else if (vp.enrolled) vpStatus.textContent = vp.active ? T('已录入 · 声纹门控生效') : T('已录入 · 当前未启用');
      else vpStatus.textContent = T('未录入声纹，当前不限制说话人');
    }
    const vpEnroll = $('#computerVoiceprintEnroll');
    if (vpEnroll) {
      vpEnroll.disabled = !!vp.enrolling;
      vpEnroll.textContent = vp.enrolling ? T('录入中…') : T('开始，录入您的声纹');
    }
    const vpClear = $('#computerVoiceprintClear');
    if (vpClear) vpClear.disabled = !!vp.enrolling || !vp.enrolled;
    // 电脑控制工作区顶部：未录入声纹时显示「开始，录入您的声纹」入口
    const vpBanner = $('#computerVoiceprintBanner');
    if (vpBanner) {
      vpBanner.hidden = !!vp.enrolled && !vp.enrolling;
      const vpTitle = $('#computerVoiceprintBannerTitle');
      const vpDesc = $('#computerVoiceprintBannerDesc');
      const vpStart = $('#computerVoiceprintStartBtn');
      if (vp.enrolling) {
        if (vpTitle) vpTitle.textContent = T('正在录入声纹…');
        if (vpDesc) vpDesc.textContent = T('请连续说几句话，例如：你好，我是这台电脑的主要使用者');
        if (vpStart) {
          vpStart.disabled = true;
          vpStart.textContent = T('录入中…');
        }
      } else {
        if (vpTitle) vpTitle.textContent = T('还没有录入您的声纹');
        if (vpDesc) vpDesc.textContent = T('录入核心用户声纹后，只识别您的声音，自动过滤其他人说话');
        if (vpStart) {
          vpStart.disabled = false;
          vpStart.textContent = T('开始，录入您的声纹');
        }
      }
    }
    const eff = $('#computerEffort');
    if (eff) {
      const levels = (prefs.thinking_levels && prefs.thinking_levels.length)
        ? prefs.thinking_levels : EFFORT_FALLBACK;
      const current = levels.indexOf(prefs.reasoning_effort) >= 0
        ? prefs.reasoning_effort
        : (levels.indexOf(prefs.thinking_default) >= 0 ? prefs.thinking_default : levels[0]);
      const sig = levels.join(',');
      if (eff.dataset.levels !== sig) {
        eff.innerHTML = '';
        levels.forEach(function (lv) {
          const opt = document.createElement('option');
          opt.value = lv;
          opt.textContent = effortLabel(lv);
          eff.appendChild(opt);
        });
        eff.dataset.levels = sig;
      }
      eff.value = current;
    }
  }

  async function saveComputerSetting(patch, opts) {
    const res = await call('settings_save', patch);
    if (!res || !res.ok) {
      toast((res && res.error) || T('保存失败'));
      loadComputerWorkspace();
      return false;
    }
    toast(T('设置已保存'));
    const settings = res.settings || {};
    if (S.settings) {
      COMPUTER_PREF_KEYS.forEach(function (k) {
        if (settings[k] !== undefined) S.settings[k] = settings[k];
      });
    }
    if (S.computer.settings) {
      COMPUTER_PREF_KEYS.forEach(function (k) {
        if (settings[k] !== undefined) S.computer.settings[k] = settings[k];
      });
      if (opts && opts.palette) S.computer.settings.wave_palette = opts.palette;
      else if (patch.island_wave_palette) S.computer.settings.wave_palette = patch.island_wave_palette;
    }
    if (patch.mode) setMode(patch.mode);
    renderComputerSettings();
    renderComputerContext();
    return true;
  }

  function syncComputerPrefs(settings) {
    if (!settings || !S.computer.settings) return;
    COMPUTER_PREF_KEYS.forEach(function (k) {
      if (settings[k] !== undefined) S.computer.settings[k] = settings[k];
    });
    if (settings.island_wave_palette) S.computer.settings.wave_palette = settings.island_wave_palette;
    applyComputerIslandPalette(S.computer.settings);
    if (S.view === 'computer') renderComputerSettings();
  }

  function switchComputerTab(tab) {
    const next = tab === 'history' ? 'history' : 'settings';
    S.computer.tab = next;
    document.querySelectorAll('.computer-tab').forEach(function (b) {
      const on = b.getAttribute('data-ctab') === next;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    const settingsPanel = $('#computerPanelSettings');
    const historyPanel = $('#computerPanelHistory');
    if (settingsPanel) settingsPanel.hidden = next !== 'settings';
    if (historyPanel) historyPanel.hidden = next !== 'history';
    if (next === 'history') {
      const log = $('#computerLog');
      if (log) log.scrollTop = log.scrollHeight;
    }
  }

  function autoGrowComputerInput() {
    const input = $('#computerInput');
    if (!input) return;
    input.style.height = 'auto';
    input.style.height = Math.min(120, Math.max(38, input.scrollHeight)) + 'px';
  }

  function renderComputerComposer() {
    const input = $('#computerInput');
    const send = $('#computerSendBtn');
    const stop = $('#computerStopBtn');
    const running = !!S.computer.running;
    if (send) send.disabled = running || !String((input && input.value) || '').trim();
    if (stop) stop.hidden = !running;
    renderComputerContext();
  }

  async function sendComputerInput() {
    const input = $('#computerInput');
    if (!input) return;
    const text = String(input.value || '').trim();
    if (!text || S.computer.running) return;
    S.computer.running = true;
    renderComputerComposer();
    const res = await call('computer_send', { text: text });
    if (!res || !res.ok) {
      S.computer.running = false;
      renderComputerComposer();
      toast((res && res.error) || T('发送失败'));
      return;
    }
    input.value = '';
    autoGrowComputerInput();
    switchComputerTab('history');
    setComputerLive(TF('正在执行：{command}', { command: text }));
    scheduleComputerRefresh(360);
  }

  function renderComputerWorkspace() {
    const log = $('#computerLog');
    if (!log) return;
    const msgs = S.computer.messages || [];
    log.querySelectorAll('.computer-msg').forEach(function (n) { n.remove(); });
    const empty = $('#computerEmpty');
    if (empty) empty.hidden = msgs.length > 0;
    if (msgs.length) {
      const frag = document.createDocumentFragment();
      msgs.forEach(function (m) { frag.appendChild(computerMessageNode(m)); });
      log.appendChild(frag);
    }
    const count = $('#computerLogCount');
    if (count) count.textContent = msgs.length ? TF('{n} 条记录', { n: msgs.length }) : '';
    const clearBtn = $('#computerClearBtn');
    if (clearBtn) clearBtn.disabled = !msgs.length || S.computer.running || !!S.computer.compressing;
    renderComputerSettings();
    switchComputerTab(S.computer.tab || 'settings');
    renderComputerComposer();
    applyComputerState(S.computer.state || 'idle');
    if (S.view === 'computer' && S.computer.tab === 'history') log.scrollTop = log.scrollHeight;
  }

  async function loadComputerWorkspace() {
    const res = await call('computer_state');
    if (!res || !res.ok) return;
    S.computer.messages = Array.isArray(res.messages) ? res.messages : [];
    S.computer.running = !!res.running;
    S.computer.active = !!res.active;
    S.computer.mode = String(res.mode || '');
    S.computer.sessionId = Number(res.session_id || 0);
    S.computer.context = res.context || null;
    if (res.settings) S.computer.settings = res.settings;
    S.computer.loaded = true;
    applyComputerState(res.state || 'idle');
    if (S.view === 'computer') renderComputerWorkspace();
    else { renderComputerContext(); renderComputerComposer(); }
  }

  function setComputerLive(text) {
    const live = $('#computerLive');
    const label = $('#computerLiveText');
    if (!live || !label) return;
    const txt = String(text || '').trim();
    S.computer.liveText = txt;
    label.textContent = txt;
    live.hidden = !txt;
  }

  function scheduleComputerRefresh(delay) {
    clearTimeout(S.computer.refreshTimer);
    S.computer.refreshTimer = setTimeout(function () {
      S.computer.refreshTimer = 0;
      if (S.view === 'computer') loadComputerWorkspace();
    }, delay == null ? 240 : delay);
  }

  function bindComputerWorkspace() {
    const island = $('#computerIslandBtn');
    if (island) island.addEventListener('click', function () {
      call('computer_voice_toggle');
    });
    document.querySelectorAll('.computer-tab').forEach(function (b) {
      b.addEventListener('click', function () {
        switchComputerTab(b.getAttribute('data-ctab'));
      });
    });
    document.querySelectorAll('#computerModeSeg button').forEach(function (b) {
      b.addEventListener('click', function () {
        const mode = b.getAttribute('data-mode') || 'supervised';
        if (S.computer.settings && S.computer.settings.mode === mode) return;
        saveComputerSetting({ mode: mode });
      });
    });
    const wake = $('#computerWakeWord');
    if (wake) wake.addEventListener('change', function () {
      saveComputerSetting({ wake_word: !!wake.checked });
    });
    const recording = $('#computerIslandRecording');
    if (recording) recording.addEventListener('change', function () {
      saveComputerSetting({ island_recording_support: !!recording.checked });
    });
    const vpEnabled = $('#computerVoiceprintEnabled');
    if (vpEnabled) vpEnabled.addEventListener('change', function () {
      saveComputerSetting({ voiceprint_enabled: !!vpEnabled.checked });
    });
    async function startVoiceprintEnroll() {
      const vp = (S.computer.settings && S.computer.settings.voiceprint) || {};
      if (vp.enrolling) return;
      const res = await call('voiceprint_enroll');
      if (!res || !res.ok) {
        toast((res && res.error) || T('录入声纹失败'));
        return;
      }
      if (S.computer.settings) {
        S.computer.settings.voiceprint = Object.assign({}, vp, res);
      }
      renderComputerSettings();
      setComputerLive(T('正在录入声纹，请连续说几句话…'));
    }
    const vpEnroll = $('#computerVoiceprintEnroll');
    if (vpEnroll) vpEnroll.addEventListener('click', startVoiceprintEnroll);
    const vpStart = $('#computerVoiceprintStartBtn');
    if (vpStart) vpStart.addEventListener('click', startVoiceprintEnroll);
    const vpClear = $('#computerVoiceprintClear');
    if (vpClear) vpClear.addEventListener('click', async function () {
      if (!window.confirm(T('确定清除已录入的声纹指纹吗？'))) return;
      const res = await call('voiceprint_clear');
      if (!res || !res.ok) {
        toast((res && res.error) || T('清除失败'));
        return;
      }
      if (S.computer.settings) {
        S.computer.settings.voiceprint = Object.assign({}, S.computer.settings.voiceprint || {}, res);
      }
      renderComputerSettings();
      toast(T('已清除声纹指纹'));
    });
    const permMap = {
      permDesktop: 'desktop', permFsRead: 'fs_read', permFsWrite: 'fs_write',
      permShell: 'shell', permWeb: 'web',
    };
    Object.keys(permMap).forEach(function (id) {
      const el = $('#' + id);
      if (!el) return;
      el.addEventListener('change', function () {
        const prefs = (S.computer.settings && S.computer.settings.perms) || {};
        const next = {
          desktop: prefs.desktop !== false,
          fs_read: prefs.fs_read !== false,
          fs_write: prefs.fs_write !== false,
          shell: prefs.shell !== false,
          web: prefs.web !== false,
        };
        next[permMap[id]] = !!el.checked;
        saveComputerSetting({ perms: next });
      });
    });
    const autoComp = $('#computerAutoCompress');
    if (autoComp) autoComp.addEventListener('change', function () {
      saveComputerSetting({ context_compress: !!autoComp.checked });
    });
    const preset = $('#computerContextPreset');
    if (preset) preset.addEventListener('change', function () {
      saveComputerSetting({ context_limit: Number(preset.value || 131072) });
    });
    const effort = $('#computerEffort');
    if (effort) effort.addEventListener('change', function () {
      saveComputerSetting({ reasoning_effort: effort.value });
    });
    const input = $('#computerInput');
    const sendBtn = $('#computerSendBtn');
    const stopBtn = $('#computerStopBtn');
    if (input) {
      input.addEventListener('input', function () {
        autoGrowComputerInput();
        renderComputerComposer();
      });
      input.addEventListener('keydown', function (e) {
        if (e.isComposing || e.keyCode === 229) return;
        if (e.key === 'Enter' && !e.shiftKey) {
          e.preventDefault();
          sendComputerInput();
        }
      });
    }
    if (sendBtn) sendBtn.addEventListener('click', function () { sendComputerInput(); });
    if (stopBtn) stopBtn.addEventListener('click', async function () {
      if (!S.computer.running) return;
      await call('stop');
      scheduleComputerRefresh(260);
    });
    const compressBtn = $('#computerCompressBtn');
    if (compressBtn) compressBtn.addEventListener('click', async function () {
      const sid = Number(S.computer.sessionId || 0);
      if (!sid || S.computer.running || S.computer.compressing) return;
      const ctx = S.computer.context;
      if (!ctx || !ctx.messages) {
        toast(T('当前会话还没有可压缩的内容'));
        return;
      }
      S.computer.compressing = true;
      renderComputerContext();
      const res = await call('compress_context', { session_id: sid });
      if (!res || !res.ok) {
        S.computer.compressing = false;
        renderComputerContext();
        toast(TF('上下文压缩失败：{msg}', { msg: (res && res.error) || '' }));
        return;
      }
      toast(T('正在压缩上下文…'));
    });
    const clearBtn = $('#computerClearBtn');
    if (clearBtn) clearBtn.addEventListener('click', async function () {
      if (!S.computer.messages.length || S.computer.running || S.computer.compressing) return;
      if (!window.confirm(T('确定清空当前上下文吗？'))) return;
      const res = await call('computer_clear');
      if (!res || !res.ok) {
        toast((res && res.error) || T('清空失败'));
        return;
      }
      S.computer.messages = [];
      S.computer.context = null;
      setComputerLive('');
      renderComputerWorkspace();
      loadComputerWorkspace();
      toast(T('已清空当前上下文'));
    });
  }

  /* ---------------- Agent Team 工作区（队长主对话 / 现在的界面） ---------------- */
  function teamViewState() {
    return S.team.view;
  }

  function teamAgentById(team, agentId) {
    if (!team) return null;
    if (!agentId || agentId === 'lead') {
      return { id: 'lead', agent: team.lead || {}, group: null, isLead: true };
    }
    const groups = team.groups || [];
    for (let i = 0; i < groups.length; i++) {
      const agents = groups[i].agents || [];
      for (let j = 0; j < agents.length; j++) {
        if (agents[j].id === agentId) {
          return { id: agents[j].id, agent: agents[j], group: groups[i], isLead: false };
        }
      }
    }
    return null;
  }

  function teamInputPlaceholder() {
    const tv = teamViewState();
    if (tv.team) {
      return tv.brainstorm
        ? T('头脑风暴中：说说你的需求，模型帮你逐步想方案…')
        : T('和队长或员工 Agent 说话…');
    }
    const ob = tv.onboard;
    const step = ob ? ob.step : 'repo';
    if (step === 'repo_value') {
      return ob.repoType === 'github'
        ? T('填写 GitHub 地址（owner/repo）')
        : T('填写本地仓库路径，例如 F:\\projects\\my-app');
    }
    if (step === 'goal') return T('写下第一个主要目标…');
    if (step === 'project') return T('说说团队主要做什么，或点上面的选项…');
    if (step === 'building') return T('队长正在组建团队…');
    return T('直接回答，或点上面的选项…');
  }

  // 头脑风暴现在和主对话技能一样：在输入框加号区的「技能」里加入/移除，加入后以技能 chip 显示
  function renderTeamBrainstorm() {
    const tv = teamViewState();
    const badge = $('#teamBrainstormBadge');
    if (badge) badge.hidden = !tv.brainstorm;
    const row = $('#teamBrainstormSkill');
    if (row) {
      if (tv.brainstorm) row.setAttribute('data-selected', '1');
      else row.removeAttribute('data-selected');
    }
    const bar = $('#teamSkillBar');
    if (bar) {
      if (!tv.brainstorm) {
        bar.hidden = true;
        bar.innerHTML = '';
      } else {
        bar.hidden = false;
        bar.innerHTML = '<span class="skill-chip"><b>' + esc(T('头脑风暴')) + '</b>' +
          '<button type="button" id="teamSkillChipClear" title="' + esc(T('移除技能')) +
          '" aria-label="' + esc(T('移除技能')) + '">×</button></span>';
        const clear = $('#teamSkillChipClear');
        if (clear) clear.addEventListener('click', function () {
          tv.brainstorm = false;
          renderTeamBrainstorm();
          toast(T('已移除技能：头脑风暴'));
        });
      }
    }
    const input = $('#teamChatInput');
    if (input) input.placeholder = teamInputPlaceholder();
  }

  function renderTeamAttachments() {
    const tv = teamViewState();
    const bar = $('#teamAttachmentBar');
    if (!bar) return;
    bar.innerHTML = '';
    if (!tv.attachments.length) { bar.hidden = true; return; }
    bar.hidden = false;
    tv.attachments.forEach(function (a, idx) {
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
        badge.textContent = String(a.name || '').split('.').pop().slice(0, 4);
        const name = document.createElement('span');
        name.className = 'att-name';
        name.textContent = a.name || T('文件');
        box.appendChild(badge);
        box.appendChild(name);
      }
      const del = document.createElement('button');
      del.type = 'button';
      del.textContent = '×';
      del.title = T('移除');
      del.addEventListener('click', function () {
        tv.attachments.splice(idx, 1);
        renderTeamAttachments();
      });
      box.appendChild(del);
      bar.appendChild(box);
    });
  }

  function teamAttachBadges(items) {
    if (!Array.isArray(items) || !items.length) return '';
    return '<div class="team-chat-attach">' + items.map(function (a) {
      if (!a) return '';
      if (a.type === 'file') return '<span>📄 ' + esc(a.name || T('附件')) + '</span>';
      return '<span>' + esc(T('图片')) + '</span>';
    }).join('') + '</div>';
  }

  function setTeamComposerBusy(busy) {
    const btn = $('#teamChatSendBtn');
    if (!btn) return;
    if (busy) btn.disabled = true; else btn.disabled = false;
    const voiceOnTeam = !!(S.voiceActive && S.voiceFieldEl && S.voiceFieldEl.id === 'teamChatInput');
    const effective = !!busy || voiceOnTeam;
    if (effective) btn.setAttribute('data-busy', '1'); else btn.removeAttribute('data-busy');
    const stopLabel = T(voiceOnTeam ? '停止录音' : '停止');
    btn.setAttribute('aria-label', effective ? stopLabel : T('发送'));
    btn.title = effective ? stopLabel : T('发送（Enter）');
    if (S.teamSendGlyph) S.teamSendGlyph.setBusy(effective);
  }

  function renderTeamRoster() {
    const tv = teamViewState();
    const team = tv.team;
    const roster = $('#teamRoster');
    if (!roster) return;
    roster.innerHTML = '';
    const makeRow = function (agent, isLead) {
      const data = agent || {};
      const id = isLead ? 'lead' : (data.id || '');
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'team-agent-btn' + (isLead ? ' is-lead' : '') + (tv.agentId === id ? ' is-active' : '');
      btn.dataset.agent = id;
      // 没有团队时也保留最基本的队长：负责与用户交接、开启组队访谈
      const role = data.role || (isLead ? (team ? '团队队长' : '负责与你交接') : '');
      const skills = Array.isArray(data.skills) ? data.skills : [];
      btn.title = [role, data.model ? ('模型: ' + data.model) : '', skills.length ? ('技能: ' + skills.join(' / ')) : '']
        .filter(Boolean).join(' · ');
      btn.innerHTML =
        '<span class="team-agent-avatar">' + esc(teamInitial(data.name || (isLead ? '队长' : '?'))) + '</span>' +
        '<span class="team-agent-meta">' +
          '<span class="team-agent-name">' + esc(data.name || (isLead ? '队长' : 'Agent')) + '</span>' +
          '<span class="team-agent-role">' + esc(isLead ? ('队长 · ' + role) : role) + '</span>' +
        '</span>' +
        '<span class="team-agent-dot status-' + esc(data.status || 'idle') + '"></span>';
      btn.addEventListener('click', function () {
        tv.agentId = id;
        renderTeamView();
        const input = $('#teamChatInput');
        if (input) input.focus();
      });
      return btn;
    };
    roster.appendChild(makeRow((team && team.lead) || {}, true));
    if (!team) return;
    (team.groups || []).forEach(function (group) {
      const head = document.createElement('div');
      head.className = 'team-roster-group';
      head.textContent = group.name || '群组';
      roster.appendChild(head);
      (group.agents || []).forEach(function (agent) {
        roster.appendChild(makeRow(agent, false));
      });
    });
  }

  function teamChatEntries(agent) {
    const ctx = (agent && Array.isArray(agent.context)) ? agent.context : [];
    return ctx.filter(function (m) {
      if (!m) return false;
      if (m.role !== 'user' && m.role !== 'assistant') return false;
      const text = String(m.content || '').trim();
      const atts = Array.isArray(m.attachments) ? m.attachments : [];
      return !!text || atts.length > 0;
    });
  }

  function teamChatEntryMeta(m, agent, isLead) {
    const kind = m.kind || '';
    const name = agent.name || (isLead ? T('队长') : 'Agent');
    if (kind === 'chat') return T('我');
    if (kind === 'chat_reply') return name;
    if (kind === 'task') return T('团队任务');
    if (kind === 'report') return T('执行汇报') + ' · ' + name;
    if (kind === 'peer') return T('同伴消息');
    if (kind === 'reports') return T('各组汇报');
    if (kind === 'lead_report') return T('团队汇总') + ' · ' + name;
    return m.role === 'user' ? T('我') : name;
  }

  function renderTeamChat() {
    const tv = teamViewState();
    const team = tv.team;
    if (!team) return;
    const found = teamAgentById(team, tv.agentId) || teamAgentById(team, 'lead');
    if (!found) return;
    tv.agentId = found.id;
    const agent = found.agent || {};
    const title = $('#teamChatTitle');
    if (title) title.textContent = agent.name || (found.isLead ? '队长' : 'Agent');
    const sub = $('#teamChatSub');
    if (sub) {
      const bits = [];
      bits.push(found.isLead ? T('队长 · 负责与你交接') : ((found.group && found.group.name) ? found.group.name + ' · ' + T('员工 Agent') : T('员工 Agent')));
      if (agent.role) bits.push(agent.role);
      if (agent.kind) bits.push(teamKindLabel(agent.kind));
      if (Array.isArray(agent.skills) && agent.skills.length) bits.push(T('技能') + ': ' + agent.skills.join(' / '));
      if (agent.model) bits.push(T('模型') + ': ' + agent.model);
      sub.textContent = bits.join(' · ');
    }
    renderTeamBrainstorm();
    const box = $('#teamChatMessages');
    if (!box) return;
    const entries = teamChatEntries(agent);
    let html = '';
    if (!entries.length) {
      html = '<div class="team-chat-empty">' + (found.isLead
        ? T('我是队长，已经准备好带着团队推进目标。告诉我下一步要做什么，或点输入框左侧加号把「头脑风暴」加入技能，一起规划方案。')
        : TF('我是 {name}，有什么需要我处理的？', { name: agent.name || 'Agent' })) + '</div>';
    } else {
      entries.slice(-120).forEach(function (m) {
        const kind = m.kind || '';
        const systemKind = (kind === 'task' || kind === 'reports' || kind === 'peer');
        const role = systemKind ? 'system' : (m.role === 'user' ? 'user' : 'assistant');
        const reportCls = (kind === 'report' || kind === 'lead_report') ? ' report' : '';
        const content = String(m.content || '').trim() || T('请看看附件');
        const meta = teamChatEntryMeta(m, agent, found.isLead);
        html += '<div class="team-chat-msg ' + role + reportCls + '">' +
          '<div class="team-chat-bubble">' + esc(content) + teamAttachBadges(m.attachments) + '</div>' +
          '<div class="team-chat-meta">' + esc(meta) +
          (m.brainstorm ? ' · <span class="team-chat-bs">' + T('头脑风暴') + '</span>' : '') +
          '</div></div>';
      });
    }
    if (tv.pending && tv.pending.agentId === tv.agentId) {
      const pendingContent = tv.pending.content || T('请看看附件');
      html += '<div class="team-chat-msg user"><div class="team-chat-bubble">' + esc(pendingContent) +
        teamAttachBadges(tv.pending.attachments) +
        '</div><div class="team-chat-meta">' + T('我') + '</div></div>' +
        '<div class="team-chat-pending">' + T('正在思考…') + '</div>';
    }
    box.innerHTML = html;
    box.scrollTop = box.scrollHeight;
  }

  /* ---------------- 队长组队访谈（真正的对话式提问） ---------------- */
  // 由队长 Agent 根据当前阶段与对话历史生成回复：先接住用户回答，再只推进一个问题。
  // 先用模板文案占位（保证对话顺序稳定），模型返回后替换为自然回复；失败则保留模板。
  const TEAM_ONBOARD_AI_STAGES = {
    repo: 1, repo_value: 1, project: 1, goal: 1, project_type: 1, focus: 1, building: 1,
  };

  async function teamOnboardAsk(ob, content, chips, step) {
    ob.step = step;
    const msg = { role: 'assistant', content: content, chips: chips || [], at: Date.now(), pending: true };
    ob.messages.push(msg);
    // 错误提示等非访谈阶段直接用模板文案，不请求模型
    if (!TEAM_ONBOARD_AI_STAGES[step]) {
      msg.pending = false;
      renderTeamOnboarding();
      return;
    }
    const seq = (ob.askSeq = (ob.askSeq || 0) + 1);
    ob.thinking = true;
    setTeamComposerBusy(true);
    renderTeamOnboarding();
    const payload = {
      stage: step === 'repo' ? 'start' : step,
      answers: {
        repo_type: ob.repoType, repo_value: ob.repoValue,
        project_type: ob.projectType, focus: ob.focus, goal: ob.goal,
        plan_imported: !!(ob.planText && String(ob.planText).trim()),
        plan_count: ob.planCount || 0,
      },
      transcript: ob.messages.slice(0, -1).map(function (m) {
        return { role: m.role === 'user' ? 'user' : 'assistant', content: String(m.content || '') };
      }),
    };
    let res = null;
    try { res = await teamApi('onboard_reply', payload); } catch (e) { res = null; }
    // 期间已经组建完成或换了一轮访谈：丢弃这次过期回复，避免重置访谈区
    if (seq !== ob.askSeq || teamViewState().onboard !== ob) return;
    ob.thinking = false;
    msg.pending = false;
    const reply = (res && res.ok && res.reply) ? String(res.reply).trim() : '';
    if (reply) msg.content = reply;
    setTeamComposerBusy(!!ob.busy);
    renderTeamOnboarding();
  }

  function teamOnboardUser(ob, content) {
    ob.messages.forEach(function (m) { if (m && m.chips && m.chips.length) m.chips = []; });
    ob.messages.push({ role: 'user', content: content, chips: [], at: Date.now() });
  }

  function teamOnboardReset() {
    const tv = teamViewState();
    tv.onboard = {
      step: 'repo', repoType: 'none', repoValue: '', projectType: 'from_zero',
      projectTypeConfirmed: false, focus: 'from_zero', goal: '',
      planText: '', planCount: 0, messages: [], busy: false, thinking: false, askSeq: 0,
    };
    const ob = tv.onboard;
    teamOnboardAsk(ob,
      T('你好，我是队长。在组建团队之前，我想先了解几件事。\n\n首先，有没有 GitHub 关联的仓库，或者本地的代码仓库？'),
      [
        { label: T('GitHub 仓库'), act: 'repo:github' },
        { label: T('本地代码仓库'), act: 'repo:local' },
        { label: T('暂无仓库'), act: 'repo:none' },
      ], 'repo');
  }

  function teamOnboardAdvanceToProject(ob) {
    teamOnboardAsk(ob,
      T('明白。接下来，这个团队主要做什么？有前置项目吗，还是已经规划好了？'),
      [
        { label: T('导入规划工作区的数据'), act: 'import' },
        { label: T('帮你一步步规划'), act: 'quiz' },
      ], 'project');
    renderTeamOnboarding();
  }

  function teamOnboardAskGoal(ob, intro) {
    teamOnboardAsk(ob,
      intro || T('用一句话告诉我：团队的第一个主要目标是什么？直接在下方输入框里写就行。'),
      [], 'goal');
    renderTeamOnboarding();
  }

  function teamOnboardAskProjectType(ob) {
    teamOnboardAsk(ob, T('这个项目属于哪种情况？'), [
      { label: T('从零搭建'), act: 'project:from_zero' },
      { label: T('已有前置项目'), act: 'project:existing' },
      { label: T('已有规划文档'), act: 'project:planned' },
    ], 'project_type');
    renderTeamOnboarding();
  }

  function teamOnboardAskFocus(ob) {
    teamOnboardAsk(ob, T('你觉得团队更需要关注什么？'), [
      { label: T('产品迭代'), act: 'focus:product' },
      { label: T('质量保证'), act: 'focus:quality' },
      { label: T('从零搭建'), act: 'focus:from_zero' },
      { label: T('存量改造'), act: 'focus:renovation' },
    ], 'focus');
    renderTeamOnboarding();
  }

  async function teamOnboardImport(ob, userText) {
    teamOnboardUser(ob, userText || T('导入规划工作区的数据'));
    ob.busy = true;
    setTeamComposerBusy(true);
    renderTeamOnboarding();
    let res = null;
    try { res = await call('team_import_plan'); } catch (e) { res = null; }
    ob.busy = false;
    setTeamComposerBusy(false);
    if (res && res.ok && res.text) {
      ob.planText = String(res.text || '');
      ob.planCount = Number(res.count || 0);
      ob.projectType = 'planned';
      ob.projectTypeConfirmed = true;
      teamOnboardAsk(ob,
        TF('已从规划工作区导入 {n} 份文档（{c} 字）。\n\n用一句话告诉我：团队的第一个主要目标是什么？直接在下方输入框里写就行。', {
          n: ob.planCount, c: String(ob.planText).length,
        }), [], 'goal');
    } else if (res && res.ok) {
      ob.projectType = 'from_zero';
      ob.projectTypeConfirmed = false;
      teamOnboardAsk(ob,
        T('规划工作区里还没有可导入的文档或对话。没关系，直接告诉我主要目标，我们边做边规划。'),
        [], 'goal');
    } else {
      const err = (res && res.error) || T('导入失败');
      teamOnboardAsk(ob,
        TF('导入规划工作区数据失败：{err}\n可以再点一次「导入规划工作区的数据」，或直接告诉我主要目标。', { err: err }),
        [
          { label: T('导入规划工作区的数据'), act: 'import' },
          { label: T('帮你一步步规划'), act: 'quiz' },
        ], 'project');
    }
    renderTeamOnboarding();
  }

  function teamOnboardFillGoal(ob) {
    if (ob.goal && String(ob.goal).trim()) return;
    const chipLabels = /^(GitHub 仓库|本地代码仓库|暂无仓库|导入规划工作区的数据|帮你一步步规划|从零搭建|已有前置项目|已有规划文档|产品迭代|质量保证|存量改造)$/;
    const skipRe = /(直接组建|直接开始|开始组建|开始建队|不用问了|别问了|跳过|你来定|你看着办|自动安排|就这样|够了|随便)/;
    for (let i = ob.messages.length - 1; i >= 0; i--) {
      const m = ob.messages[i];
      if (!m || m.role !== 'user') continue;
      const c = String(m.content || '').trim();
      if (!c || chipLabels.test(c) || skipRe.test(c)) continue;
      ob.goal = c;
      break;
    }
    if (!ob.goal || !String(ob.goal).trim()) ob.goal = T('按访谈对话信息推进团队目标');
  }

  function teamOnboardSummary(ob) {
    const projMap = { from_zero: T('从零搭建'), existing: T('已有前置项目'), planned: T('已有规划文档') };
    const focusMap = { product: T('产品迭代'), quality: T('质量保证'), from_zero: T('从零搭建'), renovation: T('存量改造') };
    return TF('好的，信息齐了：\n• 代码仓库：{repo}\n• 主要目标：{goal}\n• 前置项目：{proj}\n• 关注重点：{focus}\n\n我现在开始组建团队，请稍等…', {
      repo: ob.repoValue || T('暂无仓库'),
      goal: ob.goal,
      proj: projMap[ob.projectType] || ob.projectType,
      focus: focusMap[ob.focus] || ob.focus,
    });
  }

  async function teamOnboardBuild(ob) {
    if (ob.busy) return;
    teamOnboardFillGoal(ob);
    teamOnboardAsk(ob, teamOnboardSummary(ob), [], 'building');
    ob.busy = true;
    setTeamComposerBusy(true);
    renderTeamOnboarding();
    // 访谈记录只取到最后一条用户消息为止，排除「正在组建团队」等后续提示
    let lastUser = ob.messages.length - 1;
    for (let i = ob.messages.length - 1; i >= 0; i--) {
      if (ob.messages[i].role === 'user') { lastUser = i; break; }
    }
    const transcript = ob.messages.slice(0, lastUser + 1).map(function (m) {
      return { role: m.role === 'user' ? 'user' : 'assistant', content: String(m.content || '') };
    });
    let res = null;
    try {
      res = await teamApi('bootstrap', {
        answers: {
          repo_type: ob.repoType, repo_value: ob.repoValue,
          project_type: ob.projectType, focus: ob.focus,
          goal: ob.goal, plan_docs: ob.planText || '', transcript: transcript,
        },
      });
    } catch (e) { res = null; }
    ob.busy = false;
    setTeamComposerBusy(false);
    if (!res || !res.ok) {
      const err = (res && res.error) || T('组建团队失败');
      teamOnboardAsk(ob, TF('组建团队失败：{err}', { err: err }), [
        { label: T('重新组建团队'), act: 'retry_build' },
      ], 'error');
      renderTeamOnboarding();
      return;
    }
    const tv = teamViewState();
    tv.team = res.team || null;
    tv.teamId = (tv.team && tv.team.id) || '';
    tv.agentId = 'lead';
    tv.brainstorm = false;
    tv.onboard = null;
    tv.attachments = [];
    tv.pending = null;
    renderTeamAttachments();
    if (!tv.team) {
      loadTeamWorkspace();
      return;
    }
    toast(TF('队长已组建团队：{name}', { name: tv.team.name || 'Agent Team' }));
    renderTeamView();
  }

  async function teamOnboardChip(act) {
    const tv = teamViewState();
    const ob = tv.onboard;
    if (!ob || ob.busy || ob.thinking) return;
    if (act === 'repo:github') {
      teamOnboardUser(ob, T('GitHub 仓库'));
      ob.repoType = 'github';
      teamOnboardAsk(ob, T('好的，请把 GitHub 地址发给我（owner/repo 或完整链接）。'), [], 'repo_value');
      renderTeamOnboarding();
    } else if (act === 'repo:local') {
      teamOnboardUser(ob, T('本地代码仓库'));
      ob.repoType = 'local';
      teamOnboardAsk(ob, T('好的，请把本地仓库路径发给我，例如 F:\\projects\\my-app。'), [], 'repo_value');
      renderTeamOnboarding();
    } else if (act === 'repo:none') {
      teamOnboardUser(ob, T('暂无仓库'));
      ob.repoType = 'none';
      ob.repoValue = '';
      teamOnboardAdvanceToProject(ob);
    } else if (act === 'import') {
      teamOnboardImport(ob, T('导入规划工作区的数据'));
    } else if (act === 'quiz') {
      teamOnboardUser(ob, T('帮你一步步规划'));
      ob.projectTypeConfirmed = false;
      teamOnboardAskGoal(ob, T('好的。第一个主要目标是什么？直接在下方输入框里告诉我。'));
    } else if (act.indexOf('project:') === 0) {
      const key = act.slice('project:'.length);
      const labels = { from_zero: T('从零搭建'), existing: T('已有前置项目'), planned: T('已有规划文档') };
      teamOnboardUser(ob, labels[key] || key);
      ob.projectType = key;
      ob.projectTypeConfirmed = true;
      teamOnboardAskFocus(ob);
    } else if (act.indexOf('focus:') === 0) {
      const key = act.slice('focus:'.length);
      const labels = { product: T('产品迭代'), quality: T('质量保证'), from_zero: T('从零搭建'), renovation: T('存量改造') };
      teamOnboardUser(ob, labels[key] || key);
      ob.focus = key;
      teamOnboardBuild(ob);
    } else if (act === 'retry_build') {
      teamOnboardBuild(ob);
    }
  }

  function teamOnboardText(text) {
    const tv = teamViewState();
    const ob = tv.onboard;
    if (!ob || ob.busy || ob.thinking) return;
    const value = String(text || '').trim();
    if (!value) return;
    // 不再强制走完整个访谈：用户随时可以说「直接组建 / 跳过 / 你来定」立即开始，缺失信息自动补齐
    const skipRe = /(直接组建|直接开始|开始组建|开始建队|不用问了|别问了|跳过|你来定|你看着办|自动安排|就这样吧|够了|随便)/;
    if (ob.step !== 'building' && skipRe.test(value)) {
      teamOnboardUser(ob, value);
      teamOnboardBuild(ob);
      return;
    }
    if (ob.step === 'repo') {
      const lower = value.toLowerCase();
      const noneRe = /(没有|暂无|不需要|无仓库|^无$|none|no repo|no repository)/;
      const ghRe = /github\.com|^[\w.-]+\/[\w.-]+$/i;
      const pathLike = /^[a-zA-Z]:[\\/]/.test(value) || value.indexOf('\\') >= 0 ||
        value.startsWith('/') || value.startsWith('~/');
      if (noneRe.test(lower)) {
        teamOnboardUser(ob, value);
        ob.repoType = 'none'; ob.repoValue = '';
        teamOnboardAdvanceToProject(ob);
      } else if (ghRe.test(value) && value.indexOf('/') >= 0 && !/\s/.test(value)) {
        teamOnboardUser(ob, value);
        ob.repoType = 'github'; ob.repoValue = value;
        teamOnboardAdvanceToProject(ob);
      } else if (pathLike) {
        teamOnboardUser(ob, value);
        ob.repoType = 'local'; ob.repoValue = value;
        teamOnboardAdvanceToProject(ob);
      } else if (lower.indexOf('github') >= 0) {
        teamOnboardUser(ob, value);
        ob.repoType = 'github';
        teamOnboardAsk(ob, T('好的，请把 GitHub 地址发给我（owner/repo 或完整链接）。'), [], 'repo_value');
        renderTeamOnboarding();
      } else if (lower.indexOf('本地') >= 0 || lower.indexOf('local') >= 0) {
        teamOnboardUser(ob, value);
        ob.repoType = 'local';
        teamOnboardAsk(ob, T('好的，请把本地仓库路径发给我，例如 F:\\projects\\my-app。'), [], 'repo_value');
        renderTeamOnboarding();
      } else {
        // 自由回答不再卡住流程：按暂无仓库继续，把用户说的内容保留为目标线索
        teamOnboardUser(ob, value);
        ob.repoType = 'none'; ob.repoValue = '';
        if (!ob.goal) ob.goal = value;
        teamOnboardAdvanceToProject(ob);
      }
      return;
    }
    if (ob.step === 'repo_value') {
      teamOnboardUser(ob, value);
      ob.repoValue = value;
      teamOnboardAdvanceToProject(ob);
      return;
    }
    if (ob.step === 'project') {
      const lower = value.toLowerCase();
      if (lower.indexOf('导入') >= 0 && lower.indexOf('规划') >= 0) {
        teamOnboardImport(ob, value);
        return;
      }
      if (lower.indexOf('一步步') >= 0 || lower.indexOf('逐步') >= 0 ||
          lower.indexOf('选择题') >= 0 || lower === 'quiz' ||
          lower.indexOf('帮我规划') >= 0 || lower.indexOf('规划一下') >= 0) {
        teamOnboardUser(ob, value);
        ob.projectTypeConfirmed = false;
        teamOnboardAskGoal(ob, T('好的。第一个主要目标是什么？直接在下方输入框里告诉我。'));
        return;
      }
      teamOnboardUser(ob, value);
      ob.goal = value;
      teamOnboardAskProjectType(ob);
      return;
    }
    if (ob.step === 'goal') {
      teamOnboardUser(ob, value);
      ob.goal = value;
      if (ob.projectTypeConfirmed) teamOnboardAskFocus(ob);
      else teamOnboardAskProjectType(ob);
      return;
    }
    if (ob.step === 'project_type') {
      const low = value.toLowerCase();
      let key = '';
      if (/从零|新项目|from_zero|scratch/.test(low)) key = 'from_zero';
      else if (/前置|已有项目|存量|existing/.test(low)) key = 'existing';
      else if (/规划|文档|planned/.test(low)) key = 'planned';
      if (!key) {
        // 自由回答不强制重选：默认按从零搭建继续推进
        teamOnboardUser(ob, value);
        ob.projectType = 'from_zero';
        ob.projectTypeConfirmed = true;
        teamOnboardAskFocus(ob);
        return;
      }
      teamOnboardUser(ob, value);
      ob.projectType = key;
      ob.projectTypeConfirmed = true;
      teamOnboardAskFocus(ob);
      return;
    }
    if (ob.step === 'focus') {
      const low = value.toLowerCase();
      let key = '';
      if (/产品|迭代|product/.test(low)) key = 'product';
      else if (/质量|测试|quality|qa/.test(low)) key = 'quality';
      else if (/从零|搭建|from_zero|scratch/.test(low)) key = 'from_zero';
      else if (/存量|改造|renovation|legacy/.test(low)) key = 'renovation';
      if (!key) {
        // 自由回答不强制重选：默认按从零搭建关注重点继续组建
        teamOnboardUser(ob, value);
        ob.focus = 'from_zero';
        teamOnboardBuild(ob);
        return;
      }
      teamOnboardUser(ob, value);
      ob.focus = key;
      teamOnboardBuild(ob);
      return;
    }
    toast(T('请先完成上面的问题'));
  }

  function renderTeamOnboarding() {
    const tv = teamViewState();
    if (!tv.onboard && tv.team) return;
    if (!tv.onboard) teamOnboardReset();
    const ob = tv.onboard;
    const box = $('#teamOnboardMessages');
    if (!box) return;
    let html = '';
    ob.messages.forEach(function (m, idx) {
      const isLast = idx === ob.messages.length - 1;
      const role = m.role === 'user' ? 'user' : 'assistant';
      const thinking = role === 'assistant' && isLast && !!(ob.thinking || m.pending);
      let bubbleHtml = '<div class="team-chat-bubble">' + esc(m.content || '') + '</div>';
      let askCard = false;
      // 需要用户做选择的这一步，复用主对话 ask_user 的内联提问卡片（bubble ask-inline）
      if (role === 'assistant' && isLast && m.chips && m.chips.length && !ob.busy && !ob.thinking) {
        askCard = true;
        bubbleHtml = '<div class="bubble ask-inline team-onboard-ask">' +
          '<div class="ask-inline-q">' + esc(m.content || '') + '</div>' +
          '<div class="ask-options">' + m.chips.map(function (c) {
            return '<button type="button" class="ask-option" data-onboard-chip="' +
              esc(String(c.act || '')) + '">' + esc(c.label || '') + '</button>';
          }).join('') + '</div>' +
          '<div class="ask-onboard-hint">' + T('也可以直接在下方输入框里回答') + '</div>' +
        '</div>';
      }
      html += '<div class="team-chat-msg ' + role + (askCard ? ' is-ask' : '') +
        (thinking ? ' is-thinking' : '') + '">' + bubbleHtml + '</div>';
    });
    if (ob.busy) {
      html += '<div class="team-chat-pending">' + T('队长正在组建团队…') + '</div>';
    } else if (ob.thinking) {
      html += '<div class="team-chat-pending">' + T('队长正在思考…') + '</div>';
    }
    box.innerHTML = html;
    box.scrollTop = box.scrollHeight;
    box.querySelectorAll('[data-onboard-chip]').forEach(function (btn) {
      btn.addEventListener('click', function () {
        if (ob.busy || ob.thinking) return;
        teamOnboardChip(btn.getAttribute('data-onboard-chip'));
      });
    });
    renderTeamBrainstorm();
  }

  function renderTeamView() {
    const tv = teamViewState();
    const hasTeam = !!tv.team;
    // 侧面板：团队名单；主面板：组队访谈 / 队长与员工对话
    const sideRoster = $('#teamSideRoster');
    const sideEmpty = $('#teamSideEmpty');
    // 侧栏始终显示队长行，哪怕团队还没组建
    if (sideRoster) sideRoster.hidden = false;
    if (sideEmpty) sideEmpty.hidden = true;
    const sideName = $('#teamSideName');
    const sideGoal = $('#teamSideGoal');
    if (sideName) sideName.textContent = hasTeam ? (tv.team.name || 'Agent Team') : 'Agent Team';
    if (sideGoal) sideGoal.textContent = hasTeam ? (tv.team.goal || '') : T('等待组建团队');
    const onboarding = $('#teamOnboarding');
    const built = $('#teamBuilt');
    if (onboarding) onboarding.hidden = hasTeam;
    if (built) built.hidden = !hasTeam;
    if (hasTeam && built) {
      const nameEl = $('#teamBuiltName');
      const goalEl = $('#teamBuiltGoal');
      if (nameEl) nameEl.textContent = tv.team.name || 'Agent Team';
      if (goalEl) goalEl.textContent = tv.team.goal || '';
      renderTeamRoster();
      renderTeamChat();
    } else {
      renderTeamRoster();
      renderTeamOnboarding();
    }
    renderTeamBrainstorm();
  }

  async function loadTeamWorkspace() {
    const tv = teamViewState();
    try {
      const res = await teamApi('list');
      const teams = (res && res.ok && Array.isArray(res.teams)) ? res.teams : [];
      if (!tv.teamId || !teams.some(function (t) { return t.id === tv.teamId; })) {
        tv.teamId = teams.length ? teams[0].id : '';
      }
      if (tv.teamId) {
        const detail = await teamApi('get', { id: tv.teamId });
        if (detail && detail.ok) tv.team = detail.team;
      } else {
        tv.team = null;
      }
    } catch (e) {
      tv.team = tv.team || null;
    }
    if (tv.team) tv.onboard = null;
    tv.loaded = true;
    renderTeamView();
    if (tv.team && tv.team.status === 'running') startTeamViewPoll();
  }

  function startTeamViewPoll() {
    const tv = teamViewState();
    if (tv.pollTimer) return;
    tv.pollTimer = setInterval(async function () {
      if (S.view !== 'team' || !tv.team) {
        clearInterval(tv.pollTimer);
        tv.pollTimer = 0;
        return;
      }
      const res = await teamApi('get', { id: tv.team.id });
      if (res && res.ok && res.team) {
        tv.team = res.team;
        renderTeamView();
        if (res.team.status !== 'running') {
          clearInterval(tv.pollTimer);
          tv.pollTimer = 0;
        }
      }
    }, 1800);
  }

  async function refreshTeamWorkspace() {
    const tv = teamViewState();
    if (!tv.teamId) return;
    const res = await teamApi('get', { id: tv.teamId });
    if (res && res.ok && res.team) {
      tv.team = res.team;
      tv.onboard = null;
      if (S.view === 'team') renderTeamView();
      if (res.team.status === 'running') startTeamViewPoll();
    }
  }

  function scheduleTeamWorkspaceRefresh(delay) {
    clearTimeout(S.team.viewRefreshTimer);
    S.team.viewRefreshTimer = setTimeout(refreshTeamWorkspace, delay || 300);
  }

  async function sendTeamChat() {
    const tv = teamViewState();
    const input = $('#teamChatInput');
    if (!input || tv.busy) return;
    const text = String(input.value || '').trim();
    const hasAttach = tv.attachments.length > 0;
    if (!text && !hasAttach) { input.focus(); return; }
    if (text.length > 4000) { toast(T('消息最多 4000 字')); return; }
    if (!tv.team) {
      // 组队访谈阶段：把输入框内容当作对队长当前问题的回答
      if (tv.onboard && (tv.onboard.busy || tv.onboard.thinking)) return;
      if (hasAttach) {
        toast(T('组队访谈阶段暂不支持附件，直接输入回答即可'));
        return;
      }
      input.value = '';
      autoGrowTeam();
      teamOnboardText(text);
      return;
    }
    const attachments = tv.attachments.map(function (a) {
      if (a.type === 'file') return { type: 'file', name: a.name, text: a.text };
      return { type: 'image', data: a.base64 };
    });
    const attachmentMeta = tv.attachments.map(function (a) {
      return a.type === 'file' ? { type: 'file', name: a.name } : { type: 'image' };
    });
    input.value = '';
    autoGrowTeam();
    tv.attachments = [];
    renderTeamAttachments();
    tv.busy = true;
    tv.lastUser = text;
    const targetId = tv.agentId;
    tv.pending = {
      agentId: targetId, content: text, brainstorm: !!tv.brainstorm,
      attachments: attachmentMeta,
    };
    setTeamComposerBusy(true);
    renderTeamChat();
    let res = null;
    try {
      res = await teamApi('agent_chat', {
        team_id: tv.team.id, agent_id: targetId, text: text,
        brainstorm: !!tv.brainstorm, attachments: attachments,
      });
    } catch (e) { res = null; }
    tv.busy = false;
    tv.pending = null;
    setTeamComposerBusy(false);
    if (!res || !res.ok) {
      toast((res && res.error) || T('发送失败'));
      if (S.view === 'team') renderTeamChat();
      return;
    }
    if (res.team) tv.team = res.team;
    renderTeamRoster();
    if (S.view === 'team') renderTeamChat();
    if (S.view === 'team') input.focus();
  }

  function bindTeamWorkspace() {
    const tv = teamViewState();
    // 头脑风暴：作为加号菜单里的技能项加入 / 移除（与主对话技能一致）
    const brainstormRow = $('#teamBrainstormSkill');
    if (brainstormRow) brainstormRow.addEventListener('click', function () {
      closeMenus();
      if (!tv.team) {
        toast(T('组建团队后即可加入头脑风暴'));
        return;
      }
      tv.brainstorm = !tv.brainstorm;
      renderTeamBrainstorm();
      if (S.view === 'team' && tv.team) renderTeamChat();
      toast(tv.brainstorm ? T('已加入技能：头脑风暴') : T('已移除技能：头脑风暴'));
      const input = $('#teamChatInput');
      if (input) input.focus();
    });

    /* 复刻主对话输入框：发送、附件、语音、截图、模型与思考等级 */
    const teamInput = $('#teamChatInput');
    const sendBtn = $('#teamChatSendBtn');
    if (sendBtn) sendBtn.addEventListener('click', function () {
      if (S.voiceActive && S.voiceFieldEl && S.voiceFieldEl.id === 'teamChatInput') {
        stopVoiceCapture();
        return;
      }
      sendTeamChat();
    });
    if (teamInput) {
      teamInput.addEventListener('input', function () {
        autoGrowTeam();
        if (S.settings && effortIndex(S.settings.reasoning_effort) === effortLevels().length - 1 &&
            S.teamPromptLight) {
          S.teamPromptLight.charge(0.38);
        }
      });
      teamInput.addEventListener('keydown', function (e) {
        if (e.isComposing || e.keyCode === 229) return;
        if (e.key === 'Enter' && !e.shiftKey) {
          e.preventDefault();
          if (S.voiceActive) return;
          sendTeamChat();
        }
      });
      teamInput.addEventListener('blur', function () {
        setTimeout(function () {
          const menu = $('#teamModelMenu');
          if (menu && !menu.hidden) closeMenus();
        }, 120);
      });
    }
    const plusBtn = $('#teamPlusBtn');
    if (plusBtn) plusBtn.addEventListener('click', function (e) {
      e.stopPropagation();
      togglePop('#teamPlusMenu');
    });
    document.querySelectorAll('#teamPlusMenu .menu-row').forEach(function (row) {
      row.addEventListener('click', function () {
        const act = row.dataset.act;
        closeMenus();
        if (act === 'file') pickFileReference($('#teamChatInput'));
        else if (act === 'shot') capture(undefined, { team: true });
        else if (act === 'region') capture('region', { team: true });
      });
    });
    const teamModelBtn = $('#teamModelPill');
    if (teamModelBtn) teamModelBtn.addEventListener('click', function (e) {
      e.stopPropagation();
      openModelMenu('team');
    });
    const teamEffortBtn = $('#teamEffortBtn');
    if (teamEffortBtn) teamEffortBtn.addEventListener('click', function (e) {
      e.stopPropagation();
      const menu = $('#teamEffortMenu');
      if (menu && !menu.hidden) { closeMenus(); return; }
      openEffortMenu('team');
    });
    const teamShotBtn = $('#teamShotBtn');
    if (teamShotBtn) teamShotBtn.addEventListener('click', function () {
      capture(undefined, { team: true });
    });
    const teamRegionBtn = $('#teamRegionBtn');
    if (teamRegionBtn) teamRegionBtn.addEventListener('click', function () {
      capture('region', { team: true });
    });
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
      layoutContextHost();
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
    try {
      bind();
    } catch (err) {
      // 绑定失败会让窗口拖动、全屏与缩放整体失效；必须显式上报而不是静默。
      call('log_js', 'UI-DIAG: bind_fail ' + (err && err.message ? err.message : err), {
        stack: err && err.stack ? err.stack : '', source: 'boot.bind',
      });
      throw err;
    }
    initSignalOrb();
    initSideGooeyNav();
    initTurnSidebar();
    bindChatScrollbar();
    layoutContextHost();
    const ctxWrap = document.querySelector('.composer-wrap');
    if (ctxWrap && window.ResizeObserver) {
      new ResizeObserver(function () { layoutContextHost(); }).observe(ctxWrap);
    }
    // 兜底：任何路径都不应让主界面保持 inert，否则窗口拖动/全屏/缩放会失效。
    const appShell = $('#app');
    if (appShell) appShell.inert = false;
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
      renderPlanSuggestions();
      syncSideGooeyLabels();
      applyComputerState(S.computer.state || 'idle');
      if (S.view === 'computer') renderComputerWorkspace();
      if (S.view === 'team') renderTeamView();
      if (S.plan.open) { renderPlanModel(); renderPlanWorkspace(false); }
      setOrbState(orb.state);
    });
    renderTitle();
    updateStatusBar();
    loadSideSessions();
    bindAutoGrowObserver();
    autoGrow();
    setTimeout(function () { $('#input').focus(); }, 60);
  }

  if (window.pywebview && window.pywebview.api) boot();
  else window.addEventListener('pywebviewready', boot, { once: true });
})();
