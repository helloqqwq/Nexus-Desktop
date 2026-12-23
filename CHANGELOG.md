# 更新日志 · Changelog

Nexus Desktop 的版本更新记录。这里只列新增与改进的功能，不记录内部修复细节。

Release notes for Nexus Desktop. This file lists new features and improvements only.

---

## 0.5.0（2026-12-24）

灵动岛语音与电脑控制、Agent Team 单团队工作区、插件全量开放、模型电脑批量执行，以及更严格的 Agent 五阶段流程。

### 新增与改进

- **顶部灵动岛语音控制**：待机时持续监听助手名字，喊名字即可唤醒；支持语音打断（停止词本地快判 + 处理中片段实时识别）、自适应 VAD 与声纹门控，处理中被打断的新指令会排队并在旧任务退出后自动续接；配置波浪颜色时灵动岛自动展开实时预览；AI 接管桌面控制期间忽略灵动岛与悬浮球的误点，避免任务被打断。
- **电脑控制工作区**：独立页面承载灵动岛的语音指令、执行结果与历史记录，与主对话隔离；新增「清空当前上下文」按钮，同时清空消息与模型上下文（压缩进行中禁止清空）；组件设置中可调整灵动岛外观与录屏支持。
- **录屏与截图兼容**：默认关闭抓屏排除（`WDA_NONE`），录屏与截图软件可以正常捕获桌面与灵动岛；自动停用实时背景折射走程序化背景，避免把灵动岛自身抓入背景形成镜中镜。取消该开关后恢复 `WDA_EXCLUDEFROMCAPTURE` 与实时背景折射。
- **Agent Team（单团队独立工作区）**：Agent Team 收敛为侧栏独立入口中的单个团队，不再提供团队列表或总页面；队长通过聊天式访谈了解项目并自动划分群组与成员，支持并行分工、成员互通消息与按 Agent 切换上下文；队长对话复用主对话输入框（附件、模型、思考等级、语音、截图）；员工统一使用「前端工程师 agent」「测试员 agent」等「职能 + agent」命名；主对话不再主动询问或提供 `agent_team` 工具。
- **插件全量开放**：开放 67 个界面表面与声明式 `contributions`（表面挂载、设置页、输入框动作、灵动岛动作、右侧标签、团队预设、工具组），支持 `append` / `prepend` / `replace` / `hide`，内置插件与第三方插件使用同一套规则；新增 `NexusSlots` 运行时按表面挂载并在停用、重载、卸载时自动回滚；新增只读工具 `plugin_surface` 与插件创作手册的表面速查流程。
- **插件依赖与安装**：右侧「插件」工作区以「原版」为根展示依赖连线树，支持启停、重载、卸载、ZIP / 文件夹安装与粘贴 ZIP 链接下载（≤50MB）；`requires.plugins` 支持版本约束，启用插件时自动启用未启用的前置依赖，缺少依赖或版本不符显示占位并可一键安装，停用或卸载被依赖插件时提示依赖列表并支持级联停用。
- **模型与接入**：内置厂商扩至 10 家（新增 Baseten、OpenRouter）；火山方舟、硅基流动、通义千问与新增厂商提供 DeepSeek V4.1 Flash 1017 / 1214 快照；OpenRouter 支持推理路由 pin / allow_fallbacks 与流式 `delta.reasoning` 思考字段；新增 DeepSeek V4 系列思考参数适配。
- **上下文与思考折叠**：上下文卡片固定为文件 / 对话 / 工具 / 提示词 / 摘要五类，按实际发送结构计价并用真实用量统一校准；无待办时思考内容支持单级折叠，存在待办时保留「思考 → 待办列表 → 待办工作/思考」多级折叠。
- **Agent 循环 V4**：默认严格走完 think → plan → build → review → deliver 五步，不因请求简短、前后闲聊或模型自判而降级；结合最近对话判断复杂/轻量任务（闲聊后说「开始吧」也能识别为完整流程）；阶段完成门禁在交付前检查各阶段证据，缺失时最多提醒 4 次；用户明确要求跳过流程时才进入覆盖模式；复杂任务在 plan 阶段将项目设计、项目进度、开发日志三份文档真实落盘并二次对齐；新增零改动交付门禁；主对话提示词移除 Agent Team 询问与创建说明。
- **规划工作区语音球（React Bits Signal Orb 1:1）**：规划工作区空状态的主视觉改为 Signal Orb 的 1:1 移植（WebGL2 片元着色器、原版 CSS 与动画速率逐行保留，仅把 React 包装换成原生模块）：待机缓慢起伏，聆听时随麦克风实时能量放大并亮起外辉光，思考时中心滚动波，回答时持续涟漪。点击球即可说话，识别结果直接写入规划输入框，不会跑到主对话；主界面保持原品牌标记与麦克风按钮。
- **规划工作区（全屏预规划）**：聊天输入框旁「+」菜单新增「规划工作区」，点击进入全屏状态，先与模型简短聊天梳理目标、步骤、产出与注意点；这里只做规划对话，不执行操作、不修改文件、不调用工具。支持多轮流式回复、停止、重新规划、复制与「带入对话」一键把最后一份规划放入主对话输入框；退出后保留本次规划，可从「+」菜单再次进入。规划层只覆盖内容区、保留顶部标题栏，窗口拖动、最大化、全屏与边缘缩放在规划中始终可用；右上角提供「退出规划」按钮，Esc 也可退出。
- **窗口操作修复**：标题栏拖动与边缘缩放改用更可靠的鼠标事件链路（WebView2 下指针捕获会丢事件），边缘热区加宽，标题栏新增「全屏（F11）」按钮；拖动已最大化的窗口时会先还原再跟随鼠标，与系统窗口一致。
- **通讯层低延迟**：宿主请求轮询与客户机扫描间隔从 120ms 降到 20ms，双方改用 `JsonlTail` 增量读取请求/响应日志，不再每次轮询重读整个 JSONL；单次工具往返延迟显著下降。
- **指针引擎升级**：`computer_pointer` 新增 `middle_click`、`button` 选择；新增 `batch_click` / `click_many`（`clicks=[[x,y],...]` 按序高速点击）与 `sequence`（在单次请求内混合 move/click/double_click/right_click/down/up/wheel/drag/wait 步骤），可配置 `interval_ms` / `settle_ms` / `hold_ms`，由客户机本地时钟执行并返回 `clicks`、`elapsed_ms`、`clicks_per_minute`。
- **键盘引擎升级**：`computer_keyboard` 新增 `action=type`，通过 SendInput Unicode 通道高速输入任意文字（含中文、符号、换行），支持 `submit=true` 回车；原有全局快捷键继续保留并加快松键节奏。
- **界面树（UIA）升级**：查找改为轻量匹配（不命中节点不再构造完整节点，扫描上限提升到 6000 节点、树节点上限 400）；`computer_ui_find` 新增 `labels=true` 紧凑返回全部可交互控件名称（支持到 500 项）；`computer_ui_act` 新增 `action=click_many`，按 `targets` 顺序（控件名称或路径）从界面树解析真实位置并高速连续点击，返回每分钟次数。宿主侧 `ui_find` / `ui_act` 同步支持 labels 与 click_many（仍走 UI 树，单次用户确认）。
- **网页自动化**：新增 `computer_browser`（模型电脑内 Edge/Chrome + 原生零依赖 CDP 客户端 `app/core/cdp.py` / `app/core/sandbox_browser.py`）：`open/status/snapshot/click/click_many/type/key/eval/navigate/close`；`snapshot` 一次返回页面可点击元素的紧凑 labels 或完整坐标；`click_many` 通过浏览器真实输入管线按顺序点击并支持 `after_eval` 读取计数；`type/key/eval` 用于表单、表格与多步网页流程。
- **网页文档阅读与动态批量点击**：`computer_browser snapshot` 新增 `read_text=true`，同时返回当前视口主内容区可见文字（最多 8000 字，默认关闭；`viewport` 增加 `scrollH`），便于阅读文档/文章；`click_many` 支持 `|` 分隔的标签列表，并在每个目标点击前实时解析位置，修复文件树、收件箱等动态列表重排后的误点；点击结果附带 `pointer_trace` 轨迹。
- **模拟鼠标动画**：模型电脑画面为没有真实鼠标位移的操作（UI 树 `invoke/set_text/click_many`、网页与文件树 `click_many` 等）播放平滑的模拟光标移动、双圈点击波纹和目标标签；按客户机屏幕坐标映射到画面，首个动作从附近滑入，连续点击按轨迹依次落点；尊重系统减少动态效果设置。轨迹只用于前端动画，不进入模型上下文、工具历史或数据库。
- **树状检索与并列批量点击策略**：`computer_browser snapshot detail=full` 的 `items[].level` 标出 `role=tree/treeitem` 或 `aria-level` 的父子层级（非树页面不输出），提示词与工具说明明确：有父子关系的文件树、嵌套菜单、设置树优先用树状检索（`computer_ui_tree` 路径或 `items[].level`）逐层展开；并列同级的列表/网格/工具栏用一次 `click_many` / `batch_click` 批量点击。
- **模型电脑鼠标隔离**：模型电脑的 Windows Sandbox 窗口改用 DWM Cloak 隐藏（失败时才回退 `SW_HIDE`），并新增从启动前开始的 60ms 窗口守卫：窗口一出现立即隐藏、取消 RDP 客户端的鼠标捕获并归还被抢占的前台窗口，避免 `computer_pointer` 快速移动客户机指针时拖动宿主桌面光标。
- **真实网页操作基准（DeepSeek 文档站）**：在独立不可见桌面的 Windows Sandbox 中运行真实 deepseek-flash，模型只能使用 `snapshot/click/click_many/key`（仅翻页滚动），禁止搜索框输入、键盘输入、直接跳转 URL 和脚本；任务为查找字段 `need_content` 的说明。结果：10.25 秒完成，8 次工具调用（5 次 snapshot、2 次 click、1 次 PageDown），9 次模型请求，输入 5,568 / 输出 1,666 / 缓存读取 70,528 / 合计 77,762 tokens，正确给出页面「网页搜索」`/zh-cn/api/search/`、请求体 `SearchRequest`、类型 `boolean`、默认值 `false` 及作用；沙箱启动 10.28 秒，宿主桌面沙箱窗口 0。
- **感知与等待**：`computer_screenshot` 新增 `max_width` / `quality` 参数降低连续观察的单帧体积；新增 `computer_wait`，在客户机内等待文件出现、窗口标题匹配或界面控件出现/消失，避免模型轮询。
- **提示词与界面**：系统提示词「Model computer」升级为批量控制策略（先读一次状态 → 单次调用执行完整序列 → 读回验证；随机顺序批量任务由模型自行生成完整顺序并一次提交；破坏性控件不得盲目批量点击）；前端工具活动标签与虚拟桌面日志支持 `computer_browser`、`computer_wait`、批量点击/序列/文本输入。
- **公平视觉反应测试支持**：按 OpenAI Skydive 同款公正机制（5×5 编号格每次仅一个亮红，点中后随机换格，第一次命中起计 60 秒；模型每一步只看当前帧 JPEG 自行识别亮格，测试循环不读取 DOM/JS 亮格状态，不做本地像素反射）完成新一轮优化基准：真实 DeepSeek Flash 达到 **288 次/分钟、平均反应 208.7 ms、最快 150.7 ms、误点 0、准确率 100%**，相比 Skydive 极速档（322 次/分钟、178 ms）命中速度约 89.4%、反应速度约 85.3%，超过「极速档 80%」目标（目标命中 ≥257.6 次/分钟、反应 ≤222.5 ms）；本轮使用 24 路同请求对冲与页面 Canvas 输出的 160×160 JPEG 帧流（与实时视频流同类，不经过逐次浏览器截图），共 6,936 次等价请求，输入 1,588,344 / 输出 6,936 / 合计 1,595,280 tokens。此前 4 路对冲版本为 171 次/分钟、平均反应 352.6 ms、0 误点（约 Skydive 默认档 80%）。非公平反射工具未纳入发行版。

### English

- **Top-island voice control**: the island listens for the assistant name while idle and wakes on the name; it supports voice barge-in (local stop-word fast path plus live partial recognition), adaptive VAD and voiceprint gating, queues new instructions spoken while a task is being interrupted and runs them as soon as the old task exits, expands a live wave-palette preview while picking colours, and ignores stray clicks on the island/orb while AI desktop control is active.
- **Computer control workspace**: a dedicated page keeps island voice commands, results and history separate from the main chat; a "Clear current context" button clears both messages and model context (blocked while compression runs); component settings cover island appearance and recording support.
- **Screen-recording compatibility**: capture exclusion is off by default (`WDA_NONE`), so recording and screenshot tools can capture the desktop and the island; live backdrop refraction is disabled and a procedural background is used instead to avoid capturing the island into its own backdrop. Turning the option off restores `WDA_EXCLUDEFROMCAPTURE` and live refraction.
- **Agent Team (single-team workspace)**: Agent Team is now a single team inside its own sidebar workspace, with no team list or overview page; the lead interviews the user in chat and assigns groups and members, supports parallel work, peer messages and per-agent context switching; the lead conversation reuses the main composer (attachments, model, effort, voice, screenshots); employees use role names such as "frontend engineer agent" and "tester agent"; the main chat no longer asks about or exposes the `agent_team` tool.
- **Plugins opened up**: 67 UI surfaces with declarative `contributions` (surface mounts, settings pages, composer actions, island actions, right tabs, team presets, tool groups) supporting `append` / `prepend` / `replace` / `hide`, with one rule set for built-in and third-party plugins; a `NexusSlots` runtime mounts contributions and rolls them back on disable, reload or uninstall; a read-only `plugin_surface` tool and surface lookup flow in the Plugin Creator guide.
- **Plugin dependencies and installs**: the right-panel Plugins workspace renders a dependency tree rooted at "Original" with enable/disable, reload, uninstall, ZIP/folder install and install-from-URL (≤50MB); `requires.plugins` accepts version constraints, auto-enables installed prerequisites, shows missing-dependency placeholders with one-click install, and prompts before disabling/uninstalling a plugin others depend on, cascading as needed.
- **Models and providers**: built-in providers grow to 10 (adding Baseten and OpenRouter); Volcano Ark, SiliconFlow, Qwen and the new providers offer DeepSeek V4.1 Flash 1017 / 1214 snapshots; OpenRouter supports provider-order pinning / allow_fallbacks and streaming `delta.reasoning`; DeepSeek V4 reasoning parameters are mapped per provider.
- **Context and thinking folds**: the context card is fixed to five categories — files, conversation, tools, prompts, summary — priced from the actual payload and calibrated to real usage; thinking text folds independently when there is no todo list and nests as "thinking → todos → todo work/thinking" when a list exists.
- **Agent loop V4**: defaults to the full think → plan → build → review → deliver flow instead of downgrading on short, casual or chat-adjacent requests; classifies complex vs light work with recent conversation context (so "go ahead" after a chat still enters the full flow); a stage gate checks for evidence before delivery and reminds up to 4 times; only an explicit user request enters override mode; complex work writes design, progress and dev-log documents during plan and aligns a second time; a zero-change delivery gate was added; main-chat prompts no longer ask about or create Agent Team.
- **Planning workspace voice orb (React Bits Signal Orb 1:1)**: the planning workspace hero is now a 1:1 port of Signal Orb — the original WebGL2 fragment shader, CSS and animation rates are kept line for line, with only the React wrapper replaced by a native module. Idle drifts slowly, listening grows with the live microphone level and lights up its outer glow, thinking rolls a wave through the centre and speaking keeps rippling. Click the orb to talk; recognised text goes straight into the planning input, never into the main chat. The main chat keeps its original brand mark and mic button.
- **Planning workspace (full-screen pre-planning)**: the "+" menu beside the chat input now has "Planning workspace", opening a full-screen space to have a short planning conversation before starting work. It only talks and plans — it does not execute actions, edit files or call tools. Multi-turn streaming replies, stop, start over, copy and "Bring to chat" (puts the latest plan into the main chat input) are supported; the planning conversation is kept when you exit and can be reopened from the "+" menu.
- **Window interaction fixes**: title-bar drag and edge resize use a more reliable mouse event chain (pointer capture can drop events in WebView2), edge hot zones are wider, and the title bar gains a fullscreen (F11) button; dragging a maximised window restores it and follows the cursor like native windows.
- **Low-latency transport**: host response polling and guest request scanning drop from 120 ms to 20 ms with incremental `JsonlTail` JSONL reads on both sides.
- **Batched pointer engine**: `computer_pointer` adds `middle_click`, `batch_click` / `click_many` and `sequence` (mixed move/click/drag/wheel/wait steps in one request) with configurable timing and `clicks_per_minute` reporting.
- **Fast text input**: `computer_keyboard action=type` sends arbitrary Unicode text through SendInput with optional Enter.
- **UIA upgrades**: lighter matching scan (6000 nodes, 400-node trees), `ui_find labels=true` for compact control-name lists (up to 500), and `computer_ui_act action=click_many` / host `ui_act action=click_many` resolving controls through the UI tree and clicking them in order.
- **Browser automation**: new `computer_browser` tool (Edge/Chrome with a zero-dependency CDP client) supporting snapshot, real-input batch clicks, text, keys, JS eval, navigation and close.
- **Document reading and reflow-safe batch clicks**: `computer_browser snapshot` adds `read_text=true`, returning the visible main-content text in the current viewport (up to 8,000 chars, off by default; `viewport` also reports `scrollH`). `click_many` accepts `|`-separated label lists and re-resolves every target immediately before clicking, fixing mis-clicks after lists or file trees reflow; click results include a `pointer_trace`.
- **Simulated cursor animation**: the model computer view now animates a smooth simulated cursor, double-ring click ripple and target label for actions that do not move the real mouse (UI-tree `invoke/set_text/click_many`, web/file-tree `click_many`, etc.). Coordinates map from the guest screen to the view; the first move glides in from nearby and batch actions land in order. Reduced-motion preferences are respected. The trace is used only for frontend animation and is excluded from model context, tool history and the database.
- **Tree retrieval and parallel batch clicks**: `computer_browser snapshot detail=full` now reports `items[].level` for `role=tree/treeitem` or `aria-level` hierarchies (omitted on non-tree pages). The system prompt and tool descriptions specify tree-first traversal (`computer_ui_tree` paths or `items[].level`) for parent-child structures such as file trees, nested menus and settings trees, and a single `click_many` / `batch_click` call for flat sibling lists, grids and toolbars.
- **Real web-operation benchmark (DeepSeek docs)**: run with real deepseek-flash in Windows Sandbox on a separate invisible desktop; the model could only use `snapshot/click/click_many/key` (scroll keys), with search-box input, keyboard typing, direct URL jumps and scripts forbidden. Task: locate field `need_content`. Result: 10.25 s, 8 tool calls (5 snapshots, 2 clicks, 1 PageDown), 9 model requests, 5,568 input / 1,666 output / 70,528 cache-read / 77,762 total tokens; correct answer: page "网页搜索" `/zh-cn/api/search/`, request body `SearchRequest`, type `boolean`, default `false`, and its meaning. Sandbox startup took 10.28 s; zero sandbox windows appeared on the host desktop.
- **Model computer cursor isolation**: Windows Sandbox windows are hidden with DWM Cloak (falling back to `SW_HIDE` only if needed) under a 60 ms window guard started before launch; new windows are hidden immediately, RDP mouse capture is cancelled and stolen foreground focus is returned to the user's window, preventing fast guest pointer movement from dragging the host cursor.
- **Perception & waiting**: `computer_screenshot` accepts `max_width` / `quality`; new `computer_wait` blocks for files, window titles or UI controls instead of polling.
- **Prompt & UI**: system prompt now teaches read-once → batch-execute → verify, random-order batch tasks are submitted in one call, and bulk action labels appear in the UI.
- **Fair visual reaction benchmark**: on the Skydive-style fair protocol (5×5 numbered grid, one red cell at a time, random next cell, 60 s from first hit, the model must identify the red cell from each current JPEG frame; the loop never reads DOM/JS active-cell state and does no local pixel reflex) the optimized real DeepSeek Flash loop reaches **288 hits/min, 208.7 ms average reaction (150.7 ms fastest), zero misses and 100% accuracy**. Against Skydive Fastest (322 hits/min, 178 ms) this is ~89.4% hit speed and ~85.3% reaction speed, above the 80% Fastest target (≥257.6 hits/min and ≤222.5 ms reaction). This run uses 24-way hedging and a 160×160 JPEG frame stream rendered by the page canvas (analogous to a live video stream, avoiding per-step browser screenshots): 6,936 equivalent requests, 1,588,344 input / 6,936 output / 1,595,280 total tokens. The earlier 4-way version was 171 hits/min, 352.6 ms average reaction, zero misses (~80% of Skydive Default). No non-compliant reflex tool was shipped.

## 0.4.1（2026-12-11）

修复全新安装误报“Nexus 仍在运行”和新手引导厂商九宫格空白的问题。

### 修复

- **安装包进程检测**：安装前先用 `tasklist` 确认 `Nexus.exe` 是否真的在运行；只有确实存在进程时才尝试关闭或提示。全新安装不再弹出“Nexus 仍在运行，还要安装吗？”。
- **新手引导厂商九宫格**：引导页改用专用的 `onboarding_state` 接口并加超时重试，避免与主窗口同时请求状态时回调串窗；进入“配置模型”步骤不再显示空白九宫格。

### English

- **Installer process check**: the installer now uses `tasklist` to confirm whether `Nexus.exe` is actually running before prompting. A fresh install no longer shows the "Nexus is still running" dialog.
- **Onboarding provider grid**: the setup window now uses a dedicated `onboarding_state` call with timeout and retry, so the provider grid no longer stays blank when the main window requests state at the same time.

## 0.4.0（2026-12-09）

Agent 循环 V4：理解、规划、构建、审查、交付五阶段；模型电脑提供一次性 Windows 工作区；自动更新、桌面体验与模型目录同步升级。

### 新增与改进

- **自动更新**：点击更新后可完成下载、安装并自动重启。绿色版使用安装包原地升级，数据与插件保持；完成标记在所有文件落盘后才写入，避免启动读到旧字节码。
- **升级引导页**：新版介绍页按运行版本生成标题；运行时窗口创建串行化并延后，避免升级后页面无响应。
- **会话侧栏**：新增排序与分类，可按最近活跃、创建时间、名称 A→Z / Z→A 排序，也能按工作区分类，跨工作区用分隔线分开。
- **顶栏收纳**：窄窗时按插件加号、工作区、活动状态、标签文字、会话标题的顺序自动收起，不再压到窗口按钮；单击插件标签可恢复最小化窗口，双击不再误切主窗口大小。
- **设置搜索**：分类栏上方新增搜索框，可按名称检索全部设置项，点击直接跳转并高亮所在分组。
- **游戏守护**：检测到游戏时自动隐藏悬浮球；打开 Steam 等平台时提醒是否优化，确认后切换高性能电源计划、降低 Nexus 自身优先级并释放内存，退出游戏后自动恢复。同时识别浏览器等可关闭的高开销程序，确认后一键关闭；不会关闭 Nexus、系统进程、游戏或 Steam 等平台。
- **模型电脑**：右侧面板新增「模型电脑」标签，是模型专属的独立 Windows 工作区，可执行命令、管理文件、运行 Node.js/Python、安装软件并操作窗口和任意坐标界面，实时查看画面、指针和操作记录。文件与整个项目目录可按需复制到一次性工作区，Node/Python 运行时自动准备并复用。沙箱拥有独立、临时的文件系统与注册表，不接管宿主键鼠；关闭后安装、登录状态、截图、报告和临时文件全部清除，只有主动导出的产物会保留。启动前自动检查系统、架构、磁盘和所选文件；默认断网并关闭剪贴板、麦克风、摄像头与打印机。首次启用 Windows 沙盒需要管理员授权并手动重启。
- **Agent 循环 V4**：固定五阶段（理解 → 规划 → 构建 → 审查 → 交付）：先查资料再动手，有歧义先提问，复杂任务先写计划文档，交付前按原始需求逐条核对。新增 query / explore / plan / build / review 五种子代理，支持 `tasks` 并行派发、`after` 依赖和同批次 `agent_message` 通信；主代理改过文件后必须经过独立审查与安全检查。简单任务可直接构建，改动扩散到多文件时自动恢复完整流程。循环守卫升级为同一错误两次即停用该调用；重复读取回放原内容而不是拒绝；超过 4000 字的工具结果自动分段读取。长期记忆改为按需 `memory_read`，提示词拆分为工作、工具、用户、记忆四类。
- 继承 0.3.0 的插件系统、插件创作工作台、电脑控制模式、完整历史与工作区文件面板。

### English

- **Auto-update**: updates download, install, and restart reliably. The portable build upgrades in place and keeps its data and plugins; the completion marker is written only after every file lands.
- **Upgrade guide**: the what's-new page title follows the running version, and setup-window creation is serialized and deferred so it no longer hangs after an update.
- **Session sidebar**: sort by recent activity, creation time, or name A→Z / Z→A, and group by workspace with dividers between workspaces.
- **Top bar**: in narrow windows, items collapse right-to-left — plugin plus, workspace, activity, tab labels, then the conversation title — so nothing overlaps the window buttons. Clicking a plugin tab restores its minimized window, and double-clicking no longer toggles the main window size.
- **Settings search**: a search box above the category list finds any setting by name and jumps to its group with a highlight.
- **Game guard**: hides the floating orb while a game is running; when Steam or another launcher opens, it offers a boost that switches to the high-performance power plan, lowers Nexus process priority, and frees its memory, then restores everything when the game exits. It also lists high-overhead apps such as browsers and closes the ones you select; Nexus, system processes, games, and launchers such as Steam are never closed.
- **Model computer**: a new Model computer tab in the right panel is the model's dedicated Windows workspace for commands, file management, Node.js/Python, software installation, UIA controls, and coordinate-based input. Files and whole project folders can be copied into a disposable workspace without modifying the host originals; Node/Python runtimes are prepared automatically and reused. The live view shows the screen, pointer, activity, and an estimated session disk delta. The guest does not capture the host mouse or keyboard. Closing it erases installations, registry changes, project copies, screenshots, and output; only explicitly exported files are kept. Networking, clipboard, microphone, camera, and printing are off by default. Enabling Windows Sandbox once requires administrator approval and a manual restart.
- **Agent loop V4**: five fixed stages (understand, plan, build, review, deliver): check facts before acting, ask when something is ambiguous, write a plan for complex work, and verify every original requirement before delivery. New query/explore/plan/build/review sub-agents support parallel `tasks`, `after` dependencies, and `agent_message` within a batch; any file change must pass an independent review and security check. Simple requests go straight to work, and the full process takes over once changes spread across files. The loop guard now disables a call after the same error twice, repeated reads replay the same content instead of being refused, and tool results over 4,000 characters are read in pages. Long-term memory is loaded on demand via `memory_read`, and prompts are split into work, tool, user, and memory sections.
- Includes the 0.3.0 plugin system, Plugin Creator workbench, computer control mode, full history, and workspace file panel.

## 0.3.0 — 2026-11-28

插件系统：把能力做成可以安装、热加载、自己创作的插件。

### 新增功能

- **插件系统**：`Plugins` 文件夹即插即用。插件文件夹或 ZIP 直接放进去，约 4 秒自动发现、自动启用，不需要重启；删除目录即停止并注销工具。插件可以提供工具、技能、系统提示词、`/` 命令、独立面板与主界面注入；面板支持多窗口、标签切换、拖动、缩放与最小化。内置「插件创作」插件与工作台面板，并提供完整插件 API，模型可以按插件规范为你写新插件，写完立即热加载。清单可省略 `id` / `name` / `version` 等字段，文件夹名会自动生成 id；旧 `plugins` 与 `GameData` 目录继续兼容。
- **Agent 循环 V3**：新增 `explore` / `plan` / `general` 三种子代理，各自独立上下文，只把结论带回主循环；新增循环守卫，对重复调用、同错重试、只读连读、失败次数与步数预算先提醒后收口；工具结果超长时按字段压缩，保持 JSON 合法；Token 统计改用供应商返回的真实用量。
- **电脑控制模式**：桌面操作期间只允许使用电脑控制工具，文件读写和命令会被拒绝；需要确认的操作在确认后才接管屏幕；用户按 ESC 可随时拿回键鼠，对话不会中断，模型会收到一条系统工具结果「用户已接管」，本轮不会再次抢占控制权。
- **完整历史记录**：打开会话时按页提取全部历史，显示提取进度动画；工具调用参数、结果和模型思考过程写入加密记录，可回放展开。
- **右侧文件面板跟随工作区**：有工作区时显示工作区文件树，没有时回退默认输出目录；预览、保存与办公编辑同步使用工作区白名单。

### English

- **Plugin system**: drop a plugin folder or ZIP into `Plugins`; it is discovered and enabled within about 4 seconds, no restart. Plugins can add tools, skills, system prompts, slash commands, panels, and main-window UI. Panels open as in-app windows with tabs, drag, resize, and minimize. The built-in Plugin Creator, its workbench panel, and a complete plugin API let the model write new plugins and hot-load them immediately. Old `plugins` and `GameData` folders remain compatible.
- **Agent loop V3**: explore/plan/general sub-agents with isolated context; loop guards for repeated calls, repeated errors, read-only streaks, failure and step budgets; legal JSON compression for large tool results; real provider usage for token accounting.
- **Computer Control mode**: only desktop control tools are available while the screen is controlled; file edits and commands are blocked until `release_control`. ESC returns control to the user without ending the conversation, and the model receives a system tool result saying the user took over.
- **Full history**: all messages are paged and replayed with a loading indicator; tool arguments, results, and reasoning are stored encrypted and can be expanded in history.
- **Workspace-aware file panel**: the right file tree follows the current session workspace and falls back to the output directory.

## 0.2.0 — 2026-11-16

技能、系统提示词与长期记忆。

### 新增功能

- **技能（Skills）**：内置会议纪要、电脑排查、单页网页、周报四个技能。用输入框的 `/` 命令或 `+` 菜单选择，技能正文会随本轮对话一起发送；也可以把自己的 `SKILL.md` 或 `.json` 放进技能目录，刷新后即可使用。支持按描述自动匹配，或在设置里关闭自动匹配、只用 `/` 点名调用。
- **系统提示词库**：可以创建多条 Markdown 系统提示词，分别启用或停用，按名称顺序注入。编辑框左侧写 Markdown、右侧实时预览；名称留空时会根据正文自动取名。文件保存在 `prompts` 目录，也可以直接用外部编辑器修改。
- **长期记忆**：你明确说过的偏好、习惯和长期做法会被记住，并在之后的对话中自动带入。设置 → 记忆可以手动添加、编辑、删除或清空，内容加密保存在本机；模型只能写入你直接说过的内容。
- **更准确的上下文计量**：系统提示词、工具定义和真实 API 用量一起计入，缓存命中与缓存写入也纳入统计。输入框上方的占用环与实际请求一致，达到 50% 时自动压缩，也可以随时手动压缩。

### English

- **Skills**: four built-in skills (meeting notes, PC triage, single-page site, weekly report), invoked with `/` or the `+` menu. Add your own `SKILL.md` or `.json` to the skills folder, and optionally turn off automatic matching.
- **Prompt library**: multiple Markdown system prompts with per-item enable/disable, live preview while editing, and automatic naming when the name is left empty. Files live in the `prompts` folder and can be edited externally.
- **Long-term memory**: stable preferences you state are remembered and applied in later conversations. Memories can be viewed, edited, and deleted in Settings → Memory, and are stored encrypted on this machine.
- **Accurate context metering**: the system prompt, tool schemas, and real API usage (including cache reads and writes) are counted together. The context ring matches the actual request, auto-compresses at 50%, and can be compressed manually.

## 0.1.0 — 首个开源版本

首个开源版本：本地 AI 助手、电脑诊断、Office 文档、截图与语音输入、三级运行权限、本地数据加密与自动更新。

First open-source release: local AI assistant, PC diagnostics, Office documents, screenshots and voice input, three runtime permission levels, local data encryption, and auto-update.
