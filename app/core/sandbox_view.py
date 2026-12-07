"""隐藏 Windows 沙箱自己的桌面窗口，画面由 Nexus 内的视频流显示。

Windows 11 新版沙箱使用 WinUI/RDP 复合窗口。SetParent 嵌入会干扰其最小化、
RDP 尺寸和连接状态，因此这里不修改父窗口、不移动窗口、不改变 WS_CHILD，
只做 SW_HIDE 与任务栏样式处理。所有 HWND 都必须属于本次运行关联的 PID。
"""
from __future__ import annotations

import ctypes
import logging
from ctypes import wintypes
from pathlib import Path

log = logging.getLogger("nexus.sandbox_view")

user32 = ctypes.windll.user32
GWL_EXSTYLE = -20
WS_EX_APPWINDOW = 0x00040000
WS_EX_TOOLWINDOW = 0x00000080
SW_HIDE = 0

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


def discover_sandbox_pids() -> list[int]:
    """按沙箱窗口找出当前远程会话进程，供挂载画面和退出清理使用。

    只认进程名属于 Windows Sandbox 的窗口，避免误伤其他 RDP/桌面窗口。
    """
    found: set[int] = set()

    def callback(hwnd, _lparam):
        title, cls = _window_text(hwnd)
        if title != "Windows Sandbox" and cls != "WinUIDesktopWin32WindowClass":
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        value = int(pid.value)
        if value and _process_name(value) in _SANDBOX_EXES:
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


def hide_windows_for_pids(pids: set[int]) -> int:
    """供后台监控调用的无状态隐藏；不恢复、不挂载、不改变窗口尺寸。"""
    windows = _top_windows_for_pids(pids, visible_only=True)
    changed = 0
    for window in windows:
        hwnd = window["hwnd"]
        try:
            user32.SetWindowLongW(
                hwnd, GWL_EXSTYLE,
                (window["exstyle"] & ~WS_EX_APPWINDOW) | WS_EX_TOOLWINDOW)
            user32.ShowWindow(hwnd, SW_HIDE)
            changed += 1
        except OSError:
            pass
    return changed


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
        windows = _top_windows_for_pids(self._pids)
        changed = 0
        for window in windows:
            hwnd = window["hwnd"]
            try:
                if hwnd not in self._hidden:
                    self._hidden[hwnd] = window["exstyle"]
                # 不使用最小化：直接 SW_HIDE，并去掉任务栏应用窗口标记。
                user32.SetWindowLongW(
                    hwnd, GWL_EXSTYLE,
                    (window["exstyle"] & ~WS_EX_APPWINDOW) | WS_EX_TOOLWINDOW)
                user32.ShowWindow(hwnd, SW_HIDE)
                changed += 1
            except OSError:
                log.debug("隐藏沙箱窗口失败 hwnd=%s", hwnd, exc_info=True)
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
