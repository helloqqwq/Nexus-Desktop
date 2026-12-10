# 更新日志 · Changelog

Nexus Desktop 的版本更新记录。这里只列新增与改进的功能，不记录内部修复细节。

Release notes for Nexus Desktop. This file lists new features and improvements only.

---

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
