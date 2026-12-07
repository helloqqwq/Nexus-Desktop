"""识别高开销的用户程序，并在用户确认后关闭。

安全边界：
- 只考虑拥有可见窗口的用户程序；
- 永不包含 Nexus 自身、Windows 目录下的系统进程、游戏与游戏平台；
- 关闭前重新校验进程名与排除规则，避免 PID 复用误杀。
"""
from __future__ import annotations

import ctypes
import os
import time
from ctypes import wintypes

from .game_guard import (
    GAME_DIR_MARKERS, KNOWN_GAMES, LAUNCHERS, _NON_GAME, _foreground_pid,
    _process_path,
)
from .perf import process_cpu_seconds, process_table, process_tree, process_working_set_mb

_IS_WIN = os.name == "nt"

# 系统关键进程：绝不推荐、绝不关闭
SYSTEM_NAMES = {
    "system", "system idle process", "registry", "memory compression",
    "smss.exe", "csrss.exe", "wininit.exe", "winlogon.exe", "services.exe",
    "lsass.exe", "lsaiso.exe", "svchost.exe", "fontdrvhost.exe", "dwm.exe",
    "explorer.exe", "conhost.exe", "sihost.exe", "taskhostw.exe", "ctfmon.exe",
    "audiodg.exe", "spoolsv.exe", "runtimebroker.exe", "shellexperiencehost.exe",
    "startmenuexperiencehost.exe", "searchapp.exe", "searchhost.exe",
    "textinputhost.exe", "msmpeng.exe", "nissrv.exe", "securityhealthservice.exe",
    "securityhealthsystray.exe", "wudfhost.exe", "dllhost.exe", "wmiprvse.exe",
    "python.exe", "pythonw.exe", "nexus.exe",
}

_WM_CLOSE = 0x0010
_PROCESS_TERMINATE = 0x0001
_GWL_EXSTYLE = -20
_WS_EX_TOOLWINDOW = 0x00000080

if _IS_WIN:
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    _user32.EnumWindows.argtypes = [_WNDENUMPROC, wintypes.LPARAM]
    _user32.EnumWindows.restype = wintypes.BOOL
    _user32.IsWindowVisible.argtypes = [wintypes.HWND]
    _user32.IsWindowVisible.restype = wintypes.BOOL
    _user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    _user32.GetWindowTextLengthW.restype = ctypes.c_int
    _user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.GetWindowTextW.restype = ctypes.c_int
    _user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    _user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.GetWindowLongW.restype = wintypes.LONG
    _user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    _user32.PostMessageW.restype = wintypes.BOOL
    _kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel32.OpenProcess.restype = ctypes.c_void_p
    _kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    _kernel32.TerminateProcess.argtypes = [ctypes.c_void_p, wintypes.UINT]
    _kernel32.TerminateProcess.restype = wintypes.BOOL


def _visible_windows() -> dict[int, str]:
    """pid -> 首个可见且有标题的窗口标题。"""
    if not _IS_WIN:
        return {}
    result: dict[int, str] = {}

    def callback(hwnd, _lparam):
        try:
            if not _user32.IsWindowVisible(hwnd):
                return True
            if _user32.GetWindowTextLengthW(hwnd) <= 0:
                return True
            if int(_user32.GetWindowLongW(hwnd, _GWL_EXSTYLE)) & _WS_EX_TOOLWINDOW:
                return True
            pid = wintypes.DWORD(0)
            _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value and pid.value not in result:
                buf = ctypes.create_unicode_buffer(512)
                _user32.GetWindowTextW(hwnd, buf, 512)
                title = (buf.value or "").strip()
                if title:
                    result[int(pid.value)] = title[:80]
        except Exception:
            pass
        return True

    try:
        _user32.EnumWindows(_WNDENUMPROC(callback), 0)
    except Exception:
        return {}
    return result


def _root_of(pid: int, table: dict[int, tuple[int, int, str]]) -> int:
    seen: set[int] = set()
    while pid in table and pid not in seen:
        seen.add(pid)
        parent = table[pid][0]
        if parent not in table or parent == 0:
            break
        parent_name = (table.get(parent, (0, 0, ""))[2] or "").lower()
        if parent_name in ("explorer.exe", "services.exe", "wininit.exe", "svchost.exe"):
            break
        pid = parent
    return pid


def _blocked(pid: int, name: str, path: str, nexus: set[int], fg_pid: int) -> bool:
    low = (name or "").lower()
    if pid in nexus or (fg_pid and pid == fg_pid):
        return True
    if low in SYSTEM_NAMES or low in LAUNCHERS or low in KNOWN_GAMES or low in _NON_GAME:
        return True
    if not path:
        return True
    lowered = path.lower()
    if "\\windows\\" in lowered or lowered.startswith("c:\\windows"):
        return True
    if any(marker in lowered for marker in GAME_DIR_MARKERS):
        return True
    return False


def _ancestors(pid: int, table: dict[int, tuple[int, int, str]]) -> set[int]:
    """Nexus 自身及其启动链，避免推荐关闭承载它的终端或 IDE。"""
    out: set[int] = set()
    seen: set[int] = set()
    while pid in table and pid not in seen:
        seen.add(pid)
        out.add(pid)
        pid = table[pid][0]
    return out


def _groups(table: dict[int, tuple[int, int, str]]) -> dict[int, list[int]]:
    groups: dict[int, list[int]] = {}
    for pid in table:
        groups.setdefault(_root_of(pid, table), []).append(pid)
    return groups


def scan(limit: int = 6) -> list[dict]:
    """返回按开销排序的可关闭用户程序。"""
    if not _IS_WIN:
        return []
    table = process_table()
    windows = _visible_windows()
    if not table or not windows:
        return []
    nexus = set(process_tree(os.getpid())) | _ancestors(os.getpid(), table)
    fg_pid = _foreground_pid()
    groups = _groups(table)
    candidates: list[tuple[int, str, str, str, list[int]]] = []
    claimed: set[int] = set()
    for pid, title in windows.items():
        root = _root_of(pid, table)
        if root in claimed or root not in groups:
            continue
        name = (table.get(root, (0, 0, ""))[2] or "")
        path = _process_path(root)
        if _blocked(root, name, path, nexus, fg_pid):
            continue
        claimed.add(root)
        candidates.append((root, name, path, title, groups[root]))
    if not candidates:
        return []

    pids: set[int] = set()
    for _root, _name, _path, _title, members in candidates:
        pids.update(members)
    first = {pid: process_cpu_seconds(pid) for pid in pids}
    time.sleep(0.55)
    second = {pid: process_cpu_seconds(pid) for pid in pids}
    cores = max(1, os.cpu_count() or 1)
    items: list[dict] = []
    for root, name, _path, title, members in candidates:
        cpu = 0.0
        for pid in members:
            a = first.get(pid)
            b = second.get(pid)
            if a is None or b is None:
                continue
            cpu += max(0.0, b - a)
        cpu = round(cpu / 0.55 / cores * 100.0, 1)
        mem = round(sum(process_working_set_mb(pid) for pid in members), 1)
        if cpu < 1.0 and mem < 250:
            continue
        items.append({
            "pid": int(root),
            "name": name,
            "title": title,
            "cpu": cpu,
            "mem_mb": mem,
            "score": round(mem * 0.4 + cpu * 10, 1),
            "processes": len(members),
        })
    items.sort(key=lambda item: item["score"], reverse=True)
    return items[:limit]


def _windows_of(pids: set[int]) -> list[int]:
    if not _IS_WIN:
        return []
    found: list[int] = []

    def callback(hwnd, _lparam):
        try:
            if not _user32.IsWindowVisible(hwnd):
                return True
            pid = wintypes.DWORD(0)
            _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if int(pid.value) in pids:
                found.append(int(hwnd))
        except Exception:
            pass
        return True

    try:
        _user32.EnumWindows(_WNDENUMPROC(callback), 0)
    except Exception:
        return []
    return found


def close_items(items: list[dict], force: bool = True) -> dict:
    """关闭用户确认的程序；先发 WM_CLOSE，超时后按 force 决定是否强制结束。"""
    table = process_table()
    nexus = set(process_tree(os.getpid())) | _ancestors(os.getpid(), table)
    fg_pid = _foreground_pid()
    target: list[tuple[int, str, list[int]]] = []
    skipped: list[str] = []
    for item in items or []:
        try:
            pid = int(item.get("pid") or 0)
            expected = str(item.get("name") or "")
        except (TypeError, ValueError):
            continue
        if not pid or pid not in table:
            skipped.append(expected or str(pid))
            continue
        name = (table.get(pid, (0, 0, ""))[2] or "")
        if expected and name.lower() != expected.lower():
            skipped.append(expected)
            continue
        path = _process_path(pid)
        if _blocked(pid, name, path, nexus, fg_pid):
            skipped.append(name)
            continue
        members = _groups(table).get(pid, [pid])
        target.append((pid, name, members))
    if not target:
        return {"ok": True, "closed": [], "failed": [], "skipped": skipped}

    for _pid, _name, members in target:
        for hwnd in _windows_of(set(members)):
            try:
                _user32.PostMessageW(hwnd, _WM_CLOSE, 0, 0)
            except Exception:
                pass

    deadline = time.time() + 2.6
    while time.time() < deadline:
        current = process_table()
        alive = [root for root, _name, members in target
                 if any(pid in current for pid in members)]
        if not alive:
            break
        time.sleep(0.15)

    closed: list[str] = []
    failed: list[str] = []
    current = process_table()
    for root, name, members in target:
        surviving = [pid for pid in members if pid in current]
        if surviving and force:
            for pid in surviving:
                handle = _kernel32.OpenProcess(_PROCESS_TERMINATE, False, pid)
                if not handle:
                    continue
                try:
                    _kernel32.TerminateProcess(handle, 1)
                finally:
                    _kernel32.CloseHandle(handle)
            time.sleep(0.1)
            current = process_table()
            surviving = [pid for pid in members if pid in current]
        if surviving:
            failed.append(name)
        else:
            closed.append(name)
    return {"ok": True, "closed": closed, "failed": failed, "skipped": skipped}
