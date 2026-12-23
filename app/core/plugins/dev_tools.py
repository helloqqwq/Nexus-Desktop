"""插件开发工具：列出/检查插件、暴露插件 API、通过对话创建插件。"""
from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path

from ..tools.registry import Registry, Tool
from . import surfaces as surface_catalog

MAX_FILES = 30
MAX_FILE_BYTES = 128 * 1024

# 给模型的权威接口速查。每节控制在单次工具结果上限以内，按 section 取用。
API_SECTIONS: dict[str, str] = {
    "overview": """Nexus 插件 API v1 速查（按 section 取详情）
section: overview | manifest | tools | hooks | panels | ui | surfaces | commands | storage | limits | security

基本结构
- 插件目录：<数据目录>/Plugins/<任意文件夹>/；便携版为 <Nexus.exe 同级>/Plugins/<任意文件夹>/。
- plugin.json 可省略 id/api/name/version：id 缺省用文件夹名生成，name 缺省用文件夹名，api 缺省 1，version 缺省 0.0.0；入口默认 main.py。
- 直接放入 Plugins 的文件夹或 .zip 会在约 4 秒内自动发现、启用并热加载；旧 plugins 目录仍兼容。
- 运行方式：第三方插件在独立子进程；入口模块被导入一次，setup(ctx) 可选。
- 注册方式：模块级函数前缀 tool_/command_/on_，或 setup(ctx) 里调 ctx.tool/command/on/skill/prompt/panel/ui。
- 处理器签名：(args, ctx) 或 (args)；返回值必须是 dict，且含 ok。
- 热加载：plugin_create 后下一轮对话可用；改文件约 4 秒自动重载，或 plugin_reload。

先看现状
- plugin_list：已安装插件、状态、贡献数量。
- plugin_detail(id)：清单原文、工具、技能、命令、面板、界面、钩子、声明式贡献与忽略原因。
- plugin_surface(query)：按关键词检索可扩展的表面（界面区域 / 设置页 / 输入框动作 / 团队预设 / 工具组），返回表面 id、可用操作、示例与当前占用。
- plugin_api(section)：本节及以下接口定义。

要做界面改造，先走表面流程
1. plugin_api("surfaces") 看清 contributions 协议。
2. plugin_surface("你想改的中文描述或模块名") 找到表面 id；不知道叫什么就搜关键词（团队、设置、输入框、灵动岛、右侧面板…）。
3. 在 plugin.json 写 contributions（surface 挂载 / settings 设置页 / composerActions / islandActions / rightTabs / teamPresets / toolGroups），permissions 记得含 "surfaces"（团队预设要 "team"，工具组要 "tools"）。
4. 要替换或隐藏内置表面，条目里显式写 "override": true。
5. plugin_create 后 plugin_detail 检查 declared_error 是否为空，再打开对应界面确认生效。

最小可用流程
1. plugin_api("manifest") 确认字段。
2. 写 main.py + plugin.json（或让 plugin_create 生成清单）。
3. plugin_create(id, name, files, manifest, enable=true)。
4. plugin_detail(id) + 调用一次新工具验证。
5. 有面板就打开面板，确认按钮能调 callTool。""",

    "manifest": """plugin.json 字段（api=1）
必填：无；plugin_create 会补 id/name/version，入口默认 main.py。手写时建议写全。
- id：^[a-z][a-z0-9_.-]{1,63}$，小写字母开头，2-64 位；缺省用文件夹名生成（My Cool Mod → my-cool-mod）。
- name ≤60（缺省用文件夹名）；version ≤32（建议 0.1.0，缺省 0.0.0）；description ≤800；author ≤80；homepage ≤300。
- api：缺省 1。
- entry：插件内相对路径，默认 main.py；文件必须存在。
- activation："on-demand"（默认）| "startup"；声明 hooks 时强制 startup。
- permissions：tools/skills/prompts/commands/panels/hooks/ui/surfaces/team 的子集；第三方插件写 contributions 必须声明 surfaces（团队预设声明 team，工具组声明 tools），否则该组贡献会被忽略。
- requires：{"nexus": ">=0.5.0", "plugins": ["其他id"] 或 {"其他id": ">=1.0.0"} 或 [{"id": "其他id", "version": ">=1.0.0"}]，支持版本约束；"services": ["scheduler"]}。启用插件时会自动启用未启用的前置依赖，缺少依赖或版本不符会进入失败状态并在插件树中显示；被依赖的插件停用/卸载前会要求确认并级联停用依赖它的插件。
- hooks：["assistant_done"] 等事件名数组（见 hooks 节）。
- protected：仅内置插件使用。

贡献字段
- tools：[{name, description, parameters, needs_confirm, read_only, control, interactive, timeout, activity}]
- skills：[{id, name, description, when_to_use, path}]，path 指向 md。
- prompts：[{name, path}] 或 [{name, body}]，正文 ≤20000 字。
- commands：[{name, description, parameters}]
- panels：[{id, title, path, width, height, toolbar, icon}]
- ui：[{id, label, css, js}] 或 [{id, label, css_body, js_body}]
- contributions：声明式扩展（详见 plugin_api("surfaces")）
  - surfaces：[{surface, id, action(append|prepend|replace|hide), title, html|html_file, css|css_file, js|js_file, override}]
  - settings：[{id, title, group, icon, html, css, js}]（追加设置页，自动进设置导航）
  - composerActions：[{id, surface(composer|team.composer), label, title, action(insert|tool|event), text, tool, args}]
  - islandActions：[{id, label, title, action(insert|tool|event), text, tool, args}]
  - rightTabs：[{id, title, icon, html, css, js}]（右侧面板标签页）
  - teamPresets：[{id, name, description, kind, role, task, system, skills, model}]（组队时交给队长的角色预设）
  - toolGroups：[{surface:"team.tools", tools:["工具名"]}]（把插件工具追加进所有团队 Agent 的基础工具集）
  - replace / hide 内置表面必须显式写 override=true；停用/重载/卸载自动回滚。

命名规则
- 工具：^[a-z][a-z0-9_]{1,48}$
- 命令：^[a-z][a-z0-9_-]{1,48}$
- 面板/界面 id：^[a-z][a-z0-9_-]{0,48}$
- 技能 id：小写字母数字 _ -，加载后对外是 <插件id>:<技能id>。

示例
{"api":1,"id":"com.you.notes","name":"随手记","version":"0.1.0",
 "entry":"main.py","activation":"on-demand","permissions":["tools"],
 "tools":[{"name":"note_add","description":"新增一条笔记",
   "parameters":{"type":"object","properties":{"text":{"type":"string"}},"required":["text"]}}]}""",

    "tools": """工具定义与语义
参数 parameters 是 JSON Schema（type=object + properties + required），模型据此填参。
- description：写清“什么时候调用、返回什么”，不要写实现细节。
- read_only=true：安全模式下仍可见，且不触发确认；只读查询才标。
- needs_confirm=true：调用前弹用户确认；适合会改系统/删数据的操作。
- control=true：调用期间进入桌面控制态（光晕/接管），UI 自动化类工具用。
- interactive=true：可能向用户提问或发通知。
- timeout：0-600 秒；0 表示用默认（工具调用约 120 秒）。慢操作显式设置。
- activity：≤40 字，顶栏“当前操作”文案。

返回值约定
- 成功：{"ok": true, "output": "给模型看的一句话", ...结构化字段}
- 失败：{"ok": false, "error": "人能看懂的原因", "hint": "怎么修"}
- 返回非 dict 会被包装成 {"ok": true, "output": str(...)}；抛异常会被捕获成 ok=false。
- output 建议 ≤1500 字：工具结果回传模型有总长上限（约 6000 字符），超长会被压缩。
- 列表类结果给 count/total，并支持 limit，避免一次返回过多。

限制
- 工具名全局唯一；与本插件同名函数才能被调用。
- 插件工具不能调用“需要确认”的其他工具；也不能在自己的工具里再调用自己。
- 安全模式下非只读工具不可见，模型看不到也调不到。""",

    "hooks": """钩子事件（manifest.hooks 声明，activation 自动 startup）
- turn_start：{session_id, text, mode, skill}，一轮开始。
- turn_end：{session_id}，一轮结束（含异常/取消）。适合收尾汇总、落库。
- tool_start：{name, args, session_id, origin}，工具即将执行。
- tool_pre：{name, args, session_id, origin}；可返回 {"deny":true,"reason":"..."} 拒绝，
  或 {"args":{...}} 改写参数。
- tool_post：{name, args, result, session_id}；可返回 {"result":{...}} 替换结果。
- tool_end：{name, args, ok, summary, ms, session_id}。
- assistant_done：{session_id, text, tool_calls, usage, provider, model}。
  usage={input, output, cache_read, cache_write, total}，来自供应商真实回传；
  工具调用轮可能 text 为空但仍触发，适合用量统计/计费。
- error：已声明，当前版本尚未触发，不要依赖。

规则
- 每次钩子超时 1.5 秒；连续失败 3 次，本会话停用该插件钩子。
- 钩子异常只写插件日志，不影响对话；但不要做慢操作。
- 只有 tool_pre/tool_post 能改变主流程；其余是观察型。
- 钩子里可以用 ctx.core.ask 提问（仅对话轮内），但不要滥用。
- 需要本地状态就写 ctx.core.storage，不要依赖进程内变量（空闲会退出）。""",

    "panels": """面板（manifest.panels）
字段：{id, title ≤60, path（.html/.htm）, width 360-1600（默认860）, height 320-1200（默认640）,
toolbar bool, icon ≤8 字}。
- 面板是独立窗口，加载插件内 HTML；引用的本地 CSS/JS 会被自动内联，<base> 自动注入。
- 不能用外部 CDN（离线环境）；字体/图标用内联 SVG 或系统字体。
- 可用 CSS 变量继承主题：--nx-bg/--nx-layer1/--nx-layer2/--nx-border1/--nx-border2/
  --nx-text/--nx-text2/--nx-text3/--nx-accent/--nx-accent-soft/--nx-font。
- 面板 token 12 小时有效；单次调用 30 秒超时；面板关闭后调用会失败，需重新打开。

window.NexusPlugin（宿主注入）
- pluginId, panelId, call(action, payload)
- config.get(key, default) / config.set(key, value)
- storage.get(key, default) / storage.set(key, value) / storage.delete(key)
- callTool(name, args)：只能调用本插件自己的工具
- activity(text)：更新顶栏当前操作
- notify(title, message)：桌面通知

最小用法
const res = await window.NexusPlugin.callTool("note_list", {});
if (res && res.ok) render(res.items);

注意
- 不要在面板里直接读写文件；需要文件就注册工具，用 callTool 调。
- 面板里 setInterval 刷新时，先判断上次请求是否完成，避免堆积。""",

    "ui": """主界面注入（manifest.ui，permissions 需含 ui）
字段：[{id, label ≤60, css|css_body, js|js_body}]；单文件 ≤512KB，合计 ≤1MB。
- CSS 直接注入主窗口 <head>；JS 在隔离作用域执行（new Function('NexusUI', ...)）。
- 停用/重载/卸载时自动撤销样式并执行 onCleanup。
- 第三方插件还需设置里开启“允许插件修改界面”（plugins.allow_ui）。

NexusUI 提供
- pluginId, pluginName, id, label
- onCleanup(fn)：插件卸载/重载时回调
- addStyle(css)：追加样式，返回移除函数
- listen(target, type, handler, opts)：自动解绑
- interval(fn, ms) / timeout(fn, ms)：自动清理
- callPlugin(action, payload)：走插件桥
- config.get/set、storage.get/set/delete/keys
- callTool(name, args)：只能调用本插件自己的工具
- activity(text)、toast(msg)

建议
- 选择器统一加插件前缀，例如 [data-nx-notes]，避免影响主界面。
- 只做轻量增强（角标、颜色、快捷按钮），不要重排主布局。
- 必须提供关闭入口或依赖设置总开关，保证可回滚。
- 想往某个具体界面区域挂内容，优先用 contributions.surfaces + plugin_surface 查询，而不是手写全局选择器。""",

    "surfaces": """声明式扩展（surface）：把插件内容挂到 Nexus 的任意可改区域
先用 plugin_surface(query) 查表面，再用 plugin_detail(id) 看现状，最后写 contributions。
每个表面有稳定 id（如 view.team、composer.actions、settings.page.plugins、computer.island、right.tabs）。

操作 action
- append / prepend：在表面内追加一个块（推荐）。
- replace：替换内置表面内容（必须写 "override": true）。
- hide：隐藏内置表面（必须写 "override": true）。
- 第三方插件必须在 permissions 含 "surfaces"；还受设置里 plugins.enabled 与 plugins.allow_ui 控制。
- 停用 / 重载 / 卸载 / 覆盖升级时自动回滚所有挂载。

contributions 字段（可多组同时用，单项 ≤40 条，资源合计 ≤1MB）
- surfaces：[{surface, id, action, title, html 或 html_file, css 或 css_file, js 或 js_file, override}]
  - html ≤120KB；css ≤120KB；js ≤200KB。
  - css 会自动限定在该块内；含 @media / @keyframes 等 @ 规则时按原样注入，请自行给选择器加插件前缀。
  - js 在隔离作用域执行：参数 (root, NexusUI)，root 是本次挂载的容器；NexusUI 与 ui 注入相同（onCleanup/addStyle/listen/interval/timeout/callPlugin/config/storage/callTool/activity/toast/pluginId…）。
  - 例：{"surface":"composer.actions","id":"my-btn","action":"append","html":"<button type=\\"button\\">一键整理</button>","js":"root.querySelector('button').onclick=function(){NexusUI.toast('ok')};"}
- settings：[{id, title, group, icon, html, css, js}]：自动加入设置导航（settings.nav）与设置内容区（settings.body），点击显示页面；group 缺省 groupPlugins。
- composerActions：[{id, surface:"composer"|"team.composer", label ≤8 字, title, icon, action, text, tool, args}]
  - action=insert：把 text 写入对应输入框；action=tool：调用本插件工具（通过 callTool，结果显示 toast）；action=event：派发 window 事件 nexus:composer-action:<id>。
- islandActions：[{id, label, title, action, text, tool, args}]：显示在电脑控制工作区灵动岛下方；insert 把 text 填入电脑控制输入框。
- rightTabs：[{id, title, icon, html, css, js}]：在右侧面板新增标签页，点击即可查看 html；js 同样拿到 (root, NexusUI)。
- teamPresets：[{id, name, description, kind, role, task, system, skills, model}]：组队访谈自动组建团队时，作为可用角色预设写进队长提示词。
- toolGroups：[{surface:"team.tools", tools:["工具名"]}]：把已声明的工具追加到所有团队角色的基础工具集（需 permissions 含 tools）。

权限与冲突
- 所有内置功能（设置分组、Agent Team、电脑控制、规划工作区、输入框、右侧面板、灵动岛等）都走同一套表面，插件与内置功能平等可改。
- 多个插件改同一表面时：内置插件先、第三方按 id 排序依次应用；append 全部保留，replace 后者覆盖前者，hide 优先生效；plugin_surface 会列出当前占用。
- 未知 surface、非法 action、缺 override、缺权限都会跳过并记录在 plugin_detail 的 declared_error 里，不影响其他能力。

示例（最小可用）
{"api":1,"id":"com.you.ui","permissions":["tools","surfaces"],
 "contributions":{"surfaces":[{"surface":"view.team","id":"banner","action":"append",
   "html":"<div class=\\"nx-banner\\">我的团队横幅</div>",
   "css":".nx-banner{padding:8px 12px;font-size:12px;color:var(--text-2);}"}]}}""",

    "commands": """斜杠命令（manifest.commands）
字段：{name（^[a-z][a-z0-9_-]{1,48}$）, description ≤600, parameters}。
代码：def command_<name>(args, ctx) -> dict，args 来自前端 {"text": "..."}。
返回值：
- {"ok": true, "output": "..."}：作为一条助手消息显示（不经过模型）。
- {"ok": true, "prompt": "..."}：填入输入框，用户可继续编辑再发送。
- {"ok": false, "error": "..."}：Toast 报错。
用途：快速开关、打开文件、生成本地摘要、把模板填进输入框。
不要用命令做重活；需要模型参与就返回 prompt。""",

    "storage": """数据与生命周期
- ctx.dir：插件目录（只读取代码/资源）。
- ctx.data_dir：插件数据目录，可写；用于缓存、导出、本地数据库。
- ctx.core.config：插件配置（加密保存，适合用户可改的选项）。
- ctx.core.storage：插件键值存储（加密保存，适合状态/统计/游标）。
- 覆盖升级（plugin_create overwrite 或 install 替换）保留 plugin_data；设置页卸载默认删除插件数据。
- activation：on-demand 首次调用才拉起进程；startup 每轮对话前就绪（钩子必须）。
- 第三方 worker 空闲 180 秒退出；下次调用自动拉起。进程内变量会丢，持久状态写 storage。
- 热加载：文件指纹变化约 4 秒自动 reload（调用中顺延）；reload 会清理 __pycache__。
- 新注册的工具从下一轮请求开始出现在模型工具列表；同一轮内不要再调它。

建议
- storage 只存小 JSON：大文件写 data_dir，键值里只存路径。
- 统计类数据要裁剪（按天/按会话保留上限），避免无限增长。
- 配置键加前缀，例如 note_theme、note_limit。""",

    "limits": """硬限制（超出会失败）
- plugin.json ≤64KB。
- plugin_create：≤30 个文件；单文件 ≤128KB；总计 ≤512KB。
- 安装 zip：≤50MB、≤2000 个文件；压缩包内只能有一个 plugin.json。
- 面板/界面资源：单文件 ≤512KB，界面合计 ≤1MB。
- 技能正文 ≤20000 字；提示词正文 ≤20000 字；工具描述 ≤4000 字；命令描述 ≤600 字。
- 工具结果回传模型约 6000 字符，超出会被字段压缩；单次工具调用默认 120 秒超时。
- 钩子单次 1.5 秒；连续失败 3 次停用。
- 插件进程只保证标准库可用；不要 import app.*，也不要假设 PyPI 包可用。""",

    "security": """安全边界
- 第三方插件与当前 Windows 用户同权限，不是安全沙箱；放入 Plugins 或安装后自动加载，用户可在设置里停用；只使用信任来源。
- 不向插件进程注入 API Key；插件也不应读取用户凭据。
- 插件不能调用 needs_confirm 的工具，不能绕过用户确认执行系统修改。
- 面板与界面注入只能调用本插件自己的工具，不能窥探其他插件。
- 插件钩子失败不会中断对话；但不要写死循环、阻塞 IO 或长 sleep。
- 发布/分享插件前，检查是否硬编码了密钥、令牌、个人路径。
- 需要联网时用标准库 urllib，并设置超时与错误处理；不要静默失败。""",
}


def _surface_line(item: dict) -> str:
    actions = "/".join(item.get("actions") or [])
    occupied = item.get("occupied_by") or []
    if occupied:
        occ = "、".join(
            f'{row.get("plugin_name") or row.get("plugin_id")}:{row.get("id")}'
            f'({row.get("action")})' for row in occupied[:4]
        )
        if len(occupied) > 4:
            occ += f" 等 {len(occupied)} 项"
    else:
        occ = "无"
    flag = " [动态]" if item.get("dynamic") else ""
    return (f'- {item.get("id")} | {item.get("title")}{flag} | {item.get("kind")} | '
            f'操作: {actions} | 锚点: {item.get("anchor") or "-"} | 占用: {occ}')


def _surface_text(item: dict, occupied: list[dict]) -> str:
    actions = "/".join(item.get("actions") or [])
    lines = [
        f'表面：{item.get("id")} | {item.get("title")}（{item.get("kind")}）',
        f'说明：{item.get("description") or ""}',
        f'可用操作：{actions}',
        f'DOM 锚点：{item.get("anchor") or "-"}' + ("（运行时动态生成）" if item.get("dynamic") else ""),
    ]
    if item.get("note"):
        lines.append(f'提示：{item["note"]}')
    if occupied:
        lines.append("当前占用：" + "；".join(
            f'{row.get("plugin_name") or row.get("plugin_id")} → {row.get("id")}'
            f'（{row.get("action")}）' for row in occupied))
    else:
        lines.append("当前占用：无")
    lines.append("贡献示例：" + (item.get("example") or ""))
    lines.append('完整写法见 plugin_api("surfaces")；replace / hide 需要 override=true。')
    return "\n".join(lines)


def _safe_rel(name: str) -> str:
    text = str(name or "").replace("\\", "/").strip().lstrip("/")
    if not text or ".." in text.split("/"):
        raise ValueError(f"文件路径不合法：{name}")
    return text


def register(reg: Registry, manager) -> None:
    def plugin_list(args: dict) -> dict:
        items = manager.summary()
        lines = []
        for item in items:
            counts = item.get("contributions") or {}
            surface_note = f" / 表面 {counts.get('surfaces', 0)}" if counts.get("surfaces") else ""
            lines.append(
                f"{item['id']} | {item['name']} {item['version']} | "
                f"{item['source']} | {item['state']} | "
                f"工具 {counts.get('tools', 0)} / 技能 {counts.get('skills', 0)}{surface_note}"
            )
        return {"ok": True, "items": items,
                "output": "\n".join(lines) or "还没有安装插件",
                "sections": list(API_SECTIONS)}

    def plugin_detail(args: dict) -> dict:
        pid = str(args.get("id") or "").strip().lower()
        if not pid:
            return {"ok": False, "error": "缺少插件 id"}
        result = manager.detail(pid)
        if not result.get("ok"):
            return result
        plugin = result.get("plugin") or {}
        lines = [
            f"{plugin.get('id')} | {plugin.get('name')} {plugin.get('version')}",
            f"状态：{plugin.get('state')} | 来源：{plugin.get('source')} | "
            f"热加载：{plugin.get('activation')} | 运行：{plugin.get('runtime')}",
            f"路径：{plugin.get('path')}",
            f"数据：{plugin.get('data_dir')}",
        ]
        if plugin.get("error"):
            lines.append(f"错误：{plugin['error']}")
        tools = [item.get("name") for item in result.get("tools") or []]
        if tools:
            lines.append("工具：" + "、".join(tools))
        skills = [item.get("id") for item in result.get("skills") or []]
        if skills:
            lines.append("技能：" + "、".join(skills))
        commands = [item.get("name") for item in result.get("commands") or []]
        if commands:
            lines.append("命令：" + "、".join(commands))
        panels = [item.get("id") for item in result.get("panels") or []]
        if panels:
            lines.append("面板：" + "、".join(panels))
        ui = [item.get("id") for item in result.get("ui") or []]
        if ui:
            lines.append("界面：" + "、".join(ui))
        hooks = result.get("hooks") or []
        if hooks:
            lines.append("钩子：" + "、".join(hooks))
        summary = result.get("contribution_summary") or {}
        surf_rows = summary.get("surfaces") or []
        if surf_rows:
            lines.append("表面挂载：" + "、".join(
                f"{row.get('surface')}[{row.get('action')}]" for row in surf_rows))
        page_rows = summary.get("settings") or []
        if page_rows:
            lines.append("设置页：" + "、".join(row.get("title") or row.get("id") for row in page_rows))
        actions = summary.get("composer_actions") or []
        if actions:
            lines.append("输入框动作：" + "、".join(
                f"{row.get('surface')}:{row.get('label')}" for row in actions))
        if summary.get("island_actions"):
            lines.append("灵动岛动作：" + "、".join(
                row.get("label") or row.get("id") for row in summary["island_actions"]))
        if summary.get("right_tabs"):
            lines.append("右侧标签：" + "、".join(
                row.get("title") or row.get("id") for row in summary["right_tabs"]))
        if summary.get("team_presets"):
            lines.append("团队预设：" + "、".join(
                row.get("name") or row.get("id") for row in summary["team_presets"]))
        groups = summary.get("tool_groups") or {}
        if groups:
            lines.append("工具组：" + "；".join(
                f"{key} → {'、'.join(val)}" for key, val in groups.items()))
        if summary.get("issues"):
            lines.append("被忽略的贡献：" + "；".join(summary["issues"]))
        return dict(result, output="\n".join(lines))

    def plugin_surface(args: dict) -> dict:
        """检索可扩展表面：按关键词/类型/操作查，或按 id 看详情与占用。"""
        usage = manager.surface_usage()
        sid = str(args.get("id") or "").strip()
        if sid:
            item = surface_catalog.describe(sid)
            if item is None:
                return {"ok": False, "error": f"未知表面：{sid}",
                        "hint": "先用 plugin_surface(query=\"关键词\") 搜索，或 section=kinds 看分类",
                        "output": f"没有这个表面：{sid}"}
            item["occupied_by"] = usage.get(sid, [])
            item["hint"] = ("replace/hide 需要条目里写 override=true；"
                            "第三方插件 permissions 需含 surfaces（团队预设 team / 工具组 tools）")
            return {"ok": True, "surface": item, "occupied_by": item["occupied_by"],
                    "example": item["example"], "output": _surface_text(item, item["occupied_by"])}
        query = str(args.get("query") or "").strip()
        kind = str(args.get("kind") or "").strip().lower()
        action = str(args.get("action") or "").strip().lower()
        if kind == "kinds":
            return {"ok": True, "kinds": list(surface_catalog.SURFACE_KINDS),
                    "output": "表面分类：" + "、".join(surface_catalog.SURFACE_KINDS)}
        rows = surface_catalog.search_surfaces(query, kind=kind, action=action,
                                               limit=int(args.get("limit") or 20))
        items = []
        for row in rows:
            item = surface_catalog.describe(row["id"]) or row
            item["occupied_by"] = usage.get(row["id"], [])
            items.append(item)
        if query and not items:
            tip = ("没有匹配的表面。换更短的关键词再查（例如：团队、设置、输入框、灵动岛、右侧、规划、"
                   "工具、侧栏、顶栏、历史），或 kind= 过滤：shell/view/region/composer/settings/team/plan/computer/panel/overlay/tool_group/backend")
            return {"ok": True, "items": [], "query": query, "output": tip, "hint": tip}
        head = (f'匹配 {len(items)} 个表面（query="{query}"'
                + (f'，kind={kind}' if kind else '') + "）。先 plugin_api(\"surfaces\") 看写法，"
                "再按示例写 contributions：" if query else
                f"全部 {len(items)} 个可扩展表面（先用 query 搜索更省事）：")
        lines = [head]
        for item in items:
            lines.append(_surface_line(item))
        if len(items) == 1:
            lines.append("示例：" + items[0].get("example", ""))
        return {"ok": True, "items": items, "query": query,
                "count": len(items), "output": "\n".join(lines),
                "sections": list(API_SECTIONS)}

    def plugin_api(args: dict) -> dict:
        section = str(args.get("section") or "overview").strip().lower()
        if section == "all":
            text = "\n\n".join(f"## {name}\n{body}" for name, body in API_SECTIONS.items())
            return {"ok": True, "section": "all", "output": text,
                    "sections": list(API_SECTIONS)}
        if section not in API_SECTIONS:
            return {"ok": False,
                    "error": f"未知 section：{section}",
                    "sections": list(API_SECTIONS),
                    "output": "可用 section：" + "、".join(API_SECTIONS)}
        text = API_SECTIONS[section]
        return {"ok": True, "section": section, "output": text,
                "sections": list(API_SECTIONS)}

    def plugin_create(args: dict) -> dict:
        pid = str(args.get("id") or "").strip().lower()
        if not re.match(r"^[a-z][a-z0-9_.-]{1,63}$", pid):
            return {"ok": False, "error": "id 需为小写字母开头的 2-64 位字符（可含 . _ -）"}
        name = str(args.get("name") or pid).strip()[:60] or pid
        description = str(args.get("description") or "").strip()[:800]
        overwrite = bool(args.get("overwrite"))
        files: dict[str, str] = {}
        raw_files = args.get("files") or {}
        if isinstance(raw_files, dict):
            for key, value in raw_files.items():
                files[_safe_rel(key)] = str(value)
        code = args.get("code")
        if code and "main.py" not in files:
            files["main.py"] = str(code)
        if not files:
            return {"ok": False, "error": "缺少 files（至少提供 main.py）"}

        manifest = args.get("manifest") if isinstance(args.get("manifest"), dict) else {}
        manifest = dict(manifest)
        manifest.setdefault("api", 1)
        manifest.setdefault("id", pid)
        manifest.setdefault("name", name)
        manifest.setdefault("version", str(args.get("version") or "0.1.0"))
        manifest.setdefault("description", description)
        manifest.setdefault("author", str(args.get("author") or "Nexus user"))
        manifest.setdefault("entry", "main.py")
        manifest.setdefault("activation", "on-demand")
        if manifest.get("id") != pid:
            return {"ok": False, "error": "manifest.id 与参数 id 不一致"}
        tools = manifest.get("tools")
        if not isinstance(tools, list) or not tools:
            # 允许从代码里的 def tool_xxx 推导一个最小 schema；参数请显式写在 manifest.tools。
            found = sorted(set(re.findall(r"def\s+tool_([a-z][a-z0-9_]+)\s*\(", files.get("main.py", ""))))
            if found:
                manifest["tools"] = [
                    {
                        "name": item,
                        "description": f"{name} 的工具 {item}",
                        "parameters": {"type": "object", "properties": {}},
                    }
                    for item in found
                ]
        permissions = set(manifest.get("permissions") or [])
        for key, permission in (("tools", "tools"), ("skills", "skills"),
                                ("prompts", "prompts"), ("commands", "commands"),
                                ("panels", "panels"), ("ui", "ui"), ("hooks", "hooks")):
            if manifest.get(key):
                permissions.add(permission)
        contrib = manifest.get("contributions")
        if isinstance(contrib, dict):
            if any(contrib.get(k) for k in ("surfaces", "settings", "composerActions",
                                            "islandActions", "rightTabs")):
                permissions.add("surfaces")
            if contrib.get("teamPresets"):
                permissions.add("team")
            if contrib.get("toolGroups"):
                permissions.add("tools")
        manifest["permissions"] = sorted(permissions)
        if "setup" in files.get("main.py", "") and not manifest.get("tools") \
                and not manifest.get("commands") and not manifest.get("hooks"):
            manifest["activation"] = "startup"

        existing = manager.summary()
        target = next((item for item in existing if item["id"] == pid), None)
        if target and target["source"] != "user":
            return {"ok": False, "error": "不能覆盖内置插件"}
        if target and not overwrite:
            return {"ok": False, "error": f"插件已存在：{pid}；覆盖请传 overwrite=true"}
        enable = args.get("enable")
        enable = True if enable is None else bool(enable)

        temp = Path(tempfile.mkdtemp(prefix=".nexus-plugin-create-",
                                     dir=str(manager.config.dir)))
        try:
            total = 0
            if len(files) > MAX_FILES:
                return {"ok": False, "error": f"文件过多（最多 {MAX_FILES} 个）"}
            for rel, content in files.items():
                data = str(content).encode("utf-8")
                total += len(data)
                if len(data) > MAX_FILE_BYTES or total > 512 * 1024:
                    return {"ok": False, "error": "插件文件过大（单文件 128KB、总计 512KB）"}
                path = (temp / rel).resolve()
                try:
                    path.relative_to(temp)
                except ValueError:
                    return {"ok": False, "error": f"文件路径越界：{rel}"}
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(str(content), encoding="utf-8")
            (temp / "plugin.json").write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            if target:
                result = manager.uninstall(pid, keep_data=True)
                if not result.get("ok"):
                    return result
            result = manager.install(temp, enable=False)
            if not result.get("ok"):
                return result
            if enable:
                enabled = manager.enable(pid)
                if not enabled.get("ok"):
                    return enabled
            item = result.get("plugin") or {}
            notes = []
            counts = item.get("contributions") or {}
            if counts.get("tools"):
                notes.append("工具：" + "、".join(
                    t.get("name", "") for t in manifest.get("tools") or []))
            if counts.get("panels"):
                notes.append("面板：" + "、".join(
                    p.get("id", "") for p in manifest.get("panels") or []))
            if manifest.get("hooks"):
                notes.append("钩子：" + "、".join(manifest.get("hooks") or []))
            if isinstance(contrib, dict) and counts.get("surfaces"):
                notes.append(f"界面/扩展贡献：{counts.get('surfaces')} 项")
            if enable and counts.get("tools"):
                notes.append("新工具从下一轮对话开始可调用")
            return {
                "ok": True,
                "id": pid,
                "installed": True,
                "enabled": enable,
                "output": (
                    f"插件「{name}」已创建并热加载。" + ("；".join(notes) if notes else "")
                    if enable else
                    f"插件「{name}」已创建并安装（当前停用），可在 设置 → 插件 中启用。"
                ),
                "plugin": item,
            }
        finally:
            import shutil
            shutil.rmtree(temp, ignore_errors=True)

    def plugin_reload(args: dict) -> dict:
        pid = str(args.get("id") or "").strip().lower()
        if not pid:
            return {"ok": False, "error": "缺少插件 id"}
        result = manager.reload(pid)
        if not result.get("ok"):
            return result
        item = result.get("plugin") or {}
        return {
            "ok": True,
            "plugin": item,
            "output": (f"插件「{item.get('name') or pid}」已重新加载，"
                       f"当前状态：{item.get('state') or 'ready'}。"),
        }

    reg.add(Tool(
        name="plugin_api",
        description=(
            "读取 Nexus 插件 API 的权威定义：manifest 字段、工具、钩子、面板、界面注入、"
            "命令、存储、限制与安全边界。写插件前先取需要的 section，不要凭记忆猜字段。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "section": {
                    "type": "string",
                    "enum": ["all"] + list(API_SECTIONS),
                    "description": "要查看的章节；all 一次取全部，默认 overview",
                },
            },
        },
        handler=plugin_api,
        tag="plugin",
        read_only=True,
    ))
    reg.add(Tool(
        name="plugin_list",
        description="列出已安装插件、来源、状态和贡献数量。创建或排查插件前先看这里。",
        parameters={"type": "object", "properties": {}},
        handler=plugin_list,
        tag="plugin",
        read_only=True,
    ))
    reg.add(Tool(
        name="plugin_detail",
        description=(
            "查看某个插件的清单原文、工具、技能、命令、面板、界面、钩子与错误信息。"
            "可用来学习内置插件写法，或创建后自检。"
        ),
        parameters={
            "type": "object",
            "properties": {"id": {"type": "string", "description": "插件 id"}},
            "required": ["id"],
        },
        handler=plugin_detail,
        tag="plugin",
        read_only=True,
    ))
    reg.add(Tool(
        name="plugin_surface",
        description=(
            "检索 Nexus 可被插件修改的表面（界面区域 / 设置页 / 输入框按钮 / 灵动岛 / 右侧面板 / "
            "团队角色预设 / 工具组）。用户描述模糊时先用关键词搜（如“团队”“设置”“输入框”“灵动岛”），"
            "拿到表面 id、可用操作、贡献示例与当前占用，再写 contributions。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "中文或英文关键词，如 团队 / 设置页 / 输入框 / 侧栏"},
                "id": {"type": "string", "description": "直接查看某个表面 id 的详情与占用"},
                "kind": {"type": "string", "description": "按分类过滤：shell/view/region/composer/settings/team/plan/computer/panel/overlay/tool_group/backend；kinds 列出全部分类"},
                "action": {"type": "string", "enum": ["append", "prepend", "replace", "hide"], "description": "按允许的操作过滤"},
                "limit": {"type": "integer", "description": "最多返回条数，默认 20"},
            },
        },
        handler=plugin_surface,
        tag="plugin",
        read_only=True,
    ))
    reg.add(Tool(
        name="plugin_create",
        description=(
            "在 Plugins 目录创建（或覆盖）插件并热加载，不用重启 Nexus。"
            "必须提供 id、name 和 files；files 至少包含 main.py。"
            "工具函数命名为 tool_<name>(args, ctx)，命令为 command_<name>(args, ctx)，"
            "钩子为 on_<event>(event, ctx)；工具 schema 写在 manifest.tools，"
            "不写则按 def tool_xxx 生成无参数 schema。"
            "先调 plugin_api 确认字段与限制；创建后用 plugin_detail 与一次真实调用自检。"
            "覆盖已有插件需 overwrite=true，会保留插件数据。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "id": {"type": "string", "description": "小写插件 id，例如 com.example.demo"},
                "name": {"type": "string", "description": "插件名称"},
                "description": {"type": "string", "description": "一句话说明"},
                "version": {"type": "string", "description": "版本，默认 0.1.0"},
                "files": {
                    "type": "object",
                    "description": "相对路径到文件内容的映射，例如 {\"main.py\": \"...\"}",
                    "additionalProperties": {"type": "string"},
                },
                "manifest": {
                    "type": "object",
                    "description": "完整清单覆盖项；至少建议提供 tools/skills/prompts/commands/panels/hooks",
                },
                "overwrite": {"type": "boolean", "description": "覆盖同名用户插件（启用中也可以）"},
                "enable": {"type": "boolean", "description": "创建后立即热加载，默认 true"},
            },
            "required": ["id", "name", "files"],
        },
        handler=plugin_create,
        needs_confirm=True,
        tag="plugin",
    ))
    reg.add(Tool(
        name="plugin_reload",
        description=(
            "重新读取插件目录并热加载指定插件，用于手动修改插件文件后立即生效，"
            "不需要重启 Nexus。插件停用时会保持停用状态。"
        ),
        parameters={
            "type": "object",
            "properties": {"id": {"type": "string", "description": "插件 id"}},
            "required": ["id"],
        },
        handler=plugin_reload,
        tag="plugin",
    ))
