"""插件表面目录（Surface Registry）。

模型和插件作者不需要猜 Nexus 有哪些可改的地方：这里用机器可读的方式列出
所有“表面”（界面区域、后端扩展点、工具分组），每个表面包含稳定 id、中文标题、
说明、关键词、允许的操作（append / prepend / replace / hide）以及 DOM 锚点。

第三方插件在 plugin.json 里声明 `contributions.surfaces`、`contributions.settings`、
`contributions.composerActions`、`contributions.islandActions`、`contributions.rightTabs`、
`contributions.teamPresets`、`contributions.toolGroups`，由 PluginManager 校验后交给前端
NexusSlots 挂载；停用 / 重载 / 卸载时整体回滚。
"""
from __future__ import annotations

import re
from typing import Any

SURFACE_ACTIONS = ("append", "prepend", "replace", "hide")
SURFACE_KINDS = (
    "shell", "view", "region", "composer", "settings", "team",
    "plan", "computer", "panel", "overlay", "tool_group", "backend",
)
MAX_SURFACE_HTML = 120 * 1024
MAX_SURFACE_CSS = 120 * 1024
MAX_SURFACE_JS = 200 * 1024
MAX_CONTRIB_ITEMS = 40


def _s(sid: str, title: str, description: str, kind: str, keywords: list[str],
       anchor: str, *, actions: tuple[str, ...] = SURFACE_ACTIONS,
       dynamic: bool = False, note: str = "") -> dict:
    return {
        "id": sid,
        "title": title,
        "description": description,
        "kind": kind,
        "keywords": keywords,
        "actions": list(actions),
        "anchor": anchor,
        "dynamic": dynamic,
        "note": note,
    }


_SURFACES: list[dict] = [
    # ---------------- 外壳：侧栏 / 顶栏 ----------------
    _s("app.sidebar", "侧边栏", "左侧整个侧边栏容器，可追加自定义区块或整体替换外观",
       "shell", ["侧栏", "sidebar", "左边", "导航"], "#sidebar"),
    _s("sidebar.nav", "侧边导航按钮组", "对话 / 历史 / 技能 / 设置等导航按钮所在区域，可插入新的入口按钮",
       "shell", ["导航", "nav", "按钮", "入口", "视图切换"], "#sidebar .side-nav"),
    _s("sidebar.sessions", "最近对话列表", "侧栏里的会话列表，可追加分组、提示或替换列表外观",
       "shell", ["最近对话", "会话", "历史列表", "sessions"], "#sideSessions"),
    _s("sidebar.footer", "侧栏底部", "运行模式切换与外观切换按钮所在区域",
       "shell", ["运行模式", "模式", "主题", "外观", "footer"], "#sidebar .side-foot"),
    _s("app.topbar", "顶栏", "主窗口顶部栏容器，包含标题、工作区、插件栏与窗口按钮",
       "shell", ["顶栏", "标题栏", "topbar", "header"], "#topbar"),
    _s("topbar.left", "顶栏左侧（标题 / 状态 / 工作区）", "视图标题、活动状态徽标、工作区选择所在区域",
       "shell", ["标题", "状态", "工作区", "topbar left"], "#topbar .topbar-left"),
    _s("topbar.actions", "顶栏右侧按钮区", "右侧面板、快捷键、最小化/最大化/关闭等按钮区域",
       "shell", ["顶栏按钮", "窗口按钮", "topbar actions"], "#topbar .topbar-actions"),
    _s("topbar.pluginbar", "插件面板栏", "顶栏里的插件工具按钮与已打开插件窗口标签区域",
       "shell", ["插件栏", "plugin bar", "插件窗口", "面板栏"], "#pluginBar"),

    # ---------------- 主视图 ----------------
    _s("view.chat", "对话视图", "主对话视图整体容器（消息区 + 输入框）",
       "view", ["对话", "聊天", "主界面", "chat"], "#viewChat"),
    _s("view.history", "历史视图", "历史记录视图（对话 / 文件 / 排查记录 / 定时任务）",
       "view", ["历史", "记录", "history"], "#viewHistory"),
    _s("view.settings", "设置视图", "设置页面整体容器（左侧导航 + 右侧设置页）",
       "view", ["设置", "偏好", "settings"], "#viewSettings"),
    _s("view.team", "Agent Team 工作区", "多 Agent 团队工作区整体容器（侧栏 + 队长对话/组队访谈）",
       "view", ["团队", "agent team", "组队", "多 agent", "队长"], "#viewTeam"),
    _s("view.plan", "规划工作区", "规划工作区整体容器（顶栏 + 引导 + 消息区 + 输入框）",
       "view", ["规划", "plan", "方案"], "#planWorkspace"),
    _s("view.computer", "电脑控制工作区", "电脑控制（灵动岛 / 声纹 / 组件设置 / 历史）整体容器",
       "view", ["电脑控制", "桌面", "灵动岛", "声纹", "computer"], "#viewComputer"),

    # ---------------- 对话与主输入框 ----------------
    _s("chat.thread", "对话消息列表", "主对话的消息流容器，可追加快捷提示、角标、自定义消息块",
       "region", ["消息", "对话流", "thread", "消息列表"], "#thread"),
    _s("chat.empty", "对话空状态", "还没有消息时的欢迎语与场景建议（chips）区域",
       "region", ["空状态", "欢迎语", "场景", "empty"], "#empty"),
    _s("composer", "主输入框", "主对话输入框容器（含输入区、附件栏、按钮行与弹出菜单）",
       "composer", ["输入框", "composer", "输入", "提示词"], "#composer"),
    _s("composer.actions", "输入框工具按钮行", "加号、模型、思考等级、语音、截图、发送等按钮所在行",
       "composer", ["发送", "按钮", "工具栏", "composer actions"], "#composer .composer-actions"),
    _s("composer.plus-menu", "输入框加号菜单", "点加号弹出的菜单（技能、引用文件、截图）",
       "composer", ["加号菜单", "plus menu", "附件"], "#plusMenu"),
    _s("chat.ask.inline", "对话内联提问", "ask_user 在对话里生成的内联提问卡片（动态生成，不在 index.html）",
       "overlay", ["提问", "ask", "内联提问", "选择"], ".bubble.ask-inline", dynamic=True),

    # ---------------- 历史视图 ----------------
    _s("history.tabs", "历史分类标签", "对话 / 文件 / 排查记录 / 定时任务 的切换标签",
       "region", ["历史标签", "分类", "history tabs"], "#histTabs"),
    _s("history.list", "历史内容列表", "历史记录列表容器",
       "region", ["历史列表", "记录", "history list"], "#historyList"),

    # ---------------- 设置 ----------------
    _s("settings.nav", "设置导航", "设置页左侧的分类导航按钮列表",
       "settings", ["设置导航", "分类", "settings nav"], "#settingsNav"),
    _s("settings.body", "设置内容区", "设置页右侧内容容器，可追加设置卡片或整页",
       "settings", ["设置内容", "设置项", "settings body"], "#settingsBody .settings-pages"),
    _s("settings.search", "设置搜索", "设置项搜索框与搜索结果区",
       "settings", ["搜索设置", "设置搜索"], "#viewSettings .settings-search"),
    _s("settings.page.account", "设置页：账号与语言", "昵称、助手名称、头像、界面语言",
       "settings", ["账号", "语言", "昵称", "头像"], '.settings-page[data-page="groupAccount"]', dynamic=True),
    _s("settings.page.model", "设置页：模型与 API", "模型供应商、API Key、模型列表与参数",
       "settings", ["模型", "api", "供应商", "key"], '.settings-page[data-page="groupModel"]', dynamic=True),
    _s("settings.page.skills", "设置页：技能与提示词", "技能列表与提示词管理",
       "settings", ["技能", "提示词", "skill", "prompt"], '.settings-page[data-page="groupSkills"]', dynamic=True),
    _s("settings.page.plugins", "设置页：插件", "插件总开关、插件列表、插件目录与界面权限",
       "settings", ["插件", "plugin", "扩展"], '.settings-page[data-page="groupPlugins"]', dynamic=True),
    _s("settings.page.memory", "设置页：记忆", "长期记忆的查看与清理",
       "settings", ["记忆", "memory"], '.settings-page[data-page="groupMemory"]', dynamic=True),
    _s("settings.page.mode", "设置页：运行时模式", "受限制 / 标准 / 完全访问等运行模式",
       "settings", ["模式", "权限", "运行时"], '.settings-page[data-page="groupMode"]', dynamic=True),
    _s("settings.page.shortcut", "设置页：快捷键与启动", "全局快捷键、开机启动等",
       "settings", ["快捷键", "启动", "hotkey"], '.settings-page[data-page="groupShortcut"]', dynamic=True),
    _s("settings.page.appearance", "设置页：通知与外观", "桌面通知、主题、背景与自定义 CSS",
       "settings", ["通知", "外观", "主题", "背景", "css"], '.settings-page[data-page="groupNotifyLook"]', dynamic=True),
    _s("settings.page.files", "设置页：文件与数据", "工作区目录、备份恢复与数据统计",
       "settings", ["文件", "数据", "备份", "目录"], '.settings-page[data-page="groupFiles"]', dynamic=True),
    _s("settings.page.perf", "设置页：性能", "资源占用、系统优化与高开销程序",
       "settings", ["性能", "cpu", "内存", "优化"], '.settings-page[data-page="groupPerf"]', dynamic=True),
    _s("settings.page.about", "设置页：关于与更新", "版本、数据目录、更新检查与新手引导",
       "settings", ["关于", "更新", "版本"], '.settings-page[data-page="groupAbout"]', dynamic=True),

    # ---------------- Agent Team ----------------
    _s("team.sidepanel", "Agent Team 侧栏", "团队工作区左侧栏（团队信息、名单与操作按钮）",
       "team", ["团队侧栏", "团队名单容器", "agent team side"], "#viewTeam .team-sidepanel"),
    _s("team.roster", "团队名单", "队长与员工 Agent 的列表，可追加状态、角标或自定义条目",
       "team", ["团队名单", "队长", "成员", "roster"], "#teamRoster"),
    _s("team.onboarding", "组队访谈区", "还没有团队时的聊天式访谈区域",
       "team", ["组队", "访谈", "onboarding", "组建"], "#teamOnboarding"),
    _s("team.captain", "队长对话区", "已组建团队后与队长 / 员工 Agent 的聊天区域",
       "team", ["队长", "团队对话", "captain"], "#teamCaptainPane"),
    _s("team.composer", "团队输入框", "Agent Team 的输入框容器（与主输入框同构）",
       "team", ["团队输入框", "team composer"], "#teamComposer"),
    _s("team.composer.actions", "团队输入框按钮行", "团队输入框的加号、模型、思考等级、语音、截图、发送按钮行",
       "team", ["团队按钮", "团队工具栏", "team composer actions"], "#teamComposer .composer-actions"),
    _s("team.agent-presets", "团队 Agent 角色预设（后端）", "组队时提供给队长的角色预设，会写进自动组建的提示词；通过 contributions.teamPresets 追加",
       "backend", ["团队预设", "角色", "preset", "员工", "agent"], "backend:team.presets",
       actions=("append",), note="使用 contributions.teamPresets 声明，字段：{id, name, description, kind, role, task, system, skills, model}"),
    _s("team.tools", "团队 Agent 工具集（后端）", "所有团队角色默认补齐的基础工具集（文件读写与 shell）；通过 contributions.toolGroups 追加",
       "tool_group", ["团队工具", "工具集", "team tools"], "backend:team.tools",
       actions=("append",), note="使用 contributions.toolGroups：[{surface:'team.tools', tools:['你的工具名']}]；工具必须在本插件或已启用插件中存在"),

    # ---------------- 规划工作区 ----------------
    _s("plan.toolbar", "规划工作区顶栏", "规划模式顶栏（标题、运行状态、模型/思考等级、重置/带入/退出）",
       "plan", ["规划顶栏", "plan head"], "#planWorkspace .plan-head"),
    _s("plan.hero", "规划引导区", "规划工作区的标题、说明与建议问题区",
       "plan", ["规划引导", "plan hero"], "#planHero"),
    _s("plan.suggestions", "规划建议问题", "规划引导区的建议提示词列表",
       "plan", ["规划建议", "建议", "prompt"], "#planSuggestions"),
    _s("plan.thread", "规划消息区", "规划对话的消息流",
       "plan", ["规划消息", "plan thread"], "#planThread"),
    _s("plan.composer", "规划输入框", "规划工作区底部输入框容器",
       "plan", ["规划输入框", "plan composer"], "#planWorkspace .plan-composer"),
    _s("plan.ask.inline", "规划内联提问", "规划工作区里 ask_user 生成的内联提问卡片（动态生成）",
       "overlay", ["规划提问", "plan ask"], ".plan-ask .bubble.ask-inline", dynamic=True),

    # ---------------- 电脑控制 ----------------
    _s("computer.head", "电脑控制顶栏", "电脑控制工作区顶栏（标题、状态、上下文压缩、清空）",
       "computer", ["电脑控制", "顶栏", "computer head"], "#viewComputer .computer-head"),
    _s("computer.island", "灵动岛操作区", "电脑控制工作区中间的灵动岛与说明文字区域，可挂自定义快捷动作",
       "computer", ["灵动岛", "island", "语音", "唤醒"], '[data-nx-slot="computer.island"]'),
    _s("computer.tabs", "电脑控制标签栏", "组件设置 / 历史对话 切换标签",
       "computer", ["电脑控制标签", "组件设置", "历史对话"], "#viewComputer .computer-tabs"),
    _s("computer.settings", "电脑控制设置面板", "灵动岛外观、语音唤醒、声纹、模型与上下文设置",
       "computer", ["组件设置", "声纹", "唤醒", "灵动岛设置"], "#computerPanelSettings"),
    _s("computer.history", "电脑控制历史面板", "语音指令与执行结果记录",
       "computer", ["电脑历史", "语音记录", "指令历史"], "#computerPanelHistory"),
    _s("computer.composer", "电脑控制输入行", "电脑控制工作区底部的文本指令输入框",
       "computer", ["电脑输入", "指令输入", "computer composer"], "#viewComputer .computer-composer"),

    # ---------------- 右侧面板 ----------------
    _s("right.panel", "右侧面板", "右侧文件/工具面板整体容器",
       "panel", ["右侧面板", "文件面板", "right panel"], "#rightPanel"),
    _s("right.tabs", "右侧面板标签栏", "右侧面板的标签按钮栏",
       "panel", ["右侧标签", "rp tabs"], "#rpTabs"),
    _s("right.menu", "右侧新建标签菜单", "点加号弹出的标签类型菜单（编辑器/浏览器/终端/插件/团队）",
       "panel", ["右侧菜单", "新建标签", "rp menu"], "#rpTabMenu"),
    _s("right.views", "右侧面板视图容器", "右侧面板各个视图的挂载容器",
       "panel", ["右侧视图", "rp views"], "#rpViews"),

    # ---------------- 工具分组 ----------------
    _s("tools.registry", "全局工具注册表（后端）", "模型可调用的全部工具；在 manifest.tools 里声明工具即自动加入",
       "tool_group", ["工具", "tool", "注册表", "模型工具"], "backend:tools.registry",
       actions=("append",), note="在 plugin.json 的 tools 字段声明即可，无需 contributions"),
    _s("tools.fs", "工具组：文件读写", "fs_read / fs_write / fs_edit / fs_list / fs_search / fs_glob",
       "tool_group", ["文件", "读写", "fs"], "backend:tools.fs", actions=("append",),
       note="工具组说明；插件工具统一注册到 tools.registry"),
    _s("tools.shell", "工具组：命令与终端", "shell_run / shell_exec",
       "tool_group", ["shell", "命令", "终端", "脚本"], "backend:tools.shell", actions=("append",),
       note="工具组说明；插件工具统一注册到 tools.registry"),
    _s("tools.desktop", "工具组：桌面与界面控制", "截图、窗口、UI 树、点击输入等桌面操作工具",
       "tool_group", ["桌面", "ui", "截图", "点击"], "backend:tools.desktop", actions=("append",),
       note="工具组说明；插件工具统一注册到 tools.registry"),
    _s("tools.web", "工具组：联网", "web_search / web_fetch",
       "tool_group", ["联网", "搜索", "网页", "抓取"], "backend:tools.web", actions=("append",),
       note="工具组说明；插件工具统一注册到 tools.registry"),
    _s("tools.office", "工具组：办公文档", "Word / Excel / PPT / PDF 等办公文档读写工具",
       "tool_group", ["办公", "word", "excel", "ppt", "pdf"], "backend:tools.office", actions=("append",),
       note="工具组说明；插件工具统一注册到 tools.registry"),
    _s("tools.agent", "工具组：子代理", "subagent 与规划相关工具",
       "tool_group", ["子代理", "团队", "规划", "agent"], "backend:tools.agent", actions=("append",),
       note="工具组说明；插件工具统一注册到 tools.registry"),
]

_BY_ID: dict[str, dict] = {item["id"]: item for item in _SURFACES}

_CONTRIBUTION_SCHEMA = {
    "surfaces": [
        {"surface": "表面 id", "id": "唯一块 id", "action": "append|prepend|replace|hide",
         "title": "块标题（可选）", "html": "HTML 片段", "css": "仅作用于该块的 CSS（可选）",
         "js": "挂载后执行的脚本（可选，作用域内可用 NexusUI 与 root 元素）",
         "override": "replace/hide 内置表面时必须为 true"},
    ],
    "settings": [
        {"id": "页面 id", "title": "设置项名称", "group": "groupPlugins 等分组（可选）",
         "icon": "单个字符（可选）", "html": "页面 HTML", "css": "可选", "js": "可选"},
    ],
    "composerActions": [
        {"id": "动作 id", "surface": "composer 或 team.composer", "title": "悬停提示",
         "label": "按钮文字（≤6 字）", "icon": "单个字符（可选）",
         "action": "insert 写入输入框 | tool 调用本插件工具 | event 派发 window 事件",
         "text": "insert 时插入的文本", "tool": "tool 时调用的本插件工具名", "args": {}},
    ],
    "islandActions": [
        {"id": "动作 id", "title": "提示", "label": "按钮文字", "icon": "单个字符（可选）",
         "action": "insert 填入电脑控制输入框 | tool 调用本插件工具 | event 派发 window 事件",
         "text": "insert 文本", "tool": "本插件工具名", "args": {}},
    ],
    "rightTabs": [
        {"id": "标签 id", "title": "标签名", "icon": "单个字符（可选）",
         "html": "标签页 HTML", "css": "可选", "js": "可选"},
    ],
    "teamPresets": [
        {"id": "预设 id", "name": "角色名称", "description": "适用场景",
         "kind": "explore|plan|query|review|general|build|computer",
         "role": "职责", "task": "持续负责的工作", "system": "身份提示词",
         "skills": [], "model": ""},
    ],
    "toolGroups": [
        {"surface": "team.tools", "tools": ["工具名"]},
    ],
}

_EXAMPLE = {
    "api": 1,
    "id": "com.you.demo",
    "permissions": ["tools", "surfaces"],
    "contributions": {
        "surfaces": [{
            "surface": "composer.actions",
            "id": "quick-review",
            "action": "append",
            "html": "<button type=\"button\" class=\"nx-demo-review\">检查一下</button>",
            "js": "root.querySelector('button').addEventListener('click', function(){ NexusUI.toast('已触发'); });",
        }],
    },
}


def all_surfaces() -> list[dict]:
    """返回全部表面（副本，避免调用方误改目录）。"""
    return [dict(item, actions=list(item["actions"]), keywords=list(item["keywords"])) for item in _SURFACES]


def surface_ids() -> set[str]:
    return set(_BY_ID)


def get_surface(sid: str) -> dict | None:
    item = _BY_ID.get(str(sid or "").strip())
    if item is None:
        return None
    return dict(item, actions=list(item["actions"]), keywords=list(item["keywords"]))


def _score(item: dict, query: str) -> int:
    q = query.strip().lower()
    if not q:
        return 1
    sid = item["id"].lower()
    title = item["title"].lower()
    desc = item["description"].lower()
    keywords = [str(k).lower() for k in item["keywords"]]
    score = 0
    if q == sid:
        score += 200
    if q in sid:
        score += 70
    if q == title:
        score += 150
    if q in title:
        score += 80
    if any(q == k for k in keywords):
        score += 90
    if any(q in k or k in q for k in keywords if len(k) >= 2):
        score += 45
    if q in desc:
        score += 30
    # 中文短句常由多个词组成：逐词与逐字兜底，避免“团队 设置”这类查询查不到
    tokens = [t for t in re.split(r"[\s,，、/]+", q) if t]
    if len(tokens) > 1:
        for token in tokens:
            if token in sid or token in title or any(token in k for k in keywords):
                score += 25
    if score == 0 and len(q) >= 2:
        chars = [c for c in q if not c.isspace()]
        hay = sid + " " + title + " " + desc + " " + " ".join(keywords)
        hit = sum(1 for c in chars if c in hay)
        if hit == len(chars):
            score += 12
        elif hit >= max(2, len(chars) - 1):
            score += 5
    return score


def search_surfaces(query: str = "", kind: str = "", action: str = "",
                    limit: int = 20) -> list[dict]:
    """按关键词、类型、操作过滤表面，按相关度排序。"""
    q = str(query or "").strip()
    kind = str(kind or "").strip().lower()
    action = str(action or "").strip().lower()
    scored: list[tuple[int, dict]] = []
    for item in _SURFACES:
        if kind and item["kind"] != kind:
            continue
        if action and action not in item["actions"]:
            continue
        score = _score(item, q)
        if q and score <= 0:
            continue
        scored.append((score, item))
    scored.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
    out: list[dict] = []
    for score, item in scored[:max(1, min(100, int(limit or 20)))]:
        row = dict(item, actions=list(item["actions"]), keywords=list(item["keywords"]))
        if q:
            row["score"] = score
        out.append(row)
    return out


def contribution_template(sid: str) -> str:
    """给某个表面生成一段可直接改的贡献示例。"""
    item = _BY_ID.get(sid)
    if item is None:
        return ""
    if sid.startswith("settings.") or sid in ("settings.nav", "settings.body"):
        return (
            '{"contributions":{"settings":[{"id":"my-settings","title":"我的设置页",'
            '"group":"groupPlugins","html":"<div class=\\"group\\"><div class=\\"group-title\\">我的设置</div>'
            '<p class=\\"field-note\\">在这里放插件自己的设置项。</p></div>"}]}}'
        )
    if sid == "team.agent-presets":
        return ('{"contributions":{"teamPresets":[{"id":"security-auditor","name":"安全审计员",'
                '"description":"审查代码与配置的安全风险","kind":"review","role":"安全审计",'
                '"task":"检查改动中的安全漏洞并给出修复建议","system":"你是团队的安全审计员…"}]}}')
    if sid == "team.tools":
        return '{"contributions":{"toolGroups":[{"surface":"team.tools","tools":["my_tool"]}]}}'
    if sid.startswith("tools."):
        return ('{"tools":[{"name":"my_tool","description":"放在全局工具注册表里的新工具",'
                '"parameters":{"type":"object","properties":{}}}]}')
    action = "append"
    if sid.startswith("right.panel") or sid == "right.tabs":
        return ('{"contributions":{"rightTabs":[{"id":"my-tab","title":"我的工具页",'
                '"html":"<div class=\\"nx-my-tab\\" style=\\"padding:16px\\">右侧标签页内容</div>",'
                '"js":"root.querySelector(\\".nx-my-tab\\").textContent = NexusUI.pluginName;"}]}}')
    return (
        '{"contributions":{"surfaces":[{"surface":"%s","id":"my-block","action":"%s",'
        '"title":"我的区块","html":"<div class=\\"nx-my-block\\">这里是插件挂载的内容</div>",'
        '"css":".nx-my-block{padding:8px 12px;font-size:12px;color:var(--text-2);}",'
        '"js":"/* root 为挂载容器，NexusUI 为插件桥 */"}]}}' % (sid, action)
    )


def catalog() -> dict:
    """完整机器可读目录：表面 + 贡献协议 + 示例。"""
    return {
        "version": 1,
        "actions": list(SURFACE_ACTIONS),
        "kinds": list(SURFACE_KINDS),
        "surfaces": all_surfaces(),
        "contributions_schema": _CONTRIBUTION_SCHEMA,
        "example": _EXAMPLE,
    }


def surface_example(sid: str) -> str:
    return contribution_template(sid)


def _public(surface: dict) -> dict[str, Any]:
    row = dict(surface)
    row["example"] = contribution_template(surface["id"])
    return row


def describe(sid: str) -> dict | None:
    item = _BY_ID.get(str(sid or "").strip())
    if item is None:
        return None
    return _public(item)
