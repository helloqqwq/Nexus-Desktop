"""电脑操作工具：基于 Windows UI Automation（UI 树）。

设计要点：
- 只暴露「窗口句柄 + 元素路径」这种稳定引用，每次操作重新解析，避免控件对象失效。
- 读操作（ui_windows/ui_tree/ui_find）不需要确认；写操作（ui_act）必须由用户确认。
- 拒绝操作 UAC、安全中心、凭据管理器等安全桌面，以及 Nexus 自己的窗口。
"""
from __future__ import annotations

import ctypes
import os
import re
import threading
import time
from ctypes import wintypes

from ..config import Config
from ..safety import Safety
from .registry import Registry, Tool

MAX_WINDOWS = 40
MAX_TREE_NODES = 400
MAX_FIND_NODES = 6000
MAX_TEXT = 2000
MAX_OUTPUT = 6000
READ_DEPTH = 6
TREE_MAX_DEPTH = 12
MAP_MAX_DEPTH = 16
TREE_OUTPUT_CHARS = 3400
MAP_OUTPUT_CHARS = 3300
ACTION_TYPES = frozenset({
    "button", "hyperlink", "menuitem", "listitem", "tabitem", "edit",
    "checkbox", "radiobutton", "splitbutton", "treeitem", "combobox",
    "slider", "spinner", "togglebutton",
})

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
SW_RESTORE = 9

# 这些进程/窗口属于系统安全边界，绝不自动化操作
CRITICAL_PROCESSES = {
    "consent.exe", "logonui.exe", "winlogon.exe", "csrss.exe", "lsass.exe",
    "services.exe", "securityhealthservice.exe", "smartscreen.exe",
}
CRITICAL_TITLES = (
    "用户账户控制", "user account control", "windows 安全中心", "windows security",
    "windows defender", "凭据管理器", "credential manager", "安全桌面",
)
BLOCKED_CLASSES = {"Credential Dialog Xaml Host"}

# 允许发送的按键，覆盖日常操作，不提供 Win / Alt+F4 等危险组合
KEY_MAP = {
    "enter": "{Enter}", "tab": "{Tab}", "esc": "{Esc}", "space": " ",
    "up": "{Up}", "down": "{Down}", "left": "{Left}", "right": "{Right}",
    "home": "{Home}", "end": "{End}", "pgup": "{PageUp}", "pgdn": "{PageDown}",
    "backspace": "{Back}", "delete": "{Delete}",
    "ctrl+a": "{Ctrl}a", "ctrl+c": "{Ctrl}c", "ctrl+v": "{Ctrl}v",
    "ctrl+s": "{Ctrl}s", "ctrl+z": "{Ctrl}z", "ctrl+y": "{Ctrl}y",
}

_lock = threading.RLock()
_control_release = None


def set_control_release(fn) -> None:
    """由桌面外壳注入：把屏幕控制权交还给用户。"""
    global _control_release
    _control_release = fn


# ---------------- 基础辅助 ----------------
def _uia():
    """在调用线程初始化 COM 后返回 uiautomation 模块。"""
    try:
        import comtypes

        comtypes.CoInitialize()
    except Exception:
        pass  # 已初始化或公寓模型不同，继续尝试
    import uiautomation as auto

    auto.SetGlobalSearchTimeout(1.2)
    return auto


def _proc_name(pid: int) -> str:
    if not pid:
        return ""
    kernel32 = ctypes.windll.kernel32
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
    ]
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value)
    finally:
        kernel32.CloseHandle(handle)
    return ""


def _rect(ctrl) -> list[int]:
    try:
        r = ctrl.BoundingRectangle
        return [int(r.left), int(r.top), int(r.right) - int(r.left), int(r.bottom) - int(r.top)]
    except Exception:
        return [0, 0, 0, 0]


class _WINDOWPLACEMENT(ctypes.Structure):
    _fields_ = [
        ("length", ctypes.c_uint),
        ("flags", ctypes.c_uint),
        ("showCmd", ctypes.c_uint),
        ("ptMinPosition", wintypes.POINT),
        ("ptMaxPosition", wintypes.POINT),
        ("rcNormalPosition", wintypes.RECT),
    ]


def _placement_rect(hwnd: int) -> list[int]:
    """最小化窗口的 UIA 矩形是 0 或屏幕外，用 GetWindowPlacement 取还原后的位置。"""
    wp = _WINDOWPLACEMENT()
    wp.length = ctypes.sizeof(_WINDOWPLACEMENT)
    try:
        if ctypes.windll.user32.GetWindowPlacement(hwnd, ctypes.byref(wp)):
            r = wp.rcNormalPosition
            return [int(r.left), int(r.top), int(r.right - r.left), int(r.bottom - r.top)]
    except OSError:
        pass
    return [0, 0, 0, 0]


def _type_name(ctrl) -> str:
    raw = getattr(ctrl, "ControlTypeName", "") or ""
    return raw[:-7] if raw.endswith("Control") else raw


def _children(ctrl) -> list:
    try:
        return list(ctrl.GetChildren())
    except Exception:
        return []


def _foreground() -> int:
    try:
        return int(ctypes.windll.user32.GetForegroundWindow() or 0)
    except OSError:
        return 0


def _critical_reason(title: str, proc: str, cls: str) -> str:
    low_title = (title or "").lower()
    low_proc = (proc or "").lower()
    if low_proc in CRITICAL_PROCESSES:
        return f"系统安全进程 {proc}"
    if any(word in low_title for word in CRITICAL_TITLES):
        return f"系统安全窗口「{title}」"
    if cls in BLOCKED_CLASSES:
        return "系统凭据对话框"
    return ""


def _check_root(root) -> None:
    """校验目标窗口是否允许操作。"""
    try:
        title = (root.Name or "").strip()
        cls = root.ClassName or ""
        pid = int(root.ProcessId or 0)
    except Exception as e:
        raise PermissionError(f"无法识别目标窗口：{e}") from e
    if pid and pid == os.getpid():
        raise PermissionError("Nexus 不会操作自己的窗口")
    reason = _critical_reason(title, _proc_name(pid), cls)
    if reason:
        raise PermissionError(f"出于安全考虑，不操作该窗口：{reason}")


def _window(hwnd, auto=None):
    try:
        hwnd = int(hwnd)
    except (TypeError, ValueError):
        hwnd = 0
    if hwnd <= 0:
        raise ValueError("请提供窗口句柄 hwnd（可先用 ui_windows 查看）")
    auto = auto or _uia()
    try:
        root = auto.ControlFromHandle(hwnd)
    except Exception as e:
        raise LookupError(f"找不到窗口 {hwnd}：{e}") from e
    if root is None:
        raise LookupError(f"找不到窗口 {hwnd}")
    return root


def _resolve(root, path: str):
    cur = root
    parts = [p for p in str(path or "").split(".") if p != ""]
    if not parts:
        raise ValueError("缺少 path（可先用 ui_tree/ui_find 查看元素路径）")
    for seg in parts:
        if not seg.isdigit():
            raise ValueError(f"元素路径格式不正确：{path}")
        kids = _children(cur)
        idx = int(seg)
        if idx >= len(kids):
            raise LookupError(f"元素路径已失效（{path}），请重新用 ui_tree 查看")
        cur = kids[idx]
    return cur


def _meaningful(text: str) -> str:
    """过滤图标字体（私有区字符）和纯空白；返回可读文本或空串。"""
    cleaned = " ".join(str(text or "").split())
    core = "".join(
        ch for ch in cleaned
        if not (0xE000 <= ord(ch) <= 0xF8FF or ord(ch) < 32)
    ).strip()
    return cleaned[:60] if core else ""


def _node(ctrl, path: str) -> dict:
    name = (ctrl.Name or "").strip().replace("\n", " ").replace("\r", " ")
    try:
        enabled = bool(ctrl.IsEnabled)
    except Exception:
        enabled = True
    try:
        offscreen = bool(ctrl.IsOffscreen)
    except Exception:
        offscreen = False
    return {
        "p": path,
        "t": _type_name(ctrl),
        "n": name[:60],
        "i": (ctrl.AutomationId or "").strip()[:40],
        "r": _rect(ctrl),
        "e": enabled,
        "o": offscreen,
    }


def _line(item: dict) -> str:
    flags = []
    if not item.get("e", True):
        flags.append("禁用")
    if item.get("o"):
        flags.append("不可见")
    tail = f" [{'/'.join(flags)}]" if flags else ""
    ident = f" id={item['i']}" if item.get("i") else ""
    return f"{item['p']} ({item['t']}) \"{item['n']}\"{ident}{tail}"


def _tree_line(ctrl, path: str, level: int) -> str:
    """单个节点的可读行：名称过滤图标字体，无名称时退回控件 id 或 (icon)。"""
    typ = _type_name(ctrl)
    name = _meaningful(ctrl.Name or "")
    aid = _meaningful(ctrl.AutomationId or "")[:32]
    flags = []
    try:
        if not ctrl.IsEnabled:
            flags.append("禁用")
    except Exception:
        pass
    try:
        if ctrl.IsOffscreen:
            flags.append("不可见")
    except Exception:
        pass
    label = f'"{name[:36]}"' if name else (f"id={aid}" if aid else "(icon)")
    tail = f" [{'/'.join(flags)}]" if flags else ""
    indent = "  " * min(level, 8)
    return f"{indent}{path} {typ} {label}{tail}"


def _activate(hwnd: int) -> None:
    try:
        user32 = ctypes.windll.user32
        user32.ShowWindow(hwnd, SW_RESTORE)
        user32.SetForegroundWindow(hwnd)
    except OSError:
        pass
    time.sleep(0.08)


def _ctrl_matches(ctrl, name: str, ctype: str, aid: str, cls: str,
                  exact: bool) -> bool:
    """只读取匹配所需的 UIA 属性；不命中的节点不再构造完整节点，扫描快一个量级。"""
    try:
        if name:
            actual = (ctrl.Name or "").strip().replace("\n", " ").replace("\r", " ")
            needle = name.lower()
            if (actual.lower() != needle) if exact else (needle not in actual.lower()):
                return False
        if ctype:
            want = ctype.lower()
            if want.endswith("control"):
                want = want[:-7]
            raw = getattr(ctrl, "ControlTypeName", "") or ""
            got = raw[:-7] if raw.endswith("Control") else raw
            if got.lower() != want:
                return False
        if aid and aid.lower() not in (ctrl.AutomationId or "").lower():
            return False
        if cls and cls.lower() not in (ctrl.ClassName or "").lower():
            return False
        return True
    except Exception:
        return False


# ---------------- 读：窗口 / UI 树 / 查找 ----------------
_SKIP_EMPTY_CLASSES = frozenset({
    "Chrome_WidgetWin_1", "MicrosoftWindowsTooltip", "ThumbnailDeviceHelperWnd",
    "EdgeUiInputTopWndClass",
})
_NUM_PATH = re.compile(r"^\d+(?:\.\d+)*$")


def _list_windows(_auto=None) -> list[dict]:
    """用 Win32 枚举顶层窗口：比逐窗口读 UIA 属性快两个数量级（秒级 → 毫秒级）。"""
    user32 = ctypes.windll.user32
    active = _foreground()
    items: list[dict] = []

    def collect(hwnd, _lparam):
        try:
            if not user32.IsWindowVisible(hwnd):
                return True
            cloaked = wintypes.DWORD(0)
            try:
                ctypes.windll.dwmapi.DwmGetWindowAttribute(
                    wintypes.HWND(hwnd), 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
                if cloaked.value:
                    return True
            except Exception:
                pass
            length = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = (buf.value or "").strip()
            cls_buf = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(hwnd, cls_buf, 256)
            cls = cls_buf.value or ""
            if cls == "Shell_TrayWnd":
                title = "任务栏"
            if not title:
                if cls in _SKIP_EMPTY_CLASSES or cls not in ("Progman",):
                    return True
            minimized = bool(user32.IsIconic(hwnd))
            if minimized:
                x, y, w, h = _placement_rect(hwnd)
            else:
                rect = wintypes.RECT()
                if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                    return True
                x, y, w, h = rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top
                if w <= 0 or h <= 0 or (w < 8 and h < 8):
                    return True
            pid = wintypes.DWORD(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            pid_value = int(pid.value or 0)
            proc = _proc_name(pid_value)
            if proc.lower() == "textinputhost.exe":
                return True
            reason = _critical_reason(title, proc, cls)
            is_self = pid_value == os.getpid()
            items.append({
                "hwnd": int(hwnd),
                "title": title or cls,
                "class": cls,
                "pid": pid_value,
                "proc": proc,
                "x": x, "y": y, "w": w, "h": h,
                "minimized": minimized,
                "active": int(hwnd) == active,
                "self": is_self,
                "blocked": bool(reason or is_self),
                "reason": reason or ("Nexus 自身窗口" if is_self else ""),
            })
        except Exception:
            pass
        return True

    user32.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(collect), 0)
    items.sort(key=lambda i: (not i["active"], i["self"], not i["title"], -i["w"] * i["h"]))
    return items[:MAX_WINDOWS]


def _element(root, raw: str, by: str = "auto"):
    """按数字路径或控件名称解析单个元素，名称支持包含匹配。"""
    text = str(raw or "").strip()
    if not text:
        raise ValueError("缺少 path（可先用 ui_tree/ui_find 查看元素路径）")
    if str(by or "auto").lower() != "name" and _NUM_PATH.match(text):
        return _resolve(root, text)
    resolved, _missing = resolve_targets(root, [text], "name")
    if resolved:
        return resolved[0][1]
    wanted = " ".join(text.split()).lower()
    queue = [(root, 0)]
    scanned = 0
    while queue and scanned < MAX_FIND_NODES:
        ctrl, level = queue.pop(0)
        scanned += 1
        if level:
            try:
                name = " ".join((ctrl.Name or "").split()).lower()
            except Exception:
                name = ""
            if name and wanted in name:
                return ctrl
        if level >= READ_DEPTH:
            continue
        for kid in _children(ctrl):
            queue.append((kid, level + 1))
    raise LookupError(f"没有找到名称匹配的控件：{text}")


def _tree(root, depth: int, max_nodes: int, start_path: str = "") -> dict:
    start = root if not start_path else _resolve(root, start_path)
    count = 0
    chars = 0
    lines: list[str] = []
    queue = [(start, start_path, 0)]
    hit_budget = False
    while queue and count < max_nodes:
        ctrl, path, level = queue.pop(0)
        if path:
            line = _tree_line(ctrl, path, level)
            if chars + len(line) + 1 > TREE_OUTPUT_CHARS:
                hit_budget = True
                break
            lines.append(line)
            chars += len(line) + 1
            count += 1
        if level >= depth:
            continue
        for idx, kid in enumerate(_children(ctrl)):
            child_path = f"{path}.{idx}" if path else str(idx)
            queue.append((kid, child_path, level + 1))
    return {
        "ok": True,
        "count": count,
        "truncated": bool(queue) or hit_budget,
        "output": "\n".join(lines) or "（这个窗口没有可读取的子元素）",
    }


def _locate(root, raw: str) -> tuple[str, object]:
    """按数字路径或控件名称定位单个元素，返回 (path, ctrl)。"""
    text = str(raw or "").strip()
    if not text:
        raise ValueError("缺少 path/name（先用 ui_map 或 ui_find 查看）")
    if _NUM_PATH.match(text):
        return text, _resolve(root, text)
    wanted = " ".join(text.split()).lower()
    contains = None
    queue = [(root, "", 0)]
    scanned = 0
    while queue and scanned < MAX_FIND_NODES:
        ctrl, path, level = queue.pop(0)
        scanned += 1
        if path:
            try:
                name = " ".join((ctrl.Name or "").split()).lower()
            except Exception:
                name = ""
            if name == wanted:
                return path, ctrl
            if contains is None and name and wanted in name:
                contains = (path, ctrl)
        if level >= TREE_MAX_DEPTH:
            continue
        for idx, kid in enumerate(_children(ctrl)):
            queue.append((kid, f"{path}.{idx}" if path else str(idx), level + 1))
    if contains:
        return contains
    raise LookupError(f"没有找到名称匹配的控件：{text}")


def _hit_test(hwnd: int, rect: list[int]) -> dict:
    """检查控件中心点当前最上层属于哪个窗口，判断是否被其他窗口遮挡。"""
    if not rect or rect[2] <= 0 or rect[3] <= 0:
        return {"ok": False, "reason": "控件没有可见区域"}
    x = int(rect[0] + rect[2] // 2)
    y = int(rect[1] + rect[3] // 2)
    user32 = ctypes.windll.user32
    try:
        user32.WindowFromPoint.argtypes = [wintypes.POINT]
        user32.WindowFromPoint.restype = wintypes.HWND
        user32.GetAncestor.argtypes = [wintypes.HWND, ctypes.c_uint]
        user32.GetAncestor.restype = wintypes.HWND
        hit = int(user32.WindowFromPoint(wintypes.POINT(x, y)) or 0)
        if not hit:
            return {"ok": False, "reason": "该坐标不在任何窗口上"}
        top = int(user32.GetAncestor(hit, 2) or hit)  # GA_ROOT
    except Exception as exc:
        return {"ok": True, "reason": f"无法检测遮挡：{exc}"}
    if top == int(hwnd) or hit == int(hwnd):
        return {"ok": True}
    length = user32.GetWindowTextLengthW(top)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(top, buf, length + 1)
    cls_buf = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(top, cls_buf, 128)
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(top, ctypes.byref(pid))
    return {
        "ok": False,
        "covered_by": (buf.value or cls_buf.value or str(top))[:40],
        "covered_class": cls_buf.value or "",
        "covered_pid": int(pid.value or 0),
    }


def _inspect_control(root, ctrl, path: str, hwnd: int, depth: int = 4,
                     max_nodes: int = 120) -> dict:
    """点击前探测单个控件：功能标签、父级链、子树、状态与遮挡情况。"""
    typ = _type_name(ctrl)
    name = _meaningful(ctrl.Name or "")[:60]
    aid = _meaningful(ctrl.AutomationId or "")[:40]
    try:
        help_text = _meaningful(ctrl.HelpText or "")[:80]
    except Exception:
        help_text = ""
    try:
        enabled = bool(ctrl.IsEnabled)
    except Exception:
        enabled = True
    try:
        offscreen = bool(ctrl.IsOffscreen)
    except Exception:
        offscreen = False
    rect = _rect(ctrl)
    inferred = ""
    if not name and not aid:
        queue = list(_children(ctrl))[:80]
        scanned = 0
        while queue and scanned < 80:
            kid = queue.pop(0)
            scanned += 1
            found = _meaningful(kid.Name or "")
            if found:
                inferred = found[:36]
                break
            queue.extend(_children(kid)[:12])
    label = name or inferred or aid or help_text or "(icon)"
    hit = _hit_test(hwnd, rect)
    # 父级容器链
    anc: list[str] = []
    parts = [p for p in str(path).split(".") if p]
    for i in range(1, len(parts)):
        prefix = ".".join(parts[:i])
        try:
            cur = _resolve(root, prefix)
        except Exception:
            break
        cname = _meaningful(cur.Name or "")[:24]
        cid = _meaningful(cur.AutomationId or "")[:24]
        anc.append(f"{prefix} {_type_name(cur)} {cname or ('id=' + cid if cid else '')}".strip())
    flags = []
    if not enabled:
        flags.append("禁用")
    if offscreen:
        flags.append("不可见")
    if rect[2] <= 0 or rect[3] <= 0:
        flags.append("无可见区域")
    headline = (f"探测控件：{path} {typ} \"{label}\""
                f"{(' id=' + aid) if aid else ''} "
                f"@{rect[0]},{rect[1]},{rect[2]}x{rect[3]}"
                + (f" [{'/'.join(flags)}]" if flags else ""))
    lines = [headline]
    if help_text and help_text != label:
        lines.append(f"说明：{help_text}")
    if anc:
        lines.append("父级：" + " > ".join(anc[-4:]))
    ready = True
    if not enabled:
        ready = False
        lines.append("判定：控件当前被禁用，不应点击")
    elif offscreen or rect[2] <= 0 or rect[3] <= 0:
        ready = False
        lines.append("判定：控件不可见/无区域，不应点击")
    if not hit.get("ok"):
        ready = False
        if hit.get("covered_by"):
            target_class = ""
            try:
                target_class = (root.ClassName or "").lower()
            except Exception:
                pass
            if target_class == "progman":
                lines.append(
                    f"判定：桌面被「{hit['covered_by']}」遮挡；先点任务栏「显示桌面」露出桌面，再操作图标")
            else:
                lines.append(
                    f"判定：中心点被「{hit['covered_by']}」遮挡；ui_act 会先激活目标窗口，"
                    "若仍点不到先切前台/还原窗口")
        else:
            lines.append(f"判定：{hit.get('reason') or '无法点击'}")
    elif ready:
        lines.append("判定：可用（标签与所在容器匹配你的目标再点击）")
    sub = _deep_map(ctrl, depth=depth, max_nodes=max_nodes, max_controls=40,
                    max_chars=1700, start_path=path, include_offscreen=False,
                    time_limit=3.0, start_direct=True)
    sub_lines = str(sub.get("output") or "").split("\n")
    if len(sub_lines) > 1:
        lines.append("[子树]")
        lines.extend(sub_lines[1:])
    return {
        "ok": True,
        "path": path,
        "type": typ,
        "label": label,
        "id": aid,
        "rect": rect,
        "enabled": enabled,
        "offscreen": offscreen,
        "ready": ready and bool(hit.get("ok")),
        "covered_by": hit.get("covered_by") or "",
        "output": "\n".join(lines)[:3000],
    }


def _deep_map(root, depth: int = MAP_MAX_DEPTH, max_nodes: int = 3000,
              max_controls: int = 120, max_chars: int = MAP_OUTPUT_CHARS,
              start_path: str = "", include_offscreen: bool = False,
              time_limit: float = 8.0, start_direct: bool = False) -> dict:
    """深组件树页面映射：遍历深层节点，把每个控件映射为可读功能与所在容器。"""
    start = root if (not start_path or start_direct) else _resolve(root, start_path)
    deadline = time.perf_counter() + max(1.0, float(time_limit))
    nodes: list[dict] = []
    queue = [(start, start_path, 0, -1)]
    while queue and len(nodes) < max_nodes:
        if time.perf_counter() > deadline:
            break
        ctrl, path, level, parent = queue.pop(0)
        try:
            typ = _type_name(ctrl)
            name = _meaningful(ctrl.Name or "")[:48]
            aid = _meaningful(ctrl.AutomationId or "")[:32]
            enabled = bool(ctrl.IsEnabled)
            offscreen = bool(ctrl.IsOffscreen)
        except Exception:
            continue
        node = {"p": path, "t": typ, "n": name, "a": aid, "e": enabled,
                "o": offscreen, "lvl": level, "par": parent, "kids": [],
                "ctrl": ctrl}
        idx = len(nodes)
        nodes.append(node)
        if parent >= 0:
            nodes[parent]["kids"].append(idx)
        if level < depth:
            for kid_i, kid in enumerate(_children(ctrl)):
                child_path = f"{path}.{kid_i}" if path else str(kid_i)
                queue.append((kid, child_path, level + 1, idx))
    if not nodes:
        return {"ok": True, "controls": 0, "output": "（这个窗口没有可读取的子元素）"}
    truncated_nodes = bool(queue) or len(nodes) >= max_nodes
    max_level = max(node["lvl"] for node in nodes)

    # 后序汇总后代文字：无名称的图标按钮/自定义容器靠后代文本还原功能
    for idx in range(len(nodes) - 1, -1, -1):
        node = nodes[idx]
        texts = [node["n"]] if node["n"] else []
        for kid in node["kids"]:
            for text in nodes[kid]["texts"]:
                if text not in texts:
                    texts.append(text)
                if len(texts) >= 3:
                    break
            if len(texts) >= 3:
                break
        node["texts"] = texts
        node["inferred"] = bool(not node["n"] and texts)
        node["label"] = node["n"] or node["a"] or (texts[0] if texts else "")
        par = node["par"]
        if par >= 0:
            parent = nodes[par]
            node["region"] = (
                parent["n"] or parent["a"] or parent.get("region") or "")
        else:
            node["region"] = ""

    def node_rect(node: dict) -> list[int]:
        if "r" not in node:
            node["r"] = _rect(node["ctrl"])
        return node["r"]

    def control_line(node: dict) -> str:
        ctrl = node["ctrl"]
        typ = node["t"]
        rect = node_rect(node)
        if node["n"]:
            label = f'"{node["n"][:24]}"'
        elif node["inferred"]:
            label = f'≈"{node["texts"][0][:22]}"'
        elif node["a"]:
            label = ""
        else:
            try:
                help_text = _meaningful(ctrl.HelpText or "")[:24]
            except Exception:
                help_text = ""
            label = f'help="{help_text}"' if help_text else "(icon)"
        aid = f" id={node['a']}" if node["a"] and node["a"].lower() not in (node["n"] or "").lower() else ""
        flags = []
        if not node["e"]:
            flags.append("禁用")
        if node["o"]:
            flags.append("不可见")
        tail = f" [{'/'.join(flags)}]" if flags else ""
        region = f" @{node['region'][:18]}" if node["region"] else ""
        return (f"{node['p']} {typ} {label}{aid} "
                f"{rect[0]},{rect[1]},{rect[2]}x{rect[3]}{tail}{region}")

    control_nodes: list[dict] = []
    for node in nodes:
        if node["lvl"] == 0 or (node["o"] and not include_offscreen):
            continue
        typ = node["t"].lower()
        actionable = typ in ACTION_TYPES
        if not actionable and typ in ("group", "custom") and node["label"]:
            has_action_child = any(
                nodes[k]["t"].lower() in ACTION_TYPES for k in node["kids"])
            if not has_action_child:
                rect = node_rect(node)
                actionable = 0 < rect[2] <= 600 and 0 < rect[3] <= 180
        if not actionable:
            continue
        rect = node_rect(node)
        if not include_offscreen and (rect[2] <= 0 or rect[3] <= 0):
            continue  # 0x0 隐藏控件（折叠侧栏/离屏按钮）不列入，避免挤掉真实按钮
        control_nodes.append(node)
    total_controls = len(control_nodes)

    title = _meaningful(root.Name or "") or start_path or "窗口"
    body: list[str] = []
    used = 0
    shown_controls = 0
    truncated = truncated_nodes
    if control_nodes:
        body.append("[控件] path 类型 功能/标签 id 坐标 @所在容器")
        used += len(body[-1]) + 1
    for node in control_nodes:
        if shown_controls >= max_controls:
            truncated = True
            break
        line = control_line(node)
        if used + len(line) + 1 > max_chars - 160:
            truncated = True
            break
        body.append(line)
        used += len(line) + 1
        shown_controls += 1
    if shown_controls < total_controls:
        truncated = True

    tree_lines: list[str] = []
    for node in nodes:
        if node["o"] and not include_offscreen:
            continue
        if node["lvl"] and not node["n"] and not node["a"]:
            continue
        if node["lvl"] and node["t"].lower() in ACTION_TYPES:
            continue  # 交互控件已在 [控件] 列出
        if node["lvl"] == 0:
            label = f'"{node["n"][:36]}"' if node["n"] else (node["a"] or "窗口")
        else:
            label = f'"{node["n"][:30]}"' if node["n"] else f"id={node['a']}"
        tree_lines.append(f"{'  ' * min(node['lvl'], 7)}{node['p']} {node['t']} {label}")
    if tree_lines and used + len("[组件树]") + 1 <= max_chars - 120:
        body.append("[组件树] 只读容器/文本，局部子树可用 ui_tree(path=...)")
        used += len(body[-1]) + 1
        for line in tree_lines:
            if used + len(line) + 1 > max_chars - 90:
                truncated = True
                break
            body.append(line)
            used += len(line) + 1
    elif tree_lines:
        truncated = True
    if truncated:
        hint = "提示：已截断；传 path=容器路径 局部放大；点击前先 ui_inspect(path=...) 探测该按钮。"
    else:
        hint = "提示：先截图确认；点击前先 ui_inspect(path=...) 探测目标按钮再 ui_act；弹窗后重新 ui_map。"
    if used + len(hint) + 1 <= max_chars:
        body.append(hint)
    header = (f"页面映射：{title[:50]}（节点 {len(nodes)}，深度 {max_level}，控件 {total_controls}"
              f"，列出 {shown_controls}"
              + ("，truncated" if truncated else "") + "）")
    lines = [header] + body
    return {
        "ok": True,
        "controls": shown_controls,
        "total_controls": total_controls,
        "nodes": len(nodes),
        "depth": max_level,
        "truncated": bool(truncated),
        "output": "\n".join(lines)[:max_chars],
    }


def _find(root, name: str, ctype: str, aid: str, cls: str, exact: bool,
          max_results: int, max_depth: int) -> dict:
    results = []
    queue = [(root, "", 0)]
    scanned = 0
    while queue and scanned < MAX_FIND_NODES and len(results) < max_results:
        ctrl, path, level = queue.pop(0)
        scanned += 1
        if path and _ctrl_matches(ctrl, name, ctype, aid, cls, exact):
            try:
                results.append(_node(ctrl, path))
            except Exception:
                pass
        if level >= max_depth:
            continue
        for idx, kid in enumerate(_children(ctrl)):
            queue.append((kid, f"{path}.{idx}" if path else str(idx), level + 1))
    text = "\n".join(_line(i) for i in results)
    return {
        "ok": True,
        "items": results,
        "scanned": scanned,
        "truncated": bool(queue) and len(results) < max_results,
        "output": text[:MAX_OUTPUT] or "没有找到匹配的元素，可放宽条件或改用 ui_tree 查看结构",
    }


PATH_PATTERN = re.compile(r"^\d+(?:\.\d+)+$")
INTERACTIVE_TYPES = frozenset({
    "button", "hyperlink", "listitem", "checkbox", "radiobutton",
    "tabitem", "menuitem", "treeitem", "splitbutton",
})


def parse_target_list(raw) -> list[str]:
    """解析批量点击的目标顺序：列表或逗号/分号/竖线/换行分隔的字符串。"""
    if raw is None:
        return []
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        return [part.strip() for part in re.split(r"[\n,;|]+", text) if part.strip()]
    if isinstance(raw, (list, tuple)):
        return [str(item).strip() for item in raw if str(item).strip()]
    return []


def resolve_targets(root, targets: list[str], by: str = "auto",
                    max_depth: int = READ_DEPTH) -> tuple[list[tuple[str, object]], list[str]]:
    """把控件名称/元素路径解析为真实控件；名称按窗口界面树一次扫描建立映射。"""
    by = (by or "auto").lower()
    wanted: dict[str, str] = {}
    for target in targets:
        if by == "path" or PATH_PATTERN.match(target):
            continue
        wanted.setdefault(" ".join(target.split()).lower(), target)
    name_map: dict[str, object] = {}
    if wanted:
        remaining = set(wanted)
        queue = [(root, "", 0)]
        scanned = 0
        while queue and scanned < MAX_FIND_NODES and remaining:
            ctrl, path, level = queue.pop(0)
            scanned += 1
            if path:
                try:
                    cname = " ".join((ctrl.Name or "").split()).lower()
                except Exception:
                    cname = ""
                if cname in remaining:
                    name_map[cname] = ctrl
                    remaining.discard(cname)
            if level >= max_depth:
                continue
            for idx, kid in enumerate(_children(ctrl)):
                queue.append((kid, f"{path}.{idx}" if path else str(idx), level + 1))
    resolved: list[tuple[str, object]] = []
    missing: list[str] = []
    for target in targets:
        ctrl = None
        if by == "path" or PATH_PATTERN.match(target):
            try:
                ctrl = _resolve(root, target)
            except Exception:
                ctrl = None
        if ctrl is None:
            ctrl = name_map.get(" ".join(target.split()).lower())
        if ctrl is None:
            missing.append(target)
        else:
            resolved.append((target, ctrl))
    return resolved, missing


def scan_label_controls(root, wanted_types: set[str] | None = None,
                        max_items: int = 500, max_depth: int = READ_DEPTH) -> list[dict]:
    """按界面树扫描带短名称的可交互控件，只读取少量 UIA 属性。"""
    results: list[dict] = []
    queue = [(root, "", 0)]
    scanned = 0
    while queue and scanned < MAX_FIND_NODES and len(results) < max_items:
        ctrl, path, level = queue.pop(0)
        scanned += 1
        if path:
            try:
                kind = _type_name(ctrl)
            except Exception:
                kind = ""
            if wanted_types is None or kind.lower() in wanted_types:
                try:
                    text = (ctrl.Name or "").strip().replace("\n", " ").replace("\r", " ")
                except Exception:
                    text = ""
                if 0 < len(text) <= 30:
                    item = {"p": path, "t": kind, "n": text[:24]}
                    try:
                        item["r"] = _rect(ctrl)
                    except Exception:
                        item["r"] = [0, 0, 0, 0]
                    results.append(item)
        if level >= max_depth:
            continue
        for idx, kid in enumerate(_children(ctrl)):
            queue.append((kid, f"{path}.{idx}" if path else str(idx), level + 1))
    return results


# ---------------- 对外：给确认弹窗用的描述 ----------------
def describe(args: dict) -> dict:
    """尽量无副作用地描述一次 ui_act 的目标，供确认弹窗展示。"""
    try:
        with _lock:
            auto = _uia()
            root = _window(args.get("hwnd"), auto)
            _check_root(root)
            path = str(args.get("path") or "")
            action = str(args.get("action") or "click")
            window = (root.Name or "").strip()[:60]
            process = _proc_name(int(root.ProcessId or 0))
            if action == "click_many":
                targets = parse_target_list(
                    args.get("targets") if args.get("targets") is not None
                    else args.get("items", args.get("order")))
                return {
                    "window": window, "process": process,
                    "control": f"{len(targets)} 个控件", "type": "批量点击",
                    "action": action, "count": len(targets),
                    "text": ", ".join(targets[:12])[:120],
                }
            ctrl = _element(root, path, str(args.get("by") or "auto")) if path else root
            return {
                "window": window,
                "process": process,
                "control": (ctrl.Name or "").strip()[:80],
                "type": _type_name(ctrl),
                "action": action,
                "text": str(args.get("text") or args.get("keys") or "")[:120],
            }
    except Exception as e:
        return {"error": str(e)}


def _set_clipboard_text(text: str) -> bool:
    """把文本写入 Windows 剪贴板（CF_UNICODETEXT），供 ui_act action=paste 使用。"""
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    user32.OpenClipboard.argtypes = [ctypes.c_void_p]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p
    buf = ctypes.create_unicode_buffer(text)
    size = ctypes.sizeof(buf)
    handle = kernel32.GlobalAlloc(0x0002, size)  # GMEM_MOVEABLE
    if not handle:
        return False
    ptr = kernel32.GlobalLock(handle)
    if not ptr:
        kernel32.GlobalFree(handle)
        return False
    ctypes.memmove(ptr, ctypes.addressof(buf), size)
    kernel32.GlobalUnlock(handle)
    opened = False
    for _ in range(4):
        if user32.OpenClipboard(None):
            opened = True
            break
        time.sleep(0.03)
    if not opened:
        kernel32.GlobalFree(handle)
        return False
    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(13, handle):  # CF_UNICODETEXT
            kernel32.GlobalFree(handle)
            return False
    finally:
        user32.CloseClipboard()
    return True


def _force_foreground(hwnd: int) -> None:
    """绕过前台锁，把窗口真正切到前台。"""
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    try:
        foreground = int(user32.GetForegroundWindow() or 0)
        if foreground == hwnd:
            return
        fg_tid = int(user32.GetWindowThreadProcessId(foreground, None) or 0)
        cur_tid = int(kernel32.GetCurrentThreadId())
        attached = False
        if fg_tid and fg_tid != cur_tid:
            attached = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetFocus(hwnd)
        if attached:
            user32.AttachThreadInput(cur_tid, fg_tid, False)
    except OSError:
        pass


def _window_bounds(hwnd: int) -> tuple[int, int, int, int]:
    rect = wintypes.RECT()
    try:
        ctypes.windll.dwmapi.DwmGetWindowAttribute(
            hwnd, 9, ctypes.byref(rect), ctypes.sizeof(rect)
        )
        if rect.right > rect.left and rect.bottom > rect.top:
            return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top
    except Exception:
        pass
    user32 = ctypes.windll.user32
    user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    user32.GetWindowRect.restype = wintypes.BOOL
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        raise OSError("GetWindowRect failed")
    return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top


class _BmiHeader(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class _Bmi(ctypes.Structure):
    _fields_ = [("bmiHeader", _BmiHeader), ("bmiColors", wintypes.DWORD * 3)]


def _print_window(hwnd: int, width: int, height: int):
    """优先用 PrintWindow 截窗口内容，窗口被遮挡或不在当前桌面时也能拿到画面。"""
    try:
        from PIL import Image
    except ImportError:
        return None
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    hdc = 0
    mem = 0
    bmp = 0
    try:
        user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
        user32.PrintWindow.restype = wintypes.BOOL
        hdc = user32.GetWindowDC(hwnd)
        mem = gdi32.CreateCompatibleDC(hdc)
        bmi = _Bmi()
        bmi.bmiHeader.biSize = ctypes.sizeof(_BmiHeader)
        bmi.bmiHeader.biWidth = width
        bmi.bmiHeader.biHeight = -height
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0
        bits = ctypes.c_void_p()
        bmp = gdi32.CreateDIBSection(
            hdc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0
        )
        if not bmp or not bits:
            return None
        gdi32.SelectObject(mem, bmp)
        if not user32.PrintWindow(hwnd, mem, 2):
            return None
        raw = ctypes.string_at(bits, width * height * 4)
        return Image.frombuffer("RGBA", (width, height), raw, "raw", "BGRA", 0, 1).convert("RGB")
    except Exception:
        return None
    finally:
        try:
            if bmp:
                gdi32.DeleteObject(bmp)
            if mem:
                gdi32.DeleteDC(mem)
            if hdc:
                user32.ReleaseDC(hwnd, hdc)
        except Exception:
            pass


def app_focus_capture_tool(args: dict, config: Config, safety: Safety) -> dict:
    hwnd = int(args.get("hwnd") or 0)
    title = str(args.get("title") or "").strip()
    action = str(args.get("action") or "restore").lower()
    capture = bool(args.get("capture", True))
    auto = _uia()
    match: dict = {}
    if not hwnd:
        if not title:
            return {"ok": False, "error": "请提供 hwnd 或 title"}
        items = _list_windows(auto)
        needle = title.lower()
        found = next((it for it in items if needle in it["title"].lower()), None)
        if not found:
            found = next((it for it in items if needle in (it["proc"] or "").lower()), None)
        if not found:
            return {"ok": False, "error": f"没有找到窗口「{title}」"}
        hwnd = int(found["hwnd"])
        match = found
    else:
        try:
            ctrl = auto.ControlFromHandle(hwnd)
        except Exception:
            ctrl = None
        if not ctrl:
            return {"ok": False, "error": f"窗口不存在：{hwnd}"}
        title = (ctrl.Name or "").strip() or str(hwnd)
        pid = int(ctrl.ProcessId or 0)
        match = {
            "title": title, "class": ctrl.ClassName or "", "pid": pid,
            "proc": _proc_name(pid),
        }
    reason = _critical_reason(match.get("title", ""), match.get("proc", ""),
                              match.get("class", ""))
    if reason:
        return {"ok": False, "error": f"出于安全考虑不能操作：{reason}"}
    if int(match.get("pid") or 0) == os.getpid():
        return {"ok": False, "error": "不能操作 Nexus 自己的窗口"}

    user32 = ctypes.windll.user32
    try:
        if action == "maximize":
            user32.ShowWindow(hwnd, 3)  # SW_MAXIMIZE
        elif action != "focus":
            user32.ShowWindow(hwnd, SW_RESTORE)
        _force_foreground(hwnd)
    except OSError as e:
        return {"ok": False, "error": f"切换窗口失败：{e}"}
    time.sleep(0.45)
    if not capture:
        return {"ok": True, "hwnd": hwnd, "title": match.get("title", ""), "captured": False,
                "output": f"已切换到「{match.get('title', '')}」"}

    x, y, w, h = _window_bounds(hwnd)
    if w <= 2 or h <= 2:
        return {"ok": False, "error": "窗口尺寸无效，可能仍在最小化"}
    img = _print_window(hwnd, w, h)
    method = "print"
    if img is None or all(lo == hi == 0 for lo, hi in img.getextrema()):
        try:
            from PIL import ImageGrab
            img = ImageGrab.grab(bbox=(x, y, x + w, y + h))
            method = "screen"
        except Exception as e:
            return {"ok": False, "error": f"截图失败：{e}"}

    safe = re.sub(r'[\\/:*?"<>|]+', "_", str(match.get("title") or "窗口"))[:40]
    name = f"窗口截图_{safe}_{time.strftime('%H%M%S')}.png"
    path = config.output_dir / name
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        img.save(path, "PNG")
    except OSError as e:
        return {"ok": False, "error": f"保存截图失败：{e}"}
    safety.audit("app_focus_capture", {
        "hwnd": hwnd, "title": match.get("title"), "method": method,
    })
    return {
        "ok": True, "hwnd": hwnd, "title": match.get("title", ""),
        "path": str(path), "name": name,
        "width": img.width, "height": img.height, "method": method,
        "output": f"已聚焦「{match.get('title', '')}」并截图：{path}",
    }


def _proc_path(pid: int) -> str:
    """取进程完整可执行文件路径（应用实例信息用）。"""
    if not pid:
        return ""
    kernel32 = ctypes.windll.kernel32
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
    ]
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buf))
        if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return buf.value
    finally:
        kernel32.CloseHandle(handle)
    return ""


# ---------------- 宿主桌面坐标输入 / 全局键鼠与文本（注入事件，控制模式下真实用户输入会被屏蔽） ----------------
class _MI(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_void_p)]


class _KI(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_void_p)]


class _HI(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.WORD), ("wParamL", wintypes.WORD),
                ("wParamH", wintypes.WORD)]


class _IU(ctypes.Union):
    _fields_ = [("mi", _MI), ("ki", _KI), ("hi", _HI)]


class _INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _IU)]


_KEYEVENTF_KEYUP = 0x0002
_KEYEVENTF_UNICODE = 0x0004
_MOUSE_BUTTONS = {
    "left": (0x0002, 0x0004), "right": (0x0008, 0x0010), "middle": (0x0020, 0x0040),
}
_COORD_RE = re.compile(r"^\(?\s*(-?\d{1,5})\s*[,，]\s*(-?\d{1,5})\s*\)?$")
_VK_NAMES = {
    "win": 0x5B, "winleft": 0x5B, "winright": 0x5C, "ctrl": 0x11, "control": 0x11,
    "alt": 0x12, "shift": 0x10, "enter": 0x0D, "return": 0x0D, "esc": 0x1B,
    "escape": 0x1B, "tab": 0x09, "space": 0x20, "backspace": 0x08, "delete": 0x2E,
    "del": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23, "pgup": 0x21,
    "pageup": 0x21, "pgdn": 0x22, "pagedown": 0x22, "up": 0x26, "down": 0x28,
    "left": 0x25, "right": 0x27, "esc": 0x1B, "capslock": 0x14, "printscreen": 0x2C,
    "minus": 0xBD, "-": 0xBD, "equal": 0xBB, "plus": 0xBB, "=": 0xBB,
    ",": 0xBC, "comma": 0xBC, ".": 0xBE, "period": 0xBE, "/": 0xBF, "slash": 0xBF,
    "`": 0xC0, "[": 0xDB, "]": 0xDD, "\\": 0xDC,
    **{f"f{i}": 0x6F + i for i in range(1, 13)},
}


def _coord_pair(tokens: list[str]) -> tuple[int, int] | None:
    """解析坐标参数：'x,y' / '(x,y)' 或两个独立整数 token。"""
    if not tokens:
        return None
    m = _COORD_RE.match(tokens[0])
    if m:
        return int(m.group(1)), int(m.group(2))
    if (len(tokens) >= 2 and tokens[0].lstrip("-").isdigit()
            and tokens[1].lstrip("-").isdigit()):
        return int(tokens[0]), int(tokens[1])
    return None


def _screen_click(x: int, y: int, button: str = "left", double: bool = False) -> None:
    """在屏幕坐标注入点击（SetCursorPos + mouse_event，带 INJECTED 标记可通过控制模式输入拦截）。"""
    user32 = ctypes.windll.user32
    down, up = _MOUSE_BUTTONS.get(str(button).lower(), _MOUSE_BUTTONS["left"])
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.03)
    for _ in range(2 if double else 1):
        user32.mouse_event(down, 0, 0, 0, 0)
        time.sleep(0.015)
        user32.mouse_event(up, 0, 0, 0, 0)
        time.sleep(0.05 if double else 0.02)


def _screen_drag(x1: int, y1: int, x2: int, y2: int, duration: float = 0.35,
                 button: str = "left") -> None:
    user32 = ctypes.windll.user32
    down, up = _MOUSE_BUTTONS.get(str(button).lower(), _MOUSE_BUTTONS["left"])
    user32.SetCursorPos(int(x1), int(y1))
    time.sleep(0.04)
    user32.mouse_event(down, 0, 0, 0, 0)
    time.sleep(0.06)
    duration = max(0.05, min(3.0, float(duration)))
    steps = max(6, min(60, int(duration * 60)))
    for i in range(1, steps + 1):
        user32.SetCursorPos(int(round(x1 + (x2 - x1) * i / steps)),
                            int(round(y1 + (y2 - y1) * i / steps)))
        time.sleep(max(0.005, duration / steps))
    time.sleep(0.05)
    user32.mouse_event(up, 0, 0, 0, 0)


def _screen_scroll(x: int, y: int, direction: str = "down", times: int = 3) -> None:
    user32 = ctypes.windll.user32
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.03)
    delta = -120 if str(direction).lower().startswith("d") else 120
    for _ in range(max(1, min(50, int(times)))):
        user32.mouse_event(0x0800, 0, 0, delta, 0)  # MOUSEEVENTF_WHEEL
        time.sleep(0.04)


def _vk_code(name: str) -> int:
    key = str(name or "").strip().lower()
    if not key:
        raise ValueError("空按键")
    if key in _VK_NAMES:
        return _VK_NAMES[key]
    if len(key) == 1 and key.isalnum():
        return ord(key.upper())
    raise ValueError(f"不支持的按键：{name}")


def _send_key_combo(token: str) -> None:
    """发送按键组合，如 enter / ctrl+s / win+d / alt+f4。"""
    parts = [p for p in str(token or "").split("+") if p.strip()]
    if not parts:
        raise ValueError("空按键组合")
    codes = [_vk_code(p) for p in parts]
    user32 = ctypes.windll.user32
    for code in codes:
        user32.keybd_event(code, 0, 0, 0)
        time.sleep(0.012)
    time.sleep(0.02)
    for code in reversed(codes):
        user32.keybd_event(code, 0, _KEYEVENTF_KEYUP, 0)
        time.sleep(0.012)


def _send_text_global(text: str) -> None:
    """向当前焦点注入 Unicode 文本（SendInput Unicode 通道，支持中文；失败退回 keybd_event）。"""
    user32 = ctypes.windll.user32
    try:
        user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
        user32.SendInput.restype = wintypes.UINT
    except Exception:
        pass
    events: list[_INPUT] = []

    def push(vk: int, scan: int, flags: int) -> None:
        item = _INPUT()
        item.type = 1  # INPUT_KEYBOARD
        item.u.ki = _KI(vk, scan, flags, 0, 0)
        events.append(item)

    for ch in text:
        if ch in "\r\n":
            push(0x0D, 0, 0)
            push(0x0D, 0, _KEYEVENTF_KEYUP)
            continue
        if ch == "\t":
            push(0x09, 0, 0)
            push(0x09, 0, _KEYEVENTF_KEYUP)
            continue
        raw = ch.encode("utf-16-le")
        for off in range(0, len(raw), 2):
            scan = int.from_bytes(raw[off:off + 2], "little")
            push(0, scan, _KEYEVENTF_UNICODE)
            push(0, scan, _KEYEVENTF_UNICODE | _KEYEVENTF_KEYUP)
    sent = 0
    chunk = 64
    for start in range(0, len(events), chunk):
        part = events[start:start + chunk]
        arr = (_INPUT * len(part))(*part)
        count = int(user32.SendInput(len(part), arr, ctypes.sizeof(_INPUT)) or 0)
        sent += count
        if count < len(part):
            break
    if sent < len(events):
        for ch in text:
            if ch in "\r\n\t":
                continue
            raw = ch.encode("utf-16-le")
            for off in range(0, len(raw), 2):
                scan = int.from_bytes(raw[off:off + 2], "little")
                user32.keybd_event(0, scan, _KEYEVENTF_UNICODE, 0)
                user32.keybd_event(0, scan, _KEYEVENTF_UNICODE | _KEYEVENTF_KEYUP, 0)


def _send_paste_global(text: str) -> bool:
    if not _set_clipboard_text(text):
        return False
    time.sleep(0.05)
    user32 = ctypes.windll.user32
    user32.keybd_event(0x11, 0, 0, 0)  # Ctrl
    time.sleep(0.01)
    user32.keybd_event(0x56, 0, 0, 0)  # V
    time.sleep(0.02)
    user32.keybd_event(0x56, 0, _KEYEVENTF_KEYUP, 0)
    time.sleep(0.01)
    user32.keybd_event(0x11, 0, _KEYEVENTF_KEYUP, 0)
    return True


# 组件树（UI DOM 树）探测：默认列出的「有意义」节点类型（有名称的控件类型）
_CLI_NAMED_TYPES = frozenset({
    "button", "hyperlink", "menuitem", "listitem", "tabitem", "edit",
    "checkbox", "radiobutton", "splitbutton", "treeitem", "combobox",
    "slider", "spinner", "togglebutton", "text", "image", "datagrid",
    "dataitem", "custom", "toolbar", "menubar", "tab", "tree", "list",
    "table", "document", "window",
})
_CLI_TYPE_SELECTORS = _CLI_NAMED_TYPES | frozenset({
    "menu", "pane", "group", "header", "headeritem", "scrollbar",
    "progressbar", "titlebar", "statusbar", "tooltip",
})
# 最近一次组件树探测的索引缓存：hwnd -> (时间戳, {序号: 路径})，供跨调用 @序号 直接控制
_CLI_NODE_CACHE: dict[int, tuple[float, dict[int, str]]] = {}


def _probe_tree(root, max_depth: int = 18, max_nodes: int = 2500,
                time_limit: float = 4.0) -> dict:
    """整棵组件树（UI 树）一次深度探测：广度优先遍历，返回全部节点的路径/类型/名称/id。

    与浅层 ui_tree 不同：一次性遍历到很深的层级并保留完整数字路径，后续可直接按路径
    或 @序号 控制任意深层组件，不需要模型逐层展开。
    """
    deadline = time.perf_counter() + max(0.5, float(time_limit))
    nodes: list[dict] = []
    queue: list[tuple[object, str, int]] = [(root, "", 0)]
    head = 0
    truncated = False
    while head < len(queue):
        if len(nodes) >= max_nodes:
            truncated = True
            break
        if time.perf_counter() > deadline:
            truncated = True
            break
        ctrl, path, level = queue[head]
        head += 1
        if path:
            try:
                typ = _type_name(ctrl)
                name = _meaningful(ctrl.Name or "")[:80]
                aid = _meaningful(ctrl.AutomationId or "")[:40]
            except Exception:
                typ, name, aid = "", "", ""
            try:
                enabled = bool(ctrl.IsEnabled)
            except Exception:
                enabled = True
            try:
                offscreen = bool(ctrl.IsOffscreen)
            except Exception:
                offscreen = False
            nodes.append({"p": path, "t": typ, "n": name, "i": aid,
                          "d": level, "e": enabled, "o": offscreen})
        if level >= max_depth:
            continue
        try:
            kids = _children(ctrl)
        except Exception:
            kids = []
        for idx, kid in enumerate(kids):
            child_path = f"{path}.{idx}" if path else str(idx)
            queue.append((kid, child_path, level + 1))
    if head < len(queue):
        truncated = True
    return {"nodes": nodes, "truncated": truncated}


_CLI_ACTION_ALIASES = {
    "click": "click", "dblclick": "double_click", "double_click": "double_click",
    "doubleclick": "double_click", "rightclick": "right_click", "right_click": "right_click",
    "focus": "focus", "invoke": "invoke",
    "settext": "set_text", "set_text": "set_text", "setvalue": "set_text",
    "set_value": "set_text", "paste": "paste",
    "keys": "send_keys", "send_keys": "send_keys",
    "scroll": "scroll",
    "clickmany": "click_many", "click_many": "click_many",
}


def _cli_split(line: str) -> list[str]:
    """命令行分词：空白分隔，单/双引号内保留空格，支持反斜杠转义引号。"""
    tokens: list[str] = []
    cur: list[str] = []
    quote = ""
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if quote:
            if ch == quote:
                quote = ""
            elif ch == "\\" and i + 1 < n:
                i += 1
                cur.append(line[i])
            else:
                cur.append(ch)
        elif ch in ("\"", "'"):
            quote = ch
        elif ch.isspace():
            if cur:
                tokens.append("".join(cur))
                cur = []
        else:
            cur.append(ch)
        i += 1
    if quote:
        raise ValueError("引号未闭合")
    if cur:
        tokens.append("".join(cur))
    return tokens


def _cli_split_opts(tokens: list[str]) -> tuple[list[str], dict]:
    """拆出 --key=value / --flag 参数，其余为位置参数。"""
    opts: dict = {}
    plain: list[str] = []
    for tok in tokens:
        if tok.startswith("--") and len(tok) > 2:
            body = tok[2:]
            if "=" in body:
                key, value = body.split("=", 1)
                opts[key.strip().lower()] = value.strip()
            else:
                opts[body.strip().lower()] = True
        else:
            plain.append(tok)
    return plain, opts


def register(reg: Registry, config: Config, safety: Safety) -> None:
    def ui_windows_tool(args: dict) -> dict:
        with _lock:
            items = _list_windows()
        lines = []
        for idx, item in enumerate(items, 1):
            flags = []
            if item["active"]:
                flags.append("当前")
            if item["minimized"]:
                flags.append("最小化")
            if item["blocked"]:
                flags.append("禁止操作")
            tail = f" [{'/'.join(flags)}]" if flags else ""
            lines.append(
                f"{idx}. {item['title']} | {item['proc'] or '未知程序'} | "
                f"{item['w']}x{item['h']} | hwnd={item['hwnd']}{tail}"
            )
        safety.audit("ui_windows", {"count": len(items)})
        return {
            "ok": True,
            "items": items,
            "output": "\n".join(lines) or "没有找到可见窗口",
        }

    def ui_tree_tool(args: dict) -> dict:
        depth = max(1, min(int(args.get("depth") or 3), TREE_MAX_DEPTH))
        max_nodes = max(20, min(int(args.get("max_nodes") or 80), 1200))
        with _lock:
            auto = _uia()
            root = _window(args.get("hwnd"), auto)
            _check_root(root)
            result = _tree(root, depth, max_nodes, str(args.get("path") or ""))
        result["window"] = (root.Name or "").strip()[:60]
        safety.audit("ui_tree", {"hwnd": args.get("hwnd"), "nodes": result.get("count"),
                                 "window": result["window"]})
        return result

    def ui_inspect_tool(args: dict) -> dict:
        raw = str(args.get("path") or args.get("name") or "").strip()
        if not raw:
            return {"ok": False, "error": "缺少 path 或 name",
                    "hint": "先用 ui_map / ui_find 拿到控件路径或名称，再探测该按钮"}
        try:
            depth = max(1, min(int(args.get("depth") or 4), 8))
            max_nodes = max(20, min(int(args.get("max_nodes") or 120), 400))
        except (TypeError, ValueError):
            return {"ok": False, "error": "depth / max_nodes 必须是整数"}
        hwnd = int(args.get("hwnd") or 0)
        with _lock:
            auto = _uia()
            root = _window(hwnd, auto)
            _check_root(root)
            path, ctrl = _locate(root, raw)
            result = _inspect_control(root, ctrl, path, hwnd, depth=depth,
                                      max_nodes=max_nodes)
        result["window"] = (root.Name or "").strip()[:60]
        safety.audit("ui_inspect", {"hwnd": hwnd, "path": path,
                                    "ready": bool(result.get("ready"))})
        return result

    def ui_map_tool(args: dict) -> dict:
        try:
            depth = max(1, min(int(args.get("depth") or 12), MAP_MAX_DEPTH))
            max_nodes = max(50, min(int(args.get("max_nodes") or 3000), 8000))
            max_controls = max(10, min(int(args.get("max_controls") or 120), 400))
            max_chars = max(1200, min(int(args.get("max_chars") or MAP_OUTPUT_CHARS), 12000))
        except (TypeError, ValueError):
            return {"ok": False, "error": "depth / max_nodes / max_controls / max_chars 必须是整数"}
        with _lock:
            auto = _uia()
            root = _window(args.get("hwnd"), auto)
            _check_root(root)
            result = _deep_map(
                root, depth=depth, max_nodes=max_nodes, max_controls=max_controls,
                max_chars=max_chars, start_path=str(args.get("path") or ""),
                include_offscreen=bool(args.get("include_offscreen")),
            )
        result["window"] = (root.Name or "").strip()[:60]
        safety.audit("ui_map", {"hwnd": args.get("hwnd"), "nodes": result.get("nodes"),
                                "controls": result.get("controls"),
                                "window": result["window"]})
        return result

    def ui_find_tool(args: dict) -> dict:
        name = str(args.get("name") or "").strip()
        ctype = str(args.get("control_type") or "").strip()
        aid = str(args.get("automation_id") or "").strip()
        cls = str(args.get("class_name") or "").strip()
        want_labels = bool(args.get("labels"))
        has_filter = any((name, ctype, aid, cls))
        if not has_filter and not want_labels:
            return {"ok": False, "error": "请至少提供 name / control_type / automation_id / class_name 之一"}
        default_results = 200 if want_labels else 10
        try:
            max_results = max(1, min(int(args.get("max_results") or default_results),
                                     500 if want_labels else 100))
        except (TypeError, ValueError):
            max_results = default_results
        max_depth = max(1, min(int(args.get("depth") or READ_DEPTH), READ_DEPTH))
        with _lock:
            auto = _uia()
            root = _window(args.get("hwnd"), auto)
            _check_root(root)
            window = (root.Name or "").strip()[:60]
            if want_labels and not has_filter:
                items = scan_label_controls(root, INTERACTIVE_TYPES, max_results, max_depth)
                result = {
                    "ok": True, "window": window, "count": len(items),
                    "labels": "|".join(item["n"] for item in items),
                    "truncated": len(items) >= max_results,
                    "hint": "labels 是窗口界面树中的可交互控件名称（| 分隔）。"
                            "按任意顺序传给 ui_act action=click_many targets=[...] 批量点击。",
                }
            else:
                result = _find(root, name, ctype, aid, cls, bool(args.get("exact")),
                               max_results, max_depth)
                result["window"] = window
                if want_labels:
                    items = result.get("items") or []
                    result = {
                        "ok": True, "window": window, "count": len(items),
                        "labels": "|".join(
                            str(it.get("n") or it.get("i") or it.get("p") or "").strip()
                            or str(it.get("p")) for it in items),
                        "truncated": bool(result.get("truncated")),
                        "hint": "labels 为匹配到的控件名称（| 分隔）。",
                    }
        safety.audit("ui_find", {"hwnd": args.get("hwnd"), "name": name,
                                 "found": result.get("count", len(result.get("items") or []))})
        return result

    def ui_act_tool(args: dict) -> dict:
        try:
            return _ui_act(args)
        except LookupError as e:
            return {"ok": False, "error": f"元素路径已失效：{e}",
                    "hint": "重新调用 ui_tree 获取最新路径后再操作。"}
        except TypeError as e:
            return {"ok": False,
                    "error": "这个控件不支持该操作（可能不可见或没有可点击区域）",
                    "hint": f"可改用 invoke，或先用 ui_tree 确认控件状态。原始错误：{e}"}
        except Exception as e:
            return {"ok": False, "error": f"操作失败：{type(e).__name__}: {e}",
                    "hint": "控件可能已变化，重新读取 ui_tree 后再试。"}

    def _ui_act(args: dict) -> dict:
        action = str(args.get("action") or "click").lower()
        if action == "click_many":
            raw = args.get("targets")
            if raw is None:
                raw = args.get("items", args.get("order"))
            targets = parse_target_list(raw)
            if not targets:
                return {"ok": False,
                        "error": "缺少 targets：按点击顺序给出控件名称或元素路径",
                        "hint": "名称来自 ui_find labels=true，例如 targets=\"开始,设置\" 或数组。"}
            if len(targets) > 500:
                return {"ok": False, "error": "宿主界面单次最多 500 个点击目标"}
            try:
                max_depth = max(1, min(int(args.get("depth") or READ_DEPTH), READ_DEPTH))
                interval_ms = max(0.0, min(1000.0, float(args.get("interval_ms") or 0)))
            except (TypeError, ValueError):
                max_depth = READ_DEPTH
                interval_ms = 0.0
            with _lock:
                auto = _uia()
                root = _window(args.get("hwnd"), auto)
                _check_root(root)
                window = (root.Name or "").strip()[:60]
                _activate(int(args.get("hwnd")))
                resolved, missing = resolve_targets(
                    root, targets, str(args.get("by") or "auto"), max_depth)
                started = time.perf_counter()
                clicked = 0
                for target, ctrl in resolved:
                    try:
                        ctrl.Click()
                        clicked += 1
                    except Exception:
                        missing.append(target)
                    if interval_ms > 0:
                        time.sleep(interval_ms / 1000.0)
                elapsed_ms = max(1, int(round((time.perf_counter() - started) * 1000)))
            cpm = int(round(clicked * 60000.0 / elapsed_ms)) if clicked else 0
            safety.audit("ui_act", {"hwnd": args.get("hwnd"), "action": action,
                                    "window": window, "clicked": clicked,
                                    "requested": len(targets)})
            result = {
                "ok": clicked > 0, "action": action, "window": window,
                "requested": len(targets), "clicked": clicked,
                "missing_count": len(missing), "missing": missing[:20],
                "elapsed_ms": elapsed_ms, "clicks_per_minute": cpm,
            }
            if not clicked:
                result["error"] = "没有找到可点击的控件"
                result["hint"] = "先用 ui_find labels=true 获取控件名称，或 ui_tree 查看路径。"
                return result
            result["output"] = (
                f"已在「{window}」批量点击 {clicked}/{len(targets)} 个控件，"
                f"用时 {elapsed_ms} ms（{cpm} 次/分钟）"
                + (f"，{len(missing)} 个未找到" if missing else "")
            )
            return result
        if action not in ("click", "double_click", "right_click", "focus",
                          "invoke", "set_text", "send_keys", "scroll", "paste"):
            return {"ok": False, "error": f"不支持的动作：{action}"}
        with _lock:
            auto = _uia()
            root = _window(args.get("hwnd"), auto)
            _check_root(root)
            raw_path = str(args.get("path") or "")
            if action == "scroll" and not raw_path.strip():
                ctrl = root
            else:
                ctrl = _element(root, raw_path, str(args.get("by") or "auto"))
            info = {
                "window": (root.Name or "").strip()[:60],
                "control": (ctrl.Name or "").strip()[:80],
                "type": _type_name(ctrl),
            }
            _activate(int(args.get("hwnd")))
            if action == "click":
                ctrl.Click()
            elif action == "double_click":
                ctrl.DoubleClick()
            elif action == "right_click":
                ctrl.RightClick()
            elif action == "focus":
                ctrl.SetFocus()
            elif action == "invoke":
                try:
                    ctrl.GetInvokePattern().Invoke()
                except Exception:
                    ctrl.Click()
            elif action == "set_text":
                text = str(args.get("text") or "")[:MAX_TEXT]
                if not text:
                    return {"ok": False, "error": "缺少 text"}
                done = False
                try:
                    ctrl.GetValuePattern().SetValue(text)
                    done = True
                except Exception:
                    pass
                if not done:
                    ctrl.SetFocus()
                    auto.SendKeys("{Ctrl}a")
                    auto.SendKeys(text.replace("{", "{{}").replace("}", "{}}"))
                info["text"] = text[:120]
            elif action == "send_keys":
                keys = str(args.get("keys") or "").strip().lower()
                if not keys:
                    return {"ok": False, "error": "缺少 keys"}
                tokens = [t for t in keys.replace(",", " ").split() if t]
                unknown = [t for t in tokens if t not in KEY_MAP]
                if unknown:
                    return {
                        "ok": False,
                        "error": f"不支持的按键：{', '.join(unknown)}。可用：{', '.join(KEY_MAP)}",
                    }
                ctrl.SetFocus()
                auto.SendKeys("".join(KEY_MAP[t] for t in tokens))
                info["keys"] = " ".join(tokens)
            elif action == "scroll":
                direction = str(args.get("direction") or "down").strip().lower()
                if direction not in ("up", "down"):
                    return {"ok": False, "error": "direction 只能是 up 或 down"}
                try:
                    times = max(1, min(20, int(args.get("times") or 3)))
                except (TypeError, ValueError):
                    times = 3
                try:
                    ctrl.SetFocus()
                except Exception:
                    pass
                try:
                    if direction == "down":
                        ctrl.WheelDown(wheelTimes=times)
                    else:
                        ctrl.WheelUp(wheelTimes=times)
                except Exception:
                    # 控件不支持滚轮定位时退回页面滚动键
                    try:
                        ctrl.SetFocus()
                        for _ in range(times):
                            auto.SendKeys("{PageDown}" if direction == "down" else "{PageUp}")
                            time.sleep(0.06)
                    except Exception as e:
                        return {"ok": False, "error": f"滚动失败：{e}",
                                "hint": "可改用 send_keys 发送 pgdn/pgup，或操作滚动条控件。"}
                info["direction"] = direction
                info["times"] = times
            elif action == "paste":
                text = str(args.get("text") or "")[:MAX_TEXT]
                if not text:
                    return {"ok": False, "error": "缺少 text"}
                if not _set_clipboard_text(text):
                    return {"ok": False, "error": "无法写入剪贴板"}
                ctrl.SetFocus()
                time.sleep(0.05)
                auto.SendKeys("{Ctrl}v")
                info["text"] = text[:120]
        safety.audit("ui_act", {"hwnd": args.get("hwnd"), "path": args.get("path"),
                                "action": action, **info})
        return {
            "ok": True,
            "action": action,
            "control": info,
            "output": f"已在「{info['window']}」对「{info['control'] or info['type']}」执行 {action}",
        }

    def release_control_tool(args: dict) -> dict:
        fn = _control_release
        if fn is None:
            return {"ok": False, "error": "当前没有正在进行的屏幕接管",
                    "hint": "只有在 AI 控制屏幕时才能交还控制权。"}
        try:
            fn()
        except Exception as e:
            return {"ok": False, "error": f"交还控制权失败：{e}"}
        return {"ok": True, "output": "已把电脑控制权交还给用户"}

    reg.add(Tool(
        name="release_control",
        description=(
            "交还电脑控制权并退出电脑控制模式：结束屏幕接管、隐藏边缘光晕、恢复用户的键鼠输入。"
            "电脑控制模式下只能使用桌面工具；界面操作一旦做完就立刻调用本工具，"
            "否则无法写文件、改文件或执行命令。"
        ),
        parameters={"type": "object", "properties": {}},
        handler=release_control_tool,
        tag="ui",
    ))
    reg.add(Tool(
        name="ui_windows",
        description=(
            "电脑操作第一步：列出当前打开的窗口（标题、程序、窗口句柄 hwnd）。"
            "调用后会进入电脑控制模式（用户暂时无法使用键鼠），拿到 hwnd 后用 "
            "ui_tree / ui_find / ui_act 操作，完成后立刻调用 release_control 退出。"
            "要操作被窗口挡住的桌面图标时，先找「任务栏」窗口（Shell_TrayWnd），"
            "用 ui_find(labels=true) 找到「显示桌面」并 click_many 点击，桌面就会露出。"
        ),
        parameters={"type": "object", "properties": {}},
        handler=ui_windows_tool,
        tag="desktop",
    ))
    reg.add(Tool(
        name="ui_tree",
        description=(
            "读取窗口局部 UI 树（缩进层级 + 元素路径 path、类型、名称/id）。用于查看某个子树。"
            "默认 depth=3、max_nodes=80；整页规划请用 ui_map 深挖组件树。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "hwnd": {"type": "integer", "description": "窗口句柄，来自 ui_windows"},
                "depth": {"type": "integer", "description": "展开层数 1-12，默认 3"},
                "max_nodes": {"type": "integer", "description": "最多返回元素数 20-1200，默认 80"},
                "path": {"type": "string", "description": "可选：从某个元素开始展开，如 0.2"},
            },
            "required": ["hwnd"],
        },
        handler=ui_tree_tool,
        tag="desktop",
    ))
    reg.add(Tool(
        name="ui_inspect",
        description=(
            "点击前探测单个按钮/控件：从组件树解析目标（path 或控件名称），返回它的功能标签、"
            "控件 id、坐标、启用/可见状态、父级容器链、子树结构，以及中心点是否被其他窗口遮挡。"
            "在 ui_act 点击前先用本工具扫一遍目标控件，确认功能匹配且状态可用后再决定是否点击。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "hwnd": {"type": "integer", "description": "窗口句柄，来自 ui_windows"},
                "path": {"type": "string", "description": "控件路径（ui_map/ui_tree/ui_find 返回）或控件名称"},
                "name": {"type": "string", "description": "控件名称（path 为空时使用）"},
                "depth": {"type": "integer", "description": "子树展开深度 1-8，默认 4"},
                "max_nodes": {"type": "integer", "description": "子树最多节点 20-400，默认 120"},
            },
            "required": ["hwnd"],
        },
        handler=ui_inspect_tool,
        read_only=True,
        tag="desktop",
    ))
    reg.add(Tool(
        name="ui_map",
        description=(
            "页面结构规划（深组件树）：深层遍历窗口组件（默认深度 12、最多 3000 节点），"
            "把每个按钮/菜单/输入框/自定义控件映射为可读功能标签、控件 id、坐标和所在容器，"
            "并输出缩进的组件树。进入目标页面后先用截图 + ui_map 规划每个按钮对应的功能，"
            "再按返回的 path 用 ui_act 操作；弹窗/菜单打开后重新 ui_map（可传 path 聚焦子树）。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "hwnd": {"type": "integer", "description": "窗口句柄，来自 ui_windows"},
                "path": {"type": "string", "description": "可选：从某个元素/子树开始分析"},
                "depth": {"type": "integer", "description": "最大遍历深度 1-16，默认 12"},
                "max_nodes": {"type": "integer", "description": "最多遍历节点 50-8000，默认 3000"},
                "max_controls": {"type": "integer", "description": "最多列出控件 10-400，默认 120"},
                "max_chars": {"type": "integer", "description": "输出字符预算 1200-12000，默认 3300"},
                "include_offscreen": {"type": "boolean", "description": "是否包含不可见/离屏控件，默认 false"},
            },
            "required": ["hwnd"],
        },
        handler=ui_map_tool,
        read_only=True,
        tag="desktop",
    ))
    reg.add(Tool(
        name="ui_find",
        description=(
            "在窗口的 UI 树里按名称/类型/自动化 ID 查找控件，返回元素路径 path。"
            "name 默认模糊匹配（包含即可），exact=true 时精确匹配；control_type 如 Button、Edit、MenuItem。"
            "labels=true 时只返回紧凑的控件名称列表（| 分隔），适合先拿全部按钮再批量操作。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "hwnd": {"type": "integer", "description": "窗口句柄，来自 ui_windows"},
                "name": {"type": "string", "description": "控件名称/文字"},
                "control_type": {"type": "string", "description": "控件类型，如 Button、Edit"},
                "automation_id": {"type": "string", "description": "自动化 ID"},
                "class_name": {"type": "string", "description": "窗口类名片段"},
                "exact": {"type": "boolean", "description": "名称是否精确匹配"},
                "depth": {"type": "integer", "description": "搜索深度 1-6，默认 6"},
                "max_results": {"type": "integer", "description": "最多返回条数，默认 10，最大 500"},
                "labels": {"type": "boolean", "description": "只返回紧凑名称列表"},
            },
            "required": ["hwnd"],
        },
        handler=ui_find_tool,
        tag="desktop",
    ))
    reg.add(Tool(
        name="ui_act",
        description=(
            "对 UI 元素执行操作（需要用户确认）：click 单击、double_click 双击、"
            "right_click 右键、focus 聚焦、invoke 触发默认动作、set_text 写入文字、"
            "paste 粘贴文字（写入剪贴板后 Ctrl+V）、send_keys 发送按键（enter/tab/esc/"
            "up/down/left/right/backspace/delete/ctrl+a/ctrl+c/ctrl+v/ctrl+s/ctrl+z/ctrl+y）、"
            "scroll 在控件/列表上滚轮滚动（direction=up/down，times 次数）、click_many 按 "
            "targets 顺序对多个控件连续执行界面树点击（单次确认）。path 来自 ui_tree/ui_find，"
            "也可以是控件名称；按名称批量点击优先用 click_many targets=[...]。"
            "点击前先用 ui_inspect(hwnd, path=...) 探测目标控件功能与状态，再决定是否点击。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "hwnd": {"type": "integer", "description": "窗口句柄"},
                "path": {"type": "string", "description": "元素路径（如 0.2.1）或控件名称（如 保存），名称支持包含匹配"},
                "action": {
                    "type": "string",
                    "enum": ["click", "double_click", "right_click", "focus",
                             "invoke", "set_text", "paste", "send_keys", "scroll",
                             "click_many"],
                },
                "text": {"type": "string", "description": "set_text / paste 时要写入的文字"},
                "keys": {"type": "string", "description": "send_keys 时的按键，空格分隔"},
                "direction": {"type": "string", "enum": ["up", "down"],
                              "description": "scroll 方向，默认 down"},
                "times": {"type": "integer", "description": "scroll 滚动次数 1-20，默认 3"},
                "targets": {
                    "description": "click_many 的目标顺序：控件名称/路径数组或逗号分隔字符串",
                },
                "by": {"type": "string", "enum": ["auto", "name", "path"]},
                "interval_ms": {"type": "number"},
                "depth": {"type": "integer", "description": "click_many 扫描深度 1-6"},
            },
            "required": ["hwnd", "action"],
        },
        handler=ui_act_tool,
        needs_confirm=True,
        tag="desktop",
    ))
    reg.add(Tool(
        name="app_focus_capture",
        description=(
            "把指定软件窗口从最小化恢复、聚焦到前台并截图，适合需要查看某个应用当前画面的任务。"
            "title 为窗口标题或程序名关键字；也可以先用 ui_windows 拿到 hwnd。"
            "action=restore 恢复、maximize 最大化、focus 仅聚焦；capture=false 时只切换不截图。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "窗口标题或程序名关键字，如 记事本、chrome"},
                "hwnd": {"type": "integer", "description": "可选：窗口句柄，优先于 title"},
                "action": {
                    "type": "string",
                    "enum": ["restore", "maximize", "focus"],
                },
                "capture": {"type": "boolean", "description": "是否截图，默认 true"},
            },
        },
        handler=lambda args: app_focus_capture_tool(args, config, safety),
        tag="desktop",
    ))

    # ---------------- 桌面控制命令行：一次调用执行多行命令 ----------------
    def ui_cli_tool(args: dict) -> dict:
        """命令式桌面控制台：一次调用按行执行多条桌面命令，减少模型往返轮次。"""
        raw_script = args.get("script")
        commands_raw = args.get("commands")
        if isinstance(commands_raw, list):
            script_text = "\n".join(str(x) for x in commands_raw)
        elif isinstance(raw_script, str) and raw_script.strip():
            script_text = raw_script
        elif isinstance(commands_raw, str):
            script_text = commands_raw
        else:
            script_text = ""
        lines = [ln.strip() for ln in script_text.replace("\r\n", "\n").split("\n")]
        lines = [ln for ln in lines if ln and not ln.startswith("#")]
        if not lines:
            return {"ok": False,
                    "error": "缺少 script：每行一条命令，如 windows / close 记事本 / launch 记事本",
                    "hint": "先用 windows 查看窗口，再用 close / launch / find / act 操作。"}
        if len(lines) > 80:
            return {"ok": False, "error": "单次最多 80 行命令"}
        stop_on_error = bool(args.get("stop_on_error"))
        state: dict = {"hwnd": 0, "title": "", "wins": {}, "nodes": {}}

        def list_wins() -> list[dict]:
            with _lock:
                return _list_windows()

        def resolve_win(token: str, wins: list[dict] | None = None):
            """把 #序号 / hwnd / active / 标题关键字 解析为窗口条目。"""
            items = wins if wins is not None else list_wins()
            tok = str(token or "").strip()
            if not tok:
                cur_hwnd = state["hwnd"]
                if cur_hwnd:
                    for it in items:
                        if it["hwnd"] == cur_hwnd:
                            return it, ""
                act = next((it for it in items if it["active"]), None)
                return (act, "") if act else (None, "没有活动窗口，请先执行 windows")
            low = tok.lower()
            if low in ("active", "当前", "前台"):
                act = next((it for it in items if it["active"]), None)
                return (act, "") if act else (None, "没有活动窗口")
            if tok.startswith("#") and tok[1:].isdigit():
                it = state["wins"].get(int(tok[1:]))
                return (it, "") if it else (None, f"窗口引用 {tok} 不存在，请先执行 windows")
            if tok.isdigit():
                hwnd = int(tok)
                for it in items:
                    if it["hwnd"] == hwnd:
                        return it, ""
                return None, f"窗口 hwnd={hwnd} 不存在"
            needle = low

            def _score(it: dict) -> int:
                title_l = it["title"].lower()
                proc_l = (it["proc"] or "").lower()
                if title_l == needle:
                    return 0
                if title_l.startswith(needle):
                    return 1
                if needle in title_l:
                    return 2
                if len(needle) >= 3 and needle in proc_l:
                    return 3
                return 9

            scored = [(it, _score(it)) for it in items]
            matches = [(it, r) for it, r in scored if r < 9]
            if not matches:
                return None, f"没有找到标题/程序包含「{tok}」的窗口"
            # 精确标题 > 前缀 > 包含 > 进程名；同级里优先当前/未最小化/标题更短
            matches.sort(key=lambda pair: (pair[1], bool(pair[0]["blocked"]),
                                           not pair[0]["active"], pair[0]["minimized"],
                                           len(pair[0]["title"])))
            return matches[0][0], ""

        def guard_win(it: dict) -> str:
            if it.get("blocked"):
                return f"不能操作「{it.get('title')}」：{it.get('reason') or '受保护窗口'}"
            return ""

        def window_from(opts: dict):
            tok = str(opts.get("win") or "").strip()
            if tok:
                it, err = resolve_win(tok)
                if not it:
                    return 0, err
                err = guard_win(it)
                if err:
                    return 0, err
                state["hwnd"] = it["hwnd"]
                state["title"] = it.get("title") or ""
                return it["hwnd"], ""
            it, err = resolve_win("")
            if not it:
                return 0, err
            err = guard_win(it)
            if err:
                return 0, err
            state["hwnd"] = it["hwnd"]
            state["title"] = it.get("title") or ""
            return it["hwnd"], ""

        def cmd_windows(rest: list[str]) -> tuple[bool, str]:
            kw = (rest[0] if rest else "").lower()
            wins = list_wins()
            got = [it for it in wins
                   if not kw or kw in it["title"].lower() or kw in (it["proc"] or "").lower()]
            state["wins"] = {i: it for i, it in enumerate(got, 1)}
            out = []
            for i, it in enumerate(got, 1):
                flags = []
                if it["active"]:
                    flags.append("当前")
                if it["minimized"]:
                    flags.append("最小化")
                if it["blocked"]:
                    flags.append("禁止")
                tail = (" [" + "/".join(flags) + "]") if flags else ""
                out.append(f"#{i} hwnd={it['hwnd']} 「{it['title']}」 "
                           f"{it['proc'] or '?'} {it['w']}x{it['h']}{tail}")
            return True, "\n".join(out) or "没有匹配的可见窗口"

        def cmd_use(rest: list[str], opts: dict) -> tuple[bool, str]:
            plain, parsed = _cli_split_opts(rest)
            tok = " ".join(plain) or str(parsed.get("win") or "")
            it, err = resolve_win(tok)
            if not it:
                return False, err
            err = guard_win(it)
            if err:
                return False, err
            state["hwnd"] = it["hwnd"]
            state["title"] = it.get("title") or ""
            return True, f"当前窗口「{it['title']}」 hwnd={it['hwnd']}"

        def cmd_close(rest: list[str], opts: dict) -> tuple[bool, str]:
            plain, parsed = _cli_split_opts(rest)
            tok = " ".join(plain) or str(parsed.get("win") or "")
            it, err = resolve_win(tok)
            if not it:
                return False, err
            err = guard_win(it)
            if err:
                return False, err
            hwnd = int(it["hwnd"])
            title = str(it.get("title") or "")
            user32 = ctypes.windll.user32
            try:
                user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE：与点击标题栏关闭等价
            except Exception as e:
                return False, f"发送关闭消息失败：{e}"
            closed = False
            deadline = time.perf_counter() + 0.9
            while time.perf_counter() < deadline:
                time.sleep(0.06)
                try:
                    if not user32.IsWindow(hwnd) or not user32.IsWindowVisible(hwnd):
                        closed = True
                        break
                except Exception:
                    closed = True
                    break
            if not closed:
                # 部分应用只响应标题栏系统命令 SC_CLOSE，补发一次
                try:
                    user32.PostMessageW(hwnd, 0x0112, 0xF060, 0)
                except Exception:
                    pass
                time.sleep(0.35)
                try:
                    closed = not (user32.IsWindow(hwnd) and user32.IsWindowVisible(hwnd))
                except Exception:
                    closed = True
            if closed:
                safety.audit("desktop_cli", {"cmd": "close", "hwnd": hwnd, "title": title,
                                             "ok": True})
                return True, f"已关闭「{title}」"
            return False, f"已发送关闭指令，但「{title}」仍在（可能弹出保存确认或应用拒绝关闭）"

        def cmd_focus(rest: list[str], opts: dict) -> tuple[bool, str]:
            plain, parsed = _cli_split_opts(rest)
            tok = " ".join(plain) or str(parsed.get("win") or "")
            it, err = resolve_win(tok)
            if not it:
                return False, err
            err = guard_win(it)
            if err:
                return False, err
            _activate(int(it["hwnd"]))
            state["hwnd"] = it["hwnd"]
            state["title"] = it.get("title") or ""
            return True, f"已聚焦「{it['title']}」 hwnd={it['hwnd']}"

        def cmd_ls(rest: list[str], opts: dict) -> tuple[bool, str]:
            plain, opts = _cli_split_opts(rest)
            hwnd, err = window_from(opts)
            if not hwnd:
                return False, err
            try:
                depth = int(opts.get("depth") or 4)
                nodes = int(opts.get("nodes") or 160)
            except (TypeError, ValueError):
                return False, "depth / nodes 必须是整数"
            r = ui_tree_tool({"hwnd": hwnd, "depth": depth, "max_nodes": nodes,
                              "path": str(opts.get("path") or "")})
            if not r.get("ok"):
                return False, str(r.get("error") or "读取界面树失败")
            head = (f"窗口「{r.get('window') or state['title']}」 {r.get('count', 0)} 项"
                    + ("（已截断）" if r.get("truncated") else ""))
            return True, head + "\n" + str(r.get("output") or "")

        def resolve_node_path(target: str) -> str:
            """把 @序号 / 类型:名称 选择器 / 普通路径或名称解析为元素路径。"""
            t = str(target or "").strip()
            if not t:
                return ""
            if t.startswith("@") and t[1:].isdigit():
                idx = int(t[1:])
                path = state["nodes"].get(idx)
                if path is None:
                    cached = _CLI_NODE_CACHE.get(state["hwnd"])
                    if cached and time.time() - cached[0] <= 180.0:
                        path = cached[1].get(idx)
                if not path:
                    raise LookupError(
                        f"组件引用 {t} 不存在（请先在脚本里执行 tree 或 find 获取 @序号）")
                return path
            if ":" in t:
                prefix, rest = t.split(":", 1)
                p_low = prefix.strip().lower()
                if p_low in _CLI_TYPE_SELECTORS:
                    hwnd = state["hwnd"]
                    r = ui_find_tool({"hwnd": hwnd, "name": rest.strip(),
                                      "control_type": prefix.strip(),
                                      "max_results": 40, "depth": 12})
                    items = r.get("items") or []
                    pick = None
                    for it in items:
                        if not isinstance(it, dict):
                            continue
                        p = it.get("p") or it.get("path")
                        if not p:
                            continue
                        if pick is None or (pick.get("o") and not it.get("o")):
                            pick = it
                    if pick:
                        return str(pick.get("p") or pick.get("path"))
                    raise LookupError(f"没有找到 {prefix}:{rest} 对应的控件")
            return t

        def cmd_tree(rest: list[str], opts: dict) -> tuple[bool, str]:
            """整棵组件树（DOM 树）深度探测：一次遍历全部层级，支持过滤与 @序号 索引。"""
            plain, opts = _cli_split_opts(rest)
            hwnd, err = window_from(opts)
            if not hwnd:
                return False, err
            try:
                depth = int(opts.get("depth") or 18)
                max_nodes = int(opts.get("max") or opts.get("nodes") or 2500)
                time_limit = float(opts.get("time") or 4.0)
                limit = int(opts.get("limit") or 160)
                chars_budget = int(opts.get("chars") or 4500)
            except (TypeError, ValueError):
                return False, "depth / max / time / limit / chars 参数格式不正确"
            flt = str(opts.get("filter") or "").strip().lower()
            typ = str(opts.get("type") or "").strip().lower()
            if typ.endswith("control"):
                typ = typ[:-7]
            show_all = bool(opts.get("all"))
            count_only = bool(opts.get("count"))
            with _lock:
                auto = _uia()
                root = _window(hwnd, auto)
                _check_root(root)
                window_title = (root.Name or "").strip()[:60]
                probed = _probe_tree(root, max_depth=max(1, min(depth, 30)),
                                     max_nodes=max(20, min(max_nodes, 8000)),
                                     time_limit=time_limit)
            all_nodes = probed["nodes"]
            hist: dict[str, int] = {}
            for n in all_nodes:
                tname = n["t"] or "Unknown"
                hist[tname] = hist.get(tname, 0) + 1
            top_hist = sorted(hist.items(), key=lambda kv: -kv[1])[:8]
            hist_text = "、".join(f"{k} {v}" for k, v in top_hist)
            head = (f"窗口「{window_title}」共探测 {len(all_nodes)} 个组件"
                    + ("（受时间/数量限制已截断）" if probed["truncated"] else "")
                    + (f"；主要类型：{hist_text}" if hist_text else ""))
            safety.audit("desktop_cli", {"cmd": "tree", "hwnd": hwnd,
                                         "nodes": len(all_nodes),
                                         "truncated": probed["truncated"]})
            if count_only:
                return True, head
            selected: list[dict] = []
            filtered = bool(flt or typ)
            for n in all_nodes:
                if flt and flt not in n["n"].lower() and flt not in n["i"].lower():
                    continue
                if typ and n["t"].lower() != typ:
                    continue
                if not show_all and not filtered:
                    # 默认只列出有名称/id 的控件或有意义的控件类型，压掉无意义空面板
                    if not n["n"] and not n["i"] and n["t"].lower() not in _CLI_NAMED_TYPES:
                        continue
                selected.append(n)
            state["nodes"] = {}
            lines: list[str] = []
            used_chars = 0
            more = 0
            for i, n in enumerate(selected, 1):
                if len(lines) >= limit or used_chars >= chars_budget:
                    more = len(selected) - len(lines)
                    break
                flags = []
                if not n["e"]:
                    flags.append("禁用")
                if n["o"]:
                    flags.append("不可见")
                tail = f" [{'/'.join(flags)}]" if flags else ""
                idpart = f" id={n['i']}" if n["i"] else ""
                namepart = f' "{n["n"]}"' if n["n"] else ""
                seg = f"@{i} {n['p']} d{n['d']} {n['t']}{namepart}{idpart}{tail}"
                if used_chars + len(seg) + 1 > chars_budget and lines:
                    more = len(selected) - len(lines)
                    break
                lines.append(seg)
                used_chars += len(seg) + 1
                state["nodes"][i] = n["p"]
            if state["nodes"]:
                _CLI_NODE_CACHE[hwnd] = (time.time(), dict(state["nodes"]))
            summary = f"（列出 {len(lines)} 个 / 匹配 {len(selected)} 个）"
            if more > 0 or len(selected) > len(lines):
                summary += f"；其余 {max(more, len(selected) - len(lines))} 个可用 --filter=关键字 / --type=类型 或 --all 查看"
            return True, head + "\n" + summary + ("\n" + "\n".join(lines) if lines else "")

        def cmd_find(rest: list[str], opts: dict) -> tuple[bool, str]:
            plain, opts = _cli_split_opts(rest)
            hwnd, err = window_from(opts)
            if not hwnd:
                return False, err
            name = " ".join(plain).strip()
            labels = bool(opts.get("labels"))
            ctype = str(opts.get("type") or opts.get("control_type") or "").strip()
            try:
                limit = int(opts.get("limit") or (200 if labels else 20))
                depth = int(opts.get("depth") or 6)
            except (TypeError, ValueError):
                return False, "limit / depth 必须是整数"
            if not name and not ctype:
                r = ui_find_tool({"hwnd": hwnd, "labels": True, "max_results": limit,
                                  "depth": depth})
                if not r.get("ok"):
                    return False, str(r.get("error") or "查找失败")
                return True, f"共 {r.get('count', 0)} 个可交互控件：{r.get('labels') or ''}"
            r = ui_find_tool({"hwnd": hwnd, "name": name, "control_type": ctype,
                              "labels": labels, "exact": bool(opts.get("exact")),
                              "max_results": limit, "depth": depth})
            if not r.get("ok"):
                return False, str(r.get("error") or "没有找到匹配控件")
            if labels:
                return True, f"匹配 {r.get('count', 0)} 个：{r.get('labels') or ''}"
            items = r.get("items") or r.get("results") or []
            state["nodes"] = {}
            out = [f"匹配 {len(items)} 个控件："]
            for idx, it in enumerate(items[:40], 1):
                if isinstance(it, dict):
                    p = it.get("p") or it.get("path") or "?"
                    if p != "?":
                        state["nodes"][idx] = str(p)
                    seg = f"@{idx} {p} {it.get('t') or it.get('type') or ''} \"{it.get('n') or it.get('name') or ''}\""
                    if it.get("i"):
                        seg += f" id={it.get('i')}"
                    if it.get("o"):
                        seg += " [不可见]"
                    out.append(seg)
            if state["nodes"]:
                _CLI_NODE_CACHE[hwnd] = (time.time(), dict(state["nodes"]))
            if len(out) == 1 and r.get("output"):
                out.append(str(r["output"]))
            return True, "\n".join(out)

        def cmd_map(rest: list[str], opts: dict) -> tuple[bool, str]:
            plain, opts = _cli_split_opts(rest)
            hwnd, err = window_from(opts)
            if not hwnd:
                return False, err
            try:
                depth = int(opts.get("depth") or 10)
                controls = int(opts.get("controls") or 60)
                chars = int(opts.get("chars") or 2600)
            except (TypeError, ValueError):
                return False, "depth / controls / chars 必须是整数"
            r = ui_map_tool({"hwnd": hwnd, "depth": depth, "max_controls": controls,
                             "max_chars": chars, "path": str(opts.get("path") or "")})
            if not r.get("ok"):
                return False, str(r.get("error") or "组件映射失败")
            return True, str(r.get("output") or "")

        def cmd_inspect(rest: list[str], opts: dict) -> tuple[bool, str]:
            plain, opts = _cli_split_opts(rest)
            hwnd, err = window_from(opts)
            if not hwnd:
                return False, err
            target_raw = " ".join(plain).strip()
            if not target_raw:
                return False, "缺少控件路径或名称"
            try:
                target = resolve_node_path(target_raw)
            except LookupError as e:
                return False, str(e)
            r = ui_inspect_tool({"hwnd": hwnd, "path": target})
            if not r.get("ok"):
                return False, str(r.get("error") or "探测失败")
            return True, f"ready={bool(r.get('ready'))}\n" + str(r.get("output") or "")

        def cmd_act(rest: list[str], opts: dict) -> tuple[bool, str]:
            plain, opts = _cli_split_opts(rest)
            hwnd, err = window_from(opts)
            if not hwnd:
                return False, err
            if len(plain) < 2:
                return False, "用法：act <动作> <控件路径或名称> [参数]"
            action_raw = plain[0].lower()
            action = _CLI_ACTION_ALIASES.get(action_raw)
            if not action:
                return False, f"不支持的动作：{action_raw}"
            target_raw = plain[1]
            extra = plain[2:]
            # 坐标目标：act click 120,340 / act dblclick 120 340 / act rightclick 120,340 / act scroll 120,340 down 3
            coord = _coord_pair([target_raw] + extra)
            if coord is not None:
                if action in ("click", "double_click", "right_click"):
                    button = "right" if action == "right_click" else "left"
                    _screen_click(coord[0], coord[1], button, double=(action == "double_click"))
                    return True, f"已点击屏幕坐标 ({coord[0]}, {coord[1]})"
                if action == "scroll":
                    rest_dir = extra if _COORD_RE.match(target_raw) else extra[1:]
                    direction = rest_dir[0].lower() if rest_dir else "down"
                    times = int(rest_dir[1]) if len(rest_dir) > 1 and rest_dir[1].isdigit() else 3
                    _screen_scroll(coord[0], coord[1], direction, times)
                    return True, f"已在屏幕坐标 ({coord[0]}, {coord[1]}) 滚动 {times} 次"
                return False, "坐标目标仅支持 click / dblclick / rightclick / scroll；其他动作请用控件路径或名称"
            args_a: dict = {"hwnd": hwnd, "action": action, "by": opts.get("by") or "auto"}
            if action == "click_many":
                raw_targets = " ".join([target_raw] + extra)
                targets = [x.strip() for x in re.split(r"[|,，]+", raw_targets) if x.strip()]
                resolved_targets = []
                for piece in targets:
                    try:
                        resolved_targets.append(resolve_node_path(piece))
                    except LookupError:
                        resolved_targets.append(piece)
                args_a["targets"] = resolved_targets
            else:
                try:
                    target = resolve_node_path(target_raw)
                except LookupError as e:
                    return False, str(e)
            if action == "click_many":
                if opts.get("interval"):
                    try:
                        args_a["interval_ms"] = float(opts["interval"])
                    except (TypeError, ValueError):
                        pass
                if opts.get("depth"):
                    try:
                        args_a["depth"] = int(opts["depth"])
                    except (TypeError, ValueError):
                        pass
            elif action == "scroll":
                args_a["path"] = target
                direction = extra[0].lower() if extra else "down"
                args_a["direction"] = "up" if direction in ("up", "上") else "down"
                if len(extra) > 1 and extra[1].isdigit():
                    args_a["times"] = int(extra[1])
            elif action in ("set_text", "paste"):
                args_a["path"] = target
                args_a["text"] = " ".join(extra)
            elif action == "send_keys":
                args_a["path"] = target
                args_a["keys"] = " ".join(extra)
            else:
                args_a["path"] = target
            r = ui_act_tool(args_a)
            if not r.get("ok"):
                msg = str(r.get("error") or "操作失败")
                if r.get("hint"):
                    msg += "；" + str(r["hint"])
                return False, msg
            return True, str(r.get("output") or r.get("action") or "ok")

        def cmd_launch(rest: list[str], opts: dict) -> tuple[bool, str]:
            plain, _ = _cli_split_opts(rest)
            q = " ".join(plain).strip()
            if not q:
                return False, "用法：launch <程序名称或关键字>"
            from . import app_tools as app_tools_mod
            hits = app_tools_mod._app_list_hits(q)
            if hits:
                # 精确匹配优先，否则取第一个包含匹配；启动后把出现的窗口设为当前窗口
                ql = q.lower()
                exact = [it for it in hits if str(it.get("name") or "").lower() == ql]
                pick = exact[0] if exact else hits[0]
                result = app_tools_mod._app_launch_impl("", str(pick["name"]))
                if not result.get("ok"):
                    return False, str(result.get("error") or "启动失败")
                label = str(pick["name"])
            else:
                result = app_tools_mod._app_launch_impl(q.lower(), "")
                if not result.get("ok"):
                    result = app_tools_mod._app_launch_impl("", q)
                if not result.get("ok"):
                    return False, (str(result.get("error") or "启动失败") + " "
                                   + str(result.get("hint") or "")).strip()
                label = q
            safety.audit("desktop_cli", {"cmd": "launch", "query": q,
                                         "pid": result.get("pid"), "hwnd": result.get("hwnd")})
            hwnd = int(result.get("hwnd") or 0)
            if hwnd:
                state["hwnd"] = hwnd
                state["title"] = str(result.get("title") or label)
            return True, str(result.get("output") or f"已打开{label}")

        def cmd_listapps(rest: list[str], opts: dict) -> tuple[bool, str]:
            plain, _ = _cli_split_opts(rest)
            kw = " ".join(plain).strip()
            from . import app_tools as app_tools_mod
            hits = app_tools_mod._app_list_hits(kw)
            if not hits:
                return True, (f"没有找到匹配「{kw}」的已安装程序" if kw else "没有找到开始菜单程序")
            names = "、".join(str(it["name"]) for it in hits[:30])
            return True, f"找到 {len(hits)} 个程序：{names}"

        def cmd_waitwin(rest: list[str], opts: dict) -> tuple[bool, str]:
            plain, opts = _cli_split_opts(rest)
            kw = " ".join(plain).strip().lower()
            if not kw:
                return False, "用法：waitwin <窗口标题关键字> [--timeout=5]"
            try:
                timeout = float(opts.get("timeout") or 5.0)
            except (TypeError, ValueError):
                timeout = 5.0
            timeout = max(0.2, min(20.0, timeout))
            started = time.perf_counter()
            found = None
            while time.perf_counter() - started < timeout:
                for it in list_wins():
                    if kw in it["title"].lower():
                        found = it
                        break
                if found:
                    break
                time.sleep(0.12)
            if not found:
                return False, f"{timeout:g} 秒内没有出现标题含「{kw}」的窗口"
            err = guard_win(found)
            if err:
                return False, err
            state["hwnd"] = found["hwnd"]
            state["title"] = found.get("title") or ""
            return True, f"窗口已出现「{found['title']}」 hwnd={found['hwnd']}（已设为当前窗口）"

        def cmd_appinfo(rest: list[str], opts: dict) -> tuple[bool, str]:
            """获取应用实例信息：窗口句柄、进程、可执行文件路径、位置尺寸、状态。"""
            plain, opts = _cli_split_opts(rest)
            tok = " ".join(plain) or str(opts.get("win") or "")
            it, err = resolve_win(tok)
            if not it:
                return False, err
            exe = _proc_path(int(it.get("pid") or 0))
            flags = []
            if it.get("active"):
                flags.append("当前")
            if it.get("minimized"):
                flags.append("最小化")
            if it.get("blocked"):
                flags.append("禁止:" + str(it.get("reason") or "受保护"))
            state["hwnd"] = it["hwnd"]
            state["title"] = it.get("title") or ""
            return True, (
                f"「{it.get('title')}」 hwnd={it['hwnd']} pid={it.get('pid')} "
                f"proc={it.get('proc')} class={it.get('class')} "
                f"rect={it.get('x')},{it.get('y')},{it.get('w')}x{it.get('h')}"
                + (f" [{'/'.join(flags)}]" if flags else "")
                + (f"\nexe={exe}" if exe else ""))

        def cmd_shot(rest: list[str], opts: dict) -> tuple[bool, str]:
            """全屏截图并保存为文件（直接查看图片用 screenshot_capture(inline=true)）。"""
            try:
                from PIL import ImageGrab
            except ImportError:
                return False, "缺少截图组件（Pillow）"
            try:
                img = ImageGrab.grab(all_screens=True)
            except OSError as e:
                return False, f"截图失败：{e}"
            folder = config.output_dir / "screenshots"
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"shot_cli_{time.strftime('%Y%m%d_%H%M%S')}.png"
            img.save(path, "PNG")
            safety.audit("desktop_cli", {"cmd": "shot", "path": str(path),
                                         "size": [img.width, img.height]})
            return True, (f"截图已保存：{path}（{img.width}x{img.height}）；"
                          "需要把图片给模型看请调用 screenshot_capture(inline=true)")

        def cmd_drag(rest: list[str], opts: dict) -> tuple[bool, str]:
            plain, opts = _cli_split_opts(rest)
            c1 = _coord_pair(plain)
            if c1 is None:
                return False, "用法：drag x1,y1 x2,y2 [--duration=0.35] [--button=left]"
            consumed = 1 if _COORD_RE.match(plain[0]) else 2
            c2 = _coord_pair(plain[consumed:])
            if c2 is None:
                return False, "缺少终点坐标：drag x1,y1 x2,y2"
            try:
                duration = float(opts.get("duration") or 0.35)
            except (TypeError, ValueError):
                duration = 0.35
            button = str(opts.get("button") or "left")
            _screen_drag(c1[0], c1[1], c2[0], c2[1], duration, button)
            return True, f"已拖拽 ({c1[0]},{c1[1]}) → ({c2[0]},{c2[1]})"

        def cmd_key(rest: list[str], opts: dict) -> tuple[bool, str]:
            plain, _ = _cli_split_opts(rest)
            if not plain:
                return False, "用法：key <按键组合> [更多按键]，如 key enter / key ctrl+s / key win+d"
            for tok in plain:
                _send_key_combo(tok)
                time.sleep(0.04)
            return True, f"已按键：{' '.join(plain)}"

        def cmd_type(rest: list[str], opts: dict) -> tuple[bool, str]:
            plain, opts = _cli_split_opts(rest)
            text = " ".join(plain)
            if not text:
                return False, "用法：type <文本> [--enter]"
            _send_text_global(text)
            if opts.get("enter") or opts.get("submit"):
                _send_key_combo("enter")
            return True, f"已向当前焦点输入 {len(text)} 个字符" + ("并回车" if (opts.get("enter") or opts.get("submit")) else "")

        def cmd_paste(rest: list[str], opts: dict) -> tuple[bool, str]:
            plain, _ = _cli_split_opts(rest)
            text = " ".join(plain)
            if not text:
                return False, "用法：paste <文本>（写入剪贴板并在当前焦点 Ctrl+V）"
            if not _send_paste_global(text):
                return False, "写入剪贴板失败"
            return True, f"已粘贴 {len(text)} 个字符"

        def _act_cmd(action: str):
            def _run(rest: list[str], opts: dict) -> tuple[bool, str]:
                return cmd_act([action] + rest, opts)
            return _run

        executors = {
            "windows": cmd_windows,
            "appinfo": cmd_appinfo, "app": cmd_appinfo, "getapp": cmd_appinfo,
            "shot": cmd_shot, "screenshot": cmd_shot,
            "tree": cmd_tree, "dom": cmd_tree, "probe": cmd_tree, "scan": cmd_tree,
            "use": cmd_use, "use_window": cmd_use,
            "close": cmd_close, "close_window": cmd_close,
            "focus": cmd_focus, "activate": cmd_focus,
            "ls": cmd_ls,
            "find": cmd_find,
            "map": cmd_map,
            "inspect": cmd_inspect,
            "act": cmd_act, "do": cmd_act,
            "click": _act_cmd("click"), "dblclick": _act_cmd("dblclick"),
            "rightclick": _act_cmd("rightclick"), "invoke": _act_cmd("invoke"),
            "settext": _act_cmd("settext"), "setvalue": _act_cmd("setvalue"),
            "set_value": _act_cmd("setvalue"), "scroll": _act_cmd("scroll"),
            "drag": cmd_drag, "key": cmd_key, "keys_global": cmd_key,
            "type": cmd_type, "paste": cmd_paste,
            "launch": cmd_launch, "start": cmd_launch,
            "listapps": cmd_listapps, "apps": cmd_listapps,
            "waitwin": cmd_waitwin,
        }
        results = []
        out_lines = []
        ok_all = True
        started_all = time.perf_counter()
        for idx, line in enumerate(lines, 1):
            t0 = time.perf_counter()
            try:
                parts = _cli_split(line)
            except ValueError as e:
                ok, text = False, str(e)
            else:
                if not parts:
                    continue
                cmd = parts[0].lower()
                rest = parts[1:]
                fn = executors.get(cmd)
                if fn is None:
                    ok, text = False, f"未知命令：{parts[0]}"
                else:
                    # windows 单独接收位置参数；其余命令统一做选项拆分
                    opts_dummy: dict = {}
                    try:
                        if cmd == "windows":
                            ok, text = fn(rest)
                        else:
                            ok, text = fn(rest, opts_dummy)
                    except Exception as e:
                        ok, text = False, f"{type(e).__name__}: {e}"
            ms = int(round((time.perf_counter() - t0) * 1000))
            ok_all = ok_all and ok
            results.append({"line": idx, "cmd": line, "ok": ok, "ms": ms,
                            "output": text[:3000]})
            out_lines.append(f"[{idx}] {'✓' if ok else '✗'} {line} ({ms}ms)")
            if text:
                out_lines.append(text)
            if not ok and stop_on_error:
                break
        total_ms = int(round((time.perf_counter() - started_all) * 1000))
        output = "\n".join(out_lines)
        truncated = len(output) > 6000
        safety.audit("desktop_cli", {"lines": len(lines), "ok": ok_all,
                                     "ms": total_ms})
        return {
            "ok": ok_all,
            "count": len(results),
            "ms": total_ms,
            "results": results,
            "output": output[:6000],
            "truncated": truncated,
        }

    reg.add(Tool(
        name="desktop_cli",
        description=(
            "桌面控制命令行（首选桌面操作方式）：一次调用输入多行脚本命令，快速批量操作窗口与 UI 组件。"
            "每行一条命令，含空格的参数用引号包裹；命令：\n"
            "windows [关键字] 列出可见窗口（#1、#2…索引）；\n"
            "use <#序号|hwnd|标题关键字|active> 设置当前窗口；appinfo <窗口目标> 获取应用实例信息（hwnd/pid/进程/可执行文件路径/位置尺寸/状态）；\n"
            "close <#序号|hwnd|标题关键字> 关闭窗口；focus <窗口目标> 还原并聚焦；\n"
            "tree [--depth=18] [--max=2500] [--filter=关键字] [--type=Button] [--all] [--count] "
            "一次探测整棵组件树（DOM 树），返回组件总数/类型统计与带 @序号 的深层组件列表；\n"
            "ls [--depth=4] [--nodes=160] [--path=0.2] 读取当前窗口浅层 UI 树；\n"
            "find [关键字] [--type=Button] [--exact] [--labels] [--limit=20] 查找控件并生成 @序号；\n"
            "map [--depth=10] [--controls=60] [--chars=2600] 深挖控件功能映射；\n"
            "inspect <控件路径或名称> 探测控件是否可用；\n"
            "act <动作> <控件目标> [参数]：click/dblclick/rightclick/focus/invoke/"
            "settext <文字>/paste <文字>/keys <按键>/scroll <up|down> <次数>/clickmany <目标1|目标2>；"
            "目标可用 @序号（来自 tree/find 输出，支持跨调用 180 秒内缓存）、"
            "类型:名称 选择器（如 Button:保存、Edit:搜索）或深层数字路径（如 0.3.1.0.2）；\n"
            "click/dblclick/rightclick/setvalue/scroll 可直接作命令：如 click 120,340（或 120 340）按屏幕坐标点击、"
            "click @12 点控件、click Button:保存、scroll x,y down 3；\n"
            "drag x1,y1 x2,y2 [--duration=0.35] 鼠标拖拽；key ctrl+s / key enter 发送全局按键（支持 win+d、alt+f4）；\n"
            "type <文本> [--enter] 向当前焦点输入文本；paste <文本> 粘贴文本；shot 保存全屏截图（内联看图用 screenshot_capture）；\n"
            "launch <程序名称或关键字> 启动开始菜单应用；listapps [关键字] 列出程序；\n"
            "waitwin <标题关键字> [--timeout=5] 等待窗口出现并设为当前窗口。\n"
            "命令加 --win=<窗口目标> 可临时切换目标窗口；每行都会单独返回 ✓/✗、耗时与输出，"
            "ok 表示全部行成功。做完界面操作后仍需调用 release_control 退出电脑控制模式。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "script": {"type": "string",
                           "description": "多行命令脚本，每行一条命令，例如：\nwindows\nclose 记事本"},
                "commands": {"type": "array", "items": {"type": "string"},
                             "description": "可选：命令数组（与 script 二选一）"},
                "stop_on_error": {"type": "boolean",
                                  "description": "某行失败时是否停止后续命令，默认 false"},
            },
        },
        handler=ui_cli_tool,
        needs_confirm=True,
        tag="desktop",
    ))
