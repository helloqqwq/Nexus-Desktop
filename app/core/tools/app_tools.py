"""应用级工具：打开文件/网页、截图、待办清单。"""
from __future__ import annotations

import base64
import csv
import io
import os
import subprocess
import time
from pathlib import Path

from ..config import Config
from ..safety import Safety
from .registry import Registry, Tool

OPEN_EXT = {
    ".txt", ".md", ".html", ".htm", ".pdf", ".csv", ".png", ".jpg", ".jpeg",
    ".gif", ".webp", ".docx", ".xlsx", ".pptx", ".mp4", ".mp3",
}
SCREENSHOT_MAX_B64 = 3 * 1024 * 1024
# 内联截图给模型观察用：压缩为 JPEG 并限制长边，避免整屏 PNG 的 base64 撑爆上下文。
SCREENSHOT_INLINE_MAX_SIDE = 1600
SCREENSHOT_INLINE_QUALITY = 82

# 允许直接启动的常用程序；不开放任意可执行文件，避免变成命令执行入口
APPS = {
    "notepad": ("记事本", ["notepad.exe"]),
    "calc": ("计算器", ["calc.exe"]),
    "paint": ("画图", ["mspaint.exe"]),
    "explorer": ("文件资源管理器", ["explorer.exe"]),
    "control": ("控制面板", ["control.exe"]),
    "settings": ("系统设置", ["ms-settings:"]),
    "taskmgr": ("任务管理器", ["taskmgr.exe"]),
}


def _window_for(pid: int, label: str, timeout: float = 1.6) -> dict:
    """启动后快速定位真实窗口：用 Win32 枚举顶层窗口（毫秒级，无 UIA 遍历开销）。

    应用别名/UWP 会让 Popen 的 pid 立刻失效，所以同时按进程号与标题关键字匹配；
    拿不到就尽快返回，把确认交给后续 ui_windows，避免启动较慢的应用时阻塞数秒。
    """
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    try:
        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        user32.IsWindowVisible.restype = wintypes.BOOL
        user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        user32.GetWindowTextLengthW.restype = ctypes.c_int
        user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetWindowTextW.restype = ctypes.c_int
        user32.GetWindowThreadProcessId.argtypes = [
            wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.GetWindowLongW.restype = ctypes.c_long
        user32.EnumWindows.argtypes = [ctypes.c_void_p, wintypes.LPARAM]
        user32.EnumWindows.restype = wintypes.BOOL
        cb_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    except Exception:
        return {}
    started = time.time()
    label_hit: dict = {}
    while time.time() - started < timeout:
        hits: dict = {}

        def _callback(hwnd, _lparam):
            try:
                if not user32.IsWindowVisible(hwnd):
                    return True
                if user32.GetWindowLongW(hwnd, -20) & 0x00000080:  # 跳过工具窗口
                    return True
                n = user32.GetWindowTextLengthW(hwnd)
                if n <= 0:
                    return True
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                title = buf.value.strip()
                if not title:
                    return True
                wpid = wintypes.DWORD(0)
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(wpid))
                wpid_v = int(wpid.value)
                if pid and wpid_v == pid:
                    hits["pid"] = {"pid": wpid_v, "hwnd": int(hwnd), "title": title}
                    return False
                if label and label in title:
                    prev = hits.get("label")
                    # 优先标题更短的主窗口，避免命中子面板
                    if prev is None or len(title) < len(prev["title"]):
                        hits["label"] = {"pid": wpid_v, "hwnd": int(hwnd), "title": title}
            except Exception:
                pass
            return True

        try:
            user32.EnumWindows(cb_type(_callback), 0)
        except Exception:
            pass
        if hits.get("pid"):
            return hits["pid"]
        if hits.get("label"):
            if not label_hit:
                label_hit = hits["label"]
            if not pid or time.time() - started > 0.35:
                return hits["label"]
        time.sleep(0.12)
    return label_hit


APP_HINTS = {
    "notepad": ("notepad",),
    "calc": ("calculator",),
    "paint": ("mspaint", "paint"),
    "explorer": ("explorer",),
    "control": ("control",),
    "settings": ("systemsettings", "settings"),
    "taskmgr": ("taskmgr",),
}


def _pids() -> dict[int, str]:
    """当前进程表（pid → 进程名），用于识别启动后新增的应用进程。"""
    try:
        out = subprocess.run(
            ["tasklist", "/fo", "csv", "/nh"],
            capture_output=True, timeout=20, creationflags=0x08000000,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return {}
    text = out.decode("mbcs", "replace")
    result: dict[int, str] = {}
    for row in csv.reader(io.StringIO(text)):
        if len(row) >= 2:
            try:
                result[int(row[1])] = row[0]
            except ValueError:
                continue
    return result


def _app_process(before: dict[int, str], app: str) -> tuple[int, str]:
    """在启动前后的进程差集里找应用本体；认不出就返回空，避免误报。"""
    after = _pids()
    hints = APP_HINTS.get(app, ())
    for pid, name in after.items():
        if pid in before or pid == os.getpid():
            continue
        low = name.lower()
        if any(h in low for h in hints):
            return pid, name
    return 0, ""


_START_MENU_CACHE = {"at": 0.0, "items": []}


def _start_menu_apps() -> list[dict]:
    """扫描开始菜单快捷方式（用户 + 公共），用于按名称查找并打开已安装程序。"""
    now = time.time()
    cached = _START_MENU_CACHE
    if cached["items"] and now - cached["at"] < 60.0:
        return cached["items"]
    roots = []
    for env in ("APPDATA", "PROGRAMDATA"):
        base = os.environ.get(env)
        if base:
            roots.append(Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
    items: list[dict] = []
    seen: set[str] = set()
    for root in roots:
        if not root.is_dir():
            continue
        try:
            for path in root.rglob("*"):
                if path.suffix.lower() not in (".lnk", ".url", ".appref-ms"):
                    continue
                if not path.is_file():
                    continue
                name = path.stem.strip()
                key = name.lower()
                if not name or key in seen:
                    continue
                seen.add(key)
                items.append({"name": name, "path": str(path)})
        except OSError:
            continue
    items.sort(key=lambda item: item["name"].lower())
    _START_MENU_CACHE["at"] = now
    _START_MENU_CACHE["items"] = items
    return items


def _app_list_hits(keyword: str = "") -> list[dict]:
    """按关键字匹配开始菜单程序（精确匹配优先，其次包含匹配）。"""
    keyword = str(keyword or "").strip().lower()
    items = _start_menu_apps()
    if keyword:
        exact = [it for it in items if it["name"].lower() == keyword]
        part = [it for it in items if keyword in it["name"].lower() and it not in exact]
        hits = exact + part
    else:
        hits = items
    return hits[:80]


def _app_launch_impl(name: str = "", query: str = "") -> dict:
    """启动内置程序或开始菜单程序；返回与 app_launch 工具一致的结果字典。"""
    name = str(name or "").strip().lower()
    query = str(query or "").strip()
    shortcut = ""
    cmd: list[str] = []
    item = APPS.get(name) if name else None
    if item:
        label, cmd = item
    elif query:
        hits = _app_list_hits(query)
        q = query.lower()
        exact = [it for it in hits if it["name"].lower() == q]
        part = [it for it in hits if q in it["name"].lower() and it not in exact]
        chosen = exact or part
        if not chosen:
            return {"ok": False, "error": f"开始菜单中没有找到「{query}」",
                    "hint": "先用 app_list(keyword=...) 查看已安装程序名称。"}
        if len(chosen) > 1:
            names = "、".join(it["name"] for it in chosen[:8])
            return {"ok": False, "error": f"「{query}」匹配到多个程序：{names}",
                    "hint": "用更完整的程序名称重试，或 app_list(keyword=...) 确认名称。"}
        label, shortcut = chosen[0]["name"], chosen[0]["path"]
    else:
        return {"ok": False,
                "error": f"缺少 app 或 name。内置程序：{', '.join(sorted(APPS))}；"
                         "其它程序先用 app_list(keyword=...) 查名称。"}
    before = _pids()
    launcher_pid = 0
    try:
        if shortcut:
            os.startfile(shortcut)  # noqa: S606 - 仅打开开始菜单快捷方式
        elif name == "settings":
            os.startfile(cmd[0])  # noqa: S606 - 打开系统设置页
        else:
            proc = subprocess.Popen(cmd)
            launcher_pid = proc.pid
    except OSError as e:
        return {"ok": False, "error": f"启动失败：{e}"}
    hit = _window_for(launcher_pid, label)
    hwnd = int(hit.get("hwnd") or 0)
    title = str(hit.get("title") or "")
    window_pid = int(hit.get("pid") or 0)
    app_pid, app_name = _app_process(before, name)
    if app_pid:
        pid, kind, verified = app_pid, "app", True
    elif window_pid:
        pid, kind, verified = window_pid, "window_host", False
    else:
        pid, kind, verified = launcher_pid or window_pid, "shortcut" if shortcut else "launcher", False
    result = {
        "ok": True,
        "app": name or label,
        "label": label,
        "pid": pid,
        "pid_kind": kind,
        "pid_verified": verified,
        "app_pid": app_pid or None,
        "app_process": app_name or None,
        "window_pid": window_pid or None,
        "hwnd": hwnd,
        "title": title,
        "output": f"已打开{label}（pid {pid}，hwnd {hwnd}）" if hwnd else f"已打开{label}",
    }
    if not verified:
        result["hint"] = (
            "pid 不是应用本体：它是承载窗口的进程" if window_pid else
            ("通过开始菜单快捷方式启动" if shortcut else "pid 可能只是启动器进程")
        ) + "；需要结束程序时请用 app_process 或按窗口标题定位。"
    return result


def register(reg: Registry, config: Config, safety: Safety) -> None:
    def app_open(args: dict) -> dict:
        target = str(args.get("path") or "").strip()
        if not target:
            return {"ok": False, "error": "缺少 path"}
        low = target.lower()
        if low.startswith(("http://", "https://")):
            os.startfile(target)  # noqa: S606 - 用户确认后打开浏览器
            safety.audit("app_open", {"url": target})
            return {"ok": True, "opened": target, "type": "url"}
        path = safety.resolve(target, for_write=False)
        if not path.exists():
            return {"ok": False, "error": f"文件不存在：{path}"}
        if path.suffix.lower() not in OPEN_EXT:
            return {"ok": False, "error": f"出于安全考虑，不打开该类型文件：{path.suffix}"}
        os.startfile(str(path))  # noqa: S606
        safety.audit("app_open", {"path": str(path)})
        return {"ok": True, "opened": str(path), "type": "file"}

    def app_list(args: dict) -> dict:
        keyword = str(args.get("keyword") or "").strip().lower()
        hits = _app_list_hits(keyword)
        safety.audit("app_list", {"keyword": keyword, "count": len(hits)})
        if not hits:
            return {"ok": True, "count": 0, "items": [],
                    "output": f"没有找到匹配「{keyword}」的已安装程序" if keyword else "没有找到开始菜单程序"}
        names = "、".join(it["name"] for it in hits[:30])
        return {
            "ok": True, "count": len(hits), "items": hits,
            "output": f"找到 {len(hits)} 个程序：{names}",
            "hint": "用 app_launch(name=程序名称) 打开对应程序。",
        }

    def app_launch(args: dict) -> dict:
        name = str(args.get("app") or "").strip().lower()
        query = str(args.get("name") or "").strip()
        result = _app_launch_impl(name, query)
        if result.get("ok"):
            safety.audit("app_launch", {"app": result.get("app"), "pid": result.get("pid"),
                                        "kind": result.get("pid_kind"),
                                        "hwnd": result.get("hwnd"),
                                        "verified": result.get("pid_verified")})
        return result

    def screenshot_capture(args: dict) -> dict:
        try:
            from PIL import ImageGrab
        except ImportError:
            return {"ok": False, "error": "缺少截图组件（Pillow）"}
        try:
            img = ImageGrab.grab(all_screens=True)
        except OSError as e:
            return {"ok": False, "error": f"截图失败：{e}"}
        folder = config.output_dir / "screenshots"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"shot_{time.strftime('%Y%m%d_%H%M%S')}.png"
        img.save(path, "PNG")
        safety.audit("screenshot", {"path": str(path), "size": img.size})
        from .. import audit as runtime_audit
        runtime_audit.event("screenshot", "capture", width=img.width, height=img.height,
                             saved=True, inline=bool(args.get("inline")))
        result = {"ok": True, "path": str(path), "width": img.size[0], "height": img.size[1]}
        if args.get("inline"):
            thumb = img.convert("RGB")
            thumb.thumbnail((SCREENSHOT_INLINE_MAX_SIDE, SCREENSHOT_INLINE_MAX_SIDE))
            buf = io.BytesIO()
            thumb.save(buf, "JPEG", quality=SCREENSHOT_INLINE_QUALITY, optimize=True)
            data = buf.getvalue()
            if len(data) <= SCREENSHOT_MAX_B64:
                result["image_base64"] = base64.b64encode(data).decode("ascii")
                result["image_mime"] = "image/jpeg"
                result["inline_width"], result["inline_height"] = thumb.size
        return result

    def todo_write(args: dict) -> dict:
        raw = args.get("items") or []
        items = []
        for it in raw:
            if isinstance(it, str):
                items.append({"text": it, "status": "pending"})
            elif isinstance(it, dict) and it.get("text"):
                status = it.get("status") if it.get("status") in ("pending", "doing", "done") else "pending"
                items.append({"text": str(it["text"])[:300], "status": status})
        if not items:
            return {"ok": False, "error": "items 为空"}
        return {"ok": True, "items": items[:30]}

    reg.add(Tool(
        name="app_open",
        description="用系统默认程序打开文件或网页（需要用户确认）。",
        parameters={
            "type": "object",
            "properties": {"path": {"type": "string", "description": "本地文件路径或 http(s) 网址"}},
            "required": ["path"],
        },
        handler=app_open,
        needs_confirm=True,
        tag="app",
    ))
    reg.add(Tool(
        name="app_launch",
        description=(
            "打开程序（需要用户确认）：内置 app 可选 notepad 记事本、calc 计算器、paint 画图、"
            "explorer 文件资源管理器、control 控制面板、settings 系统设置、taskmgr 任务管理器；"
            "其它应用先用 app_list(keyword=关键字) 查到开始菜单里的程序名称，再用 name 打开。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "app": {
                    "type": "string",
                    "enum": sorted(APPS),
                    "description": "要打开的内置程序",
                },
                "name": {
                    "type": "string",
                    "description": "开始菜单中的程序名称（app_list 查到的 name，支持部分匹配）",
                },
            },
        },
        handler=app_launch,
        needs_confirm=True,
        tag="app",
    ))
    reg.add(Tool(
        name="app_list",
        description=(
            "列出已安装程序（读取开始菜单快捷方式），可按 keyword 过滤名称；"
            "找到名称后用 app_launch(name=名称) 打开。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "keyword": {"type": "string", "description": "程序名称关键字，可省略"},
            },
        },
        handler=app_list,
        read_only=True,
        tag="app",
    ))
    reg.add(Tool(
        name="screenshot_capture",
        description="截取当前屏幕并保存为图片，用于分析屏幕上的报错或界面。",
        parameters={
            "type": "object",
            "properties": {"inline": {"type": "boolean", "description": "是否把图片数据一并返回"}},
        },
        handler=screenshot_capture,
        tag="app",
    ))
    reg.add(Tool(
        name="todo_write",
        description=(
            "维护本次任务的待办清单（用户展开思考时可见），并按清单顺序执行工作。"
            "开始一项前把该项状态标为 doing；一项完成后立刻再次调用 todo_write "
            "把该项状态标为 done，不要忘记标记完成，再开始下一项。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "text": {"type": "string"},
                            "status": {"type": "string", "enum": ["pending", "doing", "done"]},
                        },
                        "required": ["text"],
                    },
                }
            },
            "required": ["items"],
        },
        handler=todo_write,
        tag="app",
    ))
