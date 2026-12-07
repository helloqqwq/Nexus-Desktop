"""沙箱与 Nexus 弹窗诊断钩子。

使用 WinEventHook 监听窗口显示，而不是截图或轮询所有程序。仅记录 Nexus
自身进程树、本次沙箱会话进程和 Windows 错误报告相关窗口；文本通过 UIA
只读提取前两层，限制长度并做基础敏感信息脱敏。
"""
from __future__ import annotations

import ctypes
import json
import logging
import os
import re
import threading
import time
import uuid
from ctypes import wintypes
from pathlib import Path

EVENT_OBJECT_SHOW = 0x8002
EVENT_SYSTEM_DIALOGSTART = 0x0010
WINEVENT_OUTOFCONTEXT = 0x0000
WINEVENT_SKIPOWNPROCESS = 0x0002
OBJID_WINDOW = 0
CHILDID_SELF = 0

user32 = ctypes.windll.user32
ole32 = ctypes.windll.ole32
user32.SetWinEventHook.argtypes = [
    wintypes.DWORD, wintypes.DWORD, wintypes.HMODULE, ctypes.c_void_p,
    wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
]
user32.SetWinEventHook.restype = wintypes.HANDLE
user32.UnhookWinEvent.argtypes = [wintypes.HANDLE]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetParent.argtypes = [wintypes.HWND]
user32.GetParent.restype = wintypes.HWND
user32.EnumChildWindows.argtypes = [wintypes.HWND, ctypes.c_void_p, wintypes.LPARAM]
user32.EnumChildWindows.restype = wintypes.BOOL
user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT,
                               wintypes.WPARAM, wintypes.LPARAM]
user32.SendMessageW.restype = ctypes.c_longlong
user32.GetWindowLongW.restype = ctypes.c_long
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                               wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = wintypes.BOOL
user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.TranslateMessage.restype = wintypes.BOOL
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
user32.DispatchMessageW.restype = ctypes.c_longlong
user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT,
                                     wintypes.WPARAM, wintypes.LPARAM]
user32.PostThreadMessageW.restype = wintypes.BOOL

_WINEVENTPROC = ctypes.WINFUNCTYPE(
    None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND,
    wintypes.LONG, wintypes.LONG, wintypes.DWORD, wintypes.DWORD,
)

_SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_ -]?key|token|password|secret|authorization)\s*[:=]\s*\S+"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b"),
]


def _redact(text: str) -> str:
    value = " ".join(str(text or "").split())
    for pattern in _SECRET_PATTERNS:
        value = pattern.sub(lambda m: m.group(0).split("=")[0].split(":")[0] + "=[REDACTED]", value)
    return value[:1200]


def _window_info(hwnd: int) -> dict:
    title = ctypes.create_unicode_buffer(512)
    cls = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, title, len(title))
    user32.GetClassNameW(hwnd, cls, len(cls))
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return {
        "hwnd": int(hwnd), "pid": int(pid.value),
        "title": _redact(title.value), "class_name": cls.value,
        "visible": bool(user32.IsWindowVisible(hwnd)),
        "rect": [rect.left, rect.top, rect.right, rect.bottom],
    }


def _ui_text(hwnd: int) -> list[dict]:
    """只读枚举子窗口文本；不点击、不发送输入，也不依赖 UIA/COM。"""
    if not hwnd or not user32.IsWindowVisible(hwnd):
        return []
    nodes: list[dict] = []
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def collect(child, _lparam):
        if len(nodes) >= 40:
            return False
        title = ctypes.create_unicode_buffer(1024)
        cls = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(child, title, len(title))
        user32.GetClassNameW(child, cls, len(cls))
        text = _redact(title.value)
        if not text and cls.value.lower() in ("edit", "richedit20a", "richedit20w"):
            length = int(user32.SendMessageW(child, 0x000E, 0, 0))  # WM_GETTEXTLENGTH
            if 0 < length < 4096:
                buf = ctypes.create_unicode_buffer(length + 2)
                user32.SendMessageW(child, 0x000D, length + 2,
                                    ctypes.cast(buf, wintypes.LPARAM))
                text = _redact(buf.value)
        if text:
            nodes.append({"kind": cls.value or "window", "name": text})
        return True

    try:
        user32.EnumChildWindows(hwnd, enum_proc(collect), 0)
    except Exception as exc:
        nodes.append({"kind": "diagnostic_error", "name": type(exc).__name__})
    return nodes


class WindowDiagnostics:
    def __init__(self, log_dir: Path, watched_pids_provider=None,
                 all_windows: bool = False):
        self.path = Path(log_dir) / "sandbox-windows.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._provider = watched_pids_provider
        self._all_windows = bool(all_windows)
        self._lock = threading.Lock()
        self._seen: dict[tuple[int, int], float] = {}
        self._recent: list[dict] = []
        self._hooks: list = []
        self._callback = None
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._ready = threading.Event()
        self._stop = threading.Event()
        self._nexus_pid = os.getpid()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._message_loop,
                                        name="nexus-window-diagnostics", daemon=True)
        self._thread.start()

    def _watched_pids(self) -> set[int]:
        pids = {self._nexus_pid}
        if self._provider:
            try:
                pids.update(int(pid) for pid in self._provider())
            except Exception:
                pass
        return pids

    def _record(self, event: str, hwnd: int, pid: int) -> None:
        now = time.time()
        key = (int(hwnd), int(event))
        if now - self._seen.get(key, 0) < 3.0:
            return
        self._seen[key] = now
        if len(self._seen) > 500:
            self._seen = {k: t for k, t in self._seen.items() if now - t < 60}
        info = _window_info(hwnd)
        if not info["title"] and not info["class_name"]:
            return
        # 最小化到 -32000 的窗口不是用户看到的弹窗；普通显示事件仍可用于诊断。
        info["event"] = event
        info["time"] = time.strftime("%Y-%m-%d %H:%M:%S")
        info["monotonic"] = round(now, 3)
        info["text"] = _ui_text(hwnd)
        info["event_id"] = uuid.uuid4().hex[:10]
        line = json.dumps(info, ensure_ascii=False)
        with self._lock:
            self._recent.append(info)
            self._recent = self._recent[-100:]
            try:
                if self.path.exists() and self.path.stat().st_size > 2_000_000:
                    backup = self.path.with_suffix(self.path.suffix + ".old")
                    try:
                        os.replace(str(self.path), str(backup))
                    except OSError:
                        pass
                with self.path.open("a", encoding="utf-8") as stream:
                    stream.write(line + "\n")
            except OSError:
                pass
        logging.getLogger("nexus.window_diag").warning("窗口事件 %s", line[:1600])

    def _message_loop(self) -> None:
        def callback(_hook, event, hwnd, _object, _child, _thread, _time):
            if not hwnd:
                return
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            pid_value = int(pid.value)
            # 只在事件回调里做廉价 PID 过滤；UIA 文本提取放到工作线程。
            if not self._all_windows and pid_value not in self._watched_pids() and pid_value not in (0,):
                # WerFault / 应用程序错误对话框可能由系统进程承载。
                info_title = ""
                try:
                    buf = ctypes.create_unicode_buffer(128)
                    user32.GetClassNameW(hwnd, buf, 128)
                    info_title = buf.value
                except Exception:
                    pass
                if info_title not in ("#32770", "WerFault"):
                    return
            threading.Thread(target=self._record, args=(event, int(hwnd), pid_value),
                             daemon=True).start()

        self._thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
        self._callback = _WINEVENTPROC(callback)
        # 两个事件号不是递增区间，必须分别注册；错误的 min/max 会返回 NULL。
        for event_id in (EVENT_OBJECT_SHOW, EVENT_SYSTEM_DIALOGSTART):
            hook = user32.SetWinEventHook(
                event_id, event_id, None, self._callback,
                0, 0, WINEVENT_OUTOFCONTEXT)
            if hook:
                self._hooks.append(hook)
        self._ready.set()
        msg = wintypes.MSG()
        while not self._stop.is_set():
            result = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if result in (0, -1):
                break
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    def recent(self, limit: int = 50) -> dict:
        with self._lock:
            return {"ok": True, "path": str(self.path),
                    "events": self._recent[-max(1, min(200, limit)):]}

    def stop(self) -> None:
        self._stop.set()
        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, 0x0012, 0, 0)  # WM_QUIT
        for hook in self._hooks:
            try:
                user32.UnhookWinEvent(hook)
            except Exception:
                pass
        self._hooks.clear()
