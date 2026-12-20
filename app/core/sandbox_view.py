"""隐藏 Windows 沙箱自己的桌面窗口，画面由 Nexus 内的视频流显示。

Windows 11 新版沙箱使用 WinUI/RDP 复合窗口。SetParent 嵌入会干扰其最小化、
RDP 尺寸和连接状态，因此这里不修改父窗口、不移动窗口、不改变 WS_CHILD。
隐藏优先使用 DWM Cloak（窗口仍处于“可见”状态但不可见、不可交互）；DWM Cloak
对部分 WinUI/RDP 窗口会失败，此时退化为“移出屏幕 + 全透明 + 工具窗口”，
绝不使用 SW_HIDE —— SW_HIDE 会让 RDP 客户端进入隐藏状态后把客户机指针回写到
宿主光标（偶发控制用户真实鼠标）。同时取消窗口的鼠标捕获，并在沙箱窗口抢占
前台时把前台还给用户原来的窗口。所有 HWND 都必须属于本次运行关联的 PID。
"""
from __future__ import annotations

import ctypes
import logging
import threading
import time
from ctypes import wintypes
from pathlib import Path

log = logging.getLogger("nexus.sandbox_view")

user32 = ctypes.windll.user32
GWL_EXSTYLE = -20
WS_EX_APPWINDOW = 0x00040000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000
LWA_ALPHA = 0x00000002
SW_HIDE = 0
SW_SHOWNOACTIVATE = 4
PARK_X = -32000
PARK_Y = -32000

user32.GetWindowLongW.restype = ctypes.c_long
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetWindowLongW.restype = ctypes.c_long
user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindow.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.EnumWindows.argtypes = [ctypes.c_void_p, wintypes.LPARAM]
user32.EnumWindows.restype = wintypes.BOOL
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL

_WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

# 独立 WinDLL 实例，避免覆盖其他模块对共享 ctypes.windll.user32 的参数声明。
_u = ctypes.WinDLL("user32", use_last_error=True)
_dwm = ctypes.WinDLL("dwmapi", use_last_error=True)
DWMWA_CLOAK = 13
DWMWA_CLOAKED = 14
WM_CANCELMODE = 0x001F
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
_CHILDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
_u.GetForegroundWindow.argtypes = []
_u.GetForegroundWindow.restype = wintypes.HWND
_u.SetForegroundWindow.argtypes = [wintypes.HWND]
_u.SetForegroundWindow.restype = wintypes.BOOL
_u.BringWindowToTop.argtypes = [wintypes.HWND]
_u.BringWindowToTop.restype = wintypes.BOOL
_u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_u.GetWindowThreadProcessId.restype = wintypes.DWORD
_u.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
_u.AttachThreadInput.restype = wintypes.BOOL
_u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_u.PostMessageW.restype = wintypes.BOOL
_u.EnumChildWindows.argtypes = [wintypes.HWND, ctypes.c_void_p, wintypes.LPARAM]
_u.EnumChildWindows.restype = wintypes.BOOL
_u.SetWindowPos.argtypes = [
    wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
    ctypes.c_int, ctypes.c_int, wintypes.UINT]
_u.SetWindowPos.restype = wintypes.BOOL
_u.SetLayeredWindowAttributes.argtypes = [
    wintypes.HWND, wintypes.COLORREF, wintypes.BYTE, wintypes.DWORD]
_u.SetLayeredWindowAttributes.restype = wintypes.BOOL
_u.IsWindow.argtypes = [wintypes.HWND]
_u.IsWindow.restype = wintypes.BOOL
_u.IsWindowVisible.argtypes = [wintypes.HWND]
_u.IsWindowVisible.restype = wintypes.BOOL
_dwm.DwmSetWindowAttribute.argtypes = [
    wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
_dwm.DwmSetWindowAttribute.restype = ctypes.c_long
_dwm.DwmGetWindowAttribute.argtypes = [
    wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
_dwm.DwmGetWindowAttribute.restype = ctypes.c_long

_foreground_lock = threading.Lock()
_foreign_foreground = 0

kernel32 = ctypes.windll.kernel32
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_SANDBOX_EXES = {
    "windowssandboxremotesession.exe",
    "windowssandboxclient.exe",
    "windowssandbox.exe",
}
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL


def _process_name(pid: int) -> str:
    handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not handle:
        return ""
    try:
        size = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return ""
        return Path(buf.value).name.lower()
    finally:
        kernel32.CloseHandle(handle)


_pid_name_cache: dict[int, tuple[float, str]] = {}
_pid_name_lock = threading.Lock()


def _cached_process_name(pid: int) -> str:
    now = time.monotonic()
    with _pid_name_lock:
        hit = _pid_name_cache.get(pid)
        if hit is not None and now - hit[0] < 5.0:
            return hit[1]
    name = _process_name(pid)
    with _pid_name_lock:
        if len(_pid_name_cache) > 512:
            _pid_name_cache.clear()
        _pid_name_cache[pid] = (now, name)
    return name


def discover_sandbox_pids() -> list[int]:
    """找出当前沙箱进程（WindowsSandbox / RemoteSession / Client）。

    直接按窗口所属进程名判断，不再逐个窗口读取标题：高频守卫每 60ms
    调用一次，读取跨进程标题既慢又可能阻塞在无响应的窗口上。
    """
    found: set[int] = set()

    def callback(hwnd, _lparam):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        value = int(pid.value)
        if value and _cached_process_name(value) in _SANDBOX_EXES:
            # 命中缓存后再次确认，避免 PID 复用后把无关进程当成沙箱窗口。
            if _process_name(value) in _SANDBOX_EXES:
                found.add(value)
        return True

    user32.EnumWindows(_WNDENUMPROC(callback), 0)
    return sorted(found)



def _window_text(hwnd: int) -> tuple[str, str]:
    title = ctypes.create_unicode_buffer(512)
    cls = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, title, len(title))
    user32.GetClassNameW(hwnd, cls, len(cls))
    return title.value, cls.value


def _top_windows_for_pids(pids: set[int], visible_only: bool = False) -> list[dict]:
    found: list[dict] = []

    def callback(hwnd, _lparam):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if int(pid.value) not in pids:
            return True
        if visible_only and not user32.IsWindowVisible(hwnd):
            return True
        title, cls = _window_text(hwnd)
        exstyle = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return True
        width = rect.right - rect.left
        height = rect.bottom - rect.top
        # 只隐藏会话主窗口，不动 RDP 内部的声音、剪贴板和 IME 辅助窗口。
        if width < 120 or height < 80:
            return True
        cls_lower = cls.lower()
        if cls_lower.startswith("rdp") or "ime" in cls_lower or "sound" in cls_lower:
            return True
        found.append({
            "hwnd": int(hwnd), "pid": int(pid.value), "title": title,
            "class_name": cls, "width": width, "height": height,
            "area": width * height, "exstyle": exstyle,
        })
        return True

    user32.EnumWindows(_WNDENUMPROC(callback), 0)
    found.sort(key=lambda item: item["area"], reverse=True)
    return found


def resize_windows_for_pids(pids: set[int], width: int, height: int) -> dict:
    """在不显示外部窗口的前提下调整 RDP 主窗口，尝试触发动态分辨率。

    新版 Windows Sandbox 没有公开的 .wsb 分辨率字段，客户机 ChangeDisplaySettings
    也可能受 RDP 会话限制。调整远程会话窗口是补充路径；最终尺寸由客户机心跳确认。
    """
    windows = _top_windows_for_pids(pids)
    if not windows:
        return {"ok": False, "resized": 0, "error": "没有找到可调整的沙箱会话窗口。"}
    # 使用独立 WinDLL 实例设置 argtypes，避免影响 pywebview 的窗口拖动逻辑。
    local_user32 = ctypes.WinDLL("user32", use_last_error=True)
    local_user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    local_user32.GetClientRect.restype = wintypes.BOOL
    local_user32.SetWindowPos.argtypes = [
        wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_int, wintypes.UINT]
    local_user32.SetWindowPos.restype = wintypes.BOOL
    changed = []
    for window in windows[:1]:
        hwnd = window["hwnd"]
        client = wintypes.RECT()
        extra_w, extra_h = 0, 0
        if local_user32.GetClientRect(hwnd, ctypes.byref(client)):
            extra_w = max(0, window["width"] - (client.right - client.left))
            extra_h = max(0, window["height"] - (client.bottom - client.top))
        outer_w = max(640, int(width) + extra_w)
        outer_h = max(480, int(height) + extra_h)
        # SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE；不显示、不抢焦点。
        ok = bool(local_user32.SetWindowPos(
            hwnd, None, 0, 0, outer_w, outer_h, 0x0002 | 0x0004 | 0x0010))
        if ok:
            changed.append({"hwnd": hwnd, "width": outer_w, "height": outer_h})
    return {"ok": bool(changed), "resized": len(changed), "windows": changed}


def _window_pid(hwnd: int) -> int:
    pid = wintypes.DWORD()
    _u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def _is_cloaked(hwnd: int) -> bool:
    try:
        flag = wintypes.DWORD(0)
        hr = _dwm.DwmGetWindowAttribute(
            hwnd, DWMWA_CLOAKED, ctypes.byref(flag), ctypes.sizeof(flag))
        return hr == 0 and bool(flag.value)
    except Exception:
        return False


def _release_pointer(hwnd: int) -> None:
    """让沙箱窗口及子窗口取消鼠标捕获，切断 RDP 客户端对宿主指针的接管。"""
    try:
        _u.PostMessageW(hwnd, WM_CANCELMODE, 0, 0)
        children: list[int] = []

        def collect(child, _lparam):
            children.append(int(child))
            return True

        _u.EnumChildWindows(hwnd, _CHILDENUMPROC(collect), 0)
        for child in children:
            _u.PostMessageW(child, WM_CANCELMODE, 0, 0)
    except Exception:
        log.debug("释放沙箱窗口鼠标捕获失败 hwnd=%s", hwnd, exc_info=True)


def _remember_foreground(sandbox_pids: set[int]) -> bool:
    """记录属于用户的前台窗口；若当前前台是沙箱窗口则返回 True。"""
    global _foreign_foreground
    try:
        fg = int(_u.GetForegroundWindow() or 0)
    except Exception:
        return False
    if not fg:
        return False
    pid = _window_pid(fg)
    if pid in sandbox_pids:
        return True
    if _u.IsWindowVisible(fg):
        with _foreground_lock:
            _foreign_foreground = fg
    return False


def _restore_foreign_foreground() -> bool:
    """把前台还给用户原来的窗口；失败时下一次巡检会继续尝试。"""
    with _foreground_lock:
        target = _foreign_foreground
    if not target or not _u.IsWindow(target):
        return True
    try:
        if int(_u.GetForegroundWindow() or 0) == target:
            return True
        current_tid = int(ctypes.windll.kernel32.GetCurrentThreadId())
        fg = int(_u.GetForegroundWindow() or 0)
        fg_tid = int(_u.GetWindowThreadProcessId(fg, None)) if fg else 0
        target_tid = int(_u.GetWindowThreadProcessId(target, None))
        attached: list[int] = []
        try:
            for tid in {fg_tid, target_tid}:
                if tid and tid != current_tid and _u.AttachThreadInput(current_tid, tid, True):
                    attached.append(tid)
            _u.BringWindowToTop(target)
            _u.SetForegroundWindow(target)
            return int(_u.GetForegroundWindow() or 0) == target
        finally:
            for tid in attached:
                _u.AttachThreadInput(current_tid, tid, False)
    except Exception:
        log.debug("恢复宿主前台窗口失败", exc_info=True)
        return False


_parked_hwnds: set[int] = set()
_parked_lock = threading.Lock()


def _is_offscreen(hwnd: int) -> bool:
    """窗口是否已被本模块移到屏幕外（排除系统最小化窗口的 -32000 坐标）。"""
    with _parked_lock:
        if int(hwnd) not in _parked_hwnds:
            return False
    rect = wintypes.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return False
    if rect.left <= -15000 or rect.top <= -15000:
        return True
    # 窗口被系统/程序移回屏幕内：清除标记，让下一轮守卫重新隐藏
    with _parked_lock:
        _parked_hwnds.discard(int(hwnd))
    return False


def _park_window(window: dict) -> None:
    """把沙箱会话窗口移到屏幕外并全透明，同时保持“可见”状态。

    绝不调用 SW_HIDE：隐藏状态会让 RDP 客户端把客户机指针位置回写到宿主
    光标，偶发控制用户的真实鼠标。移出屏幕 + WS_EX_LAYERED 全透明 + 工具
    窗口后，窗口在系统看来仍可见，不会触发该链路，也不会出现在任务栏。
    """
    hwnd = int(window["hwnd"])
    exstyle = int(window.get("exstyle", 0))
    if not exstyle:
        try:
            exstyle = int(user32.GetWindowLongW(hwnd, GWL_EXSTYLE))
        except OSError:
            exstyle = 0
    new_style = ((exstyle & ~WS_EX_APPWINDOW)
                 | WS_EX_TOOLWINDOW | WS_EX_LAYERED | WS_EX_NOACTIVATE)
    try:
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_style)
        _u.SetLayeredWindowAttributes(hwnd, 0, 0, LWA_ALPHA)
    except OSError:
        log.debug("设置沙箱窗口透明失败 hwnd=%s", hwnd, exc_info=True)
    _u.SetWindowPos(
        hwnd, None, PARK_X, PARK_Y, 0, 0,
        SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)
    with _parked_lock:
        _parked_hwnds.add(hwnd)


def _conceal_window(window: dict) -> str:
    """隐藏窗口并取消其鼠标捕获；DWM Cloak 失败时移出屏幕，绝不 SW_HIDE。"""
    hwnd = int(window["hwnd"])
    # 旧版本遗留或恢复连接的窗口可能处于 SW_HIDE：这种隐藏态仍会让 RDP 客户端
    # 回写宿主指针。先移到屏外并透明，再以不激活方式恢复“可见”状态，彻底离开该链路。
    if not user32.IsWindowVisible(hwnd):
        _park_window(window)
        try:
            user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
        except OSError:
            log.debug("以不激活方式恢复沙箱窗口可见失败 hwnd=%s", hwnd, exc_info=True)
        _release_pointer(hwnd)
        return "offscreen_revived"
    exstyle = int(window.get("exstyle", 0))
    try:
        new_style = (exstyle & ~WS_EX_APPWINDOW) | WS_EX_TOOLWINDOW
        if new_style != exstyle:
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_style)
            _u.SetWindowPos(
                hwnd, None, 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED)
    except OSError:
        pass
    method = "dwm_cloak"
    if not _is_cloaked(hwnd):
        try:
            flag = wintypes.DWORD(1)
            hr = _dwm.DwmSetWindowAttribute(
                hwnd, DWMWA_CLOAK, ctypes.byref(flag), ctypes.sizeof(flag))
            if hr != 0:
                method = "offscreen"
                log.debug("DWM Cloak 失败 hr=0x%08x，改用移出屏幕隐藏 hwnd=%s",
                          hr & 0xFFFFFFFF, hwnd)
        except Exception:
            method = "offscreen"
        if method == "offscreen":
            _park_window(window)
    _release_pointer(hwnd)
    return method


def hide_windows_for_pids(pids: set[int]) -> int:
    """供后台监控/守卫调用：隐藏窗口、解除鼠标捕获并归还被抢走的前台。"""
    pids = {int(pid) for pid in pids if pid}
    if not pids:
        return 0
    focus_stolen = _remember_foreground(pids)
    windows = _top_windows_for_pids(pids, visible_only=False)
    changed = 0
    for window in windows:
        hwnd = window["hwnd"]
        if _is_cloaked(hwnd) or _is_offscreen(hwnd):
            _release_pointer(hwnd)
            continue
        try:
            _conceal_window(window)
            changed += 1
        except OSError:
            log.debug("隐藏沙箱窗口失败 hwnd=%s", hwnd, exc_info=True)
    fg = int(_u.GetForegroundWindow() or 0)
    if focus_stolen or (fg and _window_pid(fg) in pids):
        _restore_foreign_foreground()
    return changed


class SandboxWindowGuard:
    """沙箱启动即开始的高频窗口守卫。

    每 60ms 枚举一次沙箱窗口：一出现就立即 Cloak 并取消鼠标捕获，同时在
    沙箱抢占前台时把焦点还给用户原窗口，避免启动阶段窗口闪现和指针回写。
    """

    def __init__(self, pids_provider=None, interval: float = 0.06):
        self._provider = pids_provider
        self._interval = max(0.02, float(interval))
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._stolen = False
        self._lock = threading.Lock()

    def start(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(
                target=self._run, name="nexus-sandbox-window-guard", daemon=True)
            self._thread.start()

    def stop(self, timeout: float = 1.0) -> None:
        with self._lock:
            thread = self._thread
            self._thread = None
        self._stop.set()
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=timeout)

    def _pids(self) -> set[int]:
        pids: set[int] = set()
        try:
            pids.update(discover_sandbox_pids())
        except Exception:
            pass
        if self._provider:
            try:
                pids.update(int(pid) for pid in (self._provider() or []) if pid)
            except Exception:
                pass
        return pids

    def scan(self) -> int:
        pids = self._pids()
        if not pids:
            self._stolen = False
            try:
                fg = int(_u.GetForegroundWindow() or 0)
                if fg and _u.IsWindowVisible(fg):
                    with _foreground_lock:
                        global _foreign_foreground
                        _foreign_foreground = fg
            except Exception:
                pass
            return 0
        if _remember_foreground(pids):
            self._stolen = True
        windows = _top_windows_for_pids(pids, visible_only=False)
        changed = 0
        for window in windows:
            hwnd = window["hwnd"]
            if _is_cloaked(hwnd) or _is_offscreen(hwnd):
                _release_pointer(hwnd)
                continue
            method = _conceal_window(window)
            changed += 1
            log.info("隐藏沙箱窗口 hwnd=%s pid=%s method=%s", hwnd, window["pid"], method)
        fg = int(_u.GetForegroundWindow() or 0)
        if fg:
            if _window_pid(fg) in pids:
                _release_pointer(fg)
                self._stolen = True
            elif self._stolen:
                self._stolen = False
        if self._stolen:
            if _restore_foreign_foreground():
                self._stolen = False
        return changed

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.scan()
            except Exception:
                log.debug("沙箱窗口守卫巡检异常", exc_info=True)
            self._stop.wait(self._interval)


class SandboxViewHost:
    """兼容旧名称；实际职责是隐藏外部窗口，不承载画面。"""

    def __init__(self, main_hwnd=None):
        self._main_hwnd = main_hwnd
        self._pids: set[int] = set()
        self._hidden: dict[int, int] = {}

    def set_candidates(self, pids: list[int] | set[int]) -> None:
        self._pids = {int(pid) for pid in pids if pid}

    def hide(self, pids: list[int] | set[int] | None = None,
             discover: bool = False) -> dict:
        if pids is not None:
            self.set_candidates(pids)
        if discover and not self._pids:
            # 恢复旧运行或心跳尚未刷新时，按窗口反查沙箱进程，避免外部窗口闪现。
            found = discover_sandbox_pids()
            if found:
                self.set_candidates(found)
        windows = _top_windows_for_pids(self._pids, visible_only=False)
        focus_stolen = _remember_foreground(self._pids)
        changed = 0
        for window in windows:
            hwnd = window["hwnd"]
            if _is_cloaked(hwnd) or _is_offscreen(hwnd):
                _release_pointer(hwnd)
                continue
            try:
                if hwnd not in self._hidden:
                    self._hidden[hwnd] = window["exstyle"]
                # 优先 DWM Cloak，失败时移出屏幕；避免 SW_HIDE 触发 RDP 客户端向宿主回写指针。
                _conceal_window(window)
                changed += 1
            except OSError:
                log.debug("隐藏沙箱窗口失败 hwnd=%s", hwnd, exc_info=True)
        fg = int(_u.GetForegroundWindow() or 0)
        if focus_stolen or (fg and _window_pid(fg) in self._pids):
            _restore_foreign_foreground()
        return {"ok": True, "hidden": changed, "candidate_pids": sorted(self._pids),
                "windows": windows}

    def detach(self) -> None:
        # 标签切换不应让外部窗口重新出现；保持隐藏。
        self.hide()

    def close(self) -> None:
        # Nexus 退出时会一并结束本次沙箱（见 SandboxManager.shutdown）。
        # 不再把外部窗口恢复显示，否则任务栏会重新出现一个已失去控制的沙箱窗口。
        self._hidden.clear()

    def status(self) -> dict:
        return {"hidden_hwnds": list(self._hidden), "candidate_pids": sorted(self._pids)}
