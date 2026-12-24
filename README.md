<div align="center">

# Nexus

**一个真正能操作 Windows 的本地 AI 助手：读写文件、执行命令、点击界面，还能让 AI 给自己写插件。**

Windows 10 / 11 · 安装即用 · 数据本地加密 · MITNC-1.0 许可

[![Release](https://img.shields.io/github/v/release/helloqqwq/Nexus-Desktop?label=release&color=4176e6)](https://github.com/helloqqwq/Nexus-Desktop/releases)
[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%20%2F%2011-0078D4)](https://github.com/helloqqwq/Nexus-Desktop/releases)
[![Python](https://img.shields.io/badge/Python-3.11-3776AB)](https://www.python.org/)

[下载安装包](https://github.com/helloqqwq/Nexus-Desktop/releases/latest) · [官网](https://nexus-ai.traesite.cn) · [更新日志](CHANGELOG.md) · [开发文档](docs/) · [接口文档](docs/06-接口文档.md)

</div>

---

## 30 秒了解

- **数据留在本机。** 对话、设置、API Key 全部加密存放，密钥由 Windows DPAPI 绑定当前账户；没有云端账号，没有遥测。
- **真的能操作电脑。** 通过 Windows UI Automation 读取界面树、定位控件并点击输入，不是靠截图猜坐标，也不会盲点。
- **复杂任务有章法。** Agent 循环 V4 默认走完理解、规划、构建、审查、交付五阶段，query / explore / plan / build / review 五种子代理可并行；主代理改过文件后必须经过独立审查与安全检查。
- **动嘴就能操控电脑。** 顶部灵动岛持续待机监听，喊助手名字即可唤醒；支持语音打断、声纹门控与配色实时预览。电脑控制工作区独立保存指令和结果，可一键清空当前上下文。
- **团队与插件都放得开。** Agent Team 收敛为独立工作区中的单个团队；插件开放 67 个界面表面与声明式挂载，可以扩展或替换设置页、按钮、右侧标签与团队角色。
- **危险操作放进沙箱。** 模型电脑是右侧面板里的独立 Windows 工作区，默认断网；关闭后安装、登录、截图与临时文件全部清除，只有主动导出的产物保留。
- **能力可以自己长出来。** 插件文件夹或 ZIP 直接放进 `Plugins`，几秒内热加载；插件能加工具、技能、命令、面板，甚至改主界面。内置「插件创作」，AI 可以按插件规范给你写新插件。

它面向的是「想让 AI 直接把这台电脑上的事做完」的人：排查网络、整理文件、生成文档、做单文件网页、重复的软件操作。

## 它和常见的 AI 客户端有什么不同

| | 常见聊天客户端 | 浏览器类 Agent | Nexus |
| --- | --- | --- | --- |
| 数据位置 | 云端同步为主 | 云端 | 本机加密，密钥不出本机 |
| 操作范围 | 只能对话 | 只能操作网页 | 本机文件、命令、桌面软件界面 |
| 权限控制 | 通常只有开关 | 通常全权 | 安全 / 监管 / 全部下放三级，逐条确认 |
| 扩展方式 | 固定功能 | 固定流程 | 插件系统：工具、技能、命令、面板与主界面注入 |
| 依赖 | 需要账号 | 需要账号 | 只需一个你自己的模型 API Key |

## 界面演示（0.4.0 录屏）

[![Nexus 界面演示](docs/screenshots/nexus-demo.gif)](https://github.com/helloqqwq/Nexus-Desktop/releases/download/v0.4.0/Nexus-Demo-0.4.0-zh.mp4)

40 秒实录（0.4.0）：Agent 循环 V4、模型电脑与插件系统。一句需求先规划、并行子代理审查；切到模型电脑在一次性沙箱里跑命令、开浏览器；最后看插件面板、用量与系统监控。

点击画面或访问 [MP4 演示视频（中文）](https://github.com/helloqqwq/Nexus-Desktop/releases/download/v0.4.0/Nexus-Demo-0.4.0-zh.mp4)。

## 灵动岛语音、Agent Team 与插件全量开放（0.5.0）

- **顶部灵动岛语音**：待机时持续监听助手名字，喊名字即可唤醒；支持语音打断（停止词本地快判 + 处理中片段实时识别）、自适应 VAD 与声纹门控；配置波浪颜色时自动展开实时预览；AI 接管桌面控制期间忽略灵动岛与悬浮球误点。
- **电脑控制工作区**：左侧栏独立页面，保存灵动岛的语音指令、执行结果与历史，不会进入主对话；「清空当前上下文」同时清空消息与模型上下文。
- **录屏与截图兼容**：默认关闭抓屏排除，录屏与截图软件可正常捕获桌面与灵动岛；自动停用实时背景折射避免镜中镜。
- **Agent Team（单团队）**：侧栏独立工作区中的单个团队，队长通过聊天式访谈组队，支持并行分工、成员互通消息、按 Agent 切换上下文；员工使用「前端工程师 agent」「测试员 agent」等职能命名；主对话不再询问或调用 `agent_team` 工具。
- **插件全量开放**：67 个界面表面与声明式 `contributions`（表面挂载、设置页、输入框动作、灵动岛动作、右侧标签、团队预设、工具组），停用、重载、卸载自动回滚；右侧「插件」工作区提供依赖树、版本约束、自动启用前置依赖与 ZIP / 文件夹 / 链接安装。
- **模型与上下文**：内置厂商扩至 10 家（新增 Baseten、OpenRouter 与 DeepSeek V4.1 Flash 1017 / 1214 快照）；上下文卡片固定为文件 / 对话 / 工具 / 提示词 / 摘要五类，思考内容支持单级与多级折叠。

## Agent 循环 V4 与模型电脑（0.4.0）

- **五阶段交付**：理解 → 规划 → 构建 → 审查 → 交付。先查资料再动手，有歧义先提问，复杂任务先写计划文档，交付前按原始需求逐条核对。
- **五种子代理**：`query` / `explore` / `plan` / `build` / `review` 各自独立上下文，支持 `tasks` 并行派发、`after` 依赖和同批 `agent_message` 通信。
- **独立审查**：主代理改过文件后，必须经过独立审查与安全检查才能交付；简单任务可以直接构建，改动扩散到多文件时自动恢复完整流程。
- **模型电脑**：右侧面板里的独立 Windows 工作区，可执行命令、管理文件、运行 Node.js/Python、安装软件并操作窗口；实时查看画面、指针和操作记录。
- **一次性沙箱**：拥有独立、临时的文件系统与注册表，不接管宿主键鼠；默认断网并关闭剪贴板、麦克风、摄像头与打印机。关闭后安装、登录状态、截图与临时文件全部清除，只有主动导出的产物保留。
- **升级引导**：自动更新下载、安装、重启一次完成；新版介绍页按运行版本生成，绿色版原地升级并保留数据与插件。

## 插件系统（0.3.0）

- **放入即用**：把插件文件夹或 `.zip` 放进 `Plugins`，约 4 秒自动发现并启用；删除目录即停止并注销工具，不需要重启。
- **插件能做什么**：注册工具、技能、系统提示词、`/` 命令、独立面板，或向主界面注入 CSS/JS；面板是应用内窗口，支持多开、标签切换、拖动、缩放和最小化。
- **AI 自己写插件**：内置「插件创作」插件与工作台面板，模型先查 `plugin_api` 与 `plugin_detail`，再按清单规范生成文件，写完热加载。你可以在对话里直接说「给我做一个……插件」。
- **兼容旧目录**：旧的 `plugins` 与早期 `GameData` 目录仍会被扫描，已有插件不用搬家。

安装版的插件目录是 `%APPDATA%\Nexus\Plugins`，绿色版是 `Nexus.exe` 同级的 `Plugins`。

## 开始使用

1. 从 [Releases](https://github.com/helloqqwq/Nexus-Desktop/releases/latest) 下载 `Nexus-Setup-<版本>.exe`，双击安装，无需管理员权限。
2. 首次启动会打开引导窗口：称呼与语言、头像、模型连接、外观与开机启动，最后给助手起名。
3. 之后按 `Ctrl+Alt+Space` 随时唤起主界面；`Ctrl+Alt+V` 开始或结束本地语音输入。

试试这些说法：

- “我电脑上不了网，帮我修好”
- “帮我写一份本周网络维护周报”
- “做一个单文件网页，展示我的读书清单”
- “打开记事本，帮我输入今天的待办”

## 能力一览

<details>
<summary>展开完整功能表</summary>

| 能力 | 说明 |
| --- | --- |
| 对话 | 流式回复、停止、思考过程、工具调用卡片；不限制工具轮次，是否思考由模型逐轮决定；Markdown 边生成边渲染，支持表格、多级标题、代码块、引用、图片 |
| 中英文 | 设置里切换简体中文 / English / 跟随系统，主界面、设置、历史、快捷浮窗、托盘和引导页同步 |
| 本地账号 | 昵称、头像上传或默认头像、助手名称，只保存在本机 |
| 设置中心 | 账号与语言、模型与 API、上下文、运行时、快捷键、通知与外观、文件与数据、性能、关于与更新九组 |
| 上下文压缩 | 128K / 1M 两档；状态栏实时显示 token 与圆环占用，点击圆环即可压缩；达到 50% 自动把整个会话统一总结为摘要，也可关闭 |
| 输出上限 | 64K / 128K 两档，按所选上限发送请求 |
| 性能监控 | 实时显示后端、整个应用（含 WebView2）与系统的 CPU / 内存，记录上次对话平均 CPU 与用时 |
| API 报错详情 | 保留友好提示，可展开查看 HTTP 状态码与服务端原始错误 |
| 电脑诊断 | 系统信息、进程、服务、网络 ping / DNS / IP / 代理 / 端口 |
| 网络修复 | 清 DNS、重新获取 IP、释放 IP、重置 Winsock（每次确认） |
| 文件与文档 | 读写、编辑、搜索、批量查找，生成 Markdown / CSV / 文本，预览与编辑 Word / Excel / PPT / PDF |
| 单文件网页 | CSS / JS / 图片全部内联，双击即可打开，不依赖外网 |
| 截图提问 | 全屏截图、自绘区域截图，随消息发给模型分析 |
| 语音输入 | 本地 SenseVoice 模型，`Ctrl+Alt+V` 开始/结束，不经过系统语音 |
| 灵动岛语音 | 顶部灵动岛持续监听助手名字，喊名字唤醒；语音打断、自适应 VAD、声纹门控、配色实时预览；AI 接管桌面时忽略误点；默认允许录屏与截图捕获 |
| 电脑操作 | 枚举窗口、读取界面树、查找控件、点击与输入；执行时屏幕边缘光晕提示，`Esc` 随时接管 |
| 联网搜索 | DeepSeek Search / Fetch，读取网页正文 |
| 定时任务 | 延时或定时执行一次性提示词任务，可在设置里查看与取消 |
| 技能与提示词 | 用 `/` 调用可复用技能；可创建多条 Markdown 系统提示词并实时预览；模型记住稳定偏好，记忆可查看、编辑、删除 |
| 插件 | `Plugins` 放入即用：插件文件夹或 ZIP 约 4 秒自动加载；可提供工具、技能、提示词、命令、面板与主界面注入；67 个界面表面与声明式 `contributions` 可扩展或替换设置页、按钮、右侧标签与团队角色；面板支持多窗口、标签、拖动、缩放与最小化；内置插件创作与完整插件 API |
| Agent Team | 独立工作区中的单个团队：队长对话式组队、并行分工、成员互通消息、按 Agent 切换上下文、职能命名 |
| 模型厂商 | 内置 10 家厂商（小米 MiMo、火山方舟、DeepSeek、硅基流动、Kimi、智谱 GLM、MiniMax、通义千问、Baseten、OpenRouter）+ 自定义 OpenAI / Anthropic 兼容接口 |
| 电脑控制模式 | 桌面操作期间只开放电脑控制工具，文件读写和命令需先交还控制权；按 `Esc` 随时拿回键鼠，对话不中断 |
| Agent 循环 V4 | 五阶段理解 / 规划 / 构建 / 审查 / 交付；query / explore / plan / build / review 子代理，`tasks` 并行、`after` 依赖与同批 `agent_message`；改文件后强制独立审查与安全检查 |
| 模型电脑 | 右侧独立 Windows 工作区，一次性沙箱；批量指针 / 键盘 / 界面树、浏览器自动化与等待感知；实时画面与操作记录；默认断网，关闭后清除，只有导出产物保留 |
| 桌面体验 | 会话侧栏排序与工作区分类、设置搜索、窄窗顶栏收纳、游戏守护自动优化 |
| 完整历史 | 打开会话分段提取全部消息并显示进度；工具参数、结果与思考过程加密保存，可在历史中展开回看 |
| 运行时权限 | 安全（只读）/ 监管（执行命令、运行程序需确认，写文件免确认）/ 全部下放（自主执行，责任自负） |
| 自动更新 | 优先读取自建更新服务的 `update.json`，也可配置 GitHub `owner/repo` 检查 Releases；下载后先校验 SHA-256 |

</details>

## 数据与隐私

默认数据目录：`%APPDATA%\Nexus`。绿色包在程序目录下使用 `data\`。

| 文件 | 内容与保护方式 |
| --- | --- |
| `config.dat` | 设置。整体 AES-256-GCM 加密，不再保存明文 `config.json` |
| `secret.key` | 32 字节随机主密钥，只保存 Windows DPAPI 密文 |
| `nexus.db` | 会话、消息、工具记录、文件索引、审计、定时任务；敏感字段逐条 AES-256-GCM 加密 |
| `files\` | 你让 Nexus 生成的文件（本身不加密） |
| `models\` | 本地语音模型（首次使用时下载） |
| `logs\` | 运行日志，不含 API Key |
| `webview\` | WebView2 缓存 |

- 旧版本的明文 `config.json` 和明文历史会在首次启动时自动迁移为加密格式。
- 主密钥由 Windows DPAPI 保护，绑定当前 Windows 账户和电脑。把数据目录复制到别的电脑或换成别的 Windows 账户时，旧数据无法解密：程序会把 `config.dat`、`nexus.db` 等备份到 `backup-<时间>` 目录，然后以全新状态启动。
- 加密用于防止数据文件被直接拷走或读取；它不能防御已经以你的账户运行的恶意软件。
- 对话内容只在本机保存；调用模型时，消息会发送给你配置的模型服务（默认 DeepSeek）。

## 安装、升级与卸载

官方发行版只提供安装包 `Nexus-Setup-<版本>.exe`：安装向导可自选安装位置，默认 `%LOCALAPPDATA%\Programs\Nexus`，无需管理员权限。

- 升级时直接运行新安装包覆盖安装，设置与历史会保留。
- 在「设置 → 关于与更新」填写更新服务地址或 GitHub `owner/repo` 后，Nexus 会自动检查新版本，下载后先校验 SHA-256 再安装。
- 卸载从「设置 → 应用和功能」或安装目录的 `uninstall.exe` 执行；卸载时会询问是否删除 `%APPDATA%\Nexus` 中的数据，选择“否”可保留数据。

程序采用分体式结构：`Nexus.exe` 只是启动入口，依赖库在 `_internal\`，业务字节码在 `lib\app\`。请勿单独移动 `Nexus.exe`。`lib\app\` 中只有编译后的 `.pyc`，不含 `.py` 源码。

## 常见问题

**双击后没有窗口？**  
程序默认显示悬浮球。查看屏幕右下角；若被其他窗口挡住，按 `Ctrl+Alt+Space` 打开主界面。

**提示 WebView2 不可用？**  
Windows 10/11 通常自带 WebView2。若精简系统缺失，请安装 Microsoft Edge WebView2 Runtime。

**SmartScreen 提示未知发布者？**  
当前安装包没有代码签名证书，选择“更多信息 → 仍要运行”。

**悬浮球不见了？**  
右键悬浮球选择“打开主界面”，或在托盘图标菜单里重新显示。

**可以只复制 Nexus.exe 吗？**  
不可以。`_internal\` 和 `lib\app\` 都是运行必需目录。

## 从源码运行

环境：Windows 10/11、Python 3.11、Microsoft Edge WebView2 Runtime。

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# 开发模式（带控制台）
python app\main.py

# 内核自检（加密存储、工具、Office/PDF、更新清单等）
python app\main.py --selftest
```

## 构建安装包

需要额外安装 `pyinstaller`、`markdown` 与 NSIS（`makensis`）。

```powershell
pip install pyinstaller markdown
python build\build_release.py
```

产物写入 `release\`：`Nexus-Setup-<版本>.exe`、`Nexus-Portable-<版本>.zip`、`SHA256SUMS.txt`。绿色包只用于本地测试，不作为官方发行物；构建脚本不会把 `data\` 打进压缩包。

## 项目结构

```text
app\main.py            启动器与 --selftest
app\ui.py              pywebview 桥、窗口与 IPC
app\core\              内核：agent、config、store、safety、tools、office、skills、updater
app\web\               前端界面（HTML/CSS/JS）与图标、字体、xterm.js
build\                 构建脚本、PyInstaller spec、NSIS 安装脚本
site\                  官网（静态站，可在浏览器里直接试用）
docs\                  开发规划、设计、进度、日志、接口文档
```

## 路线图

- **下一步**：浏览器页面级操作、命令白名单与审计复核、快捷键自定义、代码签名。

## 参与

- 遇到问题请提 issue，附上版本号、复现步骤和相关日志；日志与截图请先移除 API Key 与个人信息。
- 想添加可复用的技能或系统提示词，可以在应用内创建，也可以参考 [接口文档](docs/06-接口文档.md)。
- 提交代码前请先跑一遍 `python app\main.py --selftest`，保持全部通过。
- 如果 Nexus 解决了你的问题，点一个 Star 能让更多人找到它。

## 许可证

源代码以 [MITNC-1.0（MIT + NO CLAUDE）许可证](LICENSE) 发布，Copyright (c) 2026 donghai。

MITNC-1.0 保留 MIT 的全部自由（使用、复制、修改、合并、发布、分发、再许可与销售），但明确排除 Anthropic, PBC 及其关联方、代表其行事的个人或承包方，以及由其拥有、运营或控制的爬虫、训练/评测管线、产品与内部研究模型，并保留文本与数据挖掘权利。该协议属于源码可用（source-available）协议，不是 OSI 认可的开源许可证；SPDX 标识符为 `LicenseRef-MITNC-1.0`。

安装包内含第三方组件，各自遵循其许可证，详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。其中 `pystray` 为 LGPL-3.0，以未修改的库形式分发，可按需替换后重新打包。

---

## English

<div align="center">

**A local-first AI assistant that actually operates Windows: reads and writes files, runs commands, clicks real UI — and can write new plugins for itself.**

Windows 10 / 11 · Installer included · Local encryption · MITNC-1.0 licensed

[Download](https://github.com/helloqqwq/Nexus-Desktop/releases/latest) · [Website](https://nexus-ai.traesite.cn) · [Changelog](CHANGELOG.md) · [Docs](docs/)

</div>

### Why Nexus

- **Your data stays here.** Conversations, settings, and API keys are encrypted on disk; the master key is bound to your Windows account via DPAPI. No cloud account, no telemetry.
- **It really operates the PC.** Windows UI Automation reads the accessibility tree, finds controls, then clicks and types — no screenshot guessing, no blind coordinates.
- **Complex work has a process.** Agent loop V4 uses five stages, with query / explore / plan / build / review sub-agents that can run in parallel. Any file change must pass an independent review and security check.
- **Risky work goes into a sandbox.** Model computer is a separate Windows workspace, offline by default. Closing it erases installs, sign-ins, screenshots and temp files; only explicit exports are kept.
- **It grows through plugins.** Drop a plugin folder or ZIP into `Plugins` and it hot-loads within seconds. Plugins can add tools, skills, commands, panels, and main-window UI. The built-in Plugin Creator lets the AI write a new plugin for you.

### How it differs

| | Typical chat client | Browser agent | Nexus |
| --- | --- | --- | --- |
| Data | Cloud sync | Cloud | Local, encrypted; keys never leave the PC |
| Reach | Chat only | Web pages only | Local files, commands, desktop app UIs |
| Control | On/off | Usually unrestricted | Three permission tiers with per-action confirmation |
| Extension | Fixed features | Fixed flows | Plugin system: tools, skills, commands, panels, and UI injection |
| Requirement | An account | An account | Just your own model API key |

### Demo (0.4.0 recording)

[![Nexus demo](docs/screenshots/nexus-demo-en.gif)](https://github.com/helloqqwq/Nexus-Desktop/releases/download/v0.4.0/Nexus-Demo-0.4.0-en.mp4)

A 40-second recording (0.4.0) of Agent loop V4, the model computer and the plugin system: plan and review with sub-agents, run commands and a browser inside a disposable sandbox, then browse plugin panels, usage and system monitor.

Click the preview or open the [MP4 demo (English)](https://github.com/helloqqwq/Nexus-Desktop/releases/download/v0.4.0/Nexus-Demo-0.4.0-en.mp4).

### Top-island voice, Agent Team and open plugins (0.5.0)

- **Top-island voice**: the island listens for the assistant name while idle and wakes on the name; voice barge-in (local stop-word fast path plus live partial recognition), adaptive VAD and voiceprint gating; a live wave-palette preview while picking colours; stray island/orb clicks are ignored while AI desktop control is active.
- **Computer control workspace**: a dedicated sidebar page keeps island voice commands, results and history out of the main chat; "Clear current context" clears both messages and model context.
- **Screen-recording compatibility**: capture exclusion is off by default so recording and screenshot tools can capture the desktop and island; live backdrop refraction is disabled to avoid a mirror effect.
- **Agent Team (single team)**: one team inside its own sidebar workspace; the lead interviews in chat and assigns groups and members, with parallel work, peer messages and per-agent context switching; employees use role names such as "frontend engineer agent" and "tester agent"; the main chat no longer asks about or exposes `agent_team`.
- **Open plugin surfaces**: 67 UI surfaces and declarative `contributions` (surface mounts, settings pages, composer actions, island actions, right tabs, team presets, tool groups) with automatic rollback on disable, reload or uninstall; the right-panel Plugins workspace adds a dependency tree, version constraints, automatic prerequisite enable and ZIP / folder / URL install.
- **Models and context**: built-in providers grow to 10 (adding Baseten, OpenRouter and DeepSeek V4.1 Flash 1017 / 1214 snapshots); the context card is fixed to files / conversation / tools / prompts / summary, and thinking text folds in single or nested levels.

### Agent loop V4 and Model computer (0.4.0)

- **Five-stage delivery**: understand → plan → build → review → deliver. Check facts before acting, ask when something is ambiguous, write a plan for complex work, and verify every original requirement before delivery.
- **Five sub-agents**: `query` / `explore` / `plan` / `build` / `review`, each with its own context, with parallel `tasks`, `after` dependencies, and in-batch `agent_message`.
- **Independent review**: any file change must pass an independent review and security check before delivery. Simple requests can go straight to work; the full process takes over once changes spread across files.
- **Model computer**: a dedicated Windows workspace in the right panel for commands, files, Node.js/Python, software installs, and window control, with live view and activity log.
- **Disposable sandbox**: its own temporary filesystem and registry, no host mouse or keyboard capture, offline by default with clipboard, microphone, camera and printing off. Closing it erases installs, sign-ins, screenshots and temp files; only explicit exports are kept.
- **Upgrade guide**: download, install and restart in one pass; the what's-new page follows the running version; the portable build upgrades in place and keeps data and plugins.

### Plugin system (0.3.0)

- **Drop-in**: put a plugin folder or `.zip` into `Plugins`; it is discovered and enabled within about 4 seconds. Remove the folder to stop it and unregister its tools. No restart.
- **What a plugin can add**: tools, skills, system prompts, slash commands, standalone panels, or CSS/JS injected into the main window. Panels are in-app windows with tabs, drag, resize, and minimize.
- **The AI writes plugins**: the built-in Plugin Creator and its workbench panel check `plugin_api` and `plugin_detail`, generate the files, and hot-load them. Ask in chat for a new plugin.
- **Legacy folders** `plugins` and `GameData` are still scanned.

Installer plugin folder: `%APPDATA%\Nexus\Plugins`. Portable: `Plugins` next to `Nexus.exe`.

### Get started

1. Download `Nexus-Setup-<version>.exe` from [Releases](https://github.com/helloqqwq/Nexus-Desktop/releases/latest) and run it. No administrator rights required.
2. The first launch opens an onboarding window: name and language, avatar, model connection, appearance and launch-at-login, then naming the assistant.
3. Press `Ctrl+Alt+Space` anytime to open the main window; `Ctrl+Alt+V` starts or stops local voice input.

### Features

<details>
<summary>Expand the full feature list</summary>

| Capability | Description |
| --- | --- |
| Chat | Streaming replies, stop, reasoning view, tool-call cards; no tool-round cap and the model decides when to reason; Markdown renders while streaming, with tables, headings, code blocks, quotes, and images |
| Chinese / English | Switch between Simplified Chinese, English, or Follow system across the app |
| Local profile | Display name, uploaded or default avatar, and assistant name, stored only on this PC |
| Settings center | Nine groups: account/language, model/API, context, runtime, shortcuts, notifications/appearance, files/data, performance, about/updates |
| Context compression | 128K / 1M tiers with live usage and a status-bar ring; click the ring to compress; at 50% the whole conversation becomes one summary; can be disabled |
| Output limit | Two tiers, 64K / 128K, sent as the request limit |
| Performance monitor | Live CPU/memory for the backend, the whole app (including WebView2), and the system, plus the last run’s average CPU and duration |
| API error details | Friendly message plus expandable HTTP status and raw server response |
| Diagnostics | System info, processes, services, ping / DNS / IP / proxy / ports |
| Network repair | Flush DNS, renew/release IP, reset Winsock (confirmation required) |
| Files & documents | Read, write, edit, search, batch lookup; preview and edit Word / Excel / PPT / PDF |
| Single-file pages | Inline CSS / JS / images; opens offline with a double-click |
| Screenshot Q&A | Full-screen or region screenshots sent to the model |
| Voice input | Local SenseVoice model; `Ctrl+Alt+V` to start/stop; no system speech service |
| Island voice | The top island listens for the assistant name and wakes on it; voice barge-in, adaptive VAD, voiceprint gating, live wave-palette preview; stray clicks ignored while AI controls the desktop; recording and screenshots allowed by default |
| PC automation | Enumerate windows, read UI trees, find controls, click and type; screen-edge glow while active, `Esc` takes back control |
| Web search | DeepSeek Search / Fetch with page text extraction |
| Scheduled tasks | One-shot delayed or timed prompt runs, visible and cancellable in Settings |
| Skills & prompts | Call reusable skills with `/`; multiple Markdown system prompts with live preview; stable preferences are remembered and editable |
| Plugins | Drop-in `Plugins` folder: a folder or ZIP loads in about 4 seconds; plugins can add tools, skills, prompts, commands, panels, and main-window UI; 67 UI surfaces with declarative `contributions` can extend or replace settings pages, buttons, right tabs and team roles; panels support tabs, drag, resize, and minimize; Plugin Creator and a complete plugin API are built in |
| Agent Team | A single team in its own workspace: chat-style onboarding by the lead, parallel work, peer messages, per-agent context switching and role naming |
| Model providers | 10 built-in providers (Xiaomi MiMo, Volcano Ark, DeepSeek, SiliconFlow, Kimi, Zhipu GLM, MiniMax, Qwen, Baseten, OpenRouter) plus a custom OpenAI- or Anthropic-compatible endpoint |
| Computer Control | Only desktop control tools are available while the screen is controlled; file edits and commands wait until control is returned; `Esc` takes the mouse and keyboard back without ending the chat |
| Agent loop V4 | Five stages — understand / plan / build / review / deliver; query / explore / plan / build / review sub-agents, parallel `tasks`, `after` dependencies and in-batch `agent_message`; file changes require independent review and security checks |
| Model computer | A separate Windows workspace in the right panel, a disposable sandbox for batched pointer / keyboard / UI-tree actions, browser automation and waiting; live view and activity log; offline by default, erased on close, only exports kept |
| Desktop experience | Chat sidebar sorting and workspace grouping, settings search, narrow-window top bar, automatic game guard |
| Full history | Every message is paged in with a progress indicator; tool arguments, results, and reasoning are stored encrypted and can be expanded in history |
| Runtime permissions | Safe (read-only) / Supervised (commands and app launches need approval; file writes do not) / Full access (autonomous; you bear the risk) |
| Auto update | Reads `update.json` from a self-hosted service first, or checks GitHub Releases for a configured `owner/repo`; SHA-256 verified before install |

</details>

### Data and privacy

Default data folder: `%APPDATA%\Nexus`. The portable build uses `data\` next to `Nexus.exe`.

| File | Content and protection |
| --- | --- |
| `config.dat` | Settings, encrypted as a whole with AES-256-GCM. No plaintext `config.json` anymore |
| `secret.key` | 32-byte random master key, stored only as a Windows DPAPI ciphertext |
| `nexus.db` | Sessions, messages, tool runs, file index, audit log, schedules; sensitive fields are individually encrypted with AES-256-GCM |
| `files\` | Files generated for you (not encrypted) |
| `models\` | Local speech model, downloaded on first use |
| `logs\` | Runtime logs without API keys |
| `webview\` | WebView2 cache |

- Legacy plaintext `config.json` and history are migrated to the encrypted format automatically on first launch.
- The master key is protected by Windows DPAPI and is bound to the current Windows account and PC. If you copy the data folder to another PC or another Windows account, the old data cannot be decrypted: Nexus moves `config.dat`, `nexus.db`, etc. into `backup-<timestamp>` and starts fresh.
- Encryption protects data files from being copied and read directly. It cannot defend against malware already running under your account.
- Chat history stays on this PC. When calling the model, messages are sent to the model service you configure (DeepSeek by default).

### Install, upgrade and uninstall

Official releases ship the installer only, `Nexus-Setup-<version>.exe`: pick an install location if you like (default `%LOCALAPPDATA%\Programs\Nexus`), no administrator rights required.

- To upgrade, run the new installer over the old installation. Settings and history are preserved.
- Fill in an update service URL or a GitHub `owner/repo` under Settings → About and updates; Nexus verifies SHA-256 before installing.
- Uninstall from Settings → Apps or `uninstall.exe` in the install folder. The uninstaller asks whether to delete `%APPDATA%\Nexus`.

The app uses a split layout: `Nexus.exe` is only the entry point, dependencies live in `_internal\`, and application bytecode lives in `lib\app\`. Do not move `Nexus.exe` by itself. `lib\app\` contains compiled `.pyc` files only.

### FAQ

**Nothing appears after launch?**  
Nexus shows the floating orb by default. Look at the bottom-right corner of the screen, or press `Ctrl+Alt+Space`.

**WebView2 is missing?**  
Windows 10/11 usually includes it. On trimmed systems, install the Microsoft Edge WebView2 Runtime.

**SmartScreen warns about an unknown publisher?**  
The installer is not code-signed yet. Choose "More info → Run anyway".

**The orb disappeared?**  
Right-click the tray icon and choose to show the orb again.

**Can I copy only Nexus.exe?**  
No. Both `_internal\` and `lib\app\` are required.

### Build from source

Requirements: Windows 10/11, Python 3.11, Microsoft Edge WebView2 Runtime.

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

# Development (with console)
python app\main.py

# Self-test (encrypted storage, tools, Office/PDF, update manifest)
python app\main.py --selftest
```

To build the installer you also need `pyinstaller`, `markdown`, and NSIS (`makensis`):

```powershell
pip install pyinstaller markdown
python build\build_release.py
```

Artifacts are written to `release\`: `Nexus-Setup-<version>.exe`, `Nexus-Portable-<version>.zip`, and `SHA256SUMS.txt`. The portable package is for local testing only and is not an official release.

### Project layout

```text
app\main.py            entry point and --selftest
app\ui.py              pywebview bridge, windows, IPC
app\core\              kernel: agent, config, store, safety, tools, office, skills, updater
app\web\               UI (HTML/CSS/JS), icons, fonts, xterm.js
build\                 build scripts, PyInstaller spec, NSIS installer script
site\                  official website (static, with an in-browser demo)
docs\                  planning, design, progress, changelog, API docs
```

### Roadmap

- **Next**: page-level browser control, command allowlist and audit review, customizable shortcuts, code signing.

### Contributing

- Open an issue with the version, reproduction steps, and relevant logs; remove API keys and personal data first.
- To add a reusable skill or system prompt, create it in the app or check the [API reference](docs/06-api-reference.md).
- Run `python app\main.py --selftest` before submitting changes; all checks must pass.
- If Nexus solves a problem for you, a star helps others find it.

### License

Source code is released under the [MITNC-1.0 (MIT + NO CLAUDE) License](LICENSE), Copyright (c) 2026 donghai.

MITNC-1.0 keeps all MIT freedoms (use, copy, modify, merge, publish, distribute, sublicense, and sell), while explicitly excluding Anthropic, PBC, its affiliates, anyone acting on its behalf, and crawlers, training/evaluation pipelines, products and internal research models owned or operated by them, and reserving text and data mining rights. It is a source-available license, not an OSI-approved open-source license; the SPDX identifier is `LicenseRef-MITNC-1.0`.

Bundled third-party components keep their own licenses; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). `pystray` is LGPL-3.0, shipped unmodified and replaceable by rebuilding.
