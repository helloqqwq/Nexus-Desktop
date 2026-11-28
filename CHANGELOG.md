# 更新日志 · Changelog

Nexus Desktop 的版本更新记录。这里只列新增与改进的功能，不记录内部修复细节。

Release notes for Nexus Desktop. This file lists new features and improvements only.

---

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
