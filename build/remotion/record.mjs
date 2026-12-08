import fs from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";
import puppeteer from "puppeteer-core";

const LANG = (process.env.NEXUS_LANG || "zh").toLowerCase() === "en" ? "en" : "zh";

const DESKTOP_HTML = `
<div class="wall"></div>
<div class="win term">
  <div class="wbar"><i></i><i></i><i></i><span>Command Prompt</span></div>
  <div class="wbody">
    <div>Microsoft Windows [Version 10.0.26200]</div>
    <div>C:\\NexusExchange\\work\\projects\\acme&gt; python -m http.server 8000</div>
    <div>Serving HTTP on 0.0.0.0 port 8000 ...</div>
    <div>127.0.0.1 - - "GET / HTTP/1.1" 200 -</div>
    <div class="caret">_</div>
  </div>
</div>
<div class="win web">
  <div class="wbar"><i></i><i></i><i></i><span>Acme Studio</span></div>
  <div class="wpage">
    <div class="nav"></div>
    <div class="hero"><b>Acme Studio</b><span>Design · Build · Ship</span></div>
    <div class="cards"><i></i><i></i><i></i></div>
  </div>
</div>
<div class="taskbar"><b></b><i></i><i></i><i></i><span>Guest · 1280×800</span></div>
<div class="cursor"></div>
`;

const DESKTOP_CSS = `
#vdFake{position:absolute;inset:0;z-index:4;overflow:hidden;
  background:radial-gradient(120% 90% at 20% 10%,#1b4f8a 0%,#0d2b4f 45%,#081a30 100%);
  font-family:"Segoe UI",sans-serif}
#vdFake .win{position:absolute;border-radius:9px;overflow:hidden;
  box-shadow:0 22px 50px rgba(0,0,0,.5);border:1px solid rgba(255,255,255,.14);background:#0c0c0c}
#vdFake .term{left:4%;top:5%;width:92%;height:45%}
#vdFake .wbar{height:23px;display:flex;align-items:center;gap:5px;padding:0 8px;background:#1f1f1f;color:#cfd6df;font-size:9.5px}
#vdFake .wbar i{width:7px;height:7px;border-radius:50%;background:#5b5b5b;display:block}
#vdFake .wbar span{margin-left:5px;opacity:.75}
#vdFake .wbody{padding:9px 11px;font-family:Consolas,monospace;font-size:10.5px;line-height:1.7;color:#d7e3f0}
#vdFake .caret{color:#7cc4ff}
#vdFake .web{right:4%;bottom:12%;width:86%;height:50%;background:#fff}
#vdFake .web .wbar{background:#e9eef5;color:#4a5563}
#vdFake .web .wbar i{background:#c3ccd8}
#vdFake .wpage{padding:9px 11px;color:#17202b}
#vdFake .nav{height:8px;border-radius:4px;background:#eef2f7;margin-bottom:9px}
#vdFake .hero{display:flex;flex-direction:column;gap:2px;margin-bottom:9px}
#vdFake .hero b{font-size:17px;letter-spacing:-.4px}
#vdFake .hero span{font-size:9px;color:#79879a}
#vdFake .cards{display:flex;gap:6px}
#vdFake .cards i{flex:1;height:30px;border-radius:5px;background:linear-gradient(160deg,#e8f0ff,#cfe0ff)}
#vdFake .taskbar{position:absolute;left:0;right:0;bottom:0;height:24px;display:flex;align-items:center;gap:8px;padding:0 10px;background:rgba(8,18,32,.88);border-top:1px solid rgba(255,255,255,.12)}
#vdFake .taskbar b{width:12px;height:12px;border-radius:3px;background:#4b8bf4}
#vdFake .taskbar i{width:10px;height:10px;border-radius:2px;background:#8fa8c6;opacity:.8}
#vdFake .taskbar span{margin-left:auto;font-size:9px;color:#9fb4cc}
#vdFake .cursor{position:absolute;left:60%;top:50%;width:0;height:0;
  border-left:8px solid #fff;border-top:11px solid transparent;border-bottom:7px solid transparent;
  transform:rotate(-18deg);filter:drop-shadow(0 1px 3px rgba(0,0,0,.7))}
#vdConnecting,#vdVideo{display:none!important}
`;

const TEXT = {
  zh: {
    profile: "东海",
    sessions: [
      { id: 1, title: "统一 fetch 签名", updated_at: "2026-12-08 22:10", msg_count: 14 },
      { id: 2, title: "插件系统演示", updated_at: "2026-12-07 14:02", msg_count: 2 },
      { id: 3, title: "本周网络维护周报", updated_at: "2026-12-06 18:02", msg_count: 12 },
    ],
    prompt: "把项目里的 fetch 调用统一改成新签名，跑通测试，再让子代理独立审查一遍。",
    first: "先说结论：这是多文件改动，我会先规划，再改调用点，最后跑测试并做独立审查。\n\n[plan] 统一 fetch 签名 → 调用点全部通过测试，并完成独立审查\n\n1. 搜索所有 fetch( 调用\n2. 改签名并同步调用点\n3. 跑测试，再交给 review 子代理独立审查",
    final: "12 处调用已统一，42 项测试通过。\n\n独立审查：0 个阻塞项，2 个小问题已记录。\n\n要我把这 2 个小问题也一并改掉吗？",
    tool: {
      search: ["12 处调用，分布在 6 个文件", "搜索 fetch 调用"],
      edit: ["已更新 6 个文件，+64 −41", "统一 fetch 签名"],
      agents: ["A1 独立审查：0 blocker · 2 minor；A2 已核对官方签名用法", "并行派发子代理"],
      test: ["42 passed in 3.1s", "跑测试"],
    },
    todos: [
      ["搜索 fetch 调用", "done"],
      ["统一签名并改调用点", "doing"],
      ["跑测试 + 独立审查", "pending"],
    ],
    todosDone: [
      ["搜索 fetch 调用", "done"],
      ["统一签名并改调用点", "done"],
      ["跑测试 + 独立审查", "done"],
    ],
    changes: {
      total: 6, added: 64, removed: 41,
      items: [
        { name: "client.ts", path: "src/api/client.ts" },
        { name: "loader.ts", path: "src/api/loader.ts" },
        { name: "sync.ts", path: "src/api/sync.ts" },
      ],
    },
    vd: {
      logs: [
        { kind: "system", time: "00:00:01", text: "启动模型电脑", detail: "一次性沙箱 · 网络关闭" },
        { kind: "action", time: "00:00:06", text: "写入 out/index.html", detail: "1.8 KB" },
        { kind: "action", time: "00:00:11", text: "运行 python -m http.server 8000", detail: "端口 8000" },
        { kind: "action", time: "00:00:16", text: "打开浏览器窗口", detail: "Acme Studio" },
        { kind: "action", time: "00:00:21", text: "读取界面树", detail: "12 个控件" },
        { kind: "system", time: "00:00:25", text: "导出产物", detail: "out/acme-site.zip" },
      ],
    },
    typeDelay: 46,
    streamDelay: 40,
    chunk: 4,
    panels: {
      usage: {
        title: "Token 消耗",
        plugin: "用量与计费",
        eyebrow: "USAGE · 本月",
        amount: "¥ 12.84",
        sub: "约 1.28M tokens · 比上月 -18%",
        chip: "实时",
        cards: [
          ["输入", "862K"],
          ["输出", "214K"],
          ["缓存命中", "2.1M"],
          ["请求", "328"],
        ],
        chartTitle: "近 12 天用量",
        tableTitle: "按模型",
        rows: [
          ["DeepSeek Flash", "68%", "¥ 8.72"],
          ["Kimi K2", "21%", "¥ 2.69"],
          ["GLM-4.6", "11%", "¥ 1.43"],
        ],
        foot: "数据来自供应商真实 usage · 60 秒缓存",
      },
      creator: {
        title: "插件创作",
        plugin: "core-plugin-creator",
        eyebrow: "PLUGIN CREATOR",
        heading: "把一句需求写成可运行插件",
        sub: "设计清单 → 生成文件 → 自检 → 热加载",
        chip: "已热加载 · 1.2s",
        steps: [
          ["01", "设计清单", "id、工具、面板与权限"],
          ["02", "生成文件", "plugin.json / main.py / panel.html"],
          ["03", "自检", "热加载后直接调用工具验证"],
        ],
        tree: "Plugins/demo.notes/\n├─ plugin.json\n├─ main.py\n└─ panel.html",
        foot: "插件 API 与清单规范内置，模型不需要猜字段",
      },
      monitor: {
        title: "系统监控",
        plugin: "demo.monitor",
        eyebrow: "SYSTEM · 实时",
        heading: "这台电脑现在怎么样",
        sub: "CPU、内存、磁盘与网络每秒刷新",
        chip: "运行中",
        stats: [
          ["CPU", "23%", "8 核 · 3.4 GHz"],
          ["内存", "41%", "13.1 / 32 GB"],
          ["磁盘", "62%", "NVMe · 42°C"],
          ["网络", "1.2 MB/s", "下行 · 0.3 上行"],
        ],
        procTitle: "占用最高的进程",
        procs: [
          ["chrome.exe", "8.4%", "2.1 GB"],
          ["Nexus.exe", "3.1%", "860 MB"],
          ["Code.exe", "2.2%", "1.4 GB"],
        ],
        foot: "数据只在本机读取，不上传",
      },
      notes: {
        title: "便签",
        plugin: "demo.notes",
        eyebrow: "NOTES · 今日",
        heading: "三件小事",
        sub: "插件自己的数据，保存在本机",
        chip: "3 条",
        notes: [
          ["14:30", "把插件说明补进 README", "done"],
          ["16:00", "给 Token 面板加一个周视图", "doing"],
          ["明天", "试试把旧脚本包成插件", "todo"],
        ],
        foot: "拖进 Plugins 就可以分享给同事",
      },
    },
    plugins: [
      ["core-usage", "用量与计费", "Token 消耗", "◔"],
      ["core-plugin-creator", "插件创作", "插件创作", "◆"],
      ["demo.monitor", "系统监控", "系统监控", "▤"],
      ["demo.notes", "便签", "便签", "✎"],
      ["demo.files", "文件速览", "文件速览", "▣"],
      ["demo.clipboard", "剪贴板", "剪贴板", "⧉"],
      ["demo.focus", "专注计时", "专注计时", "◷"],
      ["demo.reader", "网页摘要", "网页摘要", "⌁"],
      ["demo.translate", "翻译", "翻译", "⇄"],
    ],
  },
  en: {
    profile: "Alex",
    sessions: [
      { id: 1, title: "Unify the fetch signature", updated_at: "2026-12-08 22:10", msg_count: 14 },
      { id: 2, title: "Plugin system demo", updated_at: "2026-12-07 14:02", msg_count: 2 },
      { id: 3, title: "Weekly network report", updated_at: "2026-12-06 18:02", msg_count: 12 },
    ],
    prompt: "Unify every fetch call, get tests green, then have a sub-agent review it independently.",
    first: "Plan first: this touches several files, so I will map the changes, update every call site, then run tests and an independent review.\n\n[plan] Unify fetch signature → all call sites green, review passed\n\n1. Find every fetch( call\n2. Update the signature and call sites\n3. Run tests, then hand off to a review sub-agent",
    final: "12 call sites unified, 42 tests passing.\n\nIndependent review: 0 blockers, 2 minor issues recorded.\n\nWant me to fix those 2 minor issues as well?",
    tool: {
      search: ["12 calls across 6 files", "Searching fetch calls"],
      edit: ["Updated 6 files, +64 −41", "Unifying fetch signature"],
      agents: ["A1 review: 0 blockers · 2 minor; A2 checked the official signature docs", "Dispatching sub-agents in parallel"],
      test: ["42 passed in 3.1s", "Running tests"],
    },
    todos: [
      ["Find fetch calls", "done"],
      ["Update signature and call sites", "doing"],
      ["Run tests + independent review", "pending"],
    ],
    todosDone: [
      ["Find fetch calls", "done"],
      ["Update signature and call sites", "done"],
      ["Run tests + independent review", "done"],
    ],
    changes: {
      total: 6, added: 64, removed: 41,
      items: [
        { name: "client.ts", path: "src/api/client.ts" },
        { name: "loader.ts", path: "src/api/loader.ts" },
        { name: "sync.ts", path: "src/api/sync.ts" },
      ],
    },
    vd: {
      logs: [
        { kind: "system", time: "00:00:01", text: "Start model computer", detail: "Disposable sandbox · network off" },
        { kind: "action", time: "00:00:06", text: "Write out/index.html", detail: "1.8 KB" },
        { kind: "action", time: "00:00:11", text: "Run python -m http.server 8000", detail: "port 8000" },
        { kind: "action", time: "00:00:16", text: "Open browser window", detail: "Acme Studio" },
        { kind: "action", time: "00:00:21", text: "Read UI tree", detail: "12 controls" },
        { kind: "system", time: "00:00:25", text: "Export artifacts", detail: "out/acme-site.zip" },
      ],
    },
    typeDelay: 24,
    streamDelay: 32,
    chunk: 5,
    panels: {
      usage: {
        title: "Token Usage",
        plugin: "Usage & Billing",
        eyebrow: "USAGE · THIS MONTH",
        amount: "¥ 12.84",
        sub: "about 1.28M tokens · 18% less than last month",
        chip: "Live",
        cards: [
          ["Input", "862K"],
          ["Output", "214K"],
          ["Cache hit", "2.1M"],
          ["Requests", "328"],
        ],
        chartTitle: "Last 12 days",
        tableTitle: "By model",
        rows: [
          ["DeepSeek Flash", "68%", "¥ 8.72"],
          ["Kimi K2", "21%", "¥ 2.69"],
          ["GLM-4.6", "11%", "¥ 1.43"],
        ],
        foot: "Real provider usage · 60-second cache",
      },
      creator: {
        title: "Plugin Creator",
        plugin: "core-plugin-creator",
        eyebrow: "PLUGIN CREATOR",
        heading: "Turn one request into a working plugin",
        sub: "Design manifest → generate files → self-check → hot reload",
        chip: "Hot-loaded · 1.2s",
        steps: [
          ["01", "Design manifest", "id, tools, panel and permissions"],
          ["02", "Generate files", "plugin.json / main.py / panel.html"],
          ["03", "Self-check", "call the tool after hot reload"],
        ],
        tree: "Plugins/demo.notes/\n├─ plugin.json\n├─ main.py\n└─ panel.html",
        foot: "The plugin API and manifest schema are built in",
      },
      monitor: {
        title: "System Monitor",
        plugin: "demo.monitor",
        eyebrow: "SYSTEM · LIVE",
        heading: "How this PC is doing",
        sub: "CPU, memory, disk and network refresh every second",
        chip: "Running",
        stats: [
          ["CPU", "23%", "8 cores · 3.4 GHz"],
          ["Memory", "41%", "13.1 / 32 GB"],
          ["Disk", "62%", "NVMe · 42°C"],
          ["Network", "1.2 MB/s", "down · 0.3 up"],
        ],
        procTitle: "Top processes",
        procs: [
          ["chrome.exe", "8.4%", "2.1 GB"],
          ["Nexus.exe", "3.1%", "860 MB"],
          ["Code.exe", "2.2%", "1.4 GB"],
        ],
        foot: "Read locally, never uploaded",
      },
      notes: {
        title: "Notes",
        plugin: "demo.notes",
        eyebrow: "NOTES · TODAY",
        heading: "Three small things",
        sub: "Plugin data, stored on this machine",
        chip: "3 notes",
        notes: [
          ["14:30", "Add the plugin guide to the README", "done"],
          ["16:00", "Add a weekly view to the token panel", "doing"],
          ["Tomorrow", "Wrap the old script as a plugin", "todo"],
        ],
        foot: "Drop it into Plugins to share with a teammate",
      },
    },
    plugins: [
      ["core-usage", "Usage & Billing", "Token Usage", "◔"],
      ["core-plugin-creator", "Plugin Creator", "Plugin Creator", "◆"],
      ["demo.monitor", "System Monitor", "System Monitor", "▤"],
      ["demo.notes", "Notes", "Notes", "✎"],
      ["demo.files", "Files", "Files", "▣"],
      ["demo.clipboard", "Clipboard", "Clipboard", "⧉"],
      ["demo.focus", "Focus Timer", "Focus Timer", "◷"],
      ["demo.reader", "Reader", "Reader", "⌁"],
      ["demo.translate", "Translate", "Translate", "⇄"],
    ],
  },
};

const T = TEXT[LANG];

const SCENE = path.resolve("scene/v040");
const INDEX = path.join(SCENE, "app/web/index.html");
{
  // 每次都从当前工作区复制最新前端，避免复用旧场景录出过期界面。
  const src = path.resolve("../../app/web");
  fs.rmSync(SCENE, { recursive: true, force: true });
  fs.mkdirSync(path.join(SCENE, "app"), { recursive: true });
  fs.cpSync(src, path.join(SCENE, "app", "web"), { recursive: true });
}
const URL = "file:///" + INDEX.replace(/\\/g, "/");
const REC = path.resolve(LANG === "en" ? "rec-en" : "rec");
const FRAMES = path.join(REC, "frames");
const CHROME = "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const W = 1600;
const H = 900;

/* ---------------- 插件面板 HTML ---------------- */
const BASE_CSS = `
*{box-sizing:border-box}
html,body{height:100%}
body{margin:0;background:var(--nx-bg,#fff);color:var(--nx-text,#0f1115);
  font-family:"Microsoft YaHei","PingFang SC","Segoe UI",system-ui,sans-serif;
  -webkit-font-smoothing:antialiased}
.wrap{padding:18px 22px 18px;min-height:100%;display:flex;flex-direction:column;gap:12px}
.top{display:flex;align-items:flex-start;justify-content:space-between;gap:16px}
.eyebrow{font-size:10.5px;letter-spacing:1.7px;color:var(--nx-text3,#8b9199);text-transform:uppercase}
h1{margin:7px 0 4px;font-size:28px;line-height:1.05;letter-spacing:-.8px;font-weight:700}
.sub{font-size:12px;color:var(--nx-text2,#61666b);line-height:1.5}
.chip{font-size:11.5px;padding:5px 10px;border-radius:99px;white-space:nowrap;
  background:var(--nx-accent-soft,rgba(65,118,230,.12));color:var(--nx-accent,#4176e6)}
.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:9px}
.card{border:1px solid var(--nx-border1,#e7e9ee);border-radius:11px;padding:10px 12px;
  background:var(--nx-layer1,#fff)}
.card span{font-size:11px;color:var(--nx-text3,#8b9199)}
.card b{display:block;margin-top:6px;font-size:18px;letter-spacing:-.4px}
.panel{border:1px solid var(--nx-border1,#e7e9ee);border-radius:11px;
  background:var(--nx-layer1,#fff);padding:12px 14px}
.panel-title{font-size:11.5px;font-weight:600;color:var(--nx-text2,#61666b);margin-bottom:9px}
.foot{font-size:11px;color:var(--nx-text3,#8b9199);margin-top:auto}
`;

const BARS = [38, 52, 44, 61, 49, 72, 66, 58, 81, 69, 74, 63];
const chartHTML = BARS.map((h, i) =>
  `<i style="height:${h}%;${i === 10 ? "opacity:1;" : "opacity:.42;"}"></i>`
).join("");

function usageHTML(p) {
  const head = LANG === "en" ? ["model", "share", "cost"] : ["模型", "占比", "费用"];
  return `<!DOCTYPE html><html><head><meta charset="utf-8"><style>${BASE_CSS}
    .chart{display:flex;align-items:flex-end;gap:7px;height:62px;padding:4px 2px 0}
    .chart i{flex:1;border-radius:4px 4px 2px 2px;
      background:linear-gradient(180deg,var(--nx-accent,#4176e6),rgba(65,118,230,.18));
      transform-origin:bottom;animation:grow .6s cubic-bezier(.16,1,.3,1) both}
    .chart i:nth-child(2n){animation-delay:.04s}
    @keyframes grow{from{transform:scaleY(.15);opacity:0}to{transform:scaleY(1);opacity:1}}
    table{width:100%;border-collapse:collapse;font-size:12px}
    th{text-align:left;color:var(--nx-text3,#8b9199);font-weight:500;padding:0 0 6px}
    td{padding:6px 0;border-top:1px solid var(--nx-border1,#eef0f4)}
    td:last-child,th:last-child{text-align:right}
    .bar{height:5px;border-radius:3px;background:var(--nx-layer2,#f0f2f6);overflow:hidden;margin-top:5px}
    .bar i{display:block;height:100%;border-radius:3px;background:var(--nx-accent,#4176e6)}
    .row{display:grid;grid-template-columns:1.4fr .8fr 1fr 70px;gap:10px;align-items:center}
  </style></head><body><div class="wrap">
    <div class="top"><div><div class="eyebrow">${p.eyebrow}</div><h1>${p.amount}</h1>
      <div class="sub">${p.sub}</div></div><span class="chip">${p.chip}</span></div>
    <div class="cards">${p.cards.map(([k, v]) =>
      `<div class="card"><span>${k}</span><b>${v}</b></div>`).join("")}</div>
    <div class="panel"><div class="panel-title">${p.chartTitle}</div><div class="chart">${chartHTML}</div></div>
    <div class="panel"><div class="panel-title">${p.tableTitle}</div><table>
      <tr><th>${head[0]}</th><th>${head[1]}</th><th>${head[2]}</th></tr>
      ${p.rows.map(([m, s, c]) => `<tr><td>${m}</td><td><div class="bar"><i style="width:${s}"></i></div></td><td>${c}</td></tr>`).join("")}
    </table></div>
    <div class="foot">${p.foot}</div>
  </div></body></html>`;
}

function creatorHTML(p) {
  return `<!DOCTYPE html><html><head><meta charset="utf-8"><style>${BASE_CSS}
    .steps{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
    .step{border:1px solid var(--nx-border1,#e7e9ee);border-radius:11px;padding:11px 12px;
      background:var(--nx-layer1,#fff)}
    .step em{font-style:normal;font-size:10.5px;font-weight:700;color:var(--nx-accent,#4176e6)}
    .step b{display:block;margin:6px 0 3px;font-size:13px}
    .step span{font-size:11px;color:var(--nx-text3,#8b9199);line-height:1.4}
    pre{margin:0;border:1px solid var(--nx-border1,#e7e9ee);border-radius:11px;
      background:var(--nx-layer2,#f7f8fa);padding:12px 14px;font-size:11.5px;line-height:1.55;
      font-family:"JetBrains Mono",Consolas,monospace;color:var(--nx-text2,#3c4046);overflow:hidden}
    .ok{display:flex;align-items:center;gap:8px;font-size:12px;color:var(--nx-success,#1f9d63)}
    .ok i{width:16px;height:16px;border-radius:50%;background:var(--nx-success,#1f9d63);
      display:inline-flex;align-items:center;justify-content:center;color:#fff;font-style:normal;font-size:10px}
  </style></head><body><div class="wrap">
    <div class="top"><div><div class="eyebrow">${p.eyebrow}</div><h1 style="font-size:25px;letter-spacing:-.4px">${p.heading}</h1>
      <div class="sub">${p.sub}</div></div><span class="chip">${p.chip}</span></div>
    <div class="steps">${p.steps.map(([n, t, d]) =>
      `<div class="step"><em>${n}</em><b>${t}</b><span>${d}</span></div>`).join("")}</div>
    <pre>${p.tree}</pre>
    <div class="ok"><i>✓</i><span>demo.notes · enabled · tools: note_add, note_list</span></div>
    <div class="foot">${p.foot}</div>
  </div></body></html>`;
}

function monitorHTML(p) {
  return `<!DOCTYPE html><html><head><meta charset="utf-8"><style>${BASE_CSS}
    .cards{grid-template-columns:repeat(4,1fr)}
    .card b{font-size:22px}
    .card em{display:block;margin-top:4px;font-style:normal;font-size:10.5px;color:var(--nx-text3,#8b9199)}
    .line{height:56px;display:flex;align-items:flex-end;gap:4px}
    .line i{flex:1;border-radius:3px 3px 1px 1px;background:var(--nx-layer2,#eef0f4)}
    .line i.on{background:var(--nx-accent,#4176e6)}
    .row{display:flex;align-items:center;justify-content:space-between;padding:7px 0;
      border-top:1px solid var(--nx-border1,#eef0f4);font-size:12px}
    .row:first-child{border-top:0}
    .row b{font-family:"JetBrains Mono",Consolas,monospace;font-weight:600}
    .row span{color:var(--nx-text3,#8b9199);font-size:11.5px}
  </style></head><body><div class="wrap">
    <div class="top"><div><div class="eyebrow">${p.eyebrow}</div><h1 style="font-size:25px;letter-spacing:-.4px">${p.heading}</h1>
      <div class="sub">${p.sub}</div></div><span class="chip">${p.chip}</span></div>
    <div class="cards">${p.stats.map(([k, v, d]) =>
      `<div class="card"><span>${k}</span><b>${v}</b><em>${d}</em></div>`).join("")}</div>
    <div class="panel"><div class="panel-title">CPU · 60s</div><div class="line">
      ${[18,24,20,31,26,22,29,35,28,24,21,23,27,25,22,20,24,23,26,24].map((v, i) =>
        `<i class="${v > 24 ? "on" : ""}" style="height:${v * 2.4}%"></i>`).join("")}
    </div></div>
    <div class="panel"><div class="panel-title">${p.procTitle}</div>
      ${p.procs.map(([n, c, m]) => `<div class="row"><b>${n}</b><span>${c} · ${m}</span></div>`).join("")}
    </div>
    <div class="foot">${p.foot}</div>
  </div></body></html>`;
}

function notesHTML(p) {
  const tone = ["#fff7d6", "#e8f2ff", "#e9f8ee"];
  return `<!DOCTYPE html><html><head><meta charset="utf-8"><style>${BASE_CSS}
    .notes{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
    .note{border-radius:11px;padding:12px 13px;min-height:124px;display:flex;flex-direction:column;
      border:1px solid rgba(16,24,40,.06);color:#2b2f36}
    .note time{font-size:10.5px;opacity:.55;font-family:"JetBrains Mono",Consolas,monospace}
    .note p{margin:10px 0 0;font-size:13px;line-height:1.5;flex:1}
    .note i{font-style:normal;font-size:10.5px;padding:3px 7px;border-radius:99px;
      background:rgba(15,17,21,.08);align-self:flex-start}
    .note.done p{text-decoration:line-through;opacity:.55}
  </style></head><body><div class="wrap">
    <div class="top"><div><div class="eyebrow">${p.eyebrow}</div><h1 style="font-size:25px;letter-spacing:-.4px">${p.heading}</h1>
      <div class="sub">${p.sub}</div></div><span class="chip">${p.chip}</span></div>
    <div class="notes">${p.notes.map(([time, text, state], i) =>
      `<div class="note ${state}" style="background:${tone[i]}"><time>${time}</time><p>${text}</p><i>${state}</i></div>`).join("")}</div>
    <div class="foot">${p.foot}</div>
  </div></body></html>`;
}

function panelFor(pluginId, panelId) {
  if (pluginId === "core-usage") return { html: usageHTML(T.panels.usage), width: 880, height: 540, title: T.panels.usage.title, icon: "◔", plugin_name: T.panels.usage.plugin };
  if (pluginId === "core-plugin-creator") return { html: creatorHTML(T.panels.creator), width: 820, height: 520, title: T.panels.creator.title, icon: "◆", plugin_name: T.panels.creator.plugin };
  if (pluginId === "demo.monitor") return { html: monitorHTML(T.panels.monitor), width: 840, height: 540, title: T.panels.monitor.title, icon: "▤", plugin_name: T.panels.monitor.plugin };
  if (pluginId === "demo.notes") return { html: notesHTML(T.panels.notes), width: 800, height: 470, title: T.panels.notes.title, icon: "✎", plugin_name: T.panels.notes.plugin };
  return { html: `<html><body style="font-family:sans-serif;padding:24px">${pluginId}/${panelId}</body></html>`, width: 760, height: 560, title: pluginId, icon: "◈", plugin_name: pluginId };
}

const PLUGINS = T.plugins.map(([id, name, title, icon]) => ({
  id, name, title, icon, enabled: true, version: "1.0.0", source: id.startsWith("core-") ? "builtin" : "user",
  tools: id === "demo.notes" ? ["note_add", "note_list"] : [],
}));
const PLUGIN_PANELS = T.plugins.map(([id, name, title, icon]) => ({
  plugin_id: id, plugin_name: name, id: "main", title, icon, toolbar: true,
}));

/* ---------------- 录屏 ---------------- */
fs.rmSync(REC, { recursive: true, force: true });
fs.mkdirSync(FRAMES, { recursive: true });

const browser = await puppeteer.launch({
  executablePath: CHROME,
  headless: "new",
  args: [
    "--allow-file-access-from-files",
    "--hide-scrollbars",
    "--force-color-profile=srgb",
    "--font-render-hinting=none",
    "--disable-lcd-text",
    "--force-device-scale-factor=1",
  ],
});

const page = await browser.newPage();
await page.setViewport({ width: W, height: H, deviceScaleFactor: 1 });

await page.evaluateOnNewDocument(
  (cfg) => {
    const t = cfg.text;
    const settings = {
      model: "deepseek-flash",
      provider: "deepseek",
      active_provider: "deepseek",
      mode: "supervised",
      theme: "light",
      language: cfg.lang,
      accent: "blue",
      context_limit: 131072,
      max_tokens: 65536,
      assistant_name: "Nexus",
      output_dir: "C:\\Users\\donghai\\AppData\\Roaming\\Nexus\\files",
      notify_done: true,
      show_api_errors: true,
      context_compress: true,
      skills_auto: true,
      memory_enabled: true,
      plugins_enabled: true,
      plugins_allow_ui: true,
      plugins_autoload: true,
      thinking: "auto",
      reasoning_effort: "high",
      timeout: 90,
      ui_motion: true,
    };
    const profile = { name: t.profile, color: "blue" };
    const sessions = t.sessions;
    const tree = [
      {
        type: "dir", name: "files", path: "files",
        children: [
          { type: "file", name: "README.md", path: "files/README.md" },
          { type: "file", name: "report.md", path: "files/report.md" },
        ],
      },
      { type: "dir", name: "screenshots", path: "screenshots", children: [] },
    ];
    const report = "# Nexus plugin demo\n\n- Plugins load in about 4 seconds\n- Panels are real in-app windows\n";
    const panel = (payload) => {
      const key = (payload && payload.plugin_id) + ":" + (payload && payload.panel_id);
      const item = cfg.panels[key];
      return item || { html: "<html><body>panel</body></html>", width: 760, height: 560 };
    };

    window.pywebview = {
      api: new Proxy(
        {
          get_state: async () => ({
            ok: true,
            version: "0.4.0",
            data_dir: "C:\\Users\\donghai\\AppData\\Roaming\\Nexus",
            theme: "light",
            language: cfg.lang,
            accent: "blue",
            mode: "supervised",
            profile,
            settings: { ...settings, providers: { deepseek: { configured: true } } },
            providers: {
              deepseek: { configured: true, models: ["deepseek-flash"], name: "DeepSeek" },
            },
            scenes: [],
          }),
          settings_get: async () => settings,
          history_list: async () => ({ ok: true, items: sessions }),
          history_get: async () => ({ ok: true, messages: [], files: [], tool_runs: [], has_more: false, total: 0 }),
          schedule_list: async () => ({ ok: true, items: [] }),
          workspace_tree: async () => ({
            ok: true, root: "C:\\Users\\donghai\\AppData\\Roaming\\Nexus\\files", items: tree,
          }),
          read_preview: async (payload) => ({
            ok: true, path: payload && payload.path, name: "README.md",
            kind: "markdown", content: report, size: 2140,
          }),
          send: async () => ({ ok: true, session_id: 1, run_id: "demo-run", started: true }),
          stop: async () => ({ ok: true }),
          context_stats: async () => ({
            ok: true, used: 12800, limit: 131072, percent: 9.8, summarized: false,
          }),
          sandbox_status: async () => ({
            ok: true, enabled: true, active: true, state: "running", run_id: "vd-demo",
            state_message: cfg.lang === "en" ? "Ready · 1280×800" : "已就绪 · 1280×800",
            display: { width: 1280, height: 800 },
            files: [{ path: "out/acme-site.zip", name: "acme-site.zip" }],
            video_status: {},
          }),
          voice_status: async () => ({ ok: true, ready: true }),
          plugins: async (action, payload) => {
            if (action === "list") {
              return {
                ok: true, items: cfg.plugins,
                dir: "C:\\Users\\donghai\\AppData\\Roaming\\Nexus\\Plugins",
                enabled: true, allow_user: true, allow_ui: true, autoload: true,
              };
            }
            if (action === "panels") return { ok: true, items: cfg.panelItems };
            if (action === "commands") return { ok: true, items: [] };
            if (action === "ui") return { ok: true, items: [] };
            if (action === "panel_open") {
              return { ok: true, token: "demo", ...panel(payload) };
            }
            return { ok: true };
          },
          list_files: async () => ({ ok: true, items: [] }),
          pick_files: async () => ({ ok: true, items: [] }),
          browser_embed_close_all: async () => ({ ok: true }),
          log_js: async () => ({ ok: true }),
        },
        {
          get(target, key) {
            if (key in target) return target[key];
            return async () => ({ ok: true });
          },
        }
      ),
    };
  },
  {
    lang: LANG,
    text: T,
    plugins: PLUGINS,
    panelItems: PLUGIN_PANELS,
    panels: Object.fromEntries(
      ["core-usage", "core-plugin-creator", "demo.monitor", "demo.notes"].map((id) => [
        id + ":main", panelFor(id, "main"),
      ])
    ),
  }
);

await page.goto(URL, { waitUntil: "load" });
await page.waitForSelector("#thread", { visible: true });
await page.waitForSelector("#pluginMenuBtn", { visible: true, timeout: 15000 });
await page.addStyleTag({ content: DESKTOP_CSS });
await new Promise((r) => setTimeout(r, 900));

/* ---------- 录制 ---------- */
const client = await page.createCDPSession();
const frames = [];
let seq = 0;
let t0 = Date.now();
let chain = Promise.resolve();

client.on("Page.screencastFrame", (evt) => {
  const i = ++seq;
  const file = path.join(FRAMES, `f_${String(i).padStart(4, "0")}.png`);
  const t = (evt.metadata.timestamp || 0) * 1000;
  chain = chain.then(async () => {
    fs.writeFileSync(file, Buffer.from(evt.data, "base64"));
    frames.push({ file, t });
    try {
      await client.send("Page.screencastFrameAck", { sessionId: evt.sessionId });
    } catch (e) { /* page closed */ }
  });
});

const marks = [];
const mark = (name) => marks.push({ name, t: (Date.now() - t0) / 1000 });

t0 = Date.now();
await client.send("Page.startScreencast", {
  format: "png", maxWidth: W, maxHeight: H, everyNthFrame: 1,
});

const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const fire = (evt) => page.evaluate((e) => window.Nexus && window.Nexus.onEvent(e), evt);
const clickPlugin = async (pluginId) => {
  const ok = await page.evaluate((id) => {
    const btn = Array.from(document.querySelectorAll(".plugin-grid-item"))
      .find((el) => el.dataset.plugin === id);
    if (!btn) return false;
    btn.dispatchEvent(new MouseEvent("click", { bubbles: true }));
    return true;
  }, pluginId);
  if (!ok) throw new Error("plugin grid item missing: " + pluginId);
};

const stream = async (id, text, delay, step) => {
  for (let i = step; i <= text.length; i += step) {
    await fire({ type: "assistant_delta", id, text: text.slice(i - step, i), session_id: 1 });
    await wait(delay);
  }
};

const tool = async (id, name, args, activity, summary, hold) => {
  await fire({ type: "tool_start", id, name, args, activity, origin: "" });
  await wait(hold);
  await fire({
    type: "tool_end", id, name, ok: true, summary,
    ms: Math.round(hold * 0.8),
  });
  await wait(200);
};

/* 1. 空状态 */
await wait(700);
mark("intro");

/* 2. 输入并发送 */
await page.click("#input");
await page.type("#input", T.prompt, { delay: T.typeDelay });
await wait(220);
mark("typing");
await page.click("#sendBtn");
await wait(480);
mark("send");

/* 3. 规划：先声明计划，再列待办 */
await fire({ type: "state", status: "working", session_id: 1 });
await stream("m1", T.first, T.streamDelay, T.chunk);
await fire({ type: "assistant_done", id: "m1", text: T.first, session_id: 1 });
await fire({
  type: "todo",
  items: T.todos.map(([text, status]) => ({ text, status })),
});
await wait(900);
mark("plan");

/* 4. 搜索全部 fetch 调用 */
await tool("t1", "fs_search", { pattern: "fetch\\(", dir: "src" },
  T.tool.search[1], T.tool.search[0], 520);
mark("search");

/* 5. 统一签名并改调用点 */
await tool("t2", "fs_edit", { path: "src/api/client.ts" },
  T.tool.edit[1], T.tool.edit[0], 560);
mark("edit");

/* 6. 并行子代理：审查 + 查资料 */
await tool("t3", "subagent", {
  tasks: [
    { agent: "review", task: "审查本次改动" },
    { agent: "query", task: "核对官方签名用法" },
  ],
}, T.tool.agents[1], T.tool.agents[0], 1300);
mark("agents");

/* 展开工具链，让并行子代理卡片露出来 */
await page.evaluate(() => {
  const head = document.querySelector(".tool-chain .fold-head");
  if (head) head.dispatchEvent(new MouseEvent("click", { bubbles: true }));
});
await wait(650);

/* 7. 跑测试，待办全部完成 */
await tool("t4", "shell_exec", { command: "python -m pytest -q" },
  T.tool.test[1], T.tool.test[0], 780);
await fire({
  type: "todo",
  items: T.todosDone.map(([text, status]) => ({ text, status })),
});
mark("test");

/* 8. 交付：结论 + 改动汇总 */
await fire({ type: "state", status: "working", session_id: 1 });
await stream("m2", T.final, T.streamDelay, T.chunk);
await fire({ type: "assistant_done", id: "m2", text: T.final, session_id: 1 });
await fire({ type: "run_end", session_id: 1 });
await wait(240);
await fire({
  type: "changes", run_id: "demo-run",
  total: T.changes.total, added: T.changes.added, removed: T.changes.removed,
  items: T.changes.items,
});
await wait(900);

/* 9. 模型电脑：右侧面板 + 沙箱画面 + 操作记录 */
await page.click("#rpToggle");
await wait(500);
await page.click("#rpTabAdd");
await wait(450);
await page.evaluate(() => {
  const btn = document.querySelector('#rpTabMenu [data-kind="sandbox"]');
  if (btn) btn.dispatchEvent(new MouseEvent("click", { bubbles: true }));
});
await wait(1600);
await page.evaluate((html) => {
  const wrap = document.getElementById("vdScreenWrap");
  if (!wrap) return;
  wrap.style.position = "relative";
  let fake = document.getElementById("vdFake");
  if (!fake) {
    fake = document.createElement("div");
    fake.id = "vdFake";
    wrap.appendChild(fake);
  }
  fake.innerHTML = html;
}, DESKTOP_HTML);
await wait(900);
mark("computer");

for (const entry of T.vd.logs) {
  await page.evaluate((e) => {
    const box = document.getElementById("vdTimeline");
    if (!box) return;
    const empty = box.querySelector(".vdesktop-log-empty");
    if (empty) empty.remove();
    const el = document.createElement("div");
    el.className = "vd-log " + e.kind + (e.ok === false ? " failed" : "");
    el.innerHTML = '<span class="vd-log-time">' + e.time + "</span>" +
      '<span class="vd-log-dot"></span><div class="vd-log-body">' +
      '<div class="vd-log-text">' + e.text + "</div>" +
      (e.detail ? '<div class="vd-log-detail">' + e.detail + "</div>" : "") +
      "</div>";
    box.appendChild(el);
    box.scrollTop = box.scrollHeight;
  }, entry);
  await wait(650);
}
await wait(3800);
mark("computer-log");

/* 10. 插件系统：九宫格 + 四个面板 */
await page.click("#rpClose");
await wait(700);
await page.click("#pluginMenuBtn");
await wait(1100);
mark("grid");
await clickPlugin("core-usage");
await wait(2800);
mark("usage");
await page.click("#pluginMenuBtn");
await wait(500);
await clickPlugin("core-plugin-creator");
await wait(2800);
mark("creator");
await page.click("#pluginMenuBtn");
await wait(500);
await clickPlugin("demo.monitor");
await wait(2600);
mark("monitor");
await page.click("#pluginMenuBtn");
await wait(500);
await clickPlugin("demo.notes");
await wait(2600);
mark("notes");
await wait(1400);
mark("outro");

await client.send("Page.stopScreencast");
await chain;
await browser.close();

/* ---------- 时间轴 ---------- */
if (!frames.length) {
  console.error("no frames captured");
  process.exit(1);
}
const base = frames[0].t;
const timeline = frames.map((f) => ({ file: path.basename(f.file), t: (f.t - base) / 1000 }));
const duration = Math.max(
  timeline[timeline.length - 1].t,
  (Date.now() - t0) / 1000
);
fs.writeFileSync(
  path.join(REC, "timeline.json"),
  JSON.stringify({ lang: LANG, width: W, height: H, duration, frames: timeline, marks }, null, 2)
);
console.log("lang:", LANG, "frames:", frames.length, "duration:", duration.toFixed(2) + "s");
console.log("marks:", marks.map((m) => `${m.name}@${m.t.toFixed(2)}`).join(" "));
