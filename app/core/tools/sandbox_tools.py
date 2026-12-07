"""模型电脑的普通工具组。

这些工具不进入 Agent 的宿主电脑控制模式（Tool.control 始终为 False），
因此不会显示宿主光晕、屏蔽用户键鼠或限制同一轮只能调用桌面工具。
旧 sandbox_* 名称仅作为兼容别名保留，不再写入系统提示。
"""
from __future__ import annotations

from pathlib import Path

from ..config import Config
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

    def files_guest(args: dict) -> dict:
        return manager().request("files", args, timeout=60)

    def pointer_guest(args: dict) -> dict:
        return manager().request("pointer_act", args, timeout=45)

    def keyboard_guest(args: dict) -> dict:
        return manager().request("keyboard_act", args, timeout=45)

    def ui_windows(args: dict) -> dict:
        return manager().request("ui_windows", {}, timeout=45)

    def ui_tree(args: dict) -> dict:
        return manager().request("ui_tree", args, timeout=45)

    def ui_find(args: dict) -> dict:
        return manager().request("ui_find", args, timeout=45)

    def ui_act(args: dict) -> dict:
        return manager().request("ui_act", args, timeout=60)

    def screenshot(args: dict) -> dict:
        return manager().screenshot(args)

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
                "按屏幕坐标直接控制模型电脑鼠标，适合画布、游戏、自绘界面或没有 UIA 控件的区域。"
                "action=move/click/double_click/right_click/down/up/wheel/drag；"
                "x/y 为起点，drag 还需要 x2/y2，wheel 可传 delta。输入只进入虚拟机。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": [
                        "move", "click", "double_click", "right_click",
                        "down", "up", "wheel", "drag"]},
                    "x": {"type": "integer"}, "y": {"type": "integer"},
                    "x2": {"type": "integer"}, "y2": {"type": "integer"},
                    "delta": {"type": "integer", "description": "滚轮量，默认 -120"},
                    "steps": {"type": "integer", "minimum": 2, "maximum": 60},
                },
                "required": ["action", "x", "y"],
            },
            handler=pointer_guest, tag="computer", activity="操作模型电脑指针",
        ),
        Tool(
            name="computer_keyboard",
            description=(
                "向模型电脑前台窗口发送全局键盘快捷键，无需 UI 元素路径。"
                "例如 win+r、ctrl+shift+esc、alt+f4、enter、esc、tab；多个组合用空格分隔，"
                "最多 12 个。只在虚拟机内生效。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "keys": {"type": "string", "description": "快捷键，如 win+r 或 ctrl+shift+esc"},
                },
                "required": ["keys"],
            },
            handler=keyboard_guest, tag="computer", activity="发送电脑快捷键",
        ),
        Tool(
            name="computer_ui_windows",
            description="列出模型电脑内的可见窗口和 hwnd，不枚举宿主窗口。",
            parameters=common, handler=ui_windows, read_only=True,
            tag="computer", activity="查看模型电脑窗口",
        ),
        Tool(
            name="computer_ui_tree",
            description="读取模型电脑指定窗口的 UI 树，返回元素 path、类型、名称、坐标和状态。",
            parameters={
                "type": "object",
                "properties": {
                    "hwnd": {"type": "integer"}, "path": {"type": "string"},
                    "depth": {"type": "integer", "minimum": 1, "maximum": 6},
                    "max_nodes": {"type": "integer", "minimum": 20, "maximum": 200},
                },
                "required": ["hwnd"],
            },
            handler=ui_tree, read_only=True, tag="computer", activity="读取模型电脑界面",
        ),
        Tool(
            name="computer_ui_find",
            description="按名称、控件类型、AutomationId 或类名查找模型电脑窗口中的控件。",
            parameters={
                "type": "object",
                "properties": {
                    "hwnd": {"type": "integer"}, "name": {"type": "string"},
                    "control_type": {"type": "string"}, "automation_id": {"type": "string"},
                    "class_name": {"type": "string"}, "exact": {"type": "boolean"},
                    "depth": {"type": "integer", "minimum": 1, "maximum": 6},
                    "max_results": {"type": "integer", "minimum": 1, "maximum": 30},
                },
                "required": ["hwnd"],
            },
            handler=ui_find, read_only=True, tag="computer", activity="查找模型电脑控件",
        ),
        Tool(
            name="computer_ui_act",
            description=(
                "对模型电脑内控件执行 click/double_click/right_click/focus/invoke/"
                "set_text/send_keys。所有输入发生在虚拟机内部，不占用宿主键鼠。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "hwnd": {"type": "integer"}, "path": {"type": "string"},
                    "action": {"type": "string", "enum": [
                        "click", "double_click", "right_click", "focus",
                        "invoke", "set_text", "send_keys"]},
                    "text": {"type": "string"}, "keys": {"type": "string"},
                },
                "required": ["hwnd", "path", "action"],
            },
            handler=ui_act, tag="computer", activity="操作模型电脑界面",
        ),
        Tool(
            name="computer_screenshot",
            description=(
                "截取模型电脑全屏或指定窗口。图像作为本轮观察返回，不写入长期对话记录；"
                "临时截图随电脑关闭删除。"
            ),
            parameters={
                "type": "object",
                "properties": {
                    "hwnd": {"type": "integer"},
                    "inline": {"type": "boolean", "description": "默认 true"},
                },
            },
            handler=screenshot, read_only=True, tag="computer", activity="截取模型电脑画面",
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
