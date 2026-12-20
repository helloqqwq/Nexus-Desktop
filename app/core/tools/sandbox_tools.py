"""模型电脑的普通工具组。

这些工具不进入 Agent 的宿主电脑控制模式（Tool.control 始终为 False），
因此不会显示宿主光晕、屏蔽用户键鼠或限制同一轮只能调用桌面工具。
旧 sandbox_* 名称仅作为兼容别名保留，不再写入系统提示。
"""
from __future__ import annotations

from pathlib import Path

from ..config import Config
from ..fast_operator import run_reflex
from ..safety import Safety
from ..sandbox import get_default_manager
from .registry import Registry, Tool


def register(reg: Registry, config: Config, safety: Safety) -> None:
    def manager():
        return get_default_manager(config)

    def status(args: dict) -> dict:
        return manager().status()

    def preflight(args: dict) -> dict:
        files = args.get("files") or ([args["path"]] if args.get("path") else [])
        return manager().preflight(files, args.get("directories") or [])

    def enable(args: dict) -> dict:
        return manager().enable()

    def prepare_runtime(args: dict) -> dict:
        return manager().runtime.prepare(args.get("tools") or ["node", "python"])

    def start(args: dict) -> dict:
        files = args.get("files") or []
        if args.get("path") and not files:
            files = [args["path"]]
        directories = args.get("directories") or []
        result = manager().start(
            files=files,
            directories=directories,
            task=str(args.get("task") or ""),
            network=bool(args.get("network", False)),
            explicit=True,
        )
        if result.get("ok"):
            safety.audit("computer_start", {
                "run_id": result.get("run_id"),
                "files": [item.get("name") for item in result.get("inputs") or []],
                "directories": [item.get("name") for item in result.get("directories") or []],
                "network": bool(result.get("network")),
                "persistent_output": False,
            })
        return result

    def stop(args: dict) -> dict:
        result = manager().stop()
        safety.audit("computer_stop", {"ok": result.get("ok"),
                                       "cleaned": not result.get("cleaning")})
        return result

    def exec_guest(args: dict) -> dict:
        try:
            wait_timeout = max(1, min(300, int(args.get("timeout") or 90)))
        except (TypeError, ValueError):
            wait_timeout = 90
        params = {
            "program": args.get("program") or args.get("command"),
            "args": args.get("args") or [],
            "cwd": args.get("cwd") or r"C:\NexusExchange\work",
            "timeout": wait_timeout,
            "wait": args.get("wait", True),
        }
        return manager().request(
            "exec", params,
            timeout=wait_timeout + 30 if params["wait"] else 45,
        )

    def capture_after(result: dict, args: dict) -> dict:
        """动作完成后按需附带最新画面，把“操作 + 观察”合并成一次工具调用。"""
        if not isinstance(result, dict) or not result.get("ok") or not args.get("capture"):
            return result
        shot_args = {}
        for name in ("max_width", "quality", "region", "hwnd"):
            if args.get(name) is not None:
                shot_args[name] = args[name]
        shot = manager().screenshot(shot_args)
        if not shot or not shot.get("ok"):
            result["capture_error"] = str((shot or {}).get("error") or "无法截取画面")
            return result
        result["image_base64"] = shot.get("image_base64", "")
        result["image_mime"] = shot.get("image_mime", "image/jpeg")
        result["screenshot"] = {
            "relative": shot.get("relative") or "",
            "width": shot.get("width"),
            "height": shot.get("height"),
        }
        base = str(result.get("output") or "").strip()
        result["output"] = (base + "；已附带动作后的最新画面").lstrip("；")
        return result

    def files_guest(args: dict) -> dict:
        return manager().request("files", args, timeout=60)

    def pointer_guest(args: dict) -> dict:
        action = str(args.get("action") or "").lower()
        timeout = 300 if action in ("batch_click", "click_many", "sequence", "macro") else 45
        result = manager().request("pointer_act", args, timeout=timeout)
        return capture_after(result, args)

    def keyboard_guest(args: dict) -> dict:
        result = manager().request("keyboard_act", args, timeout=60)
        return capture_after(result, args)

    def ui_windows(args: dict) -> dict:
        return manager().request("ui_windows", {}, timeout=45)

    def ui_tree(args: dict) -> dict:
        return manager().request("ui_tree", args, timeout=60)

    def ui_find(args: dict) -> dict:
        return manager().request("ui_find", args, timeout=120)

    def ui_act(args: dict) -> dict:
        action = str(args.get("action") or "").lower()
        timeout = 300 if action == "click_many" else 60
        result = manager().request("ui_act", args, timeout=timeout)
        return capture_after(result, args)

    def browser_guest(args: dict) -> dict:
        action = str(args.get("action") or "").lower()
        timeout = 180 if action == "click_many" else 60
        result = manager().request("browser", args, timeout=timeout)
        return capture_after(result, args)

    def wait_guest(args: dict) -> dict:
        try:
            extra = max(1.0, min(60.0, float(args.get("timeout") or 10))) + 15
        except (TypeError, ValueError):
            extra = 30
        return manager().request("wait", args, timeout=extra)

    def screenshot(args: dict) -> dict:
        return manager().screenshot(args)

    def reflex(args: dict) -> dict:
        ctx = Registry.current_context() or {}
        return run_reflex(
            config, manager(), args,
            cancel=ctx.get("cancel"),
            store=ctx.get("store"),
            session_id=int(ctx.get("session_id") or 0),
        )

    def write_report(args: dict) -> dict:
        return manager().request("write_report", {
            "name": args.get("name") or "output.md",
            "content": args.get("content") or "",
        }, timeout=30)

    def read_output(args: dict) -> dict:
        name = str(args.get("relative") or args.get("name") or "").strip().replace("\\", "/")
        with manager()._lock:
            run = dict(manager()._run or {})
        if not run:
            return {"ok": False, "error": "当前没有运行中的模型电脑。"}
        if not name:
            return {"ok": False, "error": "缺少 relative"}
        out = (Path(run["root"]) / "out").resolve()
        path = (out / name).resolve()
        if not manager()._inside(path, out) or not path.is_file():
            return {"ok": False, "error": "只能读取本次电脑 out 目录中的文件。"}
        if path.stat().st_size > 2_000_000:
            return {"ok": False, "error": "文件超过 2MB，请先在电脑内提取关键日志。"}
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return {"ok": False, "error": f"读取失败：{exc}"}
        limit = max(1000, min(20000, int(args.get("limit") or 8000)))
        truncated = len(text) > limit
        return {"ok": True, "relative": name, "truncated": truncated,
                "content": text[-limit:] if truncated else text}

    def export_output(args: dict) -> dict:
        destination = str(args.get("destination") or "").strip()
        if not destination:
            return {"ok": False, "error": "缺少 destination"}
        try:
            target = safety.resolve(destination, for_write=True, action="export")
        except PermissionError as exc:
            return {"ok": False, "error": str(exc)}
        result = manager().export_all(str(target))
        if result.get("ok"):
            safety.audit("computer_export", {"path": result.get("path")})
        return result

    common = {"type": "object", "properties": {}}
    capture_props = {
        "capture": {
            "type": "boolean",
            "description": "动作完成后在同一调用内返回最新画面，省去额外截图调用",
        },
        "max_width": {"type": "integer", "minimum": 320, "maximum": 1920},
        "quality": {"type": "integer", "minimum": 30, "maximum": 95},
        "region": {
            "description": "可选画面裁剪区域：[x,y,w,h] 或 \"x,y,w,h\"（模型电脑屏幕像素）",
        },
    }
    tools: list[Tool] = [
        Tool(
            name="computer_status",
            description=(
                "查看模型的独立 Windows 电脑状态：是否就绪、当前运行、项目目录、"
                "Node.js/Python 工具链和本次磁盘占用估算。不会操作宿主桌面。"
            ),
            parameters=common, handler=status, read_only=True,
            tag="computer", activity="查看模型电脑",
        ),
        Tool(
            name="computer_preflight",
            description="启动前自动检查系统、磁盘、运行时和所选文件/项目目录；通常无需单独调用。",
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "files": {"type": "array", "items": {"type": "string"}},
                    "directories": {"type": "array", "items": {"type": "string"}},
                },
            },
            handler=preflight, read_only=True, tag="computer", activity="检查模型电脑",
        ),
        Tool(
            name="computer_prepare_runtime",
            description=(
                "在宿主准备 Node.js 和 Python 公共工具链并映射到电脑。已存在时复用；"
                "首次需要联网下载。准备完成后在 computer_exec 中直接使用 node/npm/python/pip。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "tools": {"type": "array", "items": {"type": "string", "enum": ["node", "python"]}},
                },
            },
            handler=prepare_runtime, tag="computer", activity="准备开发工具链",
        ),
        Tool(
            name="computer_enable",
            description="请求一次管理员授权启用 Windows 沙盒；启用后通常必须手动重启，不能绕过 UAC 或自动重启。",
            parameters=common, handler=enable, needs_confirm=True,
            tag="computer", activity="启用模型电脑",
        ),
        Tool(
            name="computer_start",
            description=(
                "启动模型专属的一次性 Windows 电脑并等待控制代理就绪。files 是可选文件，"
                "directories 是可选项目文件夹；它们会复制到本次 work，不会直接修改宿主原文件。"
                "默认断网、关闭剪贴板。电脑内可自由安装软件、修改设置、运行 Node/Python、"
                "管理文件和操作界面。关闭后系统修改和本次副本全部删除；只有显式导出的 out 保留。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "单个文件"},
                    "files": {"type": "array", "items": {"type": "string"}, "description": "文件绝对路径"},
                    "directories": {"type": "array", "items": {"type": "string"},
                                    "description": "项目文件夹绝对路径，复制到 work/projects"},
                    "task": {"type": "string", "description": "可选：本次工作背景，不是必填测试目标"},
                    "network": {"type": "boolean", "description": "是否允许联网，默认 false"},
                },
            },
            handler=start, needs_confirm=True, tag="computer", activity="启动模型电脑",
        ),
        Tool(
            name="computer_exec",
            description=(
                "在模型电脑内运行任意程序、CMD/PowerShell、Node.js 或 Python。"
                "默认工作目录 C:\\NexusExchange\\work，PATH 包含 C:\\NexusTools。"
                "长进程可 wait=false 后台启动；等待超时默认 90 秒、最多 300 秒。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "program": {"type": "string", "description": "程序路径、node、python、npm、pip、cmd 或 powershell"},
                    "command": {"type": "string", "description": "program 的兼容别名"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "cwd": {"type": "string"},
                    "timeout": {"type": "integer", "minimum": 1, "maximum": 300},
                    "wait": {"type": "boolean", "description": "默认 true；false 时后台启动"},
                },
            },
            handler=exec_guest, tag="computer", activity="在模型电脑执行命令",
        ),
        Tool(
            name="computer_files",
            description=(
                "在模型电脑内列出、读取、写入、创建目录、复制、移动或删除文件。"
                "action=list/read/write/mkdir/copy/move/delete。默认路径为 "
                "C:\\NexusExchange\\work；可访问电脑内任意普通路径。list 用 offset/limit "
                "翻页；read 返回 total_chars/next_offset，可用 offset/limit 续读全文，"
                "单次最多 100000 字符。读取自动识别 UTF-8，也可指定 encoding=mbcs；"
                "单次写入最多 200 万字符。删除驱动器根目录会被拒绝。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": [
                        "list", "read", "write", "mkdir", "copy", "move", "delete"]},
                    "path": {"type": "string"},
                    "destination": {"type": "string", "description": "copy/move 的目标路径"},
                    "content": {"type": "string", "description": "write 的文本内容"},
                    "encoding": {"type": "string", "enum": ["utf-8", "mbcs"]},
                    "offset": {"type": "integer", "minimum": 0,
                               "description": "list/read 的起始项或字符位置，默认 0"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 100000,
                              "description": "list 每页最多 500 项；read 每页最多 100000 字符"},
                },
                "required": ["action", "path"],
            },
            handler=files_guest, tag="computer", activity="管理模型电脑文件",
        ),
        Tool(
            name="computer_pointer",
            description=(
                "按屏幕坐标控制模型电脑鼠标，适合画布、游戏、自绘界面和任何窗口。"
                "单步动作：move/click/double_click/right_click/middle_click/down/up/wheel/drag"
                "（x/y 起点，drag 还需 x2/y2，wheel 可传 delta）。"
                "批量动作：batch_click/click_many 传 clicks=[[x,y],...]（按序连续点击）；"
                "sequence 传 actions=[{action,x,y,...}, {action:'wait',ms}, ...] 在一个请求内"
                "混合移动、点击、拖拽、滚轮与等待；可调 interval_ms/settle_ms/hold_ms。"
                "批量动作由客户机本地时钟高速执行并返回 clicks_per_minute，输入只进入虚拟机。"
                "capture=true 时在同一调用内附带动作后的最新画面，可配合 region/max_width 只裁剪棋盘或目标区域。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": [
                        "move", "click", "double_click", "right_click", "middle_click",
                        "down", "up", "wheel", "drag",
                        "batch_click", "click_many", "sequence"]},
                    "x": {"type": "integer"}, "y": {"type": "integer"},
                    "x2": {"type": "integer"}, "y2": {"type": "integer"},
                    "delta": {"type": "integer", "description": "滚轮量，默认 -120"},
                    "steps": {"type": "integer", "minimum": 2, "maximum": 120},
                    "button": {"type": "string", "enum": ["left", "right", "middle"]},
                    "clicks": {
                        "description": "批量点击坐标，按顺序：[[x,y], ...]、"
                                       "{\"x\":..,\"y\":..} 数组，或 \"x,y;x,y\" 字符串",
                    },
                    "actions": {
                        "type": "array", "description": "sequence 的步骤列表",
                        "items": {"type": "object"},
                    },
                    "interval_ms": {"type": "number", "description": "每步之后的间隔，默认 10ms"},
                    "settle_ms": {"type": "number", "description": "移动后到按下前的稳定时间，默认 5ms"},
                    "hold_ms": {"type": "number", "description": "按下到松开的保持时间，默认 5ms"},
                    **capture_props,
                },
                "required": ["action"],
            },
            handler=pointer_guest, tag="computer", activity="操作模型电脑指针",
        ),
        Tool(
            name="computer_keyboard",
            description=(
                "向模型电脑前台窗口发送键盘输入，无需 UI 元素路径。"
                "快捷键/单键：keys=\"win+r\"、\"ctrl+shift+esc\"、\"left\"，多个组合用空格分隔并按 interval_ms 连续发送。"
                "文本输入：action=\"type\"、text=\"任意文字\"（支持中文、符号、换行，"
                "走 Unicode 通道高速输入），submit=true 时末尾回车。只在虚拟机内生效。"
                "游戏或连续操作可设 hold_ms/interval_ms 降低按键节奏，并用 capture=true 在同一调用内取回最新画面。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["keys", "type"]},
                    "keys": {"type": "string", "description": "快捷键或单键序列，如 win+r、left、left up right"},
                    "text": {"type": "string", "description": "type 时要输入的文字"},
                    "submit": {"type": "boolean", "description": "输入后按回车"},
                    "hold_ms": {"type": "number", "description": "按下保持时间，默认 8ms"},
                    "interval_ms": {"type": "number", "description": "连续组合之间的间隔，默认 12ms"},
                    **capture_props,
                },
            },
            handler=keyboard_guest, tag="computer", activity="发送电脑键盘输入",
        ),
        Tool(
            name="computer_ui_windows",
            description="列出模型电脑内的可见窗口和 hwnd，不枚举宿主窗口。",
            parameters=common, handler=ui_windows, read_only=True,
            tag="computer", activity="查看模型电脑窗口",
        ),
        Tool(
            name="computer_ui_tree",
            description=(
                "读取模型电脑指定窗口的 UI 树，返回元素 path、类型、名称、坐标和状态。"
                "max_nodes 最大 400；元素很多时优先用 computer_ui_find。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "hwnd": {"type": "integer"}, "path": {"type": "string"},
                    "depth": {"type": "integer", "minimum": 1, "maximum": 6},
                    "max_nodes": {"type": "integer", "minimum": 20, "maximum": 400},
                },
                "required": ["hwnd"],
            },
            handler=ui_tree, read_only=True, tag="computer", activity="读取模型电脑界面",
        ),
        Tool(
            name="computer_ui_find",
            description=(
                "按名称、控件类型、AutomationId 或类名查找模型电脑窗口中的控件，返回元素路径与坐标。"
                "max_results 可到 500。labels=true 时返回紧凑的控件名称列表（| 分隔），"
                "适合一次拿到窗口里全部按钮/菜单名称，再交给 computer_ui_act action=click_many "
                "批量点击。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "hwnd": {"type": "integer"}, "name": {"type": "string"},
                    "control_type": {"type": "string"}, "automation_id": {"type": "string"},
                    "class_name": {"type": "string"}, "exact": {"type": "boolean"},
                    "depth": {"type": "integer", "minimum": 1, "maximum": 6},
                    "max_results": {"type": "integer", "minimum": 1, "maximum": 500},
                    "labels": {"type": "boolean",
                               "description": "只返回紧凑名称列表，省略大量节点详情"},
                },
                "required": ["hwnd"],
            },
            handler=ui_find, read_only=True, tag="computer", activity="查找模型电脑控件",
        ),
        Tool(
            name="computer_ui_act",
            description=(
                "对模型电脑内控件执行 click/double_click/right_click/focus/invoke/"
                "set_text/send_keys；所有输入发生在虚拟机内部，不占用宿主键鼠。"
                "action=click_many 时按 targets 顺序（控件名称或元素路径，支持列表或 "
                "\"a,b,c\" 字符串）通过 UI 树解析真实位置并高速连续点击，返回 "
                "clicks_per_minute；名称来自 computer_ui_find labels=true。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "hwnd": {"type": "integer"}, "path": {"type": "string"},
                    "action": {"type": "string", "enum": [
                        "click", "double_click", "right_click", "focus",
                        "invoke", "set_text", "send_keys", "click_many"]},
                    "text": {"type": "string"}, "keys": {"type": "string"},
                    "targets": {
                        "description": "click_many 的目标顺序：控件名称/路径数组，或逗号分隔字符串",
                    },
                    "by": {"type": "string", "enum": ["auto", "name", "path"]},
                    "interval_ms": {"type": "number"},
                    "settle_ms": {"type": "number"},
                    "hold_ms": {"type": "number"},
                    **capture_props,
                },
                "required": ["hwnd", "action"],
            },
            handler=ui_act, tag="computer", activity="操作模型电脑界面",
        ),
        Tool(
            name="computer_browser",
            description=(
                "模型电脑内浏览器（Edge/Chrome）网页自动化：open 打开网址或本地 HTML；"
                "status 查看状态；snapshot 一次返回当前页面可点击元素的紧凑 labels 或完整坐标，"
                "detail=full 的 items[].level 标出 role=treeitem/aria-level 树的层级（父子关系），"
                "并列同级项交给 click_many 一次批量点击；read_text=true 时同时返回当前视口可见文字"
                "（适合阅读文档/文章，配合 key 翻页滚动）；"
                "click/click_many 通过浏览器真实输入管线按顺序点击（items 可为标签、nx 引用"
                "或 \"x,y\"，返回 clicks_per_minute，可带 after_eval 读取页面计数）；"
                "type 输入文本；key 发送按键；eval 执行 JS 读取页面；navigate 跳转；close 关闭。"
                "适合需要完整 DOM 结构或大量网页元素的真实任务；原生应用请用 ui_*/pointer。"
                "key/click/click_many/eval 支持 capture=true 在动作后同一调用内返回最新画面；"
                "网页游戏优先用 eval 读取紧凑文本状态（远快于截图）并配合 key 操作。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": [
                        "open", "status", "snapshot", "click", "click_many",
                        "type", "key", "eval", "navigate", "close"],
                        "description": "浏览器动作"},
                    "url": {"type": "string", "description": "open/navigate 的网址或本地 HTML 路径"},
                    "pattern": {"type": "string", "description": "snapshot 按文本正则过滤"},
                    "detail": {"type": "string", "enum": ["auto", "compact", "full"]},
                    "max": {"type": "integer", "minimum": 1, "maximum": 2000},
                    "read_text": {"type": "boolean",
                                  "description": "snapshot 同时返回当前视口可见文字"},
                    "max_text": {"type": "integer", "minimum": 500, "maximum": 8000},
                    "target": {"type": "string", "description": "click 的目标：文本、nx 引用或 x,y"},
                    "x": {"type": "integer"}, "y": {"type": "integer"},
                    "items": {
                        "description": "click_many 的点击顺序：标签/nx 引用/坐标数组或逗号分隔字符串",
                    },
                    "method": {"type": "string", "enum": ["input", "dom"],
                               "description": "input 为真实鼠标事件（默认），dom 为元素 click()"},
                    "after_eval": {"type": "string", "description": "点击后执行的 JS 表达式"},
                    "text": {"type": "string"}, "submit": {"type": "boolean"},
                    "key": {"type": "string"}, "expression": {"type": "string"},
                    "delay_ms": {"type": "number"}, "hold_ms": {"type": "number"},
                    **capture_props,
                },
                "required": ["action"],
            },
            handler=browser_guest, tag="computer", activity="操作模型电脑浏览器",
        ),
        Tool(
            name="computer_wait",
            description=(
                "在模型电脑内等待条件满足再返回，避免反复轮询：file 等文件出现；"
                "title 等标题包含该文字的窗口出现；hwnd+name/control_type 等界面控件出现。"
                "gone=true 时等其消失。timeout 默认 10 秒、最多 60 秒。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "file": {"type": "string"}, "title": {"type": "string"},
                    "hwnd": {"type": "integer"}, "name": {"type": "string"},
                    "control_type": {"type": "string"},
                    "gone": {"type": "boolean"},
                    "depth": {"type": "integer", "minimum": 1, "maximum": 6},
                    "timeout": {"type": "number", "minimum": 0.1, "maximum": 60},
                },
            },
            handler=wait_guest, read_only=True, tag="computer",
            activity="等待电脑状态",
        ),
        Tool(
            name="computer_screenshot",
            description=(
                "截取模型电脑全屏或指定窗口。图像作为本轮观察返回，不写入长期对话记录；"
                "临时截图随电脑关闭删除。max_width/quality 可降低单帧体积，适合连续观察；"
                "region=[x,y,w,h] 只截取目标区域（如游戏棋盘），减少图像体积与识别耗时。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "hwnd": {"type": "integer"},
                    "inline": {"type": "boolean", "description": "默认 true"},
                    "max_width": {"type": "integer", "minimum": 320, "maximum": 1920},
                    "quality": {"type": "integer", "minimum": 30, "maximum": 95},
                    "region": {
                        "description": "可选裁剪区域：[x,y,w,h] 或 \"x,y,w,h\"（模型电脑屏幕像素）",
                    },
                },
            },
            handler=screenshot, read_only=True, tag="computer", activity="截取模型电脑画面",
        ),
        Tool(
            name="computer_reflex",
            description=(
                "通用高速交互循环：在一个调用内反复执行「看当前画面 → 模型输出动作 → 客户机执行并"
                "抓下一帧」。适合需要连续点击大量目标、屏幕上有很多需要逐个点击/选择的部分、"
                "连续按键或逐项核对等必须每步看最新画面的任务。首 token 慢由多波并发对冲掩盖："
                "按 wave（默认 16 路）分波、每 wave_ms（默认 15ms）投入一波，最多 hedge 路（默认 32），"
                "最先返回合法动作即采用并切断其余慢连接，再在客户机内一次请求完成"
                "\"执行动作 + 等待重绘 + 抓下一帧\"；稳定输出快由 ahead 利用：一次响应可预测多步"
                "（一行动作），工具逐步执行并抓帧校验，画面无变化就丢弃剩余预测重新看画面。"
                "每一步仍由模型看当前画面决定，不是预置坐标瞬点。"
                "control=grid + rows/cols：目标按规则网格排列时按行优先编号 1..rows*cols，模型输出格号；"
                "control=click：模型输出 0-1000 归一化坐标 x y；control=keys + choices：模型输出单字符令牌。"
                "用 region 裁剪目标区域、max_width 控制小图宽度（默认 384）可进一步提速；"
                "max_steps/stall_steps 可让完成或画面持续不变时自动停止。"
                "返回 steps、actions_per_minute、耗时、用量与最后一帧画面。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "goal": {"type": "string", "description": "要达成的目标（简短明确）"},
                    "control": {"type": "string", "enum": ["keys", "grid", "click"]},
                    "choices": {
                        "type": "object",
                        "description": "keys 模式的 令牌→按键 映射，单字符令牌最快",
                    },
                    "rows": {"type": "integer", "minimum": 2, "maximum": 16},
                    "cols": {"type": "integer", "minimum": 2, "maximum": 16},
                    "region": {
                        "description": "可选裁剪区域：[x,y,w,h] 或 \"x,y,w,h\"（模型电脑屏幕像素）",
                    },
                    "max_width": {"type": "integer", "minimum": 128, "maximum": 1024},
                    "quality": {"type": "integer", "minimum": 30, "maximum": 90},
                    "duration_ms": {"type": "integer", "minimum": 1000, "maximum": 120000},
                    "max_steps": {"type": "integer", "minimum": 0},
                    "settle_ms": {"type": "number", "minimum": 0, "maximum": 500},
                    "hedge": {"type": "integer", "minimum": 1, "maximum": 80},
                    "wave": {"type": "integer", "minimum": 1, "maximum": 80,
                             "description": "每波请求数，默认 16"},
                    "wave_ms": {"type": "number", "minimum": 0, "maximum": 200,
                                "description": "相邻两波间隔毫秒，默认 15"},
                    "ahead": {
                        "type": "integer", "minimum": 1, "maximum": 16,
                        "description": ("每次模型响应预测的动作步数，默认 1。屏幕上多个后续目标都能从"
                                        "当前画面确定时设 2~8：一次输出多步（利用模型稳定输出快的优势），"
                                        "工具逐步执行并每步抓帧，画面无变化就丢弃剩余预测重新决策。"
                                        "下一步依赖随机画面变化时保持 1。"),
                    },
                    "stall_steps": {
                        "type": "integer", "minimum": 0, "maximum": 60,
                        "description": "连续多少步画面完全不变后自动停止，0 为关闭",
                    },
                },
                "required": ["goal", "control"],
            },
            handler=reflex, tag="computer", activity="极速连续操作",
        ),
        Tool(
            name="computer_write_output",
            description="把文本结果写入本次电脑 out 目录；需要保留时再调用 computer_export。",
            parameters={
                "type": "object",
                "properties": {
                    "name": {"type": "string"}, "content": {"type": "string"},
                },
                "required": ["content"],
            },
            handler=write_report, tag="computer", activity="写入电脑输出文件",
        ),
        Tool(
            name="computer_read_output",
            description="读取本次电脑 out 目录中的文本文件；只能访问该目录。",
            parameters={
                "type": "object",
                "properties": {
                    "relative": {"type": "string"}, "limit": {"type": "integer"},
                },
                "required": ["relative"],
            },
            handler=read_output, read_only=True, tag="computer", activity="读取电脑输出",
        ),
        Tool(
            name="computer_export",
            description="经用户确认后，把本次 out 中的报告、日志和截图导出到宿主目录；这是唯一持久化出口。",
            parameters={
                "type": "object",
                "properties": {"destination": {"type": "string"}},
                "required": ["destination"],
            },
            handler=export_output, needs_confirm=True,
            tag="computer", activity="导出电脑文件",
        ),
        Tool(
            name="computer_stop",
            description=(
                "关闭模型电脑并删除本次系统改动、项目副本、截图和请求队列。"
                "目录被系统短暂占用时会自动在后台重试清理并返回 cleaning=true，"
                "不需要用户手动操作；已显式导出的文件不受影响。"
            ),
            parameters=common, handler=stop, needs_confirm=True,
            tag="computer", activity="关闭并清理模型电脑",
        ),
    ]
    for tool in tools:
        reg.add(tool)

    # 旧名称仅用于历史会话/第三方插件兼容，不作为新能力重复展示给模型。
    aliases = {
        "sandbox_status": status, "sandbox_preflight": preflight,
        "sandbox_enable": enable, "sandbox_start": start, "sandbox_stop": stop,
        "sandbox_exec": exec_guest, "sandbox_ui_windows": ui_windows,
        "sandbox_ui_tree": ui_tree, "sandbox_ui_find": ui_find,
        "sandbox_ui_act": ui_act, "sandbox_screenshot": screenshot,
        "sandbox_write_report": write_report, "sandbox_read_output": read_output,
        "sandbox_export": export_output,
    }
    primary = {tool.name: tool for tool in tools}
    for old_name, handler in aliases.items():
        new_name = old_name.replace("sandbox_", "computer_", 1)
        if new_name not in primary:
            continue
        template = primary[new_name]
        reg.add(Tool(
            name=old_name,
            description=f"兼容别名，请使用 {new_name}。",
            parameters=template.parameters, handler=handler,
            needs_confirm=template.needs_confirm, tag="computer-hidden",
            read_only=template.read_only, control=False,
            activity=template.activity, hidden=True,
        ))
