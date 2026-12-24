/* Nexus 官网交互：双语、主题、网页试用对话（浏览器直连厂商接口） */
(function () {
  "use strict";

  /* ---------------- 语言 ---------------- */
  var EN = {
    "本地优先 · Windows 桌面 AI 助手": "Local-first · Windows desktop AI assistant",
    "能力": "Capabilities",
    "在线试用": "Live demo",
    "安全": "Security",
    "下载": "Download",
    "版本": "Versions",
    "常见问题": "FAQ",
    "最新版本": "Latest version",
    "每个版本，都让桌面更顺手一点": "Every release makes the desktop a little smoother",
    "安装包只从官网和 GitHub Releases 发布。下面是最新版本的内容，历史版本可在 GitHub 查看。":
      "Installer builds ship only from this site and GitHub Releases. Here is what changed in the latest version; older releases are on GitHub.",
    "最新": "Latest",
    "GitHub 发布页": "GitHub release",
    "技能（Skills）：内置会议纪要、电脑排查、单页网页与周报，可用 / 或 + 调用，也能导入自己的 SKILL.md":
      "Skills: built-in meeting notes, PC triage, single-page site, and weekly report; invoke with / or +, or add your own SKILL.md",
    "插件系统：Plugins 文件夹或 ZIP 放入即用，约 4 秒自动加载；插件可加工具、技能、命令、面板与主界面注入，面板支持多窗口、标签、拖动、缩放":
      "Plugin system: drop a folder or ZIP into Plugins and it loads in about 4 seconds; plugins add tools, skills, commands, panels, and main-window UI, with multi-window panels, tabs, drag, and resize",
    "插件创作：内置插件创作技能与完整插件 API，AI 可以按规范写插件并立即热加载":
      "Plugin Creator: a built-in skill and complete plugin API let the AI write a plugin to spec and hot-load it",
    "Agent 循环 V3：explore / plan / general 三种子代理、循环守卫与真实 Token 用量统计":
      "Agent loop V3: explore / plan / general sub-agents, loop guards, and real provider token usage",
    "电脑控制模式：控制期间只开放桌面工具，按 Esc 可随时拿回键鼠，对话不中断":
      "Computer Control mode: only desktop tools while controlling; Esc returns the mouse and keyboard without ending the chat",
    "完整历史：分段提取全部消息并显示进度，工具参数、结果与思考过程加密保存":
      "Full history: every message is paged in with progress; tool arguments, results, and reasoning are stored encrypted",
    "插件系统": "Plugin system",
    "插件": "Plugins",
    "放入即用": "Drop-in",
    "插件放入即用": "Drop-in plugins",
    "多窗口": "Multi-window",
    "本地优先 · Windows 桌面 AI 助手 · 0.5.0 灵动岛语音与 Agent Team":
      "Local-first · Windows desktop AI assistant · 0.5.0 Island voice & Agent Team",
    "把电脑交给 AI，": "Hand your PC to AI,",
    "把桌面交给团队与插件。": "the desktop runs on teams and plugins.",
    "说一句「帮我把网修好」或「给我做一个用量面板」，Nexus 就去做。Agent 循环 V4 先理解、再规划，分头构建并独立审查；模型电脑在一次性 Windows 工作区里跑命令、开浏览器；30+ 个内置工具与可热加载的插件，把文件和桌面操作都接上。":
      "Say “fix my network” or “build me a usage panel” and Nexus does it. Agent loop V4 understands, plans, builds in parallel and reviews independently; Model computer runs commands and browsers inside a disposable Windows workspace; 30+ built-in tools and hot-loadable plugins cover files and desktop control.",
    "Agent V4 五阶段": "Agent V4 · 5 stages",
    "10 家厂商 + 自定义": "10 providers + custom",
    "五阶段": "5 stages",
    "一次性": "Disposable",
    "10 家 + 自定义": "10 + custom",
    "实机演示": "Product demo",
    "40 秒，看它把一件事做完": "40 seconds, one job done",
    "Agent 循环 V4 先理解、再规划，分头构建并独立审查；模型电脑在一次性 Windows 工作区里执行；最后用插件面板查看结果。":
      "Agent loop V4 understands, plans, builds in parallel and reviews independently; Model computer executes inside a disposable Windows workspace; plugin panels show the result.",
    "中文界面 · Agent 循环 V4 / 模型电脑 / 插件面板": "Chinese UI · Agent loop V4 / Model computer / Plugin panels",
    "不想看录屏？直接在浏览器里试用": "Skip the film? Try it in your browser",
    "先看看插件怎么用，再决定要不要装": "See the plugin system first, then decide",
    "下面是网页试用：对话与插件面板的界面演示，不是桌面版的完整复制。点左上角的 + 打开插件面板，也可以直接对话；填一个你自己的 API Key 就能开始，Key 只留在这台设备的浏览器里。":
      "This is a web demo of the chat and plugin panels — not a full copy of the desktop app. Click the + in the top-left to open plugin panels, or just chat. Add your own API key to start; it stays in this browser.",
    "网页版对话 + 插件面板演示：写文案、解释概念，也可以点左上角的 + 看插件":
      "Web chat + plugin panel preview: write, explain, or click + to explore plugins",
    "能力不是写死的，可以自己长出来": "Capabilities are not hard-coded — they can grow.",
    "把插件文件夹或 ZIP 放进 Plugins，几秒内自动加载。插件可以注册工具、技能、命令、独立面板，甚至改主界面；内置插件创作，AI 可以按规范给你写新插件。":
      "Drop a plugin folder or ZIP into Plugins and it loads within seconds. Plugins can register tools, skills, commands, standalone panels, and even change the main window. The built-in Plugin Creator lets the AI write new plugins to spec.",
    "插件能加什么": "What a plugin can add",
    "插件不只是提示词。它可以注册工具、技能、斜杠命令、独立面板，也可以向主界面注入 CSS/JS，做出真正属于你的工作台。":
      "A plugin is more than a prompt. It can register tools, skills, slash commands, standalone panels, or inject CSS/JS into the main window to build a workspace that is truly yours.",
    "工具、技能与 / 命令": "Tools, skills and slash commands",
    "应用内多窗口面板": "In-app multi-window panels",
    "拖动、缩放、标签与最小化": "Drag, resize, tabs and minimize",
    "AI 自己写插件": "The AI writes plugins",
    "内置插件创作与完整插件 API。你只要说清楚想要什么，模型会先查清单规范和已有插件，再生成文件、自检并热加载。":
      "The built-in Plugin Creator and a complete plugin API. Describe what you want; the model checks the manifest schema and existing plugins, generates the files, verifies them, and hot-loads the result.",
    "先查 plugin_api，不猜字段": "Checks plugin_api instead of guessing fields",
    "生成后直接调用工具自检": "Calls the new tool to verify itself",
    "保存即生效，不用重启": "Takes effect on save, no restart",
    "插件面板示例": "Sample plugin panels",
    "Token 用量": "Token Usage",
    "插件创作": "Plugin Creator",
    "系统监控": "System Monitor",
    "便签": "Notes",
    "文件速览": "Files",
    "剪贴板": "Clipboard",
    "专注计时": "Focus Timer",
    "网页摘要": "Reader",
    "翻译": "Translate",
    "插件安全吗？": "Are plugins safe?",
    "插件默认在独立进程运行，只能使用清单声明的权限；可以随时在设置里停用、重载或删除。来路不明的插件，先看清单或让 AI 用 plugin_detail 检查，再决定是否启用。":
      "Plugins run in a separate process and can only use the permissions declared in their manifest. You can disable, reload or delete them at any time. For an unfamiliar plugin, inspect the manifest or ask the AI to check it with plugin_detail before enabling it.",
    "插件和技能有什么区别？": "How are plugins different from skills?",
    "技能是提示词与流程，适合复用做法；插件可以注册工具、斜杠命令、独立面板，甚至修改主界面，适合新增真正的能力。两者可以一起用。":
      "Skills are prompts and procedures for reusing a way of working. Plugins register tools, slash commands, standalone panels, or main-window UI for adding real capabilities. They work well together.",
    "从 GitHub 下载安装包": "Download from GitHub",
    "查看源代码": "View source",
    "版权所有 · MITNC-1.0 许可": "All rights reserved · MITNC-1.0 licensed",
    "当前版本": "Current version",
    "发布日期": "Released",
    "发布渠道": "Channels",
    "官网 · GitHub Releases": "This site · GitHub Releases",
    "切换语言": "Switch language",
    "下载 Windows 版": "Download for Windows",
    "把电脑，": "Your PC,",
    "交给一句话。": "handled in one sentence.",
    "在浏览器里试用": "Try in your browser",
    "30+ 个工具": "30+ tools",
    "双击即用": "Double-click to run",
    "30+ 个": "30+",
    "未配置": "Not set",
    "已配置": "Ready",
    "还没有配置厂商": "No provider configured yet",
    "已保存，仅存本机浏览器": "Saved in this browser only",
    "请填写 API Key": "Enter an API key",
    "接口地址需要以 http:// 或 https:// 开头": "Base URL must start with http:// or https://",
    "请选择或填写模型": "Choose or type a model",
    "已清除 Key": "API key cleared",
    "已删除该厂商配置": "Provider configuration removed",
    "缺少接口地址": "Missing base URL",
    "浏览器不支持流式响应": "This browser does not support streaming",
    "（没有返回内容）": "(empty response)",
    "已停止": "Stopped",
    "已停止生成": "Generation stopped",
    "出错了：": "Something went wrong: ",
    "请求失败": "Request failed",
    "请求失败：": "Request failed: ",
    "。若厂商不允许浏览器直连，请改用其他厂商或桌面版。": ". If this provider blocks browser requests, switch to another provider or use the desktop app.",
    "账户余额不足，请到厂商控制台充值或换一家厂商。": "Insufficient balance. Top up in the provider console or switch providers.",
    "Key 无效或没有权限，请检查后重试。": "Invalid key or no permission. Check it and try again.",
    "接口或模型不存在，请检查接口地址与模型 ID。": "Endpoint or model not found. Check the base URL and model ID.",
    "请求太频繁或额度用尽，稍后再试。": "Rate limited or out of quota. Try again later.",
    "先配置模型和 API Key": "Configure a model and API key first",
    "正在生成…": "Generating…",
    "演示版只保留当前会话": "The demo keeps only the current chat",
    "关闭": "Close",
    "删除配置": "Remove",
    "确定删除该厂商的配置吗？": "Remove this provider's configuration?",
    "先聊两句，再决定要不要装": "Try it before you install it",
    "网页试用": "Web demo",
    "新对话": "New chat",
    "对话": "Chat",
    "模型设置": "Model settings",
    "最近对话": "Recent chats",
    "还没有对话": "No chats yet",
    "演示模式": "Demo mode",
    "网页演示": "Web demo",
    "切换外观": "Toggle theme",
    "演示": "Demo",
    "配置模型": "Configure models",
    "有什么可以帮你？": "What can I help with?",
    "网页版只做对话：写文案、解释概念、给代码片段": "The web demo only chats: copywriting, explanations, code snippets",
    "说说你想做什么…（Enter 发送，Shift+Enter 换行）": "Ask anything… (Enter to send, Shift+Enter for a new line)",
    "模型": "Model",
    "先配置模型": "Configure a model first",
    "Key 仅存本机浏览器": "Key stays in this browser",
    "发送": "Send",
    "配置 API Key…": "Set up an API key…",
    "Key 只保存在本机浏览器的 localStorage，不发送到任何中间服务器；对话会直接从浏览器请求厂商接口。":
      "The key is stored in this browser's localStorage only and is sent straight to the provider — never to an intermediate server of ours.",
    "厂商": "Provider",
    "收起": "Collapse",
    "接口地址": "Base URL",
    "保存并设为当前": "Save and use",
    "清除 Key": "Clear key",
    "0.5.0 新能力": "New in 0.5.0",
    "从会聊天，到能把事做完": "From chatting to getting it done",
    "Agent 循环 V4 把复杂任务拆成五步；模型电脑给出一次性 Windows 工作区；桌面体验把日常摩擦一并处理。":
      "Agent loop V4 breaks complex work into five stages; Model computer gives it a disposable Windows workspace; desktop polish removes everyday friction.",
    "五阶段把事做完": "Five stages, one finished job",
    "先查资料再动手，有歧义先提问，复杂任务先写计划；交付前按原始需求逐条核对。":
      "Check facts before acting, ask when ambiguous, write a plan for complex work, and verify every original requirement before delivery.",
    "query / explore / plan / build / review 五种子代理": "query / explore / plan / build / review sub-agents",
    "tasks 并行派发，after 依赖与 agent_message 通信": "Parallel tasks, after dependencies and in-batch agent_message",
    "改过文件后必须经过独立审查与安全检查": "File changes must pass an independent review and security check",
    "模型电脑": "Model computer",
    "右侧面板里的独立 Windows 工作区：跑命令、管理文件、开浏览器、操作窗口，实时看画面与操作记录。":
      "A dedicated Windows workspace in the right panel for commands, files, browsers and windows, with live view and activity log.",
    "一次性沙箱，关闭后安装、登录、截图与临时文件全部清除":
      "Disposable sandbox; installs, sign-ins, screenshots and temp files are erased on close",
    "默认断网，关闭剪贴板、麦克风、摄像头与打印机":
      "Networking off by default; clipboard, microphone, camera and printing off",
    "只有主动导出的产物会保留到本机": "Only files you export are kept on the host",
    "桌面体验": "Desktop experience",
    "0.4.0 把日常用起来的摩擦一并处理：会话、设置、窄窗和游戏场景都有对应改动。":
      "0.4.0 smooths the everyday friction across chats, settings, narrow windows and games.",
    "会话侧栏排序与按工作区分类": "Sort chats and group them by workspace",
    "设置搜索，输入名称直接跳转并高亮": "Search settings by name, jump and highlight",
    "游戏守护自动优化，退出游戏后恢复": "Game guard boosts automatically and restores after exit",
    "核心能力": "Core capabilities",
    "30+ 个内置工具": "30+ built-in tools",
    "电脑诊断": "PC diagnostics",
    "文件与文档": "Files & documents",
    "单文件网页": "Single-file pages",
    "截图提问": "Screenshot Q&A",
    "语音输入": "Voice input",
    "定时任务": "Scheduled tasks",
    "联网搜索": "Web search",
    "把危险操作放进一次性沙箱": "Put risky work in a disposable sandbox",
    "模型电脑不是远程桌面，也不是把宿主键鼠交出去。它是右侧面板里的独立 Windows 工作区，模型在里面跑命令、装软件、开浏览器；关闭后一切归零。":
      "Model computer is not remote desktop and does not take over your mouse and keyboard. It is a separate Windows workspace in the right panel for commands, installs and browsers; closing it resets everything.",
    "一次性工作区": "Disposable workspace",
    "独立、临时的文件系统与注册表；关闭后安装、登录状态、截图与临时文件全部清除。":
      "A separate, temporary filesystem and registry; installs, sign-ins, screenshots and temp files are erased on close.",
    "不接管宿主": "No host takeover",
    "模型在沙箱里操作，不占用你的鼠标键盘；实时画面与操作记录在右侧面板查看。":
      "The model works inside the sandbox without using your mouse or keyboard; live view and activity stay in the right panel.",
    "默认断网": "Offline by default",
    "网络、剪贴板、麦克风、摄像头与打印机默认关闭；需要时由你显式开启。":
      "Networking, clipboard, microphone, camera and printing are off by default; enable them explicitly when needed.",
    "只保留导出": "Exports only",
    "文件与整个项目目录可按需复制进去；只有你主动导出的产物会回到本机。":
      "Copy files or whole project folders in as needed; only what you explicitly export returns to the host.",
    "沙箱隔离": "Sandbox isolation",
    "模型电脑在一次性 Windows 沙箱里运行，默认断网；关闭后安装、登录与临时文件全部清除，不碰宿主系统。":
      "Model computer runs in a disposable Windows sandbox with networking off by default; closing it erases installs, sign-ins and temp files without touching the host.",
    "模型电脑会动到我的真实系统吗？": "Does Model computer touch my real system?",
    "不会。模型电脑运行在一次性 Windows 沙箱里，拥有独立的临时文件系统与注册表，默认断网，也不接管宿主键鼠；关闭后安装、登录、截图与临时文件全部清除，只有你主动导出的产物会保留。":
      "No. Model computer runs in a disposable Windows sandbox with its own temporary filesystem and registry, networking off by default, and no host mouse or keyboard capture. Closing it erases installs, sign-ins, screenshots and temp files; only files you export are kept.",
    "网页试用是对话与插件面板的界面演示，不是桌面版的完整复制；桌面版有 30+ 个真实工具、模型电脑、文件操作、历史与本地加密配置。":
      "The web demo previews the chat and plugin panels; it is not a full copy of the desktop app. The desktop app adds 30+ real tools, Model computer, file access, history and local encrypted settings.",
    "三件事，一句话就够了": "Three jobs, one sentence",
    "电脑管家": "PC care",
    "网断了、变慢了、某个端口不通，直接问。系统信息、进程、服务、ping / DNS / IP / 代理 / 端口一次查完，再给出能照着做的修复步骤。":
      "Connection down, machine slow, port unreachable — just ask. System info, processes, services, ping / DNS / IP / proxy / ports in one pass, then fix steps you can actually follow.",
    "一句话跑完一轮网络诊断": "A full network check from one sentence",
    "进程、服务、磁盘占用一屏看清": "Processes, services and disk usage in one view",
    "修复命令直接给出，确认即执行": "Repair commands handed over, run on confirm",
    "知识助手": "Knowledge work",
    "把一堆散文件变成能交付的成品：Markdown、CSV、Word、Excel、PPT，或者 CSS、JS、图片全部内联的单文件网页，说一声就生成。":
      "Turn scattered files into something deliverable: Markdown, CSV, Word, Excel, PPT, or single-file pages with CSS, JS and images inlined.",
    "Word / Excel / PPT / PDF 读与写": "Reads and writes Word / Excel / PPT / PDF",
    "单文件网页，双击就能打开": "Single-file pages that open on double-click",
    "截图丢进来就能看图说话": "Drop in a screenshot and ask about it",
    "界面操作": "UI automation",
    "不是所有软件都有 API。Nexus 走 Windows UI 树，找到窗口里的按钮和输入框，把重复的点击和填写替你做掉。":
      "Not every app has an API. Nexus walks the Windows UI tree, finds the real buttons and fields, and does the repetitive clicking and typing for you.",
    "按控件名与类型精准定位": "Targets controls by name and type",
    "点击、输入、快捷键组合都能做": "Clicks, typing and key combos",
    "没有接口的老软件也能自动化": "Automates legacy apps without APIs",
    "放得开，也收得住": "Full power, with brakes",
    "它能读写文件、执行命令、操作界面，所以把权限做成了三档：只让它看、每一步问你、或者放手让它做，按场景随时切换。数据与密钥都留在这台机器上。":
      "It can read and write files, run commands and drive the UI — so permissions come in three tiers: watch only, ask every step, or let it run. Switch whenever the job changes. Data and keys stay on this machine.",
    "数据在你手里": "Your data, your machine",
    "历史、文件与配置都在这台机器上，换台电脑不会自动跟过去；备份与清理都由你决定。":
      "History, files and settings live on this machine — they do not follow you to another PC, and backup or cleanup is your call.",
    "密钥加密保存": "Keys encrypted at rest",
    "每家厂商的 API Key 独立加密（AES-256-GCM，密钥由 Windows DPAPI 保护），只有这台机器解得开。":
      "Each provider's API key is encrypted separately (AES-256-GCM, unlocked by Windows DPAPI) and only this machine can decrypt it.",
    "三档权限": "Three permission tiers",
    "安全 / 监管 / 全部下放：从只读工具到全量工具，一个开关切换，危险动作默认逐条确认。":
      "Safe / supervised / full: from read-only tools to the whole set, one switch, with risky actions confirmed by default.",
    "写入有边界": "Writes stay in bounds",
    "写文件只落在桌面、文档、下载、图片与输出目录；系统目录与浏览器凭据不在范围内。":
      "File writes land in Desktop, Documents, Downloads, Pictures and the output folder; system directories and browser credentials are out of scope.",
    "下载与更新": "Download and updates",
    "装上就能用，更新自动完成": "Install once, update automatically",
    "当前构建": "Current build",
    "安装包由独立下载通道分发；客户端会读取同一通道的 update.json 检查新版本，下载后校验 SHA-256 再安装。":
      "Installers come from a separate download endpoint; the app reads update.json there, verifies SHA-256, then installs.",
    "前往下载通道": "Open download endpoint",
    "查看更新清单": "View update manifest",
    "下载通道目前处于更新流程测试阶段，页面会标注模拟版本；稳定版安装包请以通道内标注为准。":
      "The download endpoint is currently rehearsing the update flow and labels simulated versions; follow the labels there for the stable build.",
    "稳定版": "Stable",
    "下载安装包": "Download installer",
    "复制 SHA-256": "Copy SHA-256",
    "已复制": "Copied",
    "双击安装，不需要预装 Python 或运行库；客户端内置自动更新，读取同一通道的 update.json 检查版本，下载后校验 SHA-256 再安装。":
      "Double-click to install — no Python or runtime needed. The app checks update.json on the same endpoint and verifies SHA-256 before installing.",
    "内置 WebView2": "WebView2 included",
    "支持离线诊断": "Offline diagnostics",
    "更新可断点续传": "Resumable updates",
    "模型电脑 · Windows 沙盒": "Model computer · Windows Sandbox",
    "插件系统与插件创作：Plugins 放入即用，插件可加工具、技能、命令、面板与主界面注入；AI 可以按规范写插件并热加载（继承 0.3.0）":
      "Plugin system and Plugin Creator: drop-ins load from Plugins and can add tools, skills, commands, panels and main-window UI; the AI can write a plugin to spec and hot-load it (from 0.3.0)",
    "安装包": "Installer",
    "自动更新": "Auto-update",
    "内置": "Built in",
    "运行环境": "Runtime",
    "依赖": "Dependencies",
    "内置 WebView2 运行时": "Bundled WebView2 runtime",
    "模型接入": "Model access",
    "10 家厂商 + 自定义": "10 providers + custom",
    "数据位置": "Data location",
    "本机数据目录": "Local data folder",
    "你可能想知道": "Things you may ask",
    "需要联网吗？": "Does it need the internet?",
    "对话需要连你配置的模型服务；文件、历史与配置都留在这台机器上，断网时网络诊断照样能用。":
      "Chat needs the model service you configured; files, history and settings stay on this machine, and network diagnostics still work offline.",
    "支持哪些模型？": "Which models are supported?",
    "内置小米 MiMo、火山方舟、DeepSeek、硅基流动、Kimi、智谱 GLM、MiniMax、通义千问，另可自定义 OpenAI 兼容或 Anthropic 兼容接口。每家 Key 独立保存，可同时配置多家。":
      "MiMo, Volcano Ark, DeepSeek, SiliconFlow, Kimi, Zhipu GLM, MiniMax and Qwen are built in, plus custom OpenAI- or Anthropic-compatible endpoints. Each key is stored separately, and several can be active at once.",
    "会不会乱动我的电脑？": "Will it touch my PC on its own?",
    "默认监管模式：命令执行、打开程序、删除文件与界面操作都会先问你；想让它自己跑，切到全部下放就行。":
      "Supervised by default: commands, app launches, deletions and UI actions ask first. Switch to full access when you want it to run on its own.",
    "网页试用和桌面版有什么区别？": "How is the web demo different?",
    "网页版只做对话；文件读写、命令执行与界面操作，装桌面版就能用。":
      "The web demo just chats. File access, commands and UI control come with the desktop app.",
    "网页版只做对话；桌面版有 30+ 个工具，能读写文件、执行命令、操作界面，也能记住你的历史与配置。":
      "The web demo only chats. The desktop app has 30+ tools, reads and writes files, runs commands, drives the UI, and remembers your history and settings.",
    "更新清单": "Update manifest",
    "本地优先 · 数据在你手里": "Local-first · your data stays yours",
    "下载与更新": "Download and updates",
    "示例：用一个比喻解释本地优先": "Try: explain local-first with one analogy",
    "示例：写一段 80 字内的发布文案": "Try: write an 80-word launch note",
    "示例：把这句话改得更简洁": "Try: tighten this sentence",
    "用一个比喻解释「本地优先」，控制在 80 字内。": "Explain “local-first” with one analogy, under 40 words.",
    "帮 Nexus 写一段 80 字以内的发布文案，语气克制。": "Write a restrained 80-word launch note for Nexus.",
    "把这句话改得更简洁：我们希望能够帮助用户在不需要了解命令行的情况下完成常见的电脑维护工作。":
      "Tighten this sentence: We hope to help users complete common PC maintenance work without needing to understand the command line.",
    "插件文件夹或 ZIP 放进 Plugins，约 4 秒自动发现并启用；删除目录即停止并注销工具，不需要重启。":
      "Drop a plugin folder or ZIP into Plugins; it is discovered and enabled in about 4 seconds. Delete the folder to stop and unregister its tools without a restart.",
    "文件夹 / ZIP 直接放入": "Drop in a folder or ZIP",
    "修改文件后自动热加载": "Hot-reloads when files change",
    "旧 plugins / GameData 目录继续兼容": "Old plugins / GameData folders still work",
    "Agent 循环 V4：理解、规划、构建、审查、交付五阶段；query / explore / plan / build / review 子代理，支持 tasks 并行、after 依赖与同批 agent_message 通信":
      "Agent loop V4: five stages — understand, plan, build, review, deliver; query / explore / plan / build / review sub-agents with parallel tasks, after dependencies and in-batch agent_message",
    "模型电脑：右侧独立 Windows 工作区，一次性沙箱，实时画面与操作记录；可带入文件和项目，关闭后不留痕迹，只有主动导出的产物保留":
      "Model computer: a dedicated Windows workspace in the right panel, a disposable sandbox with live view and activity log; bring files or projects in, and closing leaves no trace except what you export",
    "自动更新与升级引导：下载、安装、重启一次完成；新版介绍页按运行版本生成，升级后数据与插件保持":
      "Auto-update and upgrade guide: download, install and restart in one pass; the what's-new page follows the running version, and data and plugins survive the upgrade",
    "桌面体验：会话侧栏排序与分类、设置搜索、窄窗顶栏收纳、游戏守护自动优化":
      "Desktop experience: chat sidebar sorting and grouping, settings search, narrow-window top bar, automatic game guard",
    "模型接入：8 家厂商 + 自定义，模型目录按各家官方文档更新至 2026 年 12 月":
      "Model access: 8 providers plus custom; catalogs updated from official docs through December 2026"
    ,
    "说一句「小白，帮我打开嘉立创 EDA」或「给我做一个用量面板」，Nexus 就去做。顶部灵动岛待机监听、喊名字唤醒，支持语音打断与声纹门控；Agent Team 在独立工作区里组队分工；插件开放 67 个界面表面；模型电脑在一次性 Windows 工作区里批量执行；Agent 循环 V4 按五步把事做完。":
      "Say “Hey, open JLC EDA” or “build me a usage panel” and Nexus does it. The top island listens for its name, wakes on call, and supports voice barge-in and voiceprint gating; Agent Team splits work in its own workspace; plugins open up 67 UI surfaces; Model computer executes batches inside a disposable Windows workspace; Agent loop V4 finishes the job in five stages.",
    "语音在顶部，团队在侧栏，能力在插件里": "Voice on top, team at the side, capabilities in plugins",
    "0.5.0 把灵动岛语音、Agent Team、插件全量开放与模型电脑批量执行装进桌面；Agent 循环 V4 继续把复杂任务拆成五步。":
      "0.5.0 brings island voice, Agent Team, fully open plugin surfaces and batched model-computer execution to the desktop; Agent loop V4 keeps breaking complex work into five stages.",
    "顶部灵动岛语音": "Top-island voice",
    "待机监听助手名字，喊名字即可唤醒；支持语音打断、自适应 VAD 与声纹门控，配色实时预览。":
      "Listens for the assistant name while idle and wakes on call; voice barge-in, adaptive VAD and voiceprint gating, with a live wave-palette preview.",
    "喊名字唤醒，直接执行桌面任务": "Wake on name, run desktop tasks directly",
    "语音打断、自适应 VAD 与声纹门控": "Voice barge-in, adaptive VAD and voiceprint gating",
    "电脑控制工作区一键清空当前上下文": "Clear the current context in the computer-control workspace",
    "单团队独立工作区": "A single team in its own workspace",
    "队长通过聊天式访谈了解项目并自动划分群组与成员，按 Agent 切换上下文，主对话不再被团队建议打断。":
      "The lead interviews you in chat and assigns groups and members automatically; switch context per agent, and the main chat is no longer interrupted by team suggestions.",
    "队长对话式组队": "Chat-style team onboarding by the lead",
    "并行分工与成员互通": "Parallel work and peer messages",
    "「职能 + agent」统一命名": "Consistent “role + agent” naming",
    "67 个界面表面开放": "67 UI surfaces opened up",
    "插件不只加工具：可挂载设置页、按钮、输入框动作、右侧标签与团队角色，停用自动回滚。":
      "Plugins do more than add tools: they can mount settings pages, buttons, composer actions, right-side tabs and team roles, and roll back automatically when disabled.",
    "声明式 contributions 挂载": "Declarative contributions mounts",
    "依赖树与版本约束": "Dependency tree and version constraints",
    "ZIP / 文件夹 / 链接安装": "ZIP / folder / URL install",
    "灵动岛语音": "Island voice",
    "Agent Team": "Agent Team",
    "插件表面": "Plugin surfaces",
    "模型电脑": "Model computer",
    "批量自动化": "Batched automation",
    "指针批量点击、Unicode 文本输入、界面树批量操作、网页自动化与等待感知，在一次调用内完成序列。":
      "Batched pointer clicks, Unicode text input, UI-tree batches, browser automation and smart waiting — all in a single call.",
    "67 个界面表面与停用回滚": "67 UI surfaces with rollback on disable",
    "顶部灵动岛语音：待机监听、喊名字唤醒、语音打断与声纹门控；电脑控制工作区独立保存指令并支持一键清空当前上下文；默认允许录屏与截图捕获":
      "Top-island voice: idle listening, wake on name, voice barge-in and voiceprint gating; the computer-control workspace keeps commands separate and clears the current context in one click; recording and screenshots are allowed by default",
    "Agent Team：独立工作区中的单个团队，队长对话式组队、并行分工、成员互通与按 Agent 切换上下文；员工使用「职能 + agent」命名":
      "Agent Team: a single team in its own workspace with chat-style onboarding, parallel work, peer messages and per-agent context; members use “role + agent” naming",
    "插件全量开放：67 个界面表面与声明式 contributions，可扩展或替换设置页、按钮、输入框动作、右侧标签与团队角色；右侧插件工作区提供依赖树、版本约束与 ZIP / 文件夹 / 链接安装":
      "Open plugin surfaces: 67 UI surfaces with declarative contributions that extend or replace settings pages, buttons, composer actions, right tabs and team roles; the right-panel Plugins workspace adds a dependency tree, version constraints and ZIP / folder / URL install",
    "模型电脑与批量控制：低延迟通讯、批量指针 / 键盘 / 界面树、浏览器自动化、等待感知与模型电脑鼠标隔离":
      "Model computer and batched control: low-latency transport, batched pointer / keyboard / UI-tree actions, browser automation, smart waiting and cursor isolation",
    "Agent 循环 V4：五阶段默认流程、结合最近对话识别切入工作、三份文档落盘与二次对齐、阶段完成门禁与零改动门禁":
      "Agent loop V4: five-stage default flow, recent-conversation detection for starting work, three documents written to disk and confirmed, a stage gate and a zero-change delivery gate",
    "模型与界面：内置厂商扩至 10 家（含 Baseten、OpenRouter 与 DeepSeek V4.1 Flash 1017 / 1214 快照）；上下文五类、思考折叠、Signal Orb 规划工作区、F11 全屏、设置搜索":
      "Models and UI: built-in providers grow to 10 (including Baseten, OpenRouter and DeepSeek V4.1 Flash 1017 / 1214 snapshots); five context categories, thinking folds, the Signal Orb planning workspace, F11 fullscreen and settings search",
    "内置小米 MiMo、火山方舟、DeepSeek、硅基流动、Kimi、智谱 GLM、MiniMax、通义千问、Baseten、OpenRouter 10 家厂商，另可自定义 OpenAI 兼容或 Anthropic 兼容接口。每家 Key 独立保存，可同时配置多家。":
      "MiMo, Volcano Ark, DeepSeek, SiliconFlow, Kimi, Zhipu GLM, MiniMax, Qwen, Baseten and OpenRouter are built in (10 providers), plus custom OpenAI- or Anthropic-compatible endpoints. Each key is stored separately, and several can be active at once.",
    "模型电脑不是远程桌面，也不是把宿主键鼠交出去。它是右侧面板里的独立 Windows 工作区，模型在里面批量执行指针、键盘、界面树与浏览器操作；关闭后一切归零。":
      "Model computer is not remote desktop and does not take over your mouse and keyboard. It is a separate Windows workspace in the right panel where the model runs batched pointer, keyboard, UI-tree and browser actions; closing it resets everything.",
    "把插件文件夹或 ZIP 放进 Plugins，几秒内自动加载。插件可以注册工具、技能、命令、独立面板，也可以声明式挂载 67 个界面表面；右侧插件工作区提供依赖树、版本约束与链接安装，内置插件创作让 AI 按规范写新插件。":
      "Drop a plugin folder or ZIP into Plugins and it loads within seconds. Plugins can register tools, skills, commands and standalone panels, and declaratively mount 67 UI surfaces; the right-panel Plugins workspace adds a dependency tree, version constraints and URL install, while the built-in Plugin Creator lets the AI write new plugins to spec."
  };

  function lang() {
    try { return localStorage.getItem("nexus.site.lang") === "en" ? "en" : "zh"; } catch (e) { return "zh"; }
  }
  function T(zh) {
    if (lang() !== "en") return zh;
    return EN[zh] || zh;
  }

  function applyLang() {
    var code = lang();
    document.documentElement.setAttribute("lang", code === "en" ? "en" : "zh-CN");
    var btns = document.querySelectorAll("[data-i18n]");
    for (var i = 0; i < btns.length; i++) {
      var el = btns[i];
      var zh = el.getAttribute("data-i18n");
      el.textContent = code === "en" ? (EN[zh] || zh) : zh;
    }
    var ph = document.querySelectorAll("[data-i18n-placeholder]");
    for (var j = 0; j < ph.length; j++) {
      var z = ph[j].getAttribute("data-i18n-placeholder");
      ph[j].setAttribute("placeholder", code === "en" ? (EN[z] || z) : z);
    }
    var ti = document.querySelectorAll("[data-i18n-title]");
    for (var k = 0; k < ti.length; k++) {
      var t = ti[k].getAttribute("data-i18n-title");
      ti[k].setAttribute("title", code === "en" ? (EN[t] || t) : t);
    }
    var langBtn = document.getElementById("langBtn");
    if (langBtn) langBtn.textContent = code === "en" ? "中文" : "EN";
    var film = document.getElementById("filmGif");
    if (film) {
      var wantGif = code === "en" ? "assets/nexus-demo-en.gif" : "assets/nexus-demo.gif";
      if (film.getAttribute("src") !== wantGif) film.setAttribute("src", wantGif);
      film.setAttribute("alt", code === "en"
        ? "Nexus demo: Agent loop V4, Model computer and plugin panels"
        : "Nexus 实机演示：Agent 循环 V4、模型电脑与插件面板");
    }
    var title = document.getElementById("demoTitle");
    if (title) title.textContent = state.sessionTitle || T("新对话");
    renderChips();
    renderDemoPlugins();
    var pluginBtn = document.getElementById("demoPluginBtn");
    if (pluginBtn) pluginBtn.setAttribute("aria-label", T("插件"));
    refreshPill();
    renderSessions();
  }

  /* ---------------- 主题 ---------------- */
  function currentTheme() {
    try { return localStorage.getItem("nexus.site.theme") === "dark" ? "dark" : "light"; } catch (e) { return "light"; }
  }
  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    try { localStorage.setItem("nexus.site.theme", theme); } catch (e) { /* ignore */ }
  }

  /* ---------------- 厂商目录 ---------------- */
  var PROVIDERS = [
    { id: "mimo", name: "小米 MiMo", nameEn: "Xiaomi MiMo", short: "MiMo", color: "#ff6900", mark: "Mi", icon: "assets/providers/mimo.png",
      base: "https://api.xiaomimimo.com/v1",
      models: [["mimo-v2.6-pro", "MiMo V2.6 Pro"], ["mimo-v2.6-flash", "MiMo V2.6 Flash"], ["mimo-v2.6-pro-ultraspeed", "MiMo V2.6 Pro UltraSpeed"]] },
    { id: "ark", name: "火山方舟", nameEn: "Volcano Ark", short: "方舟", color: "#1664ff", mark: "方", icon: "assets/providers/ark.png",
      base: "https://ark.cn-beijing.volces.com/api/v3",
      models: [["doubao-seed-evolving", "Doubao Seed Evolving"], ["doubao-seed-2-1-pro-260915", "Doubao Seed 2.1 Pro"], ["doubao-seed-2-1-turbo-260628", "Doubao Seed 2.1 Turbo"], ["doubao-seed-2-1-lite-260915", "Doubao Seed 2.1 Lite"]] },
    { id: "deepseek", name: "DeepSeek", nameEn: "DeepSeek", short: "DeepSeek", color: "#4d6bfe", mark: "DS", icon: "assets/providers/deepseek.png",
      base: "https://api.deepseek.com",
      models: [["deepseek-flash", "DeepSeek V4.1 Flash"], ["deepseek-v4-pro", "DeepSeek V4 Pro"]] },
    { id: "siliconflow", name: "硅基流动", nameEn: "SiliconFlow", short: "硅基流动", color: "#7c3aed", mark: "硅", icon: "assets/providers/siliconflow.png",
      base: "https://api.siliconflow.cn/v1",
      models: [["deepseek-ai/DeepSeek-V4.1-Flash", "DeepSeek V4.1 Flash"], ["deepseek-ai/DeepSeek-V4-Pro", "DeepSeek V4 Pro"], ["deepseek-ai/DeepSeek-V4-Flash", "DeepSeek V4 Flash"], ["Qwen/Qwen3.8-27B", "Qwen3.8 27B"], ["zai-org/GLM-5.3", "GLM-5.3"], ["moonshotai/Kimi-K2.7-Code", "Kimi K2.7 Code"], ["MiniMaxAI/MiniMax-M3.1-Flash", "MiniMax M3.1 Flash"]] },
    { id: "kimi", name: "Kimi", nameEn: "Kimi", short: "Kimi", color: "#111827", mark: "K", icon: "assets/providers/kimi.png",
      base: "https://api.moonshot.cn/v1",
      models: [["kimi-k3.1-pro", "Kimi K3.1 Pro"], ["kimi-k3.1-pro-highspeed", "Kimi K3.1 Pro 高速版"], ["kimi-k3", "Kimi K3"]] },
    { id: "glm", name: "智谱 GLM", nameEn: "Zhipu GLM", short: "GLM", color: "#0e7490", mark: "G", icon: "assets/providers/glm.png",
      base: "https://open.bigmodel.cn/api/paas/v4",
      models: [["glm-5.4", "GLM-5.4"], ["glm-5.3", "GLM-5.3"], ["glm-5.3-flash", "GLM-5.3 Flash"], ["glm-5.3-flashx", "GLM-5.3 FlashX"]] },
    { id: "minimax", name: "MiniMax", nameEn: "MiniMax", short: "MiniMax", color: "#e11d48", mark: "M", icon: "assets/providers/minimax.png",
      base: "https://api.minimax.cn/v1",
      models: [["MiniMax-M4", "MiniMax M4"], ["MiniMax-M3.1-Flash", "MiniMax M3.1 Flash"], ["MiniMax-M3", "MiniMax M3"]] },
    { id: "qwen", name: "通义千问", nameEn: "Qwen", short: "千问", color: "#2563eb", mark: "Q", icon: "assets/providers/qwen.png",
      base: "https://dashscope.aliyuncs.com/compatible-mode/v1",
      models: [["qwen4-max", "Qwen4 Max"], ["qwen4-35b-a3b", "Qwen4 35B A3B"], ["qwen3.8-flash", "Qwen3.8 Flash"]] },
    { id: "baseten", name: "Baseten", nameEn: "Baseten", short: "Baseten", color: "#0f766e", mark: "B", icon: "",
      base: "https://inference.baseten.co/v1",
      models: [["deepseek-ai/DeepSeek-V4.1-Flash-1017", "DeepSeek V4.1 Flash 1017"], ["deepseek-ai/DeepSeek-V4.1-Flash-1214", "DeepSeek V4.1 Flash 1214"]] },
    { id: "openrouter", name: "OpenRouter", nameEn: "OpenRouter", short: "OpenRouter", color: "#6366f1", mark: "OR", icon: "",
      base: "https://openrouter.ai/api/v1",
      models: [["deepseek/deepseek-v4.1-flash-1017", "DeepSeek V4.1 Flash 1017"], ["deepseek/deepseek-v4.1-flash-1214", "DeepSeek V4.1 Flash 1214"]] },
    { id: "custom", name: "自定义", nameEn: "Custom", short: "自定义", color: "#64748b", mark: "+", icon: "",
      base: "", models: [] }
  ];

  function provider(id) {
    for (var i = 0; i < PROVIDERS.length; i++) if (PROVIDERS[i].id === id) return PROVIDERS[i];
    return null;
  }

  function pname(info) {
    if (!info) return "";
    return lang() === "en" ? (info.nameEn || info.name) : info.name;
  }

  function storeKey(id) { return "nexus.site.provider." + id; }

  function readProvider(id) {
    try {
      var raw = localStorage.getItem(storeKey(id));
      return raw ? JSON.parse(raw) : null;
    } catch (e) { return null; }
  }
  function writeProvider(id, data) {
    try { localStorage.setItem(storeKey(id), JSON.stringify(data)); } catch (e) { /* ignore */ }
  }
  function dropProvider(id) {
    try { localStorage.removeItem(storeKey(id)); } catch (e) { /* ignore */ }
  }
  function readActive() {
    try {
      var raw = localStorage.getItem("nexus.site.active");
      return raw ? JSON.parse(raw) : null;
    } catch (e) { return null; }
  }
  function writeActive(data) {
    try { localStorage.setItem("nexus.site.active", JSON.stringify(data)); } catch (e) { /* ignore */ }
  }

  function configuredIds() {
    var out = [];
    for (var i = 0; i < PROVIDERS.length; i++) {
      var item = readProvider(PROVIDERS[i].id);
      if (item && item.key) out.push(PROVIDERS[i].id);
    }
    return out;
  }

  function modelLabel(pid, model) {
    var info = provider(pid);
    if (info) {
      for (var i = 0; i < info.models.length; i++) {
        if (info.models[i][0] === model) return info.models[i][1];
      }
    }
    return model || "";
  }

  /* ---------------- 演示界面 ---------------- */
  var state = {
    provider: "",
    model: "",
    messages: [],
    streaming: false,
    abort: null,
    sessionTitle: ""
  };

  function $(sel) { return document.querySelector(sel); }

  function refreshPill() {
    var pillText = $("#demoPillText");
    var pillIcon = $("#demoPillIcon");
    if (!pillText) return;
    var active = readActive();
    if (!active || !active.provider || !active.model) {
      var ids = configuredIds();
      if (ids.length) {
        var info = provider(ids[0]);
        var saved = readProvider(ids[0]);
        state.provider = ids[0];
        state.model = (saved && saved.model) || info.models[0][0];
      }
      pillText.textContent = T("先配置模型");
      if (pillIcon) { pillIcon.hidden = true; pillIcon.removeAttribute("src"); }
      return;
    }
    state.provider = active.provider;
    state.model = active.model;
    var meta = provider(active.provider);
    if (pillIcon) {
      if (meta && meta.icon) { pillIcon.src = meta.icon; pillIcon.hidden = false; }
      else { pillIcon.hidden = true; pillIcon.removeAttribute("src"); }
    }
    var short = meta ? (lang() === "en" ? pname(meta) : meta.short) : active.provider;
    pillText.textContent = short + " · " + modelLabel(active.provider, active.model);
  }

  function renderChips() {
    var box = $("#demoChips");
    if (!box) return;
    var examples = [
      ["用一个比喻解释「本地优先」，控制在 80 字内。", "示例：用一个比喻解释本地优先"],
      ["帮 Nexus 写一段 80 字以内的发布文案，语气克制。", "示例：写一段 80 字内的发布文案"],
      ["把这句话改得更简洁：我们希望能够帮助用户在不需要了解命令行的情况下完成常见的电脑维护工作。", "示例：把这句话改得更简洁"]
    ];
    box.innerHTML = "";
    examples.forEach(function (pair) {
      var btn = document.createElement("button");
      btn.className = "chip";
      btn.type = "button";
      btn.textContent = T(pair[1]);
      btn.addEventListener("click", function () { sendMessage(pair[0]); });
      box.appendChild(btn);
    });
  }

  function renderSessions() {
    var box = $("#demoSessions");
    if (!box) return;
    box.innerHTML = "";
    if (!state.sessionTitle) {
      var empty = document.createElement("div");
      empty.className = "side-empty";
      empty.textContent = T("还没有对话");
      box.appendChild(empty);
      return;
    }
    var item = document.createElement("button");
    item.className = "side-item active";
    item.type = "button";
    item.textContent = state.sessionTitle;
    item.addEventListener("click", function () {
      setStatus(T("演示版只保留当前会话"), "");
    });
    box.appendChild(item);
  }

  function setStatus(text, kind) {
    var el = $("#demoStatus");
    if (!el) return;
    el.textContent = text || "";
    el.className = "demo-status" + (kind ? " " + kind : "");
  }

  function escapeHtml(text) {
    return String(text || "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function renderMarkdown(text) {
    var raw = escapeHtml(text);
    var blocks = [];
    raw = raw.replace(/```([a-zA-Z0-9+#-]*)\n([\s\S]*?)```/g, function (m, langName, code) {
      blocks.push('<pre><code>' + code.replace(/\n$/, "") + "</code></pre>");
      return "\u0000BLOCK" + (blocks.length - 1) + "\u0000";
    });
    raw = raw.replace(/`([^`\n]+)`/g, "<code>$1</code>");
    raw = raw.replace(/\*\*([^*\n]+)\*\*/g, "<b>$1</b>");
    var lines = raw.split("\n");
    var html = "";
    var list = false;
    lines.forEach(function (line) {
      var placeholder = /^\u0000BLOCK(\d+)\u0000$/.exec(line.trim());
      if (placeholder) {
        if (list) { html += "</ul>"; list = false; }
        html += blocks[Number(placeholder[1])];
        return;
      }
      if (/^\s*[-*]\s+/.test(line)) {
        if (!list) { html += "<ul>"; list = true; }
        html += "<li>" + line.replace(/^\s*[-*]\s+/, "") + "</li>";
        return;
      }
      if (list) { html += "</ul>"; list = false; }
      if (line.trim() === "") return;
      html += "<p>" + line + "</p>";
    });
    if (list) html += "</ul>";
    return html || "<p></p>";
  }

  function ensureThread() {
    var thread = $("#demoThread");
    var empty = $("#demoEmpty");
    if (empty && empty.parentNode) empty.parentNode.removeChild(empty);
    return thread;
  }

  function addMessage(role, text) {
    var thread = ensureThread();
    var wrap = document.createElement("div");
    wrap.className = "msg " + (role === "user" ? "user" : "bot");
    if (role !== "user") {
      var avatar = document.createElement("span");
      avatar.className = "msg-avatar";
      wrap.appendChild(avatar);
    }
    var bubble = document.createElement("div");
    bubble.className = "bubble";
    if (role === "user") bubble.textContent = text;
    else bubble.innerHTML = renderMarkdown(text) + '<span class="caret"></span>';
    wrap.appendChild(bubble);
    thread.appendChild(wrap);
    scrollBottom();
    return bubble;
  }

  function scrollBottom() {
    var box = $("#demoMessages");
    if (box) box.scrollTop = box.scrollHeight;
  }

  function setBusy(busy) {
    state.streaming = busy;
    var btn = $("#demoSend");
    if (btn) btn.classList.toggle("stop", busy);
  }

  function systemPrompt() {
    if (lang() === "en") {
      return "You are the web demo assistant on the Nexus site. Be concise and practical. You can only chat: no file access, no commands, no UI control. If asked about local abilities, say the Windows desktop app provides them.";
    }
    return "你是 Nexus 官网的网页演示助手。回答简洁、可操作，优先给步骤或成品文本。你只能对话，不能读写文件、不能执行命令、不能操作电脑；被问及本地能力时，说明 Windows 桌面版可以做到。";
  }

  function buildPayload() {
    var messages = [{ role: "system", content: systemPrompt() }];
    state.messages.slice(-20).forEach(function (item) {
      messages.push({ role: item.role, content: item.content });
    });
    return { model: state.model, messages: messages, stream: true, temperature: 0.7 };
  }

  function friendlyError(err, status) {
    if (status === 401 || status === 403) {
      return T("Key 无效或没有权限，请检查后重试。");
    }
    if (status === 402) {
      return T("账户余额不足，请到厂商控制台充值或换一家厂商。");
    }
    if (status === 404) {
      return T("接口或模型不存在，请检查接口地址与模型 ID。");
    }
    if (status === 429) {
      return T("请求太频繁或额度用尽，稍后再试。");
    }
    if (status) {
      return T("请求失败") + "（HTTP " + status + "）";
    }
    return T("请求失败：") + (err && err.message ? err.message : String(err)) +
      T("。若厂商不允许浏览器直连，请改用其他厂商或桌面版。");
  }

  async function sendMessage(explicit) {
    var input = $("#demoInput");
    var text = String(explicit != null ? explicit : (input ? input.value : "")).trim();
    if (!text || state.streaming) return;

    var active = readActive();
    if (!active || !active.provider || !active.model) {
      setStatus(T("先配置模型和 API Key"), "error");
      openConfig(active && active.provider ? active.provider : "deepseek");
      return;
    }
    var saved = readProvider(active.provider);
    if (!saved || !saved.key) {
      setStatus(T("先配置模型和 API Key"), "error");
      openConfig(active.provider);
      return;
    }

    state.provider = active.provider;
    state.model = active.model;
    if (input) { input.value = ""; input.style.height = "auto"; }
    if (!state.sessionTitle) {
      state.sessionTitle = text.length > 18 ? text.slice(0, 18) + "…" : text;
      var title = $("#demoTitle");
      if (title) title.textContent = state.sessionTitle;
      renderSessions();
    }

    state.messages.push({ role: "user", content: text });
    addMessage("user", text);
    setBusy(true);
    setStatus(T("正在生成…"), "");

    var bubble = addMessage("assistant", "");
    var buffer = "";
    var controller = new AbortController();
    state.abort = controller;

    try {
      var base = String(saved.base || (provider(active.provider) || {}).base || "").replace(/\/+$/, "");
      if (!base) throw new Error(T("缺少接口地址"));
      var resp = await fetch(base + "/chat/completions", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Authorization": "Bearer " + saved.key
        },
        body: JSON.stringify(buildPayload()),
        signal: controller.signal
      });
      if (!resp.ok) {
        var detail = "";
        try {
          var data = await resp.json();
          detail = (data && data.error && (data.error.message || data.error.code)) || "";
        } catch (e) { /* ignore */ }
        throw { status: resp.status, detail: detail };
      }
      if (!resp.body) throw new Error(T("浏览器不支持流式响应"));

      var reader = resp.body.getReader();
      var decoder = new TextDecoder("utf-8");
      var pending = "";
      while (true) {
        var chunk = await reader.read();
        if (chunk.done) break;
        pending += decoder.decode(chunk.value, { stream: true });
        var parts = pending.split("\n\n");
        pending = parts.pop();
        for (var i = 0; i < parts.length; i++) {
          var block = parts[i].trim();
          if (!block) continue;
          var lines = block.split("\n");
          for (var j = 0; j < lines.length; j++) {
            var line = lines[j];
            if (line.indexOf("data:") !== 0) continue;
            var payload = line.slice(5).trim();
            if (!payload || payload === "[DONE]") continue;
            var obj = null;
            try { obj = JSON.parse(payload); } catch (e) { continue; }
            var choice = obj && obj.choices && obj.choices[0];
            var delta = choice && choice.delta;
            if (delta && delta.content) {
              buffer += delta.content;
              bubble.innerHTML = renderMarkdown(buffer) + '<span class="caret"></span>';
              scrollBottom();
            }
          }
        }
      }
      if (!buffer) buffer = T("（没有返回内容）");
      bubble.innerHTML = renderMarkdown(buffer);
      state.messages.push({ role: "assistant", content: buffer });
      setStatus("", "");
    } catch (err) {
      if (err && err.name === "AbortError") {
        bubble.innerHTML = renderMarkdown(buffer || T("已停止"));
        if (buffer) state.messages.push({ role: "assistant", content: buffer });
        setStatus(T("已停止生成"), "");
      } else {
        var message = err && err.status
          ? friendlyError(err, err.status) + (err.detail ? "：" + err.detail : "")
          : friendlyError(err, 0);
        bubble.innerHTML = renderMarkdown(T("出错了：") + message);
        if (state.messages.length && state.messages[state.messages.length - 1].role === "user") {
          state.messages.pop();
        }
        setStatus(message, "error");
      }
    } finally {
      state.abort = null;
      setBusy(false);
      scrollBottom();
    }
  }

  function stopStreaming() {
    if (state.abort) state.abort.abort();
  }

  /* ---------------- 模型菜单 ---------------- */
  function toggleMenu(sel) {
    var el = $(sel);
    if (!el) return;
    var hidden = el.hidden;
    closeMenus();
    el.hidden = !hidden;
  }
  function closeMenus() {
    ["#demoModelMenu"].forEach(function (sel) {
      var el = $(sel);
      if (el) el.hidden = true;
    });
  }

  function renderMenu() {
    var list = $("#demoModelList");
    if (!list) return;
    list.innerHTML = "";
    var ids = configuredIds();
    if (!ids.length) {
      var empty = document.createElement("button");
      empty.className = "menu-row";
      empty.type = "button";
      empty.textContent = T("还没有配置厂商");
      empty.addEventListener("click", function () { closeMenus(); openConfig("deepseek"); });
      list.appendChild(empty);
      return;
    }
    var active = readActive() || {};
    ids.forEach(function (pid) {
      var info = provider(pid);
      var saved = readProvider(pid) || {};
      var label = document.createElement("div");
      label.className = "menu-label";
      if (info.icon) {
        var img = document.createElement("img");
        img.src = info.icon;
        img.alt = "";
        label.appendChild(img);
      }
      var name = document.createElement("span");
      name.textContent = pname(info);
      label.appendChild(name);
      list.appendChild(label);
      var models = (saved.models && saved.models.length) ? saved.models : info.models.map(function (m) { return m[0]; });
      var current = saved.model || models[0];
      if (models.indexOf(current) < 0) models = [current].concat(models);
      models.forEach(function (mid) {
        var row = document.createElement("button");
        row.className = "menu-row";
        row.type = "button";
        row.dataset.model = mid;
        row.dataset.provider = pid;
        row.dataset.selected = (active.provider === pid && active.model === mid) ? "1" : "0";
        var span = document.createElement("span");
        span.textContent = modelLabel(pid, mid);
        var check = document.createElement("b");
        check.className = "menu-check";
        row.appendChild(span);
        row.appendChild(check);
        row.addEventListener("click", function () {
          writeActive({ provider: pid, model: mid });
          closeMenus();
          refreshPill();
          setStatus("", "");
        });
        list.appendChild(row);
      });
    });
  }

  /* ---------------- 配置弹窗 ---------------- */
  var configProvider = "deepseek";

  function markEl(info) {
    var mark = document.createElement("span");
    mark.className = "provider-mark";
    if (info.icon) {
      mark.classList.add("has-icon");
      var img = document.createElement("img");
      img.src = info.icon;
      img.alt = "";
      mark.appendChild(img);
    } else {
      mark.textContent = info.mark || "AI";
      mark.style.background = info.color || "#64748b";
    }
    return mark;
  }

  function renderProviderGrid() {
    var grid = $("#demoProviderGrid");
    if (!grid) return;
    grid.innerHTML = "";
    var active = readActive() || {};
    PROVIDERS.forEach(function (info) {
      var saved = readProvider(info.id);
      var configured = !!(saved && saved.key);
      var card = document.createElement("button");
      card.type = "button";
      card.className = "provider-card" +
        (configured ? " configured" : "") +
        (configProvider === info.id ? " selected" : "") +
        (active.provider === info.id ? " active" : "");
      card.style.setProperty("--provider-color", info.color || "#64748b");
      var head = document.createElement("div");
      head.className = "provider-card-head";
      head.appendChild(markEl(info));
      var name = document.createElement("span");
      name.className = "provider-card-name";
      name.textContent = pname(info);
      head.appendChild(name);
      var note = document.createElement("div");
      note.className = "provider-card-note";
      note.textContent = configured ? (saved.model || info.models[0][0]) : T("未配置");
      var foot = document.createElement("div");
      foot.className = "provider-card-foot";
      var badge = document.createElement("span");
      badge.className = "provider-state" + (configured ? " on" : "");
      badge.textContent = configured ? T("已配置") : T("未配置");
      foot.appendChild(badge);
      card.appendChild(head);
      card.appendChild(note);
      card.appendChild(foot);
      card.addEventListener("click", function () { selectConfigProvider(info.id); });
      grid.appendChild(card);
    });
  }

  function selectConfigProvider(id) {
    configProvider = id;
    var info = provider(id);
    var saved = readProvider(id) || {};
    var detail = $("#demoProviderDetail");
    if (!info || !detail) return;
    detail.hidden = false;
    var mark = $("#demoPdMark");
    mark.innerHTML = "";
    mark.className = "provider-mark" + (info.icon ? " has-icon" : "");
    if (info.icon) {
      var img = document.createElement("img");
      img.src = info.icon;
      img.alt = "";
      mark.appendChild(img);
    } else {
      mark.textContent = info.mark;
      mark.style.background = info.color;
    }
    $("#demoPdName").textContent = pname(info);
    $("#demoPdKind").textContent = "OpenAI";
    $("#demoKeyInput").value = saved.key || "";
    $("#demoBaseInput").value = saved.base || info.base || "";
    $("#demoBaseInput").placeholder = info.base || "https://api.example.com/v1";

    var sel = $("#demoModelSelect");
    var text = $("#demoModelInput");
    var models = (saved.models && saved.models.length) ? saved.models : info.models.map(function (m) { return m[0]; });
    if (info.id === "custom" || !models.length) {
      sel.hidden = true;
      text.hidden = false;
      text.value = saved.model || "";
    } else {
      sel.hidden = false;
      text.hidden = true;
      sel.innerHTML = "";
      models.forEach(function (mid) {
        var opt = document.createElement("option");
        opt.value = mid;
        opt.textContent = modelLabel(id, mid);
        sel.appendChild(opt);
      });
      sel.value = saved.model && models.indexOf(saved.model) >= 0 ? saved.model : models[0];
    }
    $("#demoKeyStatus").className = "field-status";
    $("#demoKeyStatus").textContent = "";
    renderProviderGrid();
  }

  function openConfig(id) {
    closeMenus();
    var mask = $("#demoConfigMask");
    if (!mask) return;
    mask.hidden = false;
    selectConfigProvider(id || configProvider || "deepseek");
  }
  function closeConfig() {
    var mask = $("#demoConfigMask");
    if (mask) mask.hidden = true;
  }

  function saveConfig() {
    var info = provider(configProvider);
    if (!info) return;
    var key = String($("#demoKeyInput").value || "").trim();
    var base = String($("#demoBaseInput").value || "").trim().replace(/\/+$/, "");
    var model = info.id === "custom" || !info.models.length
      ? String($("#demoModelInput").value || "").trim()
      : $("#demoModelSelect").value;
    if (!key) {
      $("#demoKeyStatus").className = "field-status fail";
      $("#demoKeyStatus").textContent = T("请填写 API Key");
      return;
    }
    if (!/^https?:\/\//i.test(base)) {
      $("#demoKeyStatus").className = "field-status fail";
      $("#demoKeyStatus").textContent = T("接口地址需要以 http:// 或 https:// 开头");
      return;
    }
    if (!model) {
      $("#demoKeyStatus").className = "field-status fail";
      $("#demoKeyStatus").textContent = T("请选择或填写模型");
      return;
    }
    var models = info.models.map(function (m) { return m[0]; });
    if (models.indexOf(model) < 0) models.unshift(model);
    writeProvider(info.id, { key: key, base: base, model: model, models: models, name: info.name });
    writeActive({ provider: info.id, model: model });
    $("#demoKeyStatus").className = "field-status ok";
    $("#demoKeyStatus").textContent = T("已保存，仅存本机浏览器");
    refreshPill();
    renderProviderGrid();
    setStatus("", "");
  }

  function clearConfig() {
    dropProvider(configProvider);
    var active = readActive();
    if (active && active.provider === configProvider) {
      try { localStorage.removeItem("nexus.site.active"); } catch (e) { /* ignore */ }
    }
    $("#demoKeyInput").value = "";
    $("#demoKeyStatus").className = "field-status";
    $("#demoKeyStatus").textContent = T("已删除该厂商配置");
    refreshPill();
    renderProviderGrid();
  }

  /* ---------------- 网页试用：0.5.0 界面 ---------------- */
  var DEMO_PLUGINS = [
    { id: "usage", icon: "◔", zh: "Token 用量", en: "Token Usage" },
    { id: "creator", icon: "◆", zh: "插件创作", en: "Plugin Creator" },
    { id: "monitor", icon: "▤", zh: "系统监控", en: "System Monitor" },
    { id: "notes", icon: "✎", zh: "便签", en: "Notes" },
    { id: "files", icon: "▣", zh: "文件速览", en: "Files" },
    { id: "clipboard", icon: "⧉", zh: "剪贴板", en: "Clipboard" },
    { id: "focus", icon: "◷", zh: "专注计时", en: "Focus Timer" },
    { id: "reader", icon: "⌁", zh: "网页摘要", en: "Reader" },
    { id: "translate", icon: "⇄", zh: "翻译", en: "Translate" }
  ];
  var demoPluginState = { open: [], active: "", z: 40 };

  function pt(zh, en) { return lang() === "en" ? en : zh; }

  function pluginById(id) {
    for (var i = 0; i < DEMO_PLUGINS.length; i++) {
      if (DEMO_PLUGINS[i].id === id) return DEMO_PLUGINS[i];
    }
    return null;
  }

  function pluginLabel(item) { return pt(item.zh, item.en); }

  function usagePanelHtml() {
    var bars = [38, 52, 44, 61, 49, 72, 66, 58, 81, 69, 74, 63];
    return '<div class="dp-top"><div>' +
      '<div class="dp-eyebrow">USAGE · ' + pt("本月", "THIS MONTH") + '</div>' +
      '<div class="dp-title">¥ 12.84</div>' +
      '<div class="dp-sub">' + pt("约 1.28M tokens · 比上月 -18%", "about 1.28M tokens · 18% less than last month") + '</div>' +
      '</div><span class="dp-chip">' + pt("实时", "Live") + '</span></div>' +
      '<div class="dp-cards">' +
      [["输入", "Input", "862K"], ["输出", "Output", "214K"],
       ["缓存命中", "Cache hit", "2.1M"], ["请求", "Requests", "328"]].map(function (c) {
        return '<div class="dp-card"><span>' + pt(c[0], c[1]) + '</span><b>' + c[2] + '</b></div>';
      }).join("") + '</div>' +
      '<div class="dp-panel"><div class="dp-panel-title">' + pt("近 12 天用量", "Last 12 days") + '</div>' +
      '<div class="dp-bars">' + bars.map(function (h) { return '<i style="height:' + h + '%"></i>'; }).join("") + '</div></div>' +
      '<div class="dp-panel"><div class="dp-panel-title">' + pt("按模型", "By model") + '</div>' +
      '<div class="dp-rows">' +
      [["DeepSeek Flash", "¥ 8.72"], ["Kimi K2", "¥ 2.69"], ["GLM-4.6", "¥ 1.43"]].map(function (r) {
        return '<div class="dp-row"><span>' + r[0] + '</span><b>' + r[1] + '</b></div>';
      }).join("") + '</div></div>';
  }

  function creatorPanelHtml() {
    return '<div class="dp-top"><div>' +
      '<div class="dp-eyebrow">PLUGIN CREATOR</div>' +
      '<div class="dp-title" style="font-size:19px">' + pt("把一句需求写成可运行插件", "Turn one request into a working plugin") + '</div>' +
      '<div class="dp-sub">' + pt("设计清单 → 生成文件 → 自检 → 热加载", "Manifest → files → self-check → hot reload") + '</div>' +
      '</div><span class="dp-chip">' + pt("已热加载 · 1.2s", "Hot-loaded · 1.2s") + '</span></div>' +
      '<div class="dp-steps">' +
      [["01", pt("设计清单", "Design"), pt("id、工具、面板与权限", "id, tools, panel, permissions")],
       ["02", pt("生成文件", "Generate"), "plugin.json / main.py / panel.html"],
       ["03", pt("自检", "Self-check"), pt("调用工具验证", "call the tool after reload")]].map(function (s) {
        return '<div class="dp-step"><em>' + s[0] + '</em><b>' + s[1] + '</b><span>' + s[2] + '</span></div>';
      }).join("") + '</div>' +
      '<pre class="dp-code">Plugins/demo.notes/\n├─ plugin.json\n├─ main.py\n└─ panel.html</pre>';
  }

  function monitorPanelHtml() {
    return '<div class="dp-top"><div>' +
      '<div class="dp-eyebrow">SYSTEM · ' + pt("实时", "LIVE") + '</div>' +
      '<div class="dp-title" style="font-size:19px">' + pt("这台电脑现在怎么样", "How this PC is doing") + '</div>' +
      '<div class="dp-sub">' + pt("CPU、内存、磁盘与网络每秒刷新", "CPU, memory, disk and network refresh every second") + '</div>' +
      '</div><span class="dp-chip">' + pt("运行中", "Running") + '</span></div>' +
      '<div class="dp-cards">' +
      [["CPU", "23%"], ["内存", "41%"], ["磁盘", "62%"], ["网络", "1.2 MB/s"]].map(function (c, i) {
        var label = i === 1 ? pt("内存", "Memory") : i === 2 ? pt("磁盘", "Disk") : i === 3 ? pt("网络", "Network") : c[0];
        return '<div class="dp-card"><span>' + label + '</span><b>' + c[1] + '</b></div>';
      }).join("") + '</div>' +
      '<div class="dp-panel"><div class="dp-panel-title">CPU · 60s</div><div class="dp-bars">' +
      [18, 24, 20, 31, 26, 22, 29, 35, 28, 24, 21, 23].map(function (v) {
        return '<i style="height:' + (v * 2.2) + '%;opacity:' + (v > 24 ? 1 : .28) + '"></i>';
      }).join("") + '</div></div>' +
      '<div class="dp-panel"><div class="dp-panel-title">' + pt("占用最高的进程", "Top processes") + '</div>' +
      '<div class="dp-rows">' +
      [["chrome.exe", "8.4% · 2.1 GB"], ["Nexus.exe", "3.1% · 860 MB"], ["Code.exe", "2.2% · 1.4 GB"]].map(function (r) {
        return '<div class="dp-row"><span>' + r[0] + '</span><b>' + r[1] + '</b></div>';
      }).join("") + '</div></div>';
  }

  function notesPanelHtml() {
    return '<div class="dp-top"><div>' +
      '<div class="dp-eyebrow">NOTES · ' + pt("今日", "TODAY") + '</div>' +
      '<div class="dp-title" style="font-size:19px">' + pt("三件小事", "Three small things") + '</div>' +
      '<div class="dp-sub">' + pt("插件自己的数据，保存在本机", "Plugin data, stored on this machine") + '</div>' +
      '</div><span class="dp-chip">' + pt("3 条", "3 notes") + '</span></div>' +
      '<div class="dp-notes">' +
      [["14:30", pt("把插件说明补进 README", "Add the plugin guide to the README")],
       ["16:00", pt("给 Token 面板加一个周视图", "Add a weekly view to the token panel")],
       [pt("明天", "Tomorrow"), pt("试试把旧脚本包成插件", "Wrap the old script as a plugin")]].map(function (n) {
        return '<div class="dp-note"><time>' + n[0] + '</time><p>' + n[1] + '</p></div>';
      }).join("") + '</div>';
  }

  function genericPanelHtml(item) {
    return '<div class="dp-top"><div>' +
      '<div class="dp-eyebrow">PLUGIN PANEL</div>' +
      '<div class="dp-title" style="font-size:19px">' + escapeHtml(pluginLabel(item)) + '</div>' +
      '<div class="dp-sub">' + pt("这是一个插件面板示例。桌面版可以打开更多插件。",
        "This is a sample plugin panel. The desktop app can open more plugins.") + '</div>' +
      '</div><span class="dp-chip">' + pt("示例", "Sample") + '</span></div>' +
      '<div class="dp-panel"><div class="dp-panel-title">' + pt("插件可以做什么", "What a plugin can do") + '</div>' +
      '<div class="dp-rows">' +
      [pt("注册工具与 / 命令", "Register tools and slash commands"),
       pt("打开独立面板", "Open a standalone panel"),
       pt("向主界面注入 CSS / JS", "Inject CSS / JS into the main window")].map(function (t) {
        return '<div class="dp-row"><span>' + t + '</span><b>·</b></div>';
      }).join("") + '</div></div>';
  }

  function pluginPanelHtml(item) {
    if (item.id === "usage") return usagePanelHtml();
    if (item.id === "creator") return creatorPanelHtml();
    if (item.id === "monitor") return monitorPanelHtml();
    if (item.id === "notes") return notesPanelHtml();
    return genericPanelHtml(item);
  }

  function renderPluginTabs() {
    var box = $("#demoPluginTabs");
    if (!box) return;
    if (!demoPluginState.open.length) {
      box.hidden = true;
      box.innerHTML = "";
      return;
    }
    box.hidden = false;
    box.innerHTML = demoPluginState.open.map(function (id) {
      var item = pluginById(id);
      if (!item) return "";
      return '<div class="demo-plugin-tab' + (id === demoPluginState.active ? " active" : "") +
        '" data-tab="' + id + '" role="button" tabindex="0">' +
        '<i>' + item.icon + '</i><span>' + escapeHtml(pluginLabel(item)) + '</span></div>';
    }).join("");
    box.querySelectorAll("[data-tab]").forEach(function (tab) {
      tab.addEventListener("click", function () { activatePluginWindow(tab.getAttribute("data-tab")); });
    });
  }

  function renderPluginWindows() {
    var layer = $("#demoPluginLayer");
    if (!layer) return;
    layer.innerHTML = demoPluginState.open.map(function (id, idx) {
      var item = pluginById(id);
      if (!item) return "";
      var active = id === demoPluginState.active;
      var left = 196 + (idx % 3) * 18;
      var top = 66 + (idx % 3) * 18;
      var z = active ? 90 : 40 + idx;
      return '<div class="demo-plugin-window" data-id="' + id + '" style="left:' + left +
        'px;top:' + top + 'px;z-index:' + z + '">' +
        '<div class="demo-plugin-window-head">' +
        '<span class="demo-plugin-window-icon">' + item.icon + '</span>' +
        '<div class="demo-plugin-window-titles"><span class="demo-plugin-window-title">' +
        escapeHtml(pluginLabel(item)) + '</span><span class="demo-plugin-window-sub">Nexus Plugin</span></div>' +
        '<button type="button" class="demo-plugin-window-close" data-close="' + id + '" title="' +
        escapeHtml(pt("关闭窗口", "Close")) + '" aria-label="' + escapeHtml(pt("关闭窗口", "Close")) + '">' +
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M7 7l10 10M17 7L7 17"/></svg></button>' +
        '</div><div class="demo-plugin-window-body">' + pluginPanelHtml(item) + '</div></div>';
    }).join("");
    layer.querySelectorAll(".demo-plugin-window-close").forEach(function (btn) {
      btn.addEventListener("click", function (e) {
        e.stopPropagation();
        closePluginWindow(btn.getAttribute("data-close"));
      });
    });
    layer.querySelectorAll(".demo-plugin-window").forEach(function (win) {
      win.addEventListener("pointerdown", function () { activatePluginWindow(win.getAttribute("data-id")); });
    });
  }

  function renderDemoPlugins() {
    var grid = $("#demoPluginGrid");
    if (grid) {
      grid.innerHTML = DEMO_PLUGINS.map(function (item) {
        return '<button type="button" data-plugin="' + item.id + '"><i>' + item.icon +
          '</i><b>' + escapeHtml(pluginLabel(item)) + '</b></button>';
      }).join("");
      grid.querySelectorAll("[data-plugin]").forEach(function (btn) {
        btn.addEventListener("click", function () {
          closePluginMenu();
          openPluginWindow(btn.getAttribute("data-plugin"));
        });
      });
    }
    renderPluginTabs();
    renderPluginWindows();
  }

  function togglePluginMenu() {
    var pop = $("#demoPluginPop");
    var bar = $("#demoPluginBar");
    var btn = $("#demoPluginBtn");
    if (!pop || !bar) return;
    var open = pop.hidden;
    pop.hidden = !open;
    bar.classList.toggle("open", open);
    if (btn) btn.setAttribute("aria-expanded", open ? "true" : "false");
  }

  function closePluginMenu() {
    var pop = $("#demoPluginPop");
    var bar = $("#demoPluginBar");
    var btn = $("#demoPluginBtn");
    if (pop) pop.hidden = true;
    if (bar) bar.classList.remove("open");
    if (btn) btn.setAttribute("aria-expanded", "false");
  }

  function activatePluginWindow(id) {
    if (demoPluginState.open.indexOf(id) < 0) {
      demoPluginState.open.push(id);
      demoPluginState.active = id;
      renderPluginTabs();
      renderPluginWindows();
      return;
    }
    if (demoPluginState.active === id) return;
    demoPluginState.active = id;
    var layer = $("#demoPluginLayer");
    if (layer) {
      layer.querySelectorAll(".demo-plugin-window").forEach(function (win) {
        win.style.zIndex = win.getAttribute("data-id") === id ? "90" : "40";
      });
    }
    renderPluginTabs();
  }

  function openPluginWindow(id) {
    activatePluginWindow(id);
  }

  function closePluginWindow(id) {
    demoPluginState.open = demoPluginState.open.filter(function (x) { return x !== id; });
    if (demoPluginState.active === id) {
      demoPluginState.active = demoPluginState.open[demoPluginState.open.length - 1] || "";
    }
    renderPluginTabs();
    renderPluginWindows();
  }

  function bindDemoPlugins() {
    var btn = $("#demoPluginBtn");
    if (btn) {
      btn.addEventListener("click", function (e) {
        e.stopPropagation();
        togglePluginMenu();
      });
    }
    document.addEventListener("click", function (e) {
      var pop = $("#demoPluginPop");
      var bar = $("#demoPluginBar");
      if (pop && !pop.hidden && bar && !bar.contains(e.target)) closePluginMenu();
    });
  }

  /* ---------------- 事件绑定 ---------------- */
  function bind() {
    var langBtn = $("#langBtn");
    if (langBtn) {
      langBtn.addEventListener("click", function () {
        try { localStorage.setItem("nexus.site.lang", lang() === "en" ? "zh" : "en"); } catch (e) { /* ignore */ }
        applyLang();
      });
    }
    var themeBtn = $("#demoThemeBtn");
    if (themeBtn) {
      themeBtn.addEventListener("click", function () {
        applyTheme(currentTheme() === "dark" ? "light" : "dark");
      });
    }

    var input = $("#demoInput");
    if (input) {
      input.addEventListener("input", function () {
        input.style.height = "auto";
        input.style.height = Math.min(input.scrollHeight, 160) + "px";
      });
      input.addEventListener("keydown", function (e) {
        if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
          e.preventDefault();
          if (state.streaming) return;
          sendMessage();
        }
      });
    }

    var send = $("#demoSend");
    if (send) {
      send.addEventListener("click", function () {
        if (state.streaming) stopStreaming();
        else sendMessage();
      });
    }

    var newChat = $("#demoNewChat");
    if (newChat) {
      newChat.addEventListener("click", function () {
        if (state.streaming) stopStreaming();
        state.messages = [];
        state.sessionTitle = "";
        var thread = $("#demoThread");
        if (thread) {
          thread.innerHTML =
            '<div class="empty" id="demoEmpty">' +
            '<div class="empty-mark"><span class="mark-ring"></span><span class="mark-dot"></span></div>' +
            "<h1>" + escapeHtml(T("有什么可以帮你？")) + "</h1>" +
            "<p>" + escapeHtml(T("网页版对话 + 插件面板演示：写文案、解释概念，也可以点左上角的 + 看插件")) + "</p>" +
            '<div class="chips" id="demoChips"></div>' +
            "</div>";
          renderChips();
        }
        var title = $("#demoTitle");
        if (title) title.textContent = T("新对话");
        renderSessions();
        setStatus("", "");
      });
    }

    var pill = $("#demoModelPill");
    if (pill) {
      pill.addEventListener("click", function (e) {
        e.stopPropagation();
        toggleMenu("#demoModelMenu");
        renderMenu();
      });
    }
    var menuConfig = $("#demoMenuConfig");
    if (menuConfig) {
      menuConfig.addEventListener("click", function () {
        closeMenus();
        openConfig(configProvider);
      });
    }
    document.addEventListener("click", function (e) {
      var menu = $("#demoModelMenu");
      if (menu && !menu.hidden) {
        if (!menu.contains(e.target) && !(pill && pill.contains(e.target))) menu.hidden = true;
      }
    });

    document.querySelectorAll("[data-demo-view]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        if (btn.getAttribute("data-demo-view") === "settings") {
          openConfig(configProvider || "deepseek");
        } else {
          closeConfig();
        }
      });
    });

    var configBtn = $("#demoConfigBtn");
    if (configBtn) configBtn.addEventListener("click", function () { openConfig(configProvider); });

    var mask = $("#demoConfigMask");
    if (mask) {
      mask.addEventListener("click", function (e) {
        if (e.target === mask) closeConfig();
      });
    }
    var close = $("#demoPdClose");
    if (close) {
      close.addEventListener("click", function () {
        var detail = $("#demoProviderDetail");
        if (detail) detail.hidden = true;
      });
    }
    var modalClose = $("#demoConfigClose");
    if (modalClose) modalClose.addEventListener("click", closeConfig);

    var saveBtn = $("#demoSaveKey");
    if (saveBtn) saveBtn.addEventListener("click", saveConfig);
    var copySha = $("#copySha");
    if (copySha) {
      copySha.addEventListener("click", async function () {
        var shaEl = document.getElementById("shaText");
        var value = (shaEl && shaEl.title) || "A7EA972B0BA79027403C0EC1003CB2EA26A0A4B486FE0E6F2DA0434F7D36F048";
        try {
          await navigator.clipboard.writeText(value);
        } catch (e) {
          var helper = document.createElement("textarea");
          helper.value = value;
          document.body.appendChild(helper);
          helper.select();
          document.execCommand("copy");
          document.body.removeChild(helper);
        }
        var original = T("复制 SHA-256");
        copySha.textContent = T("已复制");
        setTimeout(function () { copySha.textContent = original; }, 1600);
      });
    }
    var clearBtn = $("#demoClearKey");
    if (clearBtn) {
      clearBtn.addEventListener("click", function () {
        if (!window.confirm(T("确定删除该厂商的配置吗？"))) return;
        clearConfig();
      });
    }

    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") {
        closeMenus();
        closeConfig();
        closePluginMenu();
      }
    });

    /* 滚动进入 */
    var targets = document.querySelectorAll(".m-section, .m-demo, .m-download, .m-faq");
    if ("IntersectionObserver" in window) {
      var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            entry.target.classList.add("in");
            io.unobserve(entry.target);
          }
        });
      }, { threshold: 0.08 });
      targets.forEach(function (el) {
        el.classList.add("reveal");
        io.observe(el);
      });
    }
  }

  /* ---------------- 启动 ---------------- */
  applyTheme(currentTheme());
  bind();
  bindDemoPlugins();
  applyLang();
  refreshPill();
  renderSessions();
})();
