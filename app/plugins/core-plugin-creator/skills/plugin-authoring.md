# 插件创作手册（Nexus 插件 API v1）

目标：**一次对话里把插件写出来、装上、热加载、自检并交付**，不重启 Nexus。
本文件是工作流；字段、载荷、桥接 API 的权威定义用 `plugin_api` 逐节取，不要凭记忆猜。

## 0. 开工前先看现状（三步，别跳）

1. `plugin_list`：已装插件、状态、贡献数量。已有同类能力优先复用或改进，不重复造。
2. `plugin_detail(id)`：看清单原文、工具、技能、命令、面板、界面、钩子、声明式贡献与忽略原因。想参考写法就看内置插件。
3. `plugin_api(section)`：按需取接口定义：
   - `manifest`：plugin.json 全字段与命名规则
   - `tools`：工具 schema、语义、返回约定
   - `hooks`：8 个事件的载荷与返回值
   - `panels`：面板字段与 `window.NexusPlugin`
   - `ui`：主界面注入与 `NexusUI`
   - `surfaces`：声明式扩展（表面挂载 / 设置页 / 输入框按钮 / 灵动岛 / 右侧标签 / 团队预设 / 工具组）
   - `commands` / `storage` / `limits` / `security`
   - `overview`：索引与最小流程

### 要改界面或扩展点：先 `plugin_surface`

用户说“在团队工作区加个东西”“给设置加一页”“输入框加个按钮”“灵动岛加个快捷动作”时，先说清要改的位置：

1. `plugin_surface("关键词")`：例如 `plugin_surface(query="团队")`、`plugin_surface(query="设置页")`、`plugin_surface(query="输入框按钮")`。返回表面 id、可用操作（append / prepend / replace / hide）、贡献示例与当前占用。
2. `plugin_surface(id="view.team")`：看单个表面的详情。
3. `plugin_api("surfaces")`：确认 contributions 字段与限制。
4. 写 `contributions`，`permissions` 记得含 `surfaces`（团队预设要 `team`，工具组要 `tools`）；要 `replace` 或 `hide` 内置表面必须显式写 `"override": true`。
5. `plugin_create` 后看 `plugin_detail(id)` 的 `declared_error` 是否为空；再到对应界面确认生效。

表面覆盖：侧栏、顶栏、四个主视图、Agent Team 工作区（侧栏/名单/访谈/队长/输入框）、规划工作区、电脑控制工作区（灵动岛/设置/历史/输入框）、右侧面板、设置导航与每个设置页、对话内联提问、工具组与团队角色预设。所有内置功能都走同一套表面，插件与内置功能平等可改；停用 / 重载 / 卸载自动回滚。

## 1. 先判断要不要插件

- 只做一次的事：直接用现有工具（`fs_*`、`shell_*`、`office_*`、`app_*`、`ui_*`）。
- 需要**反复使用的新能力**：新工具、`/` 命令、专属面板、界面增强、事件钩子 → 做插件。
- 已有插件能覆盖 80%：用 `plugin_create(overwrite=true)` 改它，而不是新建一个近似插件。

## 2. 设计四件事（缺哪件就问，最多问一次）

1. **触发方式**：模型自动调用（工具）、`/` 命令、技能、面板按钮、自动钩子。
2. **输入输出**：工具参数（JSON Schema）、返回给模型的结构；面板展示什么。
3. **副作用与权限**：读写文件、联网、改界面、发通知；是否需要确认。
4. **失败处理**：返回 `{"ok": false, "error": "...", "hint": "..."}`，不把堆栈丢给用户。

插件 id 约定：`com.<作者>.<功能>`，全小写，2–64 位，可含 `. _ -`，必须以小写字母开头。

## 3. 五步落地

### 第 1 步：写 plugin.json

最小清单：

```json
{
  "api": 1,
  "id": "com.you.notes",
  "name": "随手记",
  "version": "0.1.0",
  "description": "本地笔记：新增、搜索、在面板里查看",
  "author": "you",
  "entry": "main.py",
  "activation": "on-demand",
  "permissions": ["tools", "panels"],
  "tools": [
    {
      "name": "note_add",
      "description": "新增一条本地笔记，返回保存路径",
      "parameters": {
        "type": "object",
        "properties": {"text": {"type": "string", "description": "笔记内容"}},
        "required": ["text"]
      },
      "read_only": false
    }
  ],
  "panels": [
    {"id": "main", "title": "随手记", "path": "panel.html",
     "width": 720, "height": 560, "toolbar": true, "icon": "✎"}
  ]
}
```

要点：

- 手写时建议写全；`api` 缺省 `1`，`id` 缺省用文件夹名生成，`name` 缺省用文件夹名，`version` 缺省 `0.0.0`，`entry` 缺省 `main.py`。`entry` 指向的文件必须存在。
- `activation`：`on-demand`（默认）| `startup`；**声明 hooks 时会被强制改成 startup**。
- `permissions` 是声明与展示，写全（`tools/skills/prompts/commands/panels/hooks/ui`）便于排查。
- 工具名 `^[a-z][a-z0-9_]{1,48}$`；命令名 `^[a-z][a-z0-9_-]{1,48}$`；面板 id `^[a-z][a-z0-9_-]{0,48}$`。
- 工具参数是 JSON Schema；不写 `manifest.tools` 会被自动推导成**无参数** schema，模型就填不了参数。
- `requires`：`{"nexus": ">=0.3.0", "plugins": [], "services": []}`，不确定就省略。

### 第 2 步：写 main.py

函数名前缀就是入口约定：

```python
import json
import time
from pathlib import Path

def _notes_file(ctx):
    return Path(ctx.data_dir) / "notes.json"

def _load(ctx):
    path = _notes_file(ctx)
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return data if isinstance(data, list) else []

def _save(ctx, items):
    _notes_file(ctx).write_text(
        json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")

def tool_note_add(args, ctx):
    text = " ".join(str(args.get("text") or "").split())
    if not text:
        return {"ok": False, "error": "缺少 text", "hint": "传入要保存的笔记内容"}
    items = _load(ctx)
    item = {"id": int(time.time() * 1000), "text": text[:2000],
            "at": time.strftime("%Y-%m-%d %H:%M:%S")}
    items.append(item)
    _save(ctx, items[-500:])
    ctx.log(f"note_add {item['id']}")
    return {"ok": True, "output": f"已保存第 {len(items)} 条笔记", "item": item}

def command_notes(args, ctx):
    items = _load(ctx)
    return {"ok": True, "output": f"共有 {len(items)} 条笔记"}
```

规则：

- 处理器签名 `(args, ctx)` 或 `(args)`；返回 dict 必须含 `ok`；返回非 dict 会被包成 `{"ok": true, "output": ...}`。
- 导入时不要做重活；需要动态注册再写 `setup(ctx)`。
- **只用 Python 标准库**；不要 `import app.*`（冻结版插件进程看不到），需要系统能力就 `ctx.core.call_tool(...)` 调已有工具。
- 不要 `print` 调试（窗口版 stdout 可能为空）；用 `ctx.log(...)`。
- 单个 `output` 建议 ≤1500 字：工具结果回传模型默认约 6000 字符，超长会被压缩。

### 第 3 步：面板（可选）

`panel.html` 是独立窗口，宿主会注入 `window.NexusPlugin` 并自动内联本地 CSS/JS
（下面假设清单里还有一个只读工具 `note_list`）：

```html
<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<style>body{font:13px "Microsoft YaHei UI",sans-serif;padding:16px;color:var(--nx-text,#111)}
li{padding:6px 0;border-bottom:1px solid var(--nx-border1,rgba(0,0,0,.06))}</style>
</head><body>
<h3>笔记</h3><ul id="list"></ul>
<script>
function esc(text) {
  return String(text || "").replace(/[&<>"]/g, function (c) {
    return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c];
  });
}
async function refresh() {
  var list = document.getElementById("list");
  var res = await window.NexusPlugin.callTool("note_list", {});
  if (!res || !res.ok) { list.innerHTML = "<li>读取失败</li>"; return; }
  var items = res.items || [];
  list.innerHTML = items.length
    ? items.map(function (n) { return "<li>" + esc(n.text) + "</li>"; }).join("")
    : "<li>还没有笔记</li>";
}
refresh();
</script>
</body></html>
```

要点：

- 面板只能调用**本插件自己的工具**；调其他插件或内置工具会被拒绝。
- 面板 token 12 小时有效，单次调用 30 秒超时；关闭面板后调用会失败。
- 不要用外部 CDN；主题色用 `--nx-*` 变量继承。
- 定时刷新先判断上次请求是否完成，避免堆积。

### 第 4 步：部署（plugin_create 或直接放入 Plugins）

两种方式效果相同，优先用 `plugin_create`，交付更可控：

```
plugin_create({
  id: "com.you.notes",
  name: "随手记",
  description: "本地笔记：新增、搜索、在面板里查看",
  files: {"main.py": "...", "panel.html": "..."},
  manifest: { ... },   // 与 plugin.json 等价的字段
  enable: true
})
```

- 工具会写 `plugin.json`、安装到 `<数据目录>\Plugins\<id>\` 并自动启用，**不重启**。
- 覆盖已有插件传 `overwrite: true`：旧插件先停用再替换，**保留 plugin_data**。
- 新工具从**下一轮对话**开始出现在可用工具列表；同一轮里先告诉用户已装好。
- 文件限制：≤30 个文件、单文件 ≤128KB、总计 ≤512KB。

手动部署同样支持“放入即用”：

- 把整套插件文件夹或 `.zip` 放进 `Plugins` 目录：
  - 便携版：`<Nexus.exe 同级>\Plugins\`
  - 安装版：`%APPDATA%\Nexus\Plugins\`
- 目录最多 3 层，找到 `plugin.json` 即识别；顶层 `.zip` 自动解压安装。
- 约 4 秒内自动发现并启用，不需要重启，也不需要点安装。
- 旧版 `plugins` 目录继续兼容，但新插件建议放 `Plugins`。
- 设置页「插件」显示当前插件文件夹路径与「自动加载放入插件文件夹的插件」开关。

### 第 5 步：自检（交付前必须做）

1. `plugin_detail(id)`：状态 `ready/running`，`error` 为空，工具/面板/钩子数量正确。
2. 真实调用一次新工具，确认 `ok: true` 且字段符合预期；只读工具可连续调用，写工具不要重复写。
3. 有面板：确认面板能打开、按钮能调 `callTool`、空状态不报错。
4. 有钩子：确认 `activation` 是 `startup`，且钩子不超时（1.5 秒）。
5. 出错看日志：`<数据目录>\logs\plugins\<插件id>.log`，修好后 `plugin_reload(id)`。
6. 手动放入的插件确认目录在 `Plugins` 根下 3 层以内；如果之前手动停用过，它不会自动重新启用。

## 4. 关键约定速查

| 项 | 约定 |
| --- | --- |
| 工具处理器 | `def tool_<name>(args, ctx)` |
| 命令处理器 | `def command_<name>(args, ctx)`，args 含 `{"text": "..."}` |
| 钩子处理器 | `def on_<event>(event, ctx)`，或 `HOOKS = {"assistant_done": fn}` |
| 动态注册 | `setup(ctx)` 里 `ctx.tool/command/on/skill/prompt/panel/ui` |
| 配置 | `ctx.core.config.get/set/all`（加密，用户可改） |
| 状态 | `ctx.core.storage.get/set/delete/keys`（加密，适合统计/游标） |
| 数据文件 | `ctx.data_dir`（可写）；`ctx.dir`（只读代码目录） |
| 通知 | `ctx.core.notify(title, message)` |
| 提问 | `ctx.core.ask(question, options)`，仅对话轮内可用 |
| 调其他工具 | `ctx.core.call_tool(name, args)`；不能调自己的工具，不能调需要确认的工具 |
| 路径校验 | `ctx.core.resolve_path(path, for_write)` 走沙箱规则 |
| 顶栏状态 | `ctx.core.set_control(True/False)`，或面板/界面里的 `activity(text)` |
| 事件推送 | `ctx.core.emit({"type": "plugin_toast"/"plugin_panel_event"/"notify", ...})` |
| 插件信息 | `ctx.core.plugin()` 返回自己的摘要 |

钩子（详见 `plugin_api("hooks")`）：

- `turn_start` / `turn_end`：一轮开始/结束，适合汇总与落库。
- `tool_start` / `tool_end`：工具执行前后，观察型。
- `tool_pre`：可 `{"deny": true, "reason": "..."}` 拒绝或 `{"args": {...}}` 改参。
- `tool_post`：可 `{"result": {...}}` 替换结果。
- `assistant_done`：`{session_id, text, tool_calls, usage, provider, model}`；工具调用轮 text 可能为空但仍触发，用量统计/计费插件用这个。
- 钩子单次 1.5 秒；连续失败 3 次本会话停用该插件钩子。

技能与提示词：

- `skills[{id, name, description, when_to_use, path}]`，正文 md ≤20000 字；加载名是 `<插件id>:<技能id>`。
- `prompts[{name, path|body}]`：注入系统提示 `## Plugin rules: <name>`；所有插件合计 8000 字上限，写短规则，不写长教程。

## 5. 常见错误对照

| 现象 | 原因 | 修法 |
| --- | --- | --- |
| 创建后没有新工具 | 清单没写 `tools`，或函数名不是 `tool_<name>` | 补 `manifest.tools`，函数名对齐 |
| 模型调工具时参数为空 | manifest 里 schema 是空对象 | 写完整 JSON Schema |
| 调用报“插件没有实现工具” | 清单与函数名不一致 | 用 `plugin_detail` 对照 |
| 钩子不触发 | 清单没声明 `hooks`，或未启用 | 声明事件名；确认 startup |
| 面板按钮无反应 | 调用了别家工具，或面板已过期 | 只调本插件工具；重新打开 |
| 改代码不生效 | 进程还在跑旧模块 | `plugin_reload(id)`，约 4 秒也会自动重载 |
| 放进 Plugins 后没出现 | 目录层级过深、清单无效，或之前手动停用过 | 放在 3 层以内；用 `plugin_detail` 或日志排查；设置里重新启用 |
| 界面注入无效 | 第三方插件未开“允许插件修改界面” | 设置里开启，或改用面板 |
| contributions 没生效 | surface 写错 / 缺权限 / replace 没写 override | `plugin_detail` 看 declared_error，用 `plugin_surface` 核对 id 与操作 |
| 不知道把内容挂在哪 | 没先检索表面 | 先 `plugin_surface(query="中文描述")`，别手写全局选择器 |
| 输出被截断 | 单次结果超 6000 字符 | 精简 `output`，列表支持 limit |
| 重启后状态丢失 | 用了进程内变量 | 写 `ctx.core.storage` 或 `data_dir` |
| 导入 app.* 报错 | 冻结版插件进程没有 app 包 | 只用标准库；需要能力走 `call_tool` |

## 6. 交付说明

告诉用户：插件名与 id、安装位置（`Plugins\<id>`）、新增了哪些工具/命令/面板/钩子、如何触发、数据存在哪、如何停用或删除、失败了看哪个日志。不要只说“已完成”。

## 7. 安全底线

- 第三方插件与当前 Windows 用户同权限，**不是沙箱**；不写删除用户数据、修改系统设置这类危险逻辑。
- 不读取、不硬编码 API Key、令牌、密码；不把密钥写进插件文件。
- 需要联网用标准库并设置超时；不要静默失败。
- 界面增强要可回滚：提供关闭方式或依赖设置总开关。
